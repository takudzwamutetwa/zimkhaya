import os
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from PIL import Image

from apps.core.models import AuditLog
from apps.listings.images import ImageRejected, process_image
from apps.listings.models import InvalidTransition, Listing, ListingImage
from apps.listings.testing import PRIVATE, ZimStayTestCase, png_bytes


class VisibilityTests(ZimStayTestCase):
    def test_only_published_listings_are_public(self):
        live = self.make_listing(status="published")
        hidden = {s: self.make_listing(status=s) for s in ["pending", "changes_requested", "paused", "rented", "rejected", "archived"]}
        self.assertEqual(self.client.get(live.get_absolute_url()).status_code, 200)
        for status, listing in hidden.items():
            self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404, status)
        search = self.client.get("/search/").content.decode()
        self.assertIn(live.get_absolute_url(), search)
        for listing in hidden.values():
            self.assertNotIn(listing.get_absolute_url(), search)
            self.assertNotIn(listing.get_absolute_url(), self.client.get("/").content.decode())

    def test_wrong_slug_redirects_to_canonical(self):
        listing = self.make_listing()
        response = self.client.get(f"/listings/{listing.reference}-wrong-words/")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], listing.get_absolute_url())
        self.assertEqual(self.client.get(f"/listings/{listing.reference}/").status_code, 301)

    def test_unknown_reference_is_404(self):
        self.assertEqual(self.client.get("/listings/ZS-99999/").status_code, 404)


class PrivacyTests(ZimStayTestCase):
    def test_privacy_public_pages(self):
        listing = self.make_listing()
        token = listing.issue_manage_token()
        pages = [
            "/", "/search/", "/search/?suburb=borrowdale", listing.get_absolute_url(),
            f"/favourites/cards/?refs={listing.reference}", "/favourites/", "/sitemap.xml", "/help/",
        ]
        secrets_ = list(PRIVATE.values()) + [token, listing.manage_token_hash]
        for url in pages:
            body = self.client.get(url).content.decode()
            for secret in secrets_:
                self.assertNotIn(secret, body, f"{secret!r} leaked on {url}")
            self.assertNotIn("wa.me/263771234567", body)

    def test_link_preview_tags_present_and_clean(self):
        listing = self.make_listing(price_usd=450)
        body = self.client.get(listing.get_absolute_url()).content.decode()
        self.assertIn('property="og:title"', body)
        self.assertIn("US$450", body)
        self.assertIn('property="og:image"', body)
        for secret in PRIVATE.values():
            self.assertNotIn(secret, body)

    def test_no_inline_styles_or_scripts(self):
        listing = self.make_listing()
        for url in ["/", "/search/", listing.get_absolute_url(), "/favourites/"]:
            body = self.client.get(url).content.decode()
            self.assertNotIn(' style="', body, url)
            self.assertNotIn("<script>", body, url)

    def test_no_verification_language(self):
        listing = self.make_listing()
        body = self.client.get(listing.get_absolute_url()).content.decode().lower()
        self.assertNotIn("verified", body)
        self.assertIn("availability confirmed", body)


class SearchTests(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.a = self.make_listing(suburb=self.borrowdale, property_type="house", rental_scope="whole", bedrooms=4, price_usd=900, furnished=False, amenities=["borehole", "solar", "parking"])
        self.b = self.make_listing(suburb=self.avondale, property_type="flat", rental_scope="whole", bedrooms=2, price_usd=400, furnished=True, amenities=["council_water", "secure"])
        self.c = self.make_listing(suburb=self.greendale, property_type="room", rental_scope="room", bedrooms=1, price_usd=120, furnished=True, amenities=["wifi"])
        self.d = self.make_listing(suburb=self.msasa, property_type="boarding_house", rental_scope="room", bedrooms=1, price_usd=80, available_from=timezone.localdate() + timedelta(days=20))
        self.hidden = self.make_listing(status="pending", suburb=self.borrowdale, price_usd=100)

    def refs(self, query):
        response = self.client.get("/search/" + query)
        self.assertEqual(response.status_code, 200)
        return {l.reference for l in response.context["page"].object_list}

    def test_each_filter(self):
        self.assertEqual(self.refs(""), {self.a.reference, self.b.reference, self.c.reference, self.d.reference})
        self.assertEqual(self.refs("?suburb=borrowdale"), {self.a.reference})
        self.assertEqual(self.refs("?suburb=borrowdale&suburb=avondale"), {self.a.reference, self.b.reference})
        self.assertEqual(self.refs("?type=flat&type=house"), {self.a.reference, self.b.reference})
        self.assertEqual(self.refs("?scope=room"), {self.c.reference, self.d.reference})
        self.assertEqual(self.refs("?beds=1"), {self.c.reference, self.d.reference})
        self.assertEqual(self.refs("?beds=4"), {self.a.reference})
        self.assertEqual(self.refs("?min=100&max=500"), {self.b.reference, self.c.reference})
        self.assertEqual(self.refs("?available=now"), {self.a.reference, self.b.reference, self.c.reference})
        self.assertEqual(self.refs("?furnished=1"), {self.b.reference, self.c.reference})

    def test_amenity_groups(self):
        self.assertEqual(self.refs("?amenity=water"), {self.a.reference, self.b.reference})
        self.assertEqual(self.refs("?amenity=power"), {self.a.reference})
        self.assertEqual(self.refs("?amenity=water&amenity=security"), {self.b.reference})
        self.assertEqual(self.refs("?amenity=water&amenity=power"), {self.a.reference})
        self.assertEqual(self.refs("?amenity=parking&amenity=security"), set())

    def test_combinations_and_budget_select(self):
        self.assertEqual(self.refs("?type=flat&furnished=1&min=300"), {self.b.reference})
        self.assertEqual(self.refs("?budget=100-200"), {self.c.reference})
        self.assertEqual(self.refs("?budget=-100"), {self.d.reference})
        self.assertEqual(self.refs("?budget=500-"), {self.a.reference})

    def test_sorting(self):
        asc = [l.reference for l in self.client.get("/search/?sort=price_asc").context["page"].object_list]
        self.assertEqual(asc, [self.d.reference, self.c.reference, self.b.reference, self.a.reference])
        desc = [l.reference for l in self.client.get("/search/?sort=price_desc").context["page"].object_list]
        self.assertEqual(desc, list(reversed(asc)))

    def test_invalid_values_are_ignored(self):
        everything = self.refs("")
        for query in ["?suburb=nowhere", "?type=castle", "?beds=99", "?min=abc&max=-5", "?sort=bogus", "?available=later", "?amenity=pool", "?page=abc", "?scope=x"]:
            self.assertEqual(self.refs(query), everything, query)

    def test_reversed_price_range_is_swapped(self):
        self.assertEqual(self.refs("?min=500&max=100"), {self.b.reference, self.c.reference})

    def test_count_and_empty_state(self):
        self.assertEqual(self.client.get("/search/count/?type=flat").json(), {"count": 1})
        response = self.client.get("/search/?min=5000")
        self.assertContains(response, "Nothing fits just yet")
        self.assertContains(response, "Clear filters")

    def test_pagination_is_twelve_per_page(self):
        for _ in range(10):
            self.make_listing(price_usd=250)
        first = self.client.get("/search/")
        self.assertEqual(len(first.context["page"].object_list), 12)
        self.assertEqual(first.context["count"], 14)
        self.assertEqual(len(self.client.get("/search/?page=2").context["page"].object_list), 2)
        self.assertEqual(self.client.get("/search/?page=999").status_code, 200)

    def test_active_filter_chips_can_be_removed(self):
        response = self.client.get("/search/?suburb=borrowdale&type=house")
        labels = [label for label, _ in response.context["chips"]]
        self.assertEqual(labels, ["Borrowdale", "House"])
        self.assertEqual(response.context["chips"][0][1], "type=house")


class HomeAndCardTests(ZimStayTestCase):
    def test_popular_locations_need_three_suburbs(self):
        self.make_listing(suburb=self.borrowdale)
        self.make_listing(suburb=self.avondale)
        self.assertNotContains(self.client.get("/"), "Popular locations")
        cache.clear()
        self.make_listing(suburb=self.greendale)
        self.assertContains(self.client.get("/"), "Popular locations")

    def test_home_shows_at_most_eight_recent_cards(self):
        for _ in range(10):
            self.make_listing()
        self.assertEqual(len(self.client.get("/").context["recent"]), 8)

    def test_home_empty_state(self):
        self.assertContains(self.client.get("/"), "No listings yet")

    def test_sample_label_and_availability_line(self):
        demo = self.make_listing(is_demo=True)
        self.assertContains(self.client.get(demo.get_absolute_url()), "Sample listing")
        self.assertContains(self.client.get("/search/"), "Sample listing")
        self.assertContains(self.client.get(demo.get_absolute_url()), "Availability confirmed today")

    def test_favourites_fragment_returns_only_published(self):
        live = self.make_listing()
        hidden = self.make_listing(status="paused")
        response = self.client.get(f"/favourites/cards/?refs={live.reference},{hidden.reference},bogus,ZS-1")
        self.assertContains(response, live.get_absolute_url())
        self.assertNotContains(response, hidden.get_absolute_url())

    def test_home_weight_under_150kb(self):
        self.make_listing()
        html = len(self.client.get("/").content)
        css = os.path.getsize(settings.BASE_DIR / "static" / "css" / "zimstay.css")
        js = os.path.getsize(settings.BASE_DIR / "static" / "js" / "favourites.js")
        self.assertLess(html + css + js, 150 * 1024)

    def test_view_count_increments(self):
        listing = self.make_listing()
        self.client.get(listing.get_absolute_url())
        listing.refresh_from_db()
        self.assertEqual(listing.view_count, 1)

    def test_stub_pages_exist(self):
        listing = self.make_listing()
        self.assertEqual(self.client.get("/list-accommodation/").status_code, 200)
        self.assertEqual(self.client.get(listing.get_absolute_url() + "enquire/").status_code, 200)
        hidden = self.make_listing(status="pending")
        self.assertEqual(self.client.get(hidden.get_absolute_url() + "enquire/").status_code, 404)


class ImagePipelineTests(ZimStayTestCase):
    def test_renditions_are_resized_jpegs(self):
        processed = process_image(BytesIO(png_bytes(size=(3200, 2400))), "big")
        sizes = {}
        for label in ("large", "medium", "thumb"):
            img = Image.open(BytesIO(getattr(processed, label)))
            self.assertEqual(img.format, "JPEG")
            sizes[label] = max(img.size)
        self.assertEqual(sizes, {"large": 1600, "medium": 800, "thumb": 400})
        self.assertEqual(len(processed.checksum), 64)

    def test_small_images_are_not_enlarged(self):
        processed = process_image(BytesIO(png_bytes(size=(300, 200))), "small")
        self.assertEqual(max(Image.open(BytesIO(processed.large)).size), 300)

    def test_metadata_is_removed(self):
        buffer = BytesIO()
        image = Image.new("RGB", (800, 600), (200, 50, 50))
        exif = Image.Exif()
        exif[0x010F] = "SecretCameraMaker"
        image.save(buffer, "JPEG", exif=exif)
        processed = process_image(BytesIO(buffer.getvalue()), "exif")
        for label in ("large", "medium", "thumb"):
            out = Image.open(BytesIO(getattr(processed, label)))
            self.assertEqual(len(out.getexif()), 0)
            self.assertNotIn(b"SecretCameraMaker", getattr(processed, label))

    def test_transparent_png_is_flattened(self):
        processed = process_image(BytesIO(png_bytes(mode="RGBA", color=(0, 0, 0, 0))), "alpha")
        self.assertEqual(Image.open(BytesIO(processed.thumb)).mode, "RGB")

    def test_orientation_is_applied(self):
        buffer = BytesIO()
        image = Image.new("RGB", (800, 400), (10, 10, 10))
        exif = Image.Exif()
        exif[0x0112] = 6  # rotate 90
        image.save(buffer, "JPEG", exif=exif)
        out = Image.open(BytesIO(process_image(BytesIO(buffer.getvalue()), "rot").large))
        self.assertGreater(out.size[1], out.size[0])

    def test_rejections(self):
        with self.assertRaises(ImageRejected):
            process_image(BytesIO(b"not an image at all"), "text")
        with self.assertRaises(ImageRejected):
            process_image(BytesIO(b""), "empty")
        gif = BytesIO()
        Image.new("RGB", (50, 50)).save(gif, "GIF")
        with self.assertRaises(ImageRejected):
            process_image(BytesIO(gif.getvalue()), "gif")
        corrupt = png_bytes()[:200]
        with self.assertRaises(ImageRejected):
            process_image(BytesIO(corrupt), "corrupt")

    @override_settings(IMAGE_MAX_BYTES=100)
    def test_oversized_file_rejected(self):
        with self.assertRaises(ImageRejected):
            process_image(BytesIO(png_bytes(size=(600, 600))), "big file")

    @override_settings(IMAGE_MAX_PIXELS=10_000)
    def test_too_many_pixels_rejected(self):
        with self.assertRaises(ImageRejected):
            process_image(BytesIO(png_bytes(size=(400, 400))), "many pixels")


class TransitionTests(ZimStayTestCase):
    def test_allowed_moves_work_and_are_logged(self):
        listing = self.make_listing(status="pending")
        listing.transition("published")
        self.assertEqual(listing.status, "published")
        self.assertIsNotNone(listing.published_at)
        self.assertIsNotNone(listing.last_confirmed_at)
        listing.transition("paused")
        self.assertEqual(listing.pause_reason, "admin")
        listing.transition("published")
        listing.transition("rented")
        listing.transition("published")
        listing.transition("archived")
        actions = list(AuditLog.objects.filter(object_type="listing", object_id=listing.pk).order_by("id").values_list("action", flat=True))
        self.assertEqual(actions, ["approved", "paused", "resumed", "rented", "resumed", "archived"])

    def test_forbidden_moves_are_refused(self):
        listing = self.make_listing(status="pending")
        for target in ["paused", "rented", "pending"]:
            with self.assertRaises(InvalidTransition):
                listing.transition(target)
        rented = self.make_listing(status="rented")
        with self.assertRaises(InvalidTransition):
            rented.transition("paused")
        archived = self.make_listing(status="archived")
        with self.assertRaises(InvalidTransition):
            archived.transition("published")
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_requirements(self):
        no_photo = self.make_listing(status="pending", with_image=False)
        with self.assertRaises(InvalidTransition):
            no_photo.transition("published")
        listing = self.make_listing(status="pending")
        with self.assertRaises(InvalidTransition):
            listing.transition("changes_requested")
        with self.assertRaises(InvalidTransition):
            listing.transition("rejected", note="   ")
        listing.transition("changes_requested", note="Please add a clearer photo")
        listing.transition("pending")
        listing.transition("rejected", note="Looks like a duplicate")
        listing.transition("pending")
        self.assertEqual(listing.status, "pending")

    def test_reconfirm_resumes_auto_paused(self):
        listing = self.make_listing()
        listing.transition("paused", pause_reason="auto_unconfirmed")
        self.assertEqual(listing.pause_reason, "auto_unconfirmed")
        listing.reconfirm(actor_label="lister via manage link")
        self.assertEqual(listing.status, "published")
        self.assertEqual(listing.pause_reason, "")

    def test_reference_and_title_generation(self):
        listing = self.make_listing(bedrooms=3, property_type="house", suburb=self.borrowdale)
        self.assertEqual(listing.reference, f"ZS-{listing.pk + 1000}")
        self.assertEqual(listing.title, "3 bedroom house in Borrowdale")
        self.assertTrue(listing.get_absolute_url().startswith(f"/listings/{listing.reference}-3-bedroom-house-in-borrowdale"))

    def test_manage_token_is_stored_hashed(self):
        listing = self.make_listing()
        token = listing.issue_manage_token()
        self.assertNotEqual(listing.manage_token_hash, token)
        self.assertEqual(listing.manage_token_hash, Listing.hash_token(token))


class SeedTests(ZimStayTestCase):
    def test_seed_and_purge(self):
        call_command("seed_locations", verbosity=0)
        call_command("seed_demo", verbosity=0)
        demo = Listing.objects.filter(is_demo=True)
        self.assertEqual(demo.count(), 18)
        self.assertEqual(demo.filter(status="published").count(), 18)
        self.assertEqual(demo.values("suburb").distinct().count(), 8)
        self.assertEqual(set(demo.values_list("property_type", flat=True)), {"room", "cottage", "flat", "house", "boarding_house"})
        for listing in demo:
            self.assertGreaterEqual(listing.images.count(), 3)
        files = [i.image_thumb.path for i in ListingImage.objects.all()[:3]]
        self.assertTrue(all(os.path.exists(f) for f in files))
        self.assertEqual(self.client.get("/").status_code, 200)
        call_command("purge_demo", verbosity=0)
        self.assertEqual(Listing.objects.count(), 0)
        self.assertFalse(any(os.path.exists(f) for f in files))

    def test_seed_locations_is_repeatable(self):
        call_command("seed_locations", verbosity=0)
        call_command("seed_locations", verbosity=0)
        from apps.listings.models import Suburb
        self.assertEqual(Suburb.objects.filter(city__slug="harare", slug="borrowdale").count(), 1)


class ConverterTests(SimpleTestCase):
    def test_converter_pattern(self):
        import re
        from apps.listings.converters import ListingRefSlugConverter as C
        pattern = re.compile(f"^{C.regex}$")
        for good in ["ZS-1042", "ZS-1042-3-bedroom-house-borrowdale"]:
            self.assertTrue(pattern.match(good), good)
        for bad in ["zs-1", "ZS-", "XX-1042", "ZS-10/42"]:
            self.assertFalse(pattern.match(bad), bad)

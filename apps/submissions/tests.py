from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.core.models import AuditLog, SiteSettings
from apps.listings.models import Listing
from apps.listings.testing import ZimStayTestCase, png_bytes
from apps.submissions.duplicates import normalise_address

SUBMIT = "/list-accommodation/"
_counter = [0]


def photo(color=None, name=None):
    _counter[0] += 1
    n = _counter[0]
    color = color or ((n * 37) % 255, (n * 91) % 255, (n * 53) % 255)
    return SimpleUploadedFile(name or f"photo{n}.png", png_bytes(color=color), content_type="image/png")


class SubmitBase(ZimStayTestCase):
    def payload(self, **over):
        data = {
            "lister_name": "Tendai Moyo",
            "lister_phone": "077 123 4567",
            "lister_role": "owner",
            "lister_email": "",
            "property_type": "house",
            "rental_scope": "whole",
            "suburb": self.borrowdale.pk,
            "address_private": "",
            "price_usd": "450",
            "deposit_usd": "",
            "bedrooms": "3",
            "bathrooms": "2",
            "available_from": "",
            "tenant_preference": "any",
            "house_rules": "",
            "description": "A quiet three bedroom house with a big garden near the shops.",
            "authority_confirmed": "on",
            "terms_accepted": "on",
            "website_url": "",
            "photos": [photo(), photo()],
        }
        data.update(over)
        return {k: v for k, v in data.items() if v is not None}

    def submit(self, **over):
        extra = {}
        if "REMOTE_ADDR" in over:
            extra["REMOTE_ADDR"] = over.pop("REMOTE_ADDR")
        return self.client.post(SUBMIT, self.payload(**over), **extra)

    def submit_ok(self, **over):
        response = self.submit(**over)
        self.assertEqual(response.status_code, 302, self._why(response, "error_items"))
        return response

    def new_listing(self):
        return Listing.objects.order_by("-id").first()


class SubmissionFlowTests(SubmitBase):
    def test_form_page_loads(self):
        response = self.client.get(SUBMIT)
        self.assertEqual(response.status_code, 200)
        for text in ["Your details", "The property", "Photos", "Review", 'enctype="multipart/form-data"']:
            self.assertContains(response, text)

    def test_valid_submission_creates_pending_listing(self):
        response = self.submit_ok()
        listing = self.new_listing()
        self.assertEqual(listing.status, "pending")
        self.assertEqual(listing.images.count(), 2)
        self.assertRegex(listing.reference, r"^ZS-\d+$")
        self.assertEqual(listing.lister_phone, "+263771234567")
        self.assertEqual(listing.city, self.city)
        self.assertEqual(listing.title, "3 bedroom house in Borrowdale")
        self.assertIsNotNone(listing.authority_confirmed_at)
        self.assertIsNotNone(listing.terms_accepted_at)
        self.assertEqual(response["Location"], f"/list-accommodation/thanks/{listing.reference}/")
        self.assertTrue(AuditLog.objects.filter(object_type="listing", object_id=listing.pk, action="submitted").exists())

    def test_confirmation_shows_manage_link_once_and_only_hash_is_stored(self):
        self.submit_ok()
        listing = self.new_listing()
        first = self.client.get(f"/list-accommodation/thanks/{listing.reference}/")
        body = first.content.decode()
        self.assertIn(listing.reference, body)
        self.assertIn("/manage-listing/", body)
        self.assertEqual(first["Cache-Control"].count("no-store"), 1)
        self.assertEqual(first["Referrer-Policy"], "same-origin")
        token = body.split("/manage-listing/")[1].split('"')[0].strip("/")
        self.assertEqual(listing.manage_token_hash, Listing.hash_token(token))
        self.assertNotEqual(listing.manage_token_hash, token)
        second = self.client.get(f"/list-accommodation/thanks/{listing.reference}/")
        self.assertNotContains(second, token)
        self.assertContains(second, "shown once")

    def test_pending_submission_is_not_public(self):
        self.submit_ok()
        listing = self.new_listing()
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get("/search/"), listing.reference)
        self.assertNotContains(self.client.get("/"), listing.reference)

    def test_amenities_and_optional_fields_are_saved(self):
        from apps.listings.models import Amenity
        self.submit_ok(amenities=[str(a.pk) for a in Amenity.objects.filter(key__in=["borehole", "solar"])],
                       deposit_usd="450", house_rules="No smoking inside.", lister_email="owner@example.com", address_private="12 Test Road")
        listing = self.new_listing()
        self.assertEqual({a.key for a in listing.amenities.all()}, {"borehole", "solar"})
        self.assertEqual(str(listing.deposit_usd), "450.00")
        self.assertEqual(listing.lister_email, "owner@example.com")

    def test_admin_is_emailed(self):
        settings_row = SiteSettings.load()
        settings_row.admin_email = "admin@example.com"
        settings_row.save()
        self.submit_ok()
        listing = self.new_listing()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, f"New listing to review: {listing.reference} {listing.title}")
        self.assertEqual(mail.outbox[0].to, ["admin@example.com"])
        self.assertIn(f"/manage/pending/{listing.pk}/", mail.outbox[0].body)

    def test_email_failure_never_blocks_the_lister(self):
        settings_row = SiteSettings.load()
        settings_row.admin_email = "admin@example.com"
        settings_row.save()
        with mock.patch("apps.submissions.notifications.send_mail", side_effect=OSError("smtp down")):
            self.submit_ok()
        self.assertEqual(Listing.objects.count(), 1)


class ValidationTests(SubmitBase):
    def assertRejected(self, response, field=None, text=None):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Listing.objects.count(), 0)
        if field:
            self.assertIn(field, response.context["form"].errors)
        if text:
            self.assertContains(response, text)

    def test_typed_answers_are_kept_and_errors_sit_beside_fields(self):
        response = self.submit(lister_phone="12345", lister_name="Tendai Moyo")
        self.assertRejected(response, "lister_phone", "Enter a Zimbabwe mobile number, for example 077 123 4567.")
        self.assertContains(response, 'value="Tendai Moyo"')
        self.assertContains(response, 'id="id_lister_phone-error"')
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'id="error-summary"')

    def test_required_fields(self):
        for field in ["lister_name", "lister_phone", "property_type", "rental_scope", "suburb", "price_usd", "description"]:
            self.assertRejected(self.submit(**{field: ""}), field)

    def test_price_bounds(self):
        for bad in ["5", "20001", "abc", "-50"]:
            self.assertRejected(self.submit(price_usd=bad), "price_usd")
        self.submit_ok(price_usd="10")

    def test_bedroom_bounds(self):
        self.assertRejected(self.submit(bedrooms="13"), "bedrooms")
        self.assertRejected(self.submit(bathrooms="-1"), "bathrooms")

    def test_description_rules(self):
        self.assertRejected(self.submit(description="Too short"), "description")
        self.assertRejected(self.submit(description="A" * 2001), "description")
        self.assertRejected(self.submit(description="Lovely house, see www.example.com for more photos."), "description")
        self.assertRejected(self.submit(description="Lovely house. Visit https://example.org/house today."), "description")
        self.assertRejected(self.submit(description="Lovely house, email me at someone@gmail.com for details."), "description")
        self.assertRejected(self.submit(description="Lovely house, call me on 077 123 4567 any time please."), "description")
        self.assertRejected(self.submit(description="THIS HOUSE IS EXTREMELY CLEAN AND QUIET ALWAYS"), "description")

    def test_house_rules_use_the_same_rules(self):
        self.assertRejected(self.submit(house_rules="Call 0771234567"), "house_rules")

    def test_consent_is_required(self):
        self.assertRejected(self.submit(authority_confirmed=None), "authority_confirmed")
        self.assertRejected(self.submit(terms_accepted=None), "terms_accepted")

    def test_inactive_suburb_is_not_accepted(self):
        self.msasa.is_active = False
        self.msasa.save()
        self.assertRejected(self.submit(suburb=self.msasa.pk), "suburb")

    def test_photo_rules(self):
        self.assertRejected(self.submit(photos=[]), text="Add at least one photo.")
        self.assertRejected(self.submit(photos=[photo() for _ in range(9)]), text="up to 8 photos")
        bad = SimpleUploadedFile("notes.png", b"this is not an image", content_type="image/png")
        response = self.submit(photos=[photo(), bad])
        self.assertRejected(response, text="Photo 2 (notes.png)")
        self.assertContains(response, "could not be read as a photo")
        self.assertContains(response, "Most Compatible")

    def test_eight_photos_are_accepted(self):
        self.submit_ok(photos=[photo() for _ in range(8)])
        self.assertEqual(self.new_listing().images.count(), 8)

    def test_nothing_is_saved_when_a_photo_fails(self):
        bad = SimpleUploadedFile("x.png", b"nope", content_type="image/png")
        self.assertRejected(self.submit(photos=[photo(), bad]))


class AbuseTests(SubmitBase):
    def test_honeypot_looks_successful_but_saves_nothing(self):
        response = self.submit(website_url="http://spam.example")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Listing.objects.count(), 0)
        page = self.client.get(response["Location"])
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "/manage-listing/")

    def test_hourly_limit_per_ip(self):
        for n in range(3):
            self.submit_ok(lister_phone=f"077 100 000{n}", photos=[photo()])
        response = self.submit(lister_phone="077 100 0009", photos=[photo()])
        self.assertEqual(response.status_code, 429)
        self.assertEqual(Listing.objects.count(), 3)
        self.assertContains(response, "Please try again later", status_code=429)

    def test_daily_limit_per_phone(self):
        for n in range(3):
            self.submit_ok(photos=[photo()], REMOTE_ADDR=f"10.0.0.{n + 1}")
        response = self.submit(photos=[photo()], REMOTE_ADDR="10.0.0.99")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(Listing.objects.count(), 3)

    def test_invalid_attempts_do_not_use_up_the_success_limit(self):
        for _ in range(5):
            self.submit(price_usd="1")
        self.submit_ok()

    def test_attempt_ceiling(self):
        for _ in range(20):
            self.submit(price_usd="1")
        self.assertEqual(self.submit(price_usd="1").status_code, 429)


class DuplicateTests(SubmitBase):
    def test_same_phone_suburb_type_bedrooms_is_flagged_not_blocked(self):
        self.submit_ok()
        first = self.new_listing()
        self.submit_ok(photos=[photo()])
        second = self.new_listing()
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(second.possible_duplicate_of, first)
        self.assertIn(first.reference, second.duplicate_note)

    def test_different_bedrooms_is_not_a_duplicate(self):
        self.submit_ok()
        self.submit_ok(bedrooms="2", photos=[photo()])
        self.assertIsNone(self.new_listing().possible_duplicate_of)

    def test_identical_photo_is_flagged(self):
        data = png_bytes(color=(9, 99, 199))
        self.submit_ok(photos=[SimpleUploadedFile("a.png", data, content_type="image/png")])
        first = self.new_listing()
        self.submit_ok(lister_phone="078 555 5555", bedrooms="1", photos=[SimpleUploadedFile("b.png", data, content_type="image/png")])
        self.assertEqual(self.new_listing().possible_duplicate_of, first)

    def test_same_address_is_flagged(self):
        self.submit_ok(address_private="12 Test Road, Borrowdale")
        first = self.new_listing()
        self.submit_ok(lister_phone="078 555 5555", bedrooms="1", address_private="12 test road borrowdale", photos=[photo()])
        self.assertEqual(self.new_listing().possible_duplicate_of, first)

    def test_rejected_listings_are_ignored(self):
        self.submit_ok()
        first = self.new_listing()
        first.transition("rejected", note="Not suitable")
        self.submit_ok(photos=[photo()])
        self.assertIsNone(self.new_listing().possible_duplicate_of)

    def test_address_normalisation(self):
        self.assertEqual(normalise_address(" 12, Test-Road! "), "12testroad")


class ManageLinkTests(SubmitBase):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing(status="pending")
        self.token = self.listing.issue_manage_token()
        self.url = f"/manage-listing/{self.token}/"

    def test_valid_link_shows_status(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending review")
        self.assertContains(response, self.listing.reference)
        self.assertEqual(response["Referrer-Policy"], "same-origin")
        self.assertIn("noindex", response["X-Robots-Tag"])
        self.assertIn("no-store", response["Cache-Control"])

    def test_invalid_link_is_404(self):
        for url in ["/manage-listing/not-a-real-token/", "/manage-listing/" + "a" * 43 + "/"]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 404)
            self.assertContains(response, "no longer valid", status_code=404)

    def test_reissued_link_invalidates_the_old_one(self):
        new_token = self.listing.issue_manage_token()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(f"/manage-listing/{new_token}/").status_code, 200)

    def test_reconfirm_updates_the_date(self):
        self.listing.transition("published")
        old = self.listing.last_confirmed_at - timedelta(days=40)
        Listing.objects.filter(pk=self.listing.pk).update(last_confirmed_at=old)
        response = self.client.post(self.url, {"action": "reconfirm"})
        self.assertEqual(response.status_code, 302)
        self.listing.refresh_from_db()
        self.assertGreater(self.listing.last_confirmed_at, old + timedelta(days=39))
        self.assertTrue(AuditLog.objects.filter(object_type="listing", object_id=self.listing.pk, action="reconfirmed", actor_label="lister via manage link").exists())

    def test_mark_rented_hides_the_listing(self):
        self.listing.transition("published")
        self.assertContains(self.client.get("/search/"), self.listing.get_absolute_url())
        self.client.post(self.url, {"action": "rented"})
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "rented")
        self.assertNotContains(self.client.get("/search/"), self.listing.get_absolute_url())
        self.assertEqual(self.client.get(self.listing.get_absolute_url()).status_code, 404)

    def test_actions_only_work_in_the_right_status(self):
        self.client.post(self.url, {"action": "rented"})
        self.client.post(self.url, {"action": "reconfirm"})
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "pending")
        self.assertIsNone(self.listing.last_confirmed_at)

    def test_auto_paused_listing_can_be_reconfirmed_but_admin_paused_cannot(self):
        self.listing.transition("published")
        self.listing.transition("paused", pause_reason="auto_unconfirmed")
        self.client.post(self.url, {"action": "reconfirm"})
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "published")
        self.listing.transition("paused", pause_reason="admin")
        self.client.post(self.url, {"action": "reconfirm"})
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "paused")

    def test_one_link_cannot_touch_another_listing(self):
        other = self.make_listing(status="published")
        self.client.post(self.url, {"action": "rented"})
        other.refresh_from_db()
        self.assertEqual(other.status, "published")

    def test_admin_message_is_shown_for_changes_requested(self):
        self.listing.transition("changes_requested", note="Please add a clearer kitchen photo")
        response = self.client.get(self.url)
        self.assertContains(response, "Please add a clearer kitchen photo")
        self.assertContains(response, "Update your listing")

    def test_edit_form_only_when_changes_requested(self):
        self.assertNotContains(self.client.get(self.url), "Update your listing")
        response = self.client.post(self.url, {"action": "resubmit", "description": "x" * 30})
        self.assertEqual(response.status_code, 302)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "pending")

    def test_resubmit_returns_listing_to_pending(self):
        self.listing.transition("changes_requested", note="Lower the price please")
        old_image = self.listing.images.first()
        data = self.payload(price_usd="350", photos=[photo()], remove_photo=[str(old_image.pk)])
        for key in ("authority_confirmed", "terms_accepted"):
            data.pop(key, None)
        data["action"] = "resubmit"
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302, self._why(response, "error_items"))
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "pending")
        self.assertEqual(str(self.listing.price_usd), "350.00")
        self.assertEqual(self.listing.images.count(), 1)
        self.assertNotEqual(self.listing.images.first().pk, old_image.pk)
        self.assertEqual(AuditLog.objects.filter(object_id=self.listing.pk, action="submitted").count(), 1)

    def test_resubmit_needs_at_least_one_photo(self):
        self.listing.transition("changes_requested", note="Fix it")
        old_image = self.listing.images.first()
        data = self.payload(photos=[], remove_photo=[str(old_image.pk)])
        data.pop("authority_confirmed"); data.pop("terms_accepted")
        data["action"] = "resubmit"
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add at least one photo.")
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "changes_requested")

    def test_manage_rate_limit(self):
        for _ in range(30):
            self.client.get(self.url)
        self.assertEqual(self.client.get(self.url).status_code, 429)

    def test_request_a_change_uses_prefilled_whatsapp(self):
        row = SiteSettings.load()
        row.admin_whatsapp = "263771234567"
        row.save()
        from django.core.cache import cache
        cache.clear()
        body = self.client.get(self.url).content.decode()
        self.assertIn("https://wa.me/263771234567?text=Hi%20ZimKhaya%2C%20I%20would%20like%20to%20change%20listing%20" + self.listing.reference, body)


class PageTests(ZimStayTestCase):
    def test_header_links_to_the_real_form(self):
        self.assertContains(self.client.get("/"), 'href="/list-accommodation/"')

    def test_form_page_has_no_inline_styles_or_scripts(self):
        body = self.client.get(SUBMIT).content.decode()
        self.assertNotIn(' style="', body)
        self.assertNotIn("<script>", body)

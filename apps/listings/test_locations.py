"""Nationwide places: matching, public queries, search, the listing form and the seed commands."""
import csv
import os
import tempfile
from io import StringIO

from django.core.management import call_command

from apps.listings import locations
from apps.listings.models import City, Listing, Suburb
from apps.listings.testing import ZimStayTestCase
from apps.submissions import tests as sub


class NameMatchingTests(ZimStayTestCase):
    def test_normalize_ignores_case_punctuation_and_order(self):
        self.assertTrue(locations.same_place("Mount Pleasant", "mount  pleasant"))
        self.assertTrue(locations.same_place("St. Mary's", "St Marys"))
        self.assertFalse(locations.same_place("Avondale", "Avonlea"))
        self.assertFalse(locations.same_place("", ""))

    def test_extension_words_are_ignored(self):
        self.assertTrue(locations.same_place("Hatfield Extension", "Hatfield"))
        self.assertTrue(locations.same_place("Hatfield Ext", "Hatfield"))

    def test_similar_places_suggests_near_misses(self):
        found = locations.similar_places("Boroudale", Suburb.objects.filter(city=self.city))
        self.assertIn(self.borrowdale, found)
        self.assertNotIn(self.msasa, found)


class PublicVisibilityTests(ZimStayTestCase):
    def test_pending_and_merged_places_are_not_public(self):
        pending = locations.get_or_create_pending_suburb(self.city, "Newtown Heights")
        self.assertTrue(pending.is_pending)
        self.assertNotIn(pending, locations.public_suburbs())
        locations.approve_suburb(pending)
        self.assertIn(pending, locations.public_suburbs())

    def test_pending_city_is_not_public(self):
        city = locations.get_or_create_pending_city("Zvimba Rise", "mashonaland-west")
        self.assertNotIn(city, locations.public_cities())

    def test_typed_existing_name_reuses_the_place(self):
        again = locations.get_or_create_pending_suburb(self.city, "borrowdale")
        self.assertEqual(again.pk, self.borrowdale.pk)

    def test_same_suburb_name_can_exist_in_two_cities(self):
        bulawayo = City.objects.create(name="Bulawayo", slug="bulawayo", province="bulawayo")
        other = Suburb.objects.create(city=bulawayo, name="Hillside", slug="hillside")
        Suburb.objects.create(city=self.city, name="Hillside", slug="hillside")
        self.assertEqual(Suburb.objects.filter(slug="hillside").count(), 2)
        self.assertEqual(other.city, bulawayo)


class SearchByCityTests(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.bulawayo = City.objects.create(name="Bulawayo", slug="bulawayo", province="bulawayo")
        self.hillside = Suburb.objects.create(city=self.bulawayo, name="Hillside", slug="hillside")
        self.harare_listing = self.make_listing()
        self.byo_listing = self.make_listing(city=self.bulawayo, suburb=self.hillside)

    def test_city_filter_only_shows_that_city(self):
        response = self.client.get("/search/", {"city": "bulawayo"})
        self.assertEqual(response.status_code, 200)
        refs = [l.reference for l in response.context["page"]]
        self.assertIn(self.byo_listing.reference, refs)
        self.assertNotIn(self.harare_listing.reference, refs)

    def test_suburb_from_another_city_is_ignored(self):
        response = self.client.get("/search/", {"city": "harare", "suburb": "hillside"})
        refs = [l.reference for l in response.context["page"]]
        self.assertIn(self.harare_listing.reference, refs)
        self.assertNotIn(self.byo_listing.reference, refs)

    def test_unknown_city_is_ignored(self):
        response = self.client.get("/search/", {"city": "atlantis"})
        self.assertEqual(response.status_code, 200)

    def test_home_loads_with_many_cities(self):
        self.assertEqual(self.client.get("/").status_code, 200)


class LocationEndpointTests(ZimStayTestCase):
    def test_suburbs_endpoint_lists_only_public_suburbs(self):
        locations.get_or_create_pending_suburb(self.city, "Secret Pending")
        data = self.client.get("/locations/suburbs/", {"city": "harare"}).json()
        names = [s["name"] for s in data["suburbs"]]
        self.assertIn("Borrowdale", names)
        self.assertNotIn("Secret Pending", names)

    def test_similar_endpoint_finds_near_match(self):
        data = self.client.get("/locations/similar/", {"kind": "suburb", "city": "harare", "name": "Avondal"}).json()
        self.assertIn("Avondale", [m["name"] for m in data["matches"]])

    def test_endpoints_reject_post(self):
        self.assertEqual(self.client.post("/locations/suburbs/").status_code, 405)


class ListingFormLocationTests(sub.SubmitBase):
    def test_existing_suburb_still_works(self):
        self.submit_ok()
        listing = self.new_listing()
        self.assertEqual(listing.suburb, self.borrowdale)
        self.assertEqual(listing.city, self.city)

    def test_typed_new_suburb_creates_a_pending_one(self):
        self.submit_ok(suburb="", city=self.city.pk, new_suburb_name="Glen Lorne Heights")
        listing = self.new_listing()
        self.assertEqual(listing.status, "pending")
        self.assertTrue(listing.suburb.is_pending)
        self.assertEqual(listing.suburb.source, "lister")
        self.assertEqual(listing.suburb.city, self.city)
        self.assertEqual(listing.city, self.city)

    def test_typed_name_of_existing_suburb_reuses_it(self):
        self.submit_ok(suburb="", city=self.city.pk, new_suburb_name="  avondale ")
        self.assertEqual(self.new_listing().suburb, self.avondale)
        self.assertFalse(Suburb.objects.filter(is_approved=False).exists())

    def test_new_town_needs_a_province(self):
        response = self.submit(suburb="", new_city_name="Mhondoro", new_suburb_name="Centre")
        self.assertEqual(response.status_code, 200)
        self.assertIn("new_city_province", response.context["form"].errors)

    def test_new_town_needs_a_suburb(self):
        response = self.submit(suburb="", new_city_name="Mhondoro", new_city_province="mashonaland-west")
        self.assertEqual(response.status_code, 200)
        self.assertIn("new_suburb_name", response.context["form"].errors)

    def test_new_town_and_suburb_are_both_pending(self):
        self.submit_ok(suburb="", new_city_name="Mhondoro", new_city_province="mashonaland-west", new_suburb_name="Growth Point")
        listing = self.new_listing()
        self.assertFalse(listing.city.is_approved)
        self.assertFalse(listing.suburb.is_approved)
        self.assertEqual(listing.suburb.city, listing.city)

    def test_suburb_in_another_city_is_rejected(self):
        bulawayo = City.objects.create(name="Bulawayo", slug="bulawayo", province="bulawayo")
        hillside = Suburb.objects.create(city=bulawayo, name="Hillside", slug="hillside")
        response = self.submit(suburb=hillside.pk, city=self.city.pk)
        self.assertEqual(response.status_code, 200)
        self.assertIn("suburb", response.context["form"].errors)

    def test_nothing_chosen_is_an_error_on_suburb(self):
        response = self.submit(suburb="")
        self.assertEqual(response.status_code, 200)
        self.assertIn("suburb", response.context["form"].errors)

    def test_pending_suburb_is_not_offered_to_other_listers(self):
        locations.get_or_create_pending_suburb(self.city, "Quiet Pending")
        response = self.client.get(sub.SUBMIT, {"city": self.city.pk})
        self.assertNotContains(response, "Quiet Pending")


class MergeTests(ZimStayTestCase):
    def test_merge_moves_listings_and_regenerates_title(self):
        pending = locations.get_or_create_pending_suburb(self.city, "Borodale")
        listing = self.make_listing(suburb=pending, status="pending")
        locations.merge_suburb(pending, self.borrowdale)
        listing.refresh_from_db()
        self.assertEqual(listing.suburb, self.borrowdale)
        self.assertIn("Borrowdale", listing.title)
        pending.refresh_from_db()
        self.assertEqual(pending.merged_into, self.borrowdale)
        self.assertNotIn(pending, locations.public_suburbs())

    def test_merge_into_unapproved_is_refused(self):
        a = locations.get_or_create_pending_suburb(self.city, "Aaa Place")
        b = locations.get_or_create_pending_suburb(self.city, "Bbb Place")
        with self.assertRaises(ValueError):
            locations.merge_suburb(a, b)

    def test_merge_city_moves_suburbs_and_listings(self):
        town = locations.get_or_create_pending_city("Hararee", "harare")
        pending = locations.get_or_create_pending_suburb(town, "Borrowdale")
        listing = self.make_listing(city=town, suburb=pending, status="pending")
        locations.merge_city(town, self.city)
        listing.refresh_from_db()
        self.assertEqual(listing.city, self.city)
        self.assertEqual(listing.suburb, self.borrowdale)

    def test_bulk_add_skips_existing_names(self):
        added, skipped = locations.add_suburbs_bulk(self.city, ["Borrowdale", "Mandara", "mandara", ""])
        self.assertEqual(added, 1)
        self.assertEqual(skipped, ["Borrowdale", "mandara"])


class SeedCommandTests(ZimStayTestCase):
    def run_cmd(self, name, *args):
        out = StringIO()
        call_command(name, *args, stdout=out, stderr=out)
        return out.getvalue()

    def test_seed_is_idempotent_and_nationwide(self):
        self.run_cmd("seed_locations")
        cities, suburbs = City.objects.count(), Suburb.objects.count()
        self.run_cmd("seed_locations")
        self.assertEqual(City.objects.count(), cities)
        self.assertEqual(Suburb.objects.count(), suburbs)
        self.assertGreater(cities, 60)
        self.assertEqual(City.objects.get(slug="harare").province, "harare")
        self.assertTrue(Suburb.objects.filter(city__slug="bulawayo", slug="hillside").exists())
        self.assertTrue(Suburb.objects.filter(city__slug="mhangura", name="Town centre").exists())

    def test_import_adds_new_rows_and_is_repeatable(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["city", "province", "suburb"])
            w.writerow(["Harare", "Harare", "Newlands Park"])
            w.writerow(["Zvimba Town", "Mashonaland West", "Central"])
            w.writerow(["Nowhere", "Narnia", "X"])
        try:
            first = self.run_cmd("import_locations", f.name)
            self.assertIn("1 rows skipped", first)
            self.assertTrue(Suburb.objects.filter(city=self.city, name="Newlands Park", is_approved=True).exists())
            self.assertTrue(City.objects.filter(name="Zvimba Town", province="mashonaland-west").exists())
            self.run_cmd("import_locations", f.name)
            self.assertEqual(Suburb.objects.filter(city=self.city, name="Newlands Park").count(), 1)
        finally:
            os.unlink(f.name)

    def test_purge_removes_only_unused_pending(self):
        used = locations.get_or_create_pending_suburb(self.city, "Used Pending")
        self.make_listing(suburb=used, status="pending")
        locations.get_or_create_pending_suburb(self.city, "Unused Pending")
        self.run_cmd("purge_pending_locations")
        self.assertTrue(Suburb.objects.filter(name="Used Pending").exists())
        self.assertFalse(Suburb.objects.filter(name="Unused Pending").exists())

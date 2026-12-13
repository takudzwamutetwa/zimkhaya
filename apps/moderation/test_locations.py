"""Staff screens for places and the rule that a listing on an unapproved place cannot go live."""
from apps.core.models import AuditLog
from apps.listings import locations
from apps.listings.models import City, Listing, Suburb

from .tests import ModerationBase


class LocationScreenTests(ModerationBase):
    def setUp(self):
        super().setUp()
        self.pending = locations.get_or_create_pending_suburb(self.city, "Borodale")
        self.listing = self.make_listing(status="pending", suburb=self.pending)

    def test_screens_load_for_staff(self):
        self.assertEqual(self.client.get("/manage/locations/").status_code, 200)
        self.assertEqual(self.client.get(f"/manage/locations/{self.city.pk}/").status_code, 200)

    def test_screens_need_staff(self):
        self.client.logout()
        for url in ["/manage/locations/", f"/manage/locations/{self.city.pk}/"]:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.post("/manage/locations/act/", {"action": "add_city"}).status_code, 302)

    def test_pending_place_shows_in_queue_and_badge(self):
        response = self.client.get("/manage/locations/")
        self.assertContains(response, "Borodale")
        self.assertEqual(response.context["nav_locations"], 1)

    def test_rejected_only_places_are_hidden_from_queue(self):
        self.listing.status = "rejected"
        self.listing.save()
        response = self.client.get("/manage/locations/")
        self.assertNotContains(response, "Borodale, Harare")

    def test_cannot_approve_listing_on_pending_place(self):
        self.act(self.listing, "approve")
        self.assertEqual(self.statuses(self.listing), "pending")

    def test_approve_place_then_listing_can_go_live(self):
        response = self.client.post("/manage/locations/act/", {"action": "approve_suburb", "suburb_id": self.pending.pk})
        self.assertEqual(response.status_code, 302)
        self.act(self.listing, "approve")
        self.assertEqual(self.statuses(self.listing), "published")
        self.assertTrue(AuditLog.objects.filter(object_type="suburb", action="location_approved").exists())

    def test_merge_from_the_queue(self):
        self.client.post("/manage/locations/act/", {"action": "merge_suburb", "suburb_id": self.pending.pk, "target_id": self.borrowdale.pk})
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.suburb, self.borrowdale)
        self.act(self.listing, "approve")
        self.assertEqual(self.statuses(self.listing), "published")

    def test_resolve_from_the_listing_review_box(self):
        review = self.client.get(f"/manage/pending/{self.listing.pk}/")
        self.assertContains(review, "New place to check")
        self.client.post(f"/manage/properties/{self.listing.pk}/location/", {"suburb_action": "approve"})
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.is_approved)
        self.assertNotContains(self.client.get(f"/manage/pending/{self.listing.pk}/"), "New place to check")

    def test_resolve_new_town_approves_town_and_suburb(self):
        town = locations.get_or_create_pending_city("Mhondoro", "mashonaland-west")
        suburb = locations.get_or_create_pending_suburb(town, "Growth Point")
        listing = self.make_listing(status="pending", city=town, suburb=suburb)
        self.client.post(f"/manage/properties/{listing.pk}/location/", {"city_action": "approve"})
        town.refresh_from_db()
        suburb.refresh_from_db()
        self.assertTrue(town.is_approved and suburb.is_approved)

    def test_add_city_and_suburbs(self):
        self.client.post("/manage/locations/act/", {"action": "add_city", "name": "Mvurwi", "province": "mashonaland-central"})
        city = City.objects.get(name="Mvurwi")
        self.assertTrue(city.is_approved)
        self.client.post("/manage/locations/act/", {"action": "add_suburbs", "city_id": city.pk, "names": "Alpha\nBeta\nalpha"})
        self.assertEqual(Suburb.objects.filter(city=city).count(), 2)

    def test_add_city_needs_province(self):
        self.client.post("/manage/locations/act/", {"action": "add_city", "name": "Mvurwi", "province": "nowhere"})
        self.assertFalse(City.objects.filter(name="Mvurwi").exists())

    def test_rename_rejects_duplicate_name(self):
        self.client.post("/manage/locations/act/", {"action": "rename_suburb", "suburb_id": self.pending.pk, "name": "Avondale"})
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.name, "Borodale")

    def test_hide_suburb_toggles(self):
        self.client.post("/manage/locations/act/", {"action": "toggle_suburb", "suburb_id": self.avondale.pk})
        self.avondale.refresh_from_db()
        self.assertFalse(self.avondale.is_active)

    def test_unknown_action_is_safe(self):
        response = self.client.post("/manage/locations/act/", {"action": "drop_everything"})
        self.assertEqual(response.status_code, 302)

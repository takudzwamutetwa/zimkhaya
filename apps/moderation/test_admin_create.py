from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import AuditLog
from apps.listings.models import Listing
from apps.listings.testing import PRIVATE, ZimStayTestCase, png_bytes


class AdminCreateTests(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.staff = User.objects.create_user("staffer", password="correct-horse-battery", is_staff=True)
        self.client.force_login(self.staff)

    def data(self, **extra):
        base = {
            "lister_name": "Tendai Moyo",
            "lister_phone": "0771234567",
            "lister_role": "agent",
            "lister_email": "",
            "property_type": "house",
            "rental_scope": "whole",
            "city": self.city.pk,
            "suburb": self.avondale.pk,
            "address_private": "",
            "price_usd": "450",
            "deposit_usd": "",
            "bedrooms": "3",
            "bathrooms": "2",
            "available_from": "",
            "tenant_preference": "any",
            "house_rules": "",
            "description": "A bright family home with a garden, close to shops and a bus route.",
        }
        base.update(extra)
        return base

    def photo(self, name="front.png"):
        return SimpleUploadedFile(name, png_bytes(), content_type="image/png")

    def test_create_page_needs_staff(self):
        self.assertEqual(self.client.get("/manage/properties/new/").status_code, 200)
        self.client.logout()
        response = self.client.get("/manage/properties/new/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/manage/login/"))
        self.assertEqual(self.client.post("/manage/properties/new/", self.data()).status_code, 302)
        self.assertFalse(Listing.objects.exists())

    def test_staff_can_create_and_publish_with_a_photo(self):
        response = self.client.post("/manage/properties/new/", {**self.data(), "publish_now": "1", "photos": [self.photo("a.png"), self.photo("b.png")]})
        self.assertEqual(response.status_code, 302, self._why(response, "form"))
        listing = Listing.objects.get()
        self.assertEqual(listing.status, "published")
        self.assertEqual(listing.images.count(), 2)
        self.assertEqual(listing.lister_name, "Tendai Moyo")
        self.assertTrue(listing.title)
        self.assertIsNotNone(listing.published_at)
        self.assertTrue(AuditLog.objects.filter(object_type="listing", object_id=listing.pk, action="submitted", note="Created by admin").exists())
        self.assertTrue(AuditLog.objects.filter(object_type="listing", object_id=listing.pk, action="approved").exists())
        public = self.client.get(listing.get_absolute_url())
        self.assertEqual(public.status_code, 200)
        self.assertNotContains(public, "Tendai Moyo")
        self.assertNotContains(public, PRIVATE["phone_local"])

    def test_staff_can_save_a_draft_without_photos(self):
        response = self.client.post("/manage/properties/new/", self.data())
        self.assertEqual(response.status_code, 302)
        listing = Listing.objects.get()
        self.assertEqual(listing.status, "pending")
        self.assertEqual(listing.images.count(), 0)

    def test_publishing_without_a_photo_is_refused(self):
        response = self.client.post("/manage/properties/new/", {**self.data(), "publish_now": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add at least one photo")
        self.assertFalse(Listing.objects.exists())

    def test_invalid_details_are_reported(self):
        response = self.client.post("/manage/properties/new/", {**self.data(lister_phone="12345", price_usd="2"), "photos": [self.photo()]})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Listing.objects.exists())

    def test_add_photos_to_an_existing_listing(self):
        listing = self.make_listing(status="pending", with_image=False)
        response = self.client.post(f"/manage/properties/{listing.pk}/photos/add/", {"photos": [self.photo("x.png")]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(listing.images.count(), 1)
        self.client.post(f"/manage/properties/{listing.pk}/photos/add/", {"photos": [self.photo("y.png")]})
        self.assertEqual([i.sort_order for i in listing.images.all()], [0, 1])

    def test_add_photos_needs_a_file_and_staff(self):
        listing = self.make_listing(status="pending", with_image=False)
        self.client.post(f"/manage/properties/{listing.pk}/photos/add/", {})
        self.assertEqual(listing.images.count(), 0)
        self.client.logout()
        response = self.client.post(f"/manage/properties/{listing.pk}/photos/add/", {"photos": [self.photo()]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(listing.images.count(), 0)

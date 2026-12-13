from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from apps.core import ratelimit
from apps.core.models import AuditLog, SiteSettings
from apps.core.phone import format_national, normalise_phone, whatsapp_digits
from apps.core.whatsapp import wa_link


class PhoneTests(SimpleTestCase):
    def test_test_phone_normalisation_accepted(self):
        for raw in ["0771234567", "077 123 4567", "077-123-4567", "+263771234567", "263771234567", " +263 77 123 4567 "]:
            self.assertEqual(normalise_phone(raw), "+263771234567", raw)
        self.assertEqual(normalise_phone("0712345678"), "+263712345678")
        self.assertEqual(normalise_phone("0782345678"), "+263782345678")

    def test_phone_normalisation_rejected(self):
        for raw in ["", "abc", "0791234567", "0701234567", "077123456", "07712345678", "+27821234567", "0242123456", None]:
            self.assertIsNone(normalise_phone(raw), raw)

    def test_national_format_and_whatsapp_digits(self):
        self.assertEqual(format_national("+263771234567"), "077 123 4567")
        self.assertEqual(whatsapp_digits("0771234567"), "263771234567")


class WhatsAppTests(SimpleTestCase):
    def test_link_is_encoded(self):
        link = wa_link("263771234567", "Hi ZimKhaya & friends")
        self.assertEqual(link, "https://wa.me/263771234567?text=Hi%20ZimKhaya%20%26%20friends")

    def test_link_without_number_is_for_sharing(self):
        self.assertTrue(wa_link("", "hello").startswith("https://wa.me/?text="))


class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_allows_up_to_the_limit_then_blocks(self):
        results = [ratelimit.allow("t", 3, 60) for _ in range(5)]
        self.assertEqual(results, [True, True, True, False, False])

    def test_keys_are_independent(self):
        for _ in range(3):
            ratelimit.allow("a", 3, 60)
        self.assertFalse(ratelimit.allow("a", 3, 60))
        self.assertTrue(ratelimit.allow("b", 3, 60))


class ModelTests(TestCase):
    def test_settings_is_a_single_row(self):
        first = SiteSettings.load()
        second = SiteSettings.load()
        self.assertEqual(first.pk, second.pk)
        SiteSettings(site_name="Other").save()
        self.assertEqual(SiteSettings.objects.count(), 1)

    def test_audit_rows_cannot_be_edited(self):
        row = AuditLog.record("listing", 1, "note", actor_label="system")
        row.note = "changed"
        with self.assertRaises(PermissionError):
            row.save()


class PagesTests(TestCase):
    def test_static_pages_and_robots(self):
        for url in ["/help/", "/safety/", "/privacy/", "/terms/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        robots = self.client.get("/robots.txt").content.decode()
        for path in ["/manage/", "/manage-listing/", "/django-admin/"]:
            self.assertIn(f"Disallow: {path}", robots)

    def test_safety_note_wording(self):
        body = self.client.get("/safety/").content.decode()
        self.assertIn("Never pay a deposit or rent before you have seen the property and met the person you are renting from.", body)

    def test_security_headers(self):
        response = self.client.get("/")
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertNotIn("script-src 'unsafe-inline'", response["Content-Security-Policy"])

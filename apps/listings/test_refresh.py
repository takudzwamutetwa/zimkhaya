from django.contrib.auth.models import User

from apps.core.models import SiteSettings
from apps.listings.testing import PRIVATE, ZimStayTestCase


class BrandTests(ZimStayTestCase):
    def test_site_uses_the_new_name(self):
        body = self.client.get("/").content.decode()
        self.assertIn("ZimKhaya", body)
        self.assertNotIn("ZimStay", body)

    def test_manifest_and_icons_are_shipped(self):
        from django.conf import settings

        for path in ["manifest.json", "img/icons/icon-192.png", "img/icons/icon-512.png", "img/icons/icon-maskable-512.png"]:
            self.assertTrue((settings.BASE_DIR / "static" / path).exists(), path)


class ListingPageTests(ZimStayTestCase):
    def test_trust_strip_and_section_nav(self):
        listing = self.make_listing(amenities=("borehole", "wifi"))
        body = self.client.get(listing.get_absolute_url()).content.decode()
        self.assertIn("Checked by ZimKhaya", body)
        self.assertIn("How we check", body)
        self.assertIn('aria-label="On this page"', body)
        self.assertIn('href="#area"', body)
        self.assertIn("See the area on a map", body)
        self.assertIn("Water", body)  # grouped amenities
        self.assertNotIn(PRIVATE["phone_local"], body)
        self.assertNotIn(PRIVATE["address"], body)

    def test_similar_places_are_listed(self):
        main = self.make_listing(price_usd=500)
        other = self.make_listing(price_usd=520, suburb=self.avondale)
        far = self.make_listing(price_usd=5000)
        body = self.client.get(main.get_absolute_url()).content.decode()
        self.assertIn('id="similar"', body)
        self.assertIn(other.get_absolute_url(), body)
        self.assertNotIn(far.get_absolute_url(), body)

    def test_no_similar_section_when_nothing_is_close(self):
        main = self.make_listing(price_usd=500)
        body = self.client.get(main.get_absolute_url()).content.decode()
        self.assertNotIn('id="similar"', body)

    def test_whatsapp_button_needs_an_admin_number(self):
        listing = self.make_listing()
        self.assertNotIn("Ask us on WhatsApp", self.client.get(listing.get_absolute_url()).content.decode())
        site = SiteSettings.load()
        site.admin_whatsapp = "263771234567"
        site.save()
        body = self.client.get(listing.get_absolute_url()).content.decode()
        self.assertIn("Ask us on WhatsApp", body)
        self.assertIn("https://wa.me/263771234567?text=Hi%20ZimKhaya", body)

    def test_prices_are_marked_for_the_currency_switch(self):
        listing = self.make_listing(price_usd=450)
        body = self.client.get(listing.get_absolute_url()).content.decode()
        self.assertIn('<span data-usd="450">US$450</span>', body)


class CurrencyAndPrefsTests(ZimStayTestCase):
    def test_zig_switch_appears_only_when_a_rate_is_set(self):
        self.assertNotIn("zig-rate", self.client.get("/").content.decode())
        self.assertNotIn("data-currency-toggle", self.client.get("/").content.decode())
        site = SiteSettings.load()
        site.zig_per_usd = "26.50"
        site.save()
        body = self.client.get("/").content.decode()
        self.assertIn('<meta name="zig-rate" content="26.50">', body)
        self.assertIn("data-currency-toggle", body)

    def test_footer_has_display_preferences(self):
        body = self.client.get("/").content.decode()
        for marker in ["data-theme-set", "data-datasaver", "data-install"]:
            self.assertIn(marker, body)

    def test_superuser_can_save_the_zig_rate(self):
        boss = User.objects.create_superuser("boss", password="correct-horse-battery")
        self.client.force_login(boss)
        response = self.client.post(
            "/manage/settings/",
            {"admin_email": "", "admin_whatsapp": "", "reconfirm_flag_days": 30, "auto_pause_days": 60, "auto_pause_enabled": "on", "zig_per_usd": "27.25"},
        )
        self.assertEqual(response.status_code, 302, self._why(response, "form"))
        self.assertEqual(str(SiteSettings.load().zig_per_usd), "27.25")

    def test_invalid_zig_rate_is_refused(self):
        boss = User.objects.create_superuser("boss", password="correct-horse-battery")
        self.client.force_login(boss)
        response = self.client.post(
            "/manage/settings/",
            {"admin_email": "", "admin_whatsapp": "", "reconfirm_flag_days": 30, "auto_pause_days": 60, "auto_pause_enabled": "on", "zig_per_usd": "0"},
        )
        self.assertEqual(response.status_code, 200)

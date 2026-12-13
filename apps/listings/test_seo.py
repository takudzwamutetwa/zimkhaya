import json
import re

from django.test import override_settings

from .testing import ZimStayTestCase


def ld_blocks(html):
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


@override_settings(SITE_URL="https://zimkhaya.co.zw")
class SeoTests(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.a = self.make_listing(suburb=self.avondale, price_usd=300, bedrooms=2, property_type="flat", amenities=("borehole", "wifi"))
        self.b = self.make_listing(suburb=self.avondale, price_usd=500, bedrooms=2, property_type="house")

    def test_listing_page_has_title_description_canonical_and_schema(self):
        html = self.client.get(self.a.get_absolute_url()).content.decode()
        self.assertIn("<title>To rent: ", html)
        self.assertIn("US$300/month", html)
        self.assertIn(f'<link rel="canonical" href="https://zimkhaya.co.zw{self.a.get_absolute_url()}">', html)
        self.assertEqual(html.count('rel="canonical"'), 1)
        self.assertIn("index, follow", html)
        listing_ld = next(b for b in ld_blocks(html) if b["@type"] == "RealEstateListing")
        self.assertEqual(listing_ld["offers"]["priceCurrency"], "USD")
        self.assertEqual(listing_ld["about"]["address"]["addressCountry"], "ZW")
        self.assertNotIn("streetAddress", json.dumps(listing_ld))
        self.assertNotIn("Hidden Road", html)  # private address never reaches the page or its data
        crumbs = next(b for b in ld_blocks(html) if b["@type"] == "BreadcrumbList")
        self.assertEqual(len(crumbs["itemListElement"]), 4)

    def test_sample_listing_is_noindex_and_left_out_of_sitemap(self):
        demo = self.make_listing(suburb=self.msasa, is_demo=True)
        self.assertIn("noindex", self.client.get(demo.get_absolute_url()).content.decode())
        sitemap = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn(demo.get_absolute_url(), sitemap)
        self.assertNotIn("/rentals/harare/msasa/", sitemap)

    def test_sitemap_lists_landing_pages_listings_and_photos(self):
        r = self.client.get("/sitemap.xml")
        self.assertEqual(r["Content-Type"], "application/xml")
        body = r.content.decode()
        for path in ["/rentals/harare/", "/rentals/harare/avondale/", "/rentals/harare/flats/", "/rentals/harare/houses/", self.a.get_absolute_url()]:
            self.assertIn(f"https://zimkhaya.co.zw{path}</loc>", body, path)
        self.assertIn("<image:loc>https://zimkhaya.co.zw/media/", body)
        self.assertNotIn("/rentals/harare/greendale/", body)  # no listings there
        self.assertNotIn("/search/", body)

    def test_city_page(self):
        r = self.client.get("/rentals/harare/")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn("<title>Houses, flats &amp; rooms to rent in Harare | ", html)
        self.assertIn('<link rel="canonical" href="https://zimkhaya.co.zw/rentals/harare/">', html)
        self.assertIn('content="index, follow"', html)
        self.assertIn("Rentals in Harare</h1>", html)
        self.assertIn("US$300", html)  # price range copy
        self.assertIn('href="/rentals/harare/avondale/"', html)  # internal links to suburbs
        self.assertTrue(any(b["@type"] == "ItemList" for b in ld_blocks(html)))
        self.assertTrue(any(b["@type"] == "BreadcrumbList" for b in ld_blocks(html)))

    def test_suburb_and_type_pages(self):
        r = self.client.get("/rentals/harare/avondale/")
        self.assertContains(r, "Rentals in Avondale, Harare</h1>")
        self.assertContains(r, "to rent in Avondale, Harare")
        r = self.client.get("/rentals/harare/flats/")
        self.assertContains(r, "Flats to rent in Harare</h1>")
        self.assertEqual(len(r.context["page"].object_list), 1)
        self.assertEqual(self.client.get("/rentals/harare/nowhere/").status_code, 404)
        self.assertEqual(self.client.get("/rentals/atlantis/").status_code, 404)

    def test_empty_place_and_filtered_views_are_noindex(self):
        self.assertIn("noindex", self.client.get("/rentals/harare/greendale/").content.decode())
        html = self.client.get("/rentals/harare/?sort=price_asc&min=100").content.decode()
        self.assertIn("noindex, follow", html)
        self.assertNotIn('rel="canonical"', html)  # one clear signal, not noindex plus a canonical
        # a plain page 2 stays indexable and points at itself
        html = self.client.get("/rentals/harare/?page=2").content.decode()
        self.assertIn('content="index, follow"', html)

    def test_search_tool_is_noindex_and_private_pages_too(self):
        self.assertIn("noindex, follow", self.client.get("/search/?city=harare").content.decode())
        self.assertIn("noindex", self.client.get("/account/login/").content.decode())
        self.assertNotIn("noindex", self.client.get("/help/").content.decode())

    def test_private_pages_get_no_canonical_or_og_url(self):
        """A private address (it can hold a reference or token) must not be copied into the page head."""
        for url in ["/account/login/", "/list-accommodation/", "/search/?city=harare", "/introductions/thanks/EQ-9999/"]:
            html = self.client.get(url).content.decode()
            self.assertNotIn('rel="canonical"', html, url)
            self.assertNotIn('property="og:url"', html, url)
        self.assertIn('rel="canonical"', self.client.get("/help/").content.decode())

    def test_home_has_site_schema_and_title(self):
        html = self.client.get("/").content.decode()
        self.assertIn("<title>Houses, flats, cottages &amp; rooms to rent in Zimbabwe | ", html)
        kinds = {b["@type"] for b in ld_blocks(html)}
        self.assertEqual(kinds, {"Organization", "WebSite"})
        self.assertIn('property="og:image" content="https://zimkhaya.co.zw/', html)
        self.assertIn('property="og:title" content="Houses, flats, cottages &amp; rooms to rent in Zimbabwe"', html)
        self.assertIn('href="/rentals/"', html)  # crawlable path into every place page

    def test_robots_blocks_private_areas_and_points_to_sitemap(self):
        body = self.client.get("/robots.txt").content.decode()
        for path in ["/account/", "/request/", "/listings/*/enquire/", "/listings/*/request/"]:
            self.assertIn(f"Disallow: {path}", body)
        self.assertIn("Sitemap: https://zimkhaya.co.zw/sitemap.xml", body)
        self.assertNotIn("Disallow: /rentals", body)

    @override_settings(GOOGLE_SITE_VERIFICATION="abc123")
    def test_search_console_verification_tag(self):
        self.assertContains(self.client.get("/"), '<meta name="google-site-verification" content="abc123">')

    def test_www_redirects_to_main_host(self):
        from django.test import Client

        with override_settings(ALLOWED_HOSTS=["zimkhaya.co.zw", "www.zimkhaya.co.zw", "testserver"]):
            from apps.core.middleware import CanonicalHostMiddleware  # noqa: F401  (host is read when the middleware loads)
            r = Client(HTTP_HOST="www.zimkhaya.co.zw").get("/rentals/harare/?page=2")
        self.assertEqual(r.status_code, 301)
        self.assertEqual(r["Location"], "https://zimkhaya.co.zw/rentals/harare/?page=2")

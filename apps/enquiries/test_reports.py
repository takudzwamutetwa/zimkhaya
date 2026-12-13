from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from apps.core.models import AuditLog, SiteSettings
from apps.enquiries.models import Report
from apps.listings.models import Listing
from apps.listings.testing import PRIVATE, ZimStayTestCase


class ReportBase(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing(status="published")
        self.url = f"/listings/{self.listing.url_key}/report/"

    def payload(self, **over):
        data = {"reason": "unavailable", "details": "The owner told me it was rented last week.", "reporter_phone": "", "website_url": ""}
        data.update(over)
        return {k: v for k, v in data.items() if v is not None}

    def send(self, listing=None, **over):
        extra = {}
        if "REMOTE_ADDR" in over:
            extra["REMOTE_ADDR"] = over.pop("REMOTE_ADDR")
        listing = listing or self.listing
        return self.client.post(f"/listings/{listing.url_key}/report/", self.payload(**over), **extra)

    def send_ok(self, **over):
        response = self.send(**over)
        self.assertEqual(response.status_code, 302, self._why(response, "form"))
        return response

    def latest(self):
        return Report.objects.order_by("-id").first()


class PublicReportTests(ReportBase):
    def test_listing_page_links_to_the_report_form(self):
        self.assertContains(self.client.get(self.listing.get_absolute_url()), f'href="{self.url}"')

    def test_form_page_loads_with_every_reason(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for label in ["It is already rented or not available", "The price or details are wrong", "It looks like a scam or a fake",
                      "It is a duplicate", "Inappropriate content or photos", "Something else"]:
            self.assertContains(response, label)
        self.assertContains(response, "You do not need to give your number")

    def test_valid_report_is_saved_open_with_reference(self):
        response = self.send_ok()
        report = self.latest()
        self.assertEqual(report.reference, f"RP-{report.pk + 3000}")
        self.assertEqual((report.status, report.reason, report.listing), ("open", "unavailable", self.listing))
        self.assertEqual(report.reporter_phone, "")
        self.assertEqual(response["Location"], f"/reports/thanks/{report.reference}/")
        self.assertTrue(AuditLog.objects.filter(object_type="report", object_id=report.pk, action="submitted").exists())

    def test_optional_phone_is_normalised(self):
        self.send_ok(reporter_phone="077 123 4567")
        self.assertEqual(self.latest().reporter_phone, "+263771234567")

    def test_confirmation_page(self):
        self.send_ok()
        report = self.latest()
        response = self.client.get(f"/reports/thanks/{report.reference}/")
        self.assertContains(response, report.reference)
        self.assertContains(response, "Never pay before you have seen the property")
        self.client.cookies.clear()
        self.assertNotContains(self.client.get(f"/reports/thanks/{report.reference}/"), report.reference)

    def test_reporting_does_not_change_the_listing(self):
        self.send_ok()
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, "published")
        self.assertEqual(self.client.get(self.listing.get_absolute_url()).status_code, 200)

    def test_wrong_slug_redirects(self):
        response = self.client.get(f"/listings/{self.listing.reference}-nope/report/")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], self.url)

    def test_reporter_details_never_appear_on_public_pages(self):
        self.send_ok(reporter_phone="078 555 6666", details="Secret reporter words")
        for url in ["/", "/search/", self.listing.get_absolute_url(), "/sitemap.xml"]:
            body = self.client.get(url).content.decode()
            for secret in ["+263785556666", "078 555 6666", "Secret reporter words"]:
                self.assertNotIn(secret, body)
        thanks = self.client.get(f"/reports/thanks/{self.latest().reference}/").content.decode()
        for secret in ["+263785556666", "Secret reporter words"] + list(PRIVATE.values()):
            self.assertNotIn(secret, thanks)

    def test_no_inline_styles_or_scripts(self):
        body = self.client.get(self.url).content.decode()
        self.assertNotIn(' style="', body)
        self.assertNotIn("<script>", body)


class ReportValidationTests(ReportBase):
    def assertRejected(self, response, field):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Report.objects.count(), 0)
        self.assertIn(field, response.context["form"].errors)

    def test_reason_is_required_and_must_be_valid(self):
        self.assertRejected(self.send(reason=""), "reason")
        self.assertRejected(self.send(reason="made_up"), "reason")

    def test_other_needs_details_but_the_rest_do_not(self):
        self.assertRejected(self.send(reason="other", details=""), "details")
        self.send_ok(reason="wrong_price", details="")

    def test_details_limit(self):
        self.assertRejected(self.send(details="x" * 501), "details")

    def test_bad_phone_is_refused_with_the_format_hint(self):
        response = self.send(reporter_phone="12345")
        self.assertRejected(response, "reporter_phone")
        self.assertContains(response, "Enter a Zimbabwe mobile number, for example 077 123 4567.")

    def test_typed_answers_are_kept(self):
        response = self.send(reason="duplicate", details="Same as another one", reporter_phone="bad")
        self.assertContains(response, "Same as another one")
        self.assertContains(response, 'aria-invalid="true"')


class ReportUnavailableTests(ReportBase):
    def test_unpublished_or_unknown_listings_get_the_friendly_page(self):
        for status in ["pending", "paused", "rented", "rejected", "archived"]:
            hidden = self.make_listing(status=status)
            for method in (self.client.get, lambda u: self.client.post(u, self.payload())):
                response = method(f"/listings/{hidden.url_key}/report/")
                self.assertEqual(response.status_code, 404, status)
                self.assertContains(response, "no longer available", status_code=404)
        self.assertContains(self.client.get("/listings/ZS-99999/report/"), "no longer available", status_code=404)
        self.assertEqual(Report.objects.count(), 0)


class ReportAbuseTests(ReportBase):
    def test_honeypot_saves_nothing(self):
        response = self.send(website_url="http://spam.example")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Report.objects.count(), 0)
        self.assertEqual(self.client.get(response["Location"]).status_code, 200)

    def test_five_reports_per_hour_per_ip(self):
        for _ in range(5):
            self.send_ok()
        response = self.send()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(Report.objects.count(), 5)
        cache.clear()
        self.send_ok(REMOTE_ADDR="10.7.7.7")

    def test_other_addresses_are_counted_separately(self):
        for _ in range(5):
            self.send_ok()
        self.send_ok(REMOTE_ADDR="10.8.8.8")

    def test_invalid_attempts_do_not_use_up_the_limit(self):
        for _ in range(8):
            self.send(reason="")
        self.send_ok()

    def test_attempt_ceiling(self):
        for _ in range(20):
            self.send(reason="")
        self.assertEqual(self.send(reason="").status_code, 429)


class ReportNotificationTests(ReportBase):
    def setUp(self):
        super().setUp()
        row = SiteSettings.load()
        row.admin_email = "admin@example.com"
        row.save()

    def test_admin_is_emailed(self):
        self.send_ok(reason="suspicious", details="Asked me to pay first", reporter_phone="077 123 4567")
        report = self.latest()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, f"Listing reported: {self.listing.reference}")
        self.assertIn("It looks like a scam or a fake", message.body)
        self.assertIn("Asked me to pay first", message.body)
        self.assertIn(f"/manage/reports/{report.pk}/", message.body)

    def test_email_failure_never_blocks_the_reporter(self):
        with mock.patch("apps.enquiries.notifications.send_mail", side_effect=OSError("smtp down")):
            self.send_ok()
        self.assertEqual(Report.objects.count(), 1)


class ReportModelTests(ReportBase):
    def make(self, **kw):
        data = dict(listing=self.listing, reason="other", details="x")
        data.update(kw)
        return Report.objects.create(**data)

    def test_any_status_to_any_status_and_each_is_logged(self):
        report = self.make()
        for target in ["reviewing", "resolved", "open", "dismissed", "reviewing"]:
            self.assertTrue(report.set_status(target))
        rows = AuditLog.objects.filter(object_type="report", object_id=report.pk, action="report_status")
        self.assertEqual(rows.count(), 5)

    def test_closing_sets_resolved_at_and_reopening_clears_it(self):
        report = self.make()
        report.set_status("resolved", note="Listing paused")
        self.assertIsNotNone(report.resolved_at)
        self.assertEqual(report.resolution_note, "Listing paused")
        report.set_status("open")
        self.assertIsNone(report.resolved_at)

    def test_same_status_without_a_note_is_a_no_op(self):
        report = self.make()
        self.assertFalse(report.set_status("open"))
        self.assertEqual(AuditLog.objects.filter(object_type="report").count(), 0)

    def test_unknown_status_is_refused(self):
        with self.assertRaises(ValueError):
            self.make().set_status("sideways")

    def test_purge_demo_removes_reports_on_sample_listings(self):
        from django.core.management import call_command

        demo = self.make_listing(status="published", is_demo=True)
        self.make(listing=demo)
        keep = self.make()
        call_command("purge_demo", verbosity=0)
        self.assertEqual(list(Report.objects.values_list("pk", flat=True)), [keep.pk])
        self.assertFalse(Listing.objects.filter(pk=demo.pk).exists())

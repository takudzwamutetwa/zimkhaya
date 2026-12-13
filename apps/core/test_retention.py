import os
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.core.management import call_command as real_call_command
from django.utils import timezone

from apps.core.models import AuditLog, SiteSettings
from apps.enquiries.models import Enquiry, Report
from apps.listings.models import Listing, ListingImage
from apps.listings.testing import PRIVATE, ZimStayTestCase


class RetentionBase(ZimStayTestCase):
    def purge(self, *args):
        out = StringIO()
        call_command("purge_expired", *args, stdout=out)
        return out.getvalue()

    def backdate_audit(self, listing, action, days):
        AuditLog.objects.filter(object_type="listing", object_id=listing.pk, action=action).update(created_at=timezone.now() - timedelta(days=days))

    def enquiry(self, status="closed", **kw):
        listing = kw.pop("listing", None) or self.make_listing(status="published")
        data = dict(listing=listing, seeker_name="Seeker Person", seeker_phone="+263782223333", message="Hello there",
                    consent_share_at=timezone.now(), status=status)
        data.update(kw)
        return Enquiry.objects.create(**data)


class ListingRetentionTests(RetentionBase):
    def reject(self, days):
        listing = self.make_listing(status="pending")
        listing.transition("rejected", note="Not suitable")
        self.backdate_audit(listing, "rejected", days)
        return listing

    def test_rejected_listings_are_deleted_after_90_days_with_their_photos(self):
        old, recent = self.reject(91), self.reject(89)
        path = old.images.first().image_thumb.path
        self.assertTrue(os.path.exists(path))
        self.purge()
        self.assertFalse(Listing.objects.filter(pk=old.pk).exists())
        self.assertTrue(Listing.objects.filter(pk=recent.pk).exists())
        self.assertFalse(os.path.exists(path))

    def test_rented_listing_is_stripped_after_12_months(self):
        listing = self.make_listing(status="rented", price_usd=450, rented_at=timezone.now() - timedelta(days=366))
        listing.issue_manage_token()
        path = listing.images.first().image_thumb.path
        self.purge()
        listing.refresh_from_db()
        self.assertEqual(listing.images.count(), 0)
        self.assertFalse(os.path.exists(path))
        for field in ("lister_name", "lister_phone", "lister_email", "address_private", "admin_notes", "manage_token_hash"):
            self.assertEqual(getattr(listing, field), "", field)
        self.assertEqual(listing.status, "rented")
        self.assertEqual(str(listing.price_usd), "450.00")
        self.assertEqual(listing.suburb, self.borrowdale)

    def test_recently_rented_listing_is_untouched(self):
        listing = self.make_listing(status="rented", rented_at=timezone.now() - timedelta(days=364))
        self.purge()
        listing.refresh_from_db()
        self.assertEqual(listing.images.count(), 1)
        self.assertEqual(listing.lister_name, PRIVATE["name"])

    def test_archived_listing_uses_the_archive_date(self):
        listing = self.make_listing(status="published")
        listing.transition("archived")
        self.backdate_audit(listing, "archived", 400)
        self.purge()
        listing.refresh_from_db()
        self.assertEqual(listing.images.count(), 0)
        self.assertEqual(listing.lister_phone, "")

    def test_stripping_is_repeatable_and_counted_once(self):
        self.make_listing(status="rented", rented_at=timezone.now() - timedelta(days=400))
        self.assertIn("from 1 rented or archived", self.purge())
        self.assertIn("from 0 rented or archived", self.purge())

    def test_live_paused_pending_and_changes_requested_are_never_purged(self):
        kept = [self.make_listing(status=s) for s in ["published", "pending", "changes_requested", "paused"]]
        Listing.objects.update(updated_at=timezone.now() - timedelta(days=900), submitted_at=timezone.now() - timedelta(days=900))
        self.purge()
        for listing in kept:
            listing.refresh_from_db()
            self.assertEqual(listing.images.count(), 1, listing.status)
            self.assertEqual(listing.lister_name, PRIVATE["name"], listing.status)

    def test_dry_run_changes_nothing(self):
        rejected = self.reject(200)
        rented = self.make_listing(status="rented", rented_at=timezone.now() - timedelta(days=500))
        output = self.purge("--dry-run")
        self.assertIn("Would remove: 1 rejected", output)
        self.assertTrue(Listing.objects.filter(pk=rejected.pk).exists())
        rented.refresh_from_db()
        self.assertEqual(rented.lister_name, PRIVATE["name"])


class EnquiryAndReportRetentionTests(RetentionBase):
    def test_closed_enquiries_are_cleared_after_12_months(self):
        old = self.enquiry("closed", closed_at=timezone.now() - timedelta(days=366))
        recent = self.enquiry("closed", closed_at=timezone.now() - timedelta(days=364))
        self.purge()
        old.refresh_from_db()
        recent.refresh_from_db()
        self.assertEqual((old.seeker_name, old.seeker_phone, old.message), ("", "", ""))
        self.assertEqual(old.reference.startswith("EQ-"), True)
        self.assertEqual(old.status, "closed")
        self.assertEqual(recent.seeker_name, "Seeker Person")

    def test_unreachable_enquiries_are_cleared_too(self):
        enquiry = self.enquiry("unreachable", first_actioned_at=timezone.now() - timedelta(days=400))
        self.purge()
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.seeker_phone, "")

    def test_open_enquiries_are_never_cleared(self):
        for status in ["new", "contacted", "introduced", "viewing"]:
            enquiry = self.enquiry(status)
            Enquiry.objects.filter(pk=enquiry.pk).update(created_at=timezone.now() - timedelta(days=900))
        self.purge()
        self.assertEqual(Enquiry.objects.exclude(seeker_phone="").count(), 4)

    def test_enquiry_clearing_is_repeatable(self):
        self.enquiry("closed", closed_at=timezone.now() - timedelta(days=500))
        self.assertIn("1 closed enquiries", self.purge())
        self.assertIn("0 closed enquiries", self.purge())

    def test_closed_reports_lose_the_reporter_phone_and_details_after_12_months(self):
        listing = self.make_listing(status="published")
        old = Report.objects.create(listing=listing, reason="other", details="Private words", reporter_phone="+263771112222",
                                    status="resolved", resolved_at=timezone.now() - timedelta(days=400))
        fresh = Report.objects.create(listing=listing, reason="other", details="Keep me", reporter_phone="+263771112223",
                                      status="dismissed", resolved_at=timezone.now() - timedelta(days=10))
        open_report = Report.objects.create(listing=listing, reason="other", details="Still open", reporter_phone="+263771112224")
        Report.objects.filter(pk=open_report.pk).update(created_at=timezone.now() - timedelta(days=900))
        self.purge()
        for r in (old, fresh, open_report):
            r.refresh_from_db()
        self.assertEqual((old.details, old.reporter_phone), ("", ""))
        self.assertEqual(fresh.details, "Keep me")
        self.assertEqual(open_report.details, "Still open")


class AuditRetentionTests(RetentionBase):
    def test_audit_rows_are_deleted_after_24_months(self):
        old = AuditLog.record("listing", 1, "note", actor_label="system")
        edge = AuditLog.record("listing", 1, "note", actor_label="system")
        new = AuditLog.record("listing", 1, "note", actor_label="system")
        AuditLog.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=731))
        AuditLog.objects.filter(pk=edge.pk).update(created_at=timezone.now() - timedelta(days=729))
        self.purge()
        self.assertEqual(set(AuditLog.objects.values_list("pk", flat=True)), {edge.pk, new.pk})

    def test_dry_run_counts_without_deleting(self):
        row = AuditLog.record("listing", 1, "note", actor_label="system")
        AuditLog.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=800))
        self.assertIn("Would remove 1 audit", self.purge("--dry-run"))
        self.assertTrue(AuditLog.objects.filter(pk=row.pk).exists())


class DailySummaryTests(RetentionBase):
    def setUp(self):
        super().setUp()
        row = SiteSettings.load()
        row.admin_email = "admin@example.com"
        row.save()

    def test_summary_email_has_counts_and_no_personal_details(self):
        self.make_listing(status="pending")
        self.make_listing(status="pending")
        self.enquiry("new")
        Report.objects.create(listing=self.make_listing(status="published"), reason="other", details="Secret details", reporter_phone="+263771112222")
        stale = self.make_listing(status="published")
        Listing.objects.filter(pk=stale.pk).update(last_confirmed_at=timezone.now() - timedelta(days=40))
        call_command("send_daily_summary", verbosity=0)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "ZimKhaya daily summary")
        self.assertEqual(message.to, ["admin@example.com"])
        self.assertIn("Listings waiting for review: 2", message.body)
        self.assertIn("New introduction requests: 1", message.body)
        self.assertIn("Open reports: 1", message.body)
        self.assertIn("Listings needing reconfirmation: 1", message.body)
        self.assertIn("/manage/", message.body)
        for secret in ["Seeker Person", "+263782223333", "Secret details", "+263771112222"] + list(PRIVATE.values()):
            self.assertNotIn(secret, message.body)

    def test_counts_auto_pauses_from_the_last_day(self):
        listing = self.make_listing(status="published")
        Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=timezone.now() - timedelta(days=90))
        call_command("flag_stale_listings", stdout=StringIO())
        call_command("send_daily_summary", verbosity=0)
        self.assertIn("paused automatically in the last 24 hours: 1", mail.outbox[0].body)

    def test_nothing_is_sent_without_an_admin_email(self):
        row = SiteSettings.load()
        row.admin_email = ""
        row.save()
        out = StringIO()
        call_command("send_daily_summary", stdout=out)
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("No admin email", out.getvalue())

    def test_a_mail_failure_does_not_raise(self):
        with mock.patch("apps.core.management.commands.send_daily_summary.send_mail", side_effect=OSError("smtp down")):
            call_command("send_daily_summary", stdout=StringIO(), stderr=StringIO())


class RunDailyTests(RetentionBase):
    def test_runs_all_three_jobs_in_order(self):
        calls = []

        def fake(name, *args, **kwargs):
            calls.append(name)

        with mock.patch("apps.core.management.commands.run_daily.call_command", side_effect=fake):
            call_command("run_daily", stdout=StringIO())
        self.assertEqual(calls, ["flag_stale_listings", "purge_expired", "send_daily_summary"])

    def test_one_failing_job_does_not_stop_the_others(self):
        calls = []

        def fake(name, *args, **kwargs):
            calls.append(name)
            if name == "purge_expired":
                raise RuntimeError("boom")

        out, err = StringIO(), StringIO()
        with mock.patch("apps.core.management.commands.run_daily.call_command", side_effect=fake):
            call_command("run_daily", stdout=out, stderr=err)
        self.assertEqual(calls, ["flag_stale_listings", "purge_expired", "send_daily_summary"])
        self.assertIn("purge_expired failed", err.getvalue())
        self.assertIn("1 failure", out.getvalue())

    def test_the_real_command_runs_end_to_end(self):
        listing = self.make_listing(status="published")
        Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=timezone.now() - timedelta(days=70))
        out = StringIO()
        real_call_command("run_daily", stdout=out)
        listing.refresh_from_db()
        self.assertEqual(listing.status, "paused")
        self.assertIn("Daily jobs finished.", out.getvalue())

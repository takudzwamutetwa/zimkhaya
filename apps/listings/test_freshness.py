from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.utils import timezone

from apps.core.models import AuditLog, SiteSettings
from apps.listings.freshness import run_freshness, stale_listings
from apps.listings.models import Listing
from apps.listings.testing import ZimStayTestCase


class FreshnessBase(ZimStayTestCase):
    def aged(self, days, **kw):
        listing = self.make_listing(status="published", **kw)
        Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=timezone.now() - timedelta(days=days, minutes=1))
        listing.refresh_from_db()
        return listing

    def run_cmd(self, *args):
        out = StringIO()
        call_command("flag_stale_listings", *args, stdout=out)
        return out.getvalue()

    def status(self, listing):
        listing.refresh_from_db()
        return listing.status


class FlagAndPauseTests(FreshnessBase):
    def test_freshness_flag_at_30_days_pause_at_60(self):
        fresh = self.aged(29)
        flagged = self.aged(30)
        old = self.aged(59)
        gone = self.aged(60)
        self.assertEqual({l.pk for l in stale_listings(30)}, {flagged.pk, old.pk, gone.pk})
        result = run_freshness()
        self.assertEqual(result["paused"], 1)
        self.assertEqual(result["flagged"], 2)
        self.assertEqual(self.status(fresh), "published")
        self.assertEqual(self.status(flagged), "published")
        self.assertEqual(self.status(old), "published")
        self.assertEqual(self.status(gone), "paused")
        self.assertEqual(gone.pause_reason, "auto_unconfirmed")
        self.assertIsNotNone(gone.paused_at)

    def test_paused_listing_is_hidden_not_deleted(self):
        listing = self.aged(75)
        run_freshness()
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get("/search/"), listing.get_absolute_url())
        self.assertTrue(Listing.objects.filter(pk=listing.pk).exists())
        self.assertEqual(listing.images.count(), 1)

    def test_pause_is_logged_as_the_system(self):
        listing = self.aged(61)
        run_freshness()
        row = AuditLog.objects.get(object_type="listing", object_id=listing.pk, action="paused")
        self.assertEqual(row.actor_label, "system")
        self.assertIsNone(row.actor)
        self.assertIn("Not confirmed for 61 days", row.note)

    def test_running_twice_changes_nothing_more(self):
        self.aged(70)
        self.assertEqual(run_freshness()["paused"], 1)
        self.assertEqual(run_freshness()["paused"], 0)
        self.assertEqual(AuditLog.objects.filter(action="paused").count(), 1)

    def test_thresholds_are_settings(self):
        row = SiteSettings.load()
        row.reconfirm_flag_days, row.auto_pause_days = 45, 90
        row.save()
        listing = self.aged(50)
        result = run_freshness()
        self.assertEqual((result["paused"], result["flagged"]), (0, 1))
        self.assertEqual(self.status(listing), "published")
        listing2 = self.aged(91)
        self.assertEqual(run_freshness()["paused"], 1)
        self.assertEqual(self.status(listing2), "paused")

    def test_auto_pause_can_be_switched_off(self):
        row = SiteSettings.load()
        row.auto_pause_enabled = False
        row.save()
        listing = self.aged(200)
        result = run_freshness()
        self.assertEqual(result["paused"], 0)
        self.assertEqual(result["flagged"], 1)
        self.assertEqual(self.status(listing), "published")
        self.assertIn("switched off", self.run_cmd())

    def test_only_live_listings_are_considered(self):
        for status in ["pending", "changes_requested", "paused", "rented", "rejected", "archived"]:
            listing = self.make_listing(status=status)
            Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=timezone.now() - timedelta(days=100))
        self.assertEqual(run_freshness()["paused"], 0)
        self.assertEqual(stale_listings(30).count(), 0)

    def test_sample_listings_are_ignored(self):
        demo = self.aged(100, is_demo=True)
        self.assertEqual(run_freshness()["paused"], 0)
        self.assertEqual(self.status(demo), "published")

    def test_missing_confirmation_date_falls_back_to_published_date(self):
        listing = self.make_listing(status="published")
        Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=None, published_at=timezone.now() - timedelta(days=65))
        run_freshness()
        self.assertEqual(self.status(listing), "paused")

    def test_dry_run_changes_nothing(self):
        listing = self.aged(80)
        output = self.run_cmd("--dry-run")
        self.assertIn("Would pause 1", output)
        self.assertEqual(self.status(listing), "published")
        self.assertFalse(AuditLog.objects.filter(action="paused").exists())

    def test_command_output_reports_counts(self):
        self.aged(35)
        self.aged(65)
        output = self.run_cmd()
        self.assertIn("Paused 1 listing(s)", output)
        self.assertIn("1 published listing(s) need reconfirmation", output)


class ReturnTests(FreshnessBase):
    def test_lister_reconfirmation_brings_an_auto_paused_listing_back(self):
        listing = self.aged(90)
        token = listing.issue_manage_token()
        run_freshness()
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)
        self.assertContains(self.client.get(f"/manage-listing/{token}/"), "It is still available")
        self.client.post(f"/manage-listing/{token}/", {"action": "reconfirm"})
        listing.refresh_from_db()
        self.assertEqual(listing.status, "published")
        self.assertEqual(listing.pause_reason, "")
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 200)
        self.assertEqual(run_freshness()["paused"], 0)

    def test_reconfirmed_listing_leaves_the_queue_and_is_not_paused_again(self):
        listing = self.aged(45)
        token = listing.issue_manage_token()
        self.assertEqual(stale_listings(30).count(), 1)
        self.client.post(f"/manage-listing/{token}/", {"action": "reconfirm"})
        self.assertEqual(stale_listings(30).count(), 0)

    def test_admin_paused_listing_is_not_touched_by_the_job(self):
        listing = self.make_listing(status="published")
        listing.transition("paused", pause_reason="admin")
        Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=timezone.now() - timedelta(days=200))
        run_freshness()
        listing.refresh_from_db()
        self.assertEqual((listing.status, listing.pause_reason), ("paused", "admin"))

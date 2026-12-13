from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.core.models import AuditLog, SiteSettings
from apps.enquiries.models import Report
from apps.listings.freshness import run_freshness
from apps.listings.models import Listing
from apps.listings.testing import PRIVATE, ZimStayTestCase

User = get_user_model()


class Base(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.staff = User.objects.create_user("staffer", password="correct-horse-battery", is_staff=True)
        self.client.force_login(self.staff)

    def aged(self, days, **kw):
        listing = self.make_listing(status="published", **kw)
        Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=timezone.now() - timedelta(days=days, minutes=1))
        listing.refresh_from_db()
        return listing

    def act(self, listing, action, **data):
        return self.client.post(f"/manage/properties/{listing.pk}/act/", {"action": action, **data})


class ReconfirmQueueTests(Base):
    def test_permissions_anonymous_users_are_redirected(self):
        self.client.logout()
        response = self.client.get("/manage/reconfirm/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/manage/login/"))

    def test_lists_stale_listings_oldest_first_with_days_and_whatsapp_reminder(self):
        older, newer = self.aged(50), self.aged(35)
        fresh = self.aged(5)
        response = self.client.get("/manage/reconfirm/")
        refs = [l.reference for l in response.context["page"].object_list]
        self.assertEqual(refs, [older.reference, newer.reference])
        self.assertNotIn(fresh.reference, refs)
        body = response.content.decode()
        self.assertIn("Not confirmed for 50 days", body)
        self.assertIn("https://wa.me/263771234567?text=Hi%20Privateperson%20Hiddenname%2C%20this%20is%20ZimKhaya.%20Is%20your%20listing%20" + older.reference, body)
        self.assertIn("still%20available", body)

    def test_demo_and_non_live_listings_are_excluded(self):
        self.aged(60, is_demo=True)
        paused = self.make_listing(status="published")
        paused.transition("paused", pause_reason="admin")
        Listing.objects.filter(pk=paused.pk).update(last_confirmed_at=timezone.now() - timedelta(days=90))
        response = self.client.get("/manage/reconfirm/")
        self.assertEqual(response.context["page"].paginator.count, 0)
        self.assertEqual(response.context["paused"], [])
        self.assertContains(response, "Everything is up to date")

    def test_auto_paused_listings_have_their_own_section(self):
        listing = self.aged(75)
        admin_paused = self.make_listing(status="published")
        admin_paused.transition("paused", pause_reason="admin")
        run_freshness()
        response = self.client.get("/manage/reconfirm/")
        self.assertEqual([l.pk for l in response.context["paused"]], [listing.pk])
        self.assertContains(response, "Paused automatically (1)")
        self.assertContains(response, "Open to resume")

    def test_mark_reminded_is_logged_and_shown(self):
        listing = self.aged(40)
        response = self.act(listing, "reminded", next="/manage/reconfirm/")
        self.assertRedirects(response, "/manage/reconfirm/", fetch_redirect_response=False)
        row = AuditLog.objects.get(object_type="listing", object_id=listing.pk, action="reminder_sent")
        self.assertEqual(row.actor_label, "admin: staffer")
        self.assertContains(self.client.get("/manage/reconfirm/"), "reminded today")

    def test_reminder_is_refused_for_listings_that_are_not_live_or_paused(self):
        pending = self.make_listing(status="pending")
        self.act(pending, "reminded")
        self.assertFalse(AuditLog.objects.filter(action="reminder_sent").exists())

    def test_still_available_removes_it_from_the_queue(self):
        listing = self.aged(40)
        self.act(listing, "reconfirm", next="/manage/reconfirm/")
        self.assertEqual(self.client.get("/manage/reconfirm/").context["page"].paginator.count, 0)

    def test_rented_removes_it_from_the_queue_and_the_site(self):
        listing = self.aged(40)
        self.act(listing, "rented", next="/manage/reconfirm/")
        listing.refresh_from_db()
        self.assertEqual(listing.status, "rented")
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)

    def test_admin_can_resume_an_auto_paused_listing(self):
        listing = self.aged(75)
        run_freshness()
        self.act(listing, "resume")
        listing.refresh_from_db()
        self.assertEqual(listing.status, "published")
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 200)

    def test_queue_follows_the_settings(self):
        self.aged(40)
        self.assertEqual(self.client.get("/manage/reconfirm/").context["page"].paginator.count, 1)
        row = SiteSettings.load()
        row.reconfirm_flag_days, row.auto_pause_days = 45, 90
        row.save()
        self.assertEqual(self.client.get("/manage/reconfirm/").context["page"].paginator.count, 0)

    def test_sidebar_badge_and_dashboard_line(self):
        self.aged(40)
        self.aged(41)
        response = self.client.get("/manage/")
        self.assertContains(response, '<span class="badge badge-amber">2</span>')
        self.assertEqual(response.context["needs_reconfirm"], 2)
        self.assertContains(response, "2 listings need reconfirmation")

    def test_queue_page_explains_the_rules(self):
        body = self.client.get("/manage/reconfirm/").content.decode()
        self.assertIn("30 days", body)
        self.assertIn("paused automatically at 60 days", body)


class ReportsInboxTests(Base):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing(status="published")

    def make(self, **kw):
        data = dict(listing=self.listing, reason="wrong_price", details="Price is different on the sign.", reporter_phone="+263771112222")
        data.update(kw)
        return Report.objects.create(**data)

    def refs(self, query=""):
        response = self.client.get("/manage/reports/" + query)
        self.assertEqual(response.status_code, 200)
        return [r.reference for r in response.context["page"].object_list]

    def test_permissions_anonymous_users_are_redirected(self):
        report = self.make()
        self.client.logout()
        for url in ["/manage/reports/", f"/manage/reports/{report.pk}/"]:
            self.assertTrue(self.client.get(url)["Location"].startswith("/manage/login/"))
        response = self.client.post(f"/manage/reports/{report.pk}/act/", {"action": "status", "status": "resolved"})
        self.assertEqual(response.status_code, 302)
        report.refresh_from_db()
        self.assertEqual(report.status, "open")

    def test_open_reports_come_first(self):
        closed = self.make(status="resolved", resolved_at=timezone.now())
        reviewing = self.make(status="reviewing")
        opened = self.make()
        refs = self.refs()
        self.assertEqual(refs[-1], closed.reference)
        self.assertEqual(set(refs[:2]), {opened.reference, reviewing.reference})

    def test_filter_and_search(self):
        a = self.make(reason="suspicious", details="Asked for money first")
        b = self.make(status="dismissed", details="Nothing wrong")
        self.assertEqual(self.refs("?status=dismissed"), [b.reference])
        self.assertEqual(self.refs("?status=open"), [a.reference])
        self.assertEqual(self.refs("?q=money"), [a.reference])
        self.assertEqual(self.refs(f"?q={b.reference}"), [b.reference])
        self.assertEqual(self.refs("?q=0771112222").__len__(), 2)

    def test_empty_states(self):
        self.assertContains(self.client.get("/manage/reports/"), "No reports yet")
        self.make()
        self.assertContains(self.client.get("/manage/reports/?q=zzzz"), "No reports match")

    def test_sidebar_badge_and_dashboard_line(self):
        self.make()
        self.make()
        self.make(status="resolved", resolved_at=timezone.now())
        response = self.client.get("/manage/")
        self.assertContains(response, '<span class="badge">2</span>')
        self.assertContains(response, "2 open reports about listings")

    def test_detail_shows_reporter_details_and_listing_link(self):
        report = self.make()
        body = self.client.get(f"/manage/reports/{report.pk}/").content.decode()
        self.assertIn("The price or details are wrong", body)
        self.assertIn("Price is different on the sign.", body)
        self.assertIn("077 111 2222", body)
        self.assertIn("tel:+263771112222", body)
        self.assertIn(f"/manage/properties/{self.listing.pk}/", body)

    def test_detail_warns_about_other_open_reports(self):
        report = self.make()
        self.make()
        self.make(status="resolved", resolved_at=timezone.now())
        self.assertContains(self.client.get(f"/manage/reports/{report.pk}/"), "1 other report about this listing is still open")

    def test_status_change_with_note_is_logged(self):
        report = self.make()
        response = self.client.post(f"/manage/reports/{report.pk}/act/", {"action": "status", "status": "resolved", "note": "Paused the listing and called the owner"})
        self.assertRedirects(response, f"/manage/reports/{report.pk}/", fetch_redirect_response=False)
        report.refresh_from_db()
        self.assertEqual(report.status, "resolved")
        self.assertIsNotNone(report.resolved_at)
        self.assertEqual(report.resolution_note, "Paused the listing and called the owner")
        row = AuditLog.objects.get(object_type="report", object_id=report.pk, action="report_status")
        self.assertEqual((row.from_value, row.to_value, row.actor_label), ("open", "resolved", "admin: staffer"))
        self.assertContains(self.client.get(f"/manage/reports/{report.pk}/"), "Paused the listing and called the owner")

    def test_every_status_can_be_set_and_invalid_is_refused(self):
        report = self.make()
        for value in ["reviewing", "dismissed", "resolved", "open"]:
            self.client.post(f"/manage/reports/{report.pk}/act/", {"action": "status", "status": value})
            report.refresh_from_db()
            self.assertEqual(report.status, value)
        self.client.post(f"/manage/reports/{report.pk}/act/", {"action": "status", "status": "sideways"})
        report.refresh_from_db()
        self.assertEqual(report.status, "open")

    def test_get_is_not_allowed_on_the_action_url(self):
        report = self.make()
        self.assertEqual(self.client.get(f"/manage/reports/{report.pk}/act/").status_code, 405)

    def test_report_details_stay_out_of_the_listing_history(self):
        report = self.make(details="Very private words")
        self.client.post(f"/manage/reports/{report.pk}/act/", {"action": "status", "status": "resolved", "note": "Handled"})
        body = self.client.get(f"/manage/properties/{self.listing.pk}/").content.decode()
        self.assertNotIn("Very private words", body)
        self.assertNotIn("Handled", body)

    def test_non_staff_users_are_redirected(self):
        self.client.force_login(User.objects.create_user("plain", password="correct-horse-battery"))
        self.assertEqual(self.client.get("/manage/reports/").status_code, 302)

import re
from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone

from apps.core.models import AuditLog, SiteSettings
from apps.listings.images import attach_image, process_image
from apps.listings.models import Listing
from apps.listings.testing import PRIVATE, ZimStayTestCase, png_bytes

User = get_user_model()

MANAGE_PAGES = ["/manage/", "/manage/pending/", "/manage/properties/", "/manage/activity/", "/manage/settings/"]


class ModerationBase(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.staff = User.objects.create_user("staffer", password="correct-horse-battery", is_staff=True)
        self.boss = User.objects.create_superuser("boss", password="correct-horse-battery")
        self.client.force_login(self.staff)

    def act(self, listing, action, **data):
        return self.client.post(f"/manage/properties/{listing.pk}/act/", {"action": action, **data})

    def statuses(self, listing):
        listing.refresh_from_db()
        return listing.status

    def add_photos(self, listing, count):
        for n in range(count):
            image = process_image(BytesIO(png_bytes(color=(20 * n + 10, 80, 120))), "p")
            attach_image(listing, image, sort_order=listing.images.count())


class PermissionTests(ModerationBase):
    def test_permissions_anonymous_users_are_redirected(self):
        listing = self.make_listing(status="pending")
        self.client.logout()
        urls = MANAGE_PAGES + [f"/manage/pending/{listing.pk}/", f"/manage/properties/{listing.pk}/", f"/manage/properties/{listing.pk}/edit/"]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response["Location"].startswith("/manage/login/?next="), url)
        for url in [f"/manage/properties/{listing.pk}/act/", f"/manage/properties/{listing.pk}/photos/"]:
            response = self.client.post(url, {"action": "approve"})
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response["Location"].startswith("/manage/login/"), url)
        self.assertEqual(self.statuses(listing), "pending")

    def test_signed_in_non_staff_user_is_redirected(self):
        user = User.objects.create_user("plain", password="correct-horse-battery")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/manage/").status_code, 302)

    def test_staff_cannot_open_settings_but_superuser_can(self):
        self.assertEqual(self.client.get("/manage/").status_code, 200)
        self.assertEqual(self.client.get("/manage/settings/").status_code, 403)
        self.assertEqual(self.client.post("/manage/settings/", {"admin_email": "x@example.com"}).status_code, 403)
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get("/manage/settings/").status_code, 200)

    def test_settings_link_only_shown_to_superuser(self):
        self.assertNotContains(self.client.get("/manage/"), "/manage/settings/")
        self.client.force_login(self.boss)
        self.assertContains(self.client.get("/manage/"), "/manage/settings/")

    def test_admin_pages_are_not_indexed_or_cached(self):
        response = self.client.get("/manage/")
        self.assertIn("noindex", response["X-Robots-Tag"])
        self.assertIn("no-store", response["Cache-Control"])

    def test_django_admin_is_superuser_only(self):
        self.assertEqual(self.client.get("/django-admin/").status_code, 302)
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get("/django-admin/").status_code, 200)

    def test_manage_link_of_one_listing_cannot_touch_another(self):
        self.client.logout()
        first = self.make_listing(status="published")
        second = self.make_listing(status="published")
        token = first.issue_manage_token()
        self.client.post(f"/manage-listing/{token}/", {"action": "rented"})
        self.assertEqual(self.statuses(first), "rented")
        self.assertEqual(self.statuses(second), "published")


class LoginTests(ModerationBase):
    def setUp(self):
        super().setUp()
        self.client.logout()

    def login(self, username="staffer", password="correct-horse-battery", **extra):
        return self.client.post("/manage/login/", {"username": username, "password": password}, **extra)

    def test_good_login_goes_to_dashboard(self):
        response = self.login()
        self.assertRedirects(response, "/manage/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/manage/").status_code, 200)

    def test_login_follows_safe_next_only(self):
        response = self.client.post("/manage/login/", {"username": "staffer", "password": "correct-horse-battery", "next": "/manage/pending/"})
        self.assertRedirects(response, "/manage/pending/", fetch_redirect_response=False)
        self.client.logout()
        response = self.client.post("/manage/login/", {"username": "staffer", "password": "correct-horse-battery", "next": "https://evil.example/"})
        self.assertRedirects(response, "/manage/", fetch_redirect_response=False)

    def test_wrong_password_shows_a_clear_error(self):
        response = self.login(password="nope")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a correct username and password.")

    def test_non_staff_cannot_sign_in(self):
        User.objects.create_user("plain", password="correct-horse-battery")
        response = self.login("plain")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_five_failures_per_ip_then_blocked(self):
        for _ in range(5):
            self.login(username="staffer", password="bad")
        response = self.login()  # correct password, still blocked
        self.assertEqual(response.status_code, 429)

    def test_five_failures_per_username_across_addresses(self):
        for n in range(5):
            self.login(password="bad", REMOTE_ADDR=f"10.1.1.{n + 1}")
        self.assertEqual(self.login(REMOTE_ADDR="10.9.9.9").status_code, 429)

    def test_logout_needs_post(self):
        self.login()
        self.assertEqual(self.client.get("/manage/logout/").status_code, 405)
        self.client.post("/manage/logout/")
        self.assertEqual(self.client.get("/manage/").status_code, 302)


class DashboardTests(ModerationBase):
    def test_four_cards_with_counts(self):
        self.make_listing(status="published")
        self.make_listing(status="published")
        self.make_listing(status="pending")
        paused = self.make_listing(status="paused")
        response = self.client.get("/manage/")
        self.assertEqual((response.context["published"], response.context["pending"], response.context["paused"]), (2, 1, 1))
        for text in ["Published", "Pending", "Enquiries today", "Paused", "Recent submissions"]:
            self.assertContains(response, text)

    def test_sidebar_badge_shows_pending_count(self):
        self.make_listing(status="pending")
        self.make_listing(status="pending")
        self.assertContains(self.client.get("/manage/"), '<span class="badge">2</span>')

    def test_inline_approve_only_with_photo_and_no_duplicate_flag(self):
        good = self.make_listing(status="pending")
        no_photo = self.make_listing(status="pending", with_image=False)
        flagged = self.make_listing(status="pending", possible_duplicate_of=good, duplicate_note="Same phone")
        by_id = {l.pk: l for l in self.client.get("/manage/").context["recent"]}
        self.assertTrue(by_id[good.pk].can_inline)
        self.assertFalse(by_id[no_photo.pk].can_inline)
        self.assertFalse(by_id[flagged.pk].can_inline)
        body = self.client.get("/manage/").content.decode()
        self.assertEqual(body.count('name="inline"'), 1)

    def test_inline_approve_refused_by_the_server_for_flagged_listing(self):
        other = self.make_listing(status="pending")
        flagged = self.make_listing(status="pending", possible_duplicate_of=other, duplicate_note="Same phone")
        self.act(flagged, "approve", inline="1")
        self.assertEqual(self.statuses(flagged), "pending")
        self.act(other, "approve", inline="1", next="/manage/")
        self.assertEqual(self.statuses(other), "published")

    def test_inline_approve_returns_to_the_list(self):
        listing = self.make_listing(status="pending")
        response = self.act(listing, "approve", inline="1", next="/manage/pending/")
        self.assertRedirects(response, "/manage/pending/", fetch_redirect_response=False)
        response = self.act(self.make_listing(status="pending"), "approve", next="https://evil.example/")
        self.assertTrue(response["Location"].startswith("/manage/properties/"))

    def test_empty_state(self):
        self.assertContains(self.client.get("/manage/"), "Nothing is waiting")


class PendingListTests(ModerationBase):
    def test_oldest_first_with_waiting_time(self):
        newer = self.make_listing(status="pending")
        older = self.make_listing(status="pending")
        Listing.objects.filter(pk=older.pk).update(submitted_at=timezone.now() - timedelta(days=3, minutes=5))
        refs = [l.reference for l in self.client.get("/manage/pending/").context["page"].object_list]
        self.assertEqual(refs, [older.reference, newer.reference])
        self.assertIn("waiting 3 days", self.client.get("/manage/pending/").content.decode().replace("\xa0", " "))

    def test_only_pending_listings_are_queued(self):
        self.make_listing(status="published")
        self.make_listing(status="changes_requested")
        self.assertEqual(self.client.get("/manage/pending/").context["page"].paginator.count, 0)

    def test_review_url_redirects_when_not_pending(self):
        live = self.make_listing(status="published")
        response = self.client.get(f"/manage/pending/{live.pk}/")
        self.assertRedirects(response, f"/manage/properties/{live.pk}/", fetch_redirect_response=False)


class ReviewTests(ModerationBase):
    def test_review_shows_private_contact_with_call_and_whatsapp(self):
        listing = self.make_listing(status="pending")
        body = self.client.get(f"/manage/pending/{listing.pk}/").content.decode()
        self.assertIn(PRIVATE["phone_national"], body)
        self.assertIn("tel:+263771234567", body)
        self.assertIn("https://wa.me/263771234567?text=", body)
        self.assertIn(PRIVATE["email"], body)
        self.assertIn(PRIVATE["address"], body)
        self.assertIn("Approve and publish", body)

    def test_approve_publishes_logs_and_offers_the_whatsapp_message(self):
        listing = self.make_listing(status="pending")
        response = self.act(listing, "approve")
        self.assertRedirects(response, f"/manage/properties/{listing.pk}/", fetch_redirect_response=False)
        self.assertEqual(self.statuses(listing), "published")
        self.assertIsNotNone(listing.last_confirmed_at)
        row = AuditLog.objects.get(object_type="listing", object_id=listing.pk, action="approved")
        self.assertEqual(row.actor, self.staff)
        self.assertEqual(row.actor_label, "admin: staffer")
        body = self.client.get(f"/manage/properties/{listing.pk}/").content.decode()
        self.assertIn("wa.me/263771234567?text=Hi%20Privateperson%20Hiddenname%2C%20your%20listing%20" + listing.reference, body)
        self.assertIn("now%20live%20on%20ZimKhaya", body)
        self.assertIn(listing.get_absolute_url().replace("/", "%2F"), body)

    def test_approve_without_a_photo_is_refused(self):
        listing = self.make_listing(status="pending", with_image=False)
        self.act(listing, "approve")
        self.assertEqual(self.statuses(listing), "pending")
        self.assertContains(self.client.get(f"/manage/pending/{listing.pk}/"), "at least one photo")

    def test_request_changes_needs_a_message_and_reaches_the_lister(self):
        listing = self.make_listing(status="pending")
        self.act(listing, "request_changes", message="   ")
        self.assertEqual(self.statuses(listing), "pending")
        self.act(listing, "request_changes", message="Please add a clearer photo of the kitchen.")
        self.assertEqual(self.statuses(listing), "changes_requested")
        token = listing.issue_manage_token()
        self.assertContains(self.client.get(f"/manage-listing/{token}/"), "Please add a clearer photo of the kitchen.")
        body = self.client.get(f"/manage/properties/{listing.pk}/").content.decode()
        self.assertIn("We%20reviewed%20your%20listing%20", body)
        self.assertIn("clearer%20photo%20of%20the%20kitchen", body)

    def test_reject_needs_a_reason(self):
        listing = self.make_listing(status="pending")
        self.act(listing, "reject", message="")
        self.assertEqual(self.statuses(listing), "pending")
        self.act(listing, "reject", message="This looks like a duplicate of another listing.")
        self.assertEqual(self.statuses(listing), "rejected")
        self.assertTrue(AuditLog.objects.filter(object_id=listing.pk, action="rejected", note__contains="duplicate").exists())
        self.assertIn("could%20not%20publish", self.client.get(f"/manage/properties/{listing.pk}/").content.decode())

    def test_actions_are_refused_from_the_wrong_status(self):
        pending = self.make_listing(status="pending")
        for action in ["resume", "rented", "reopen", "pause", "reconfirm", "return_to_review"]:
            self.act(pending, action)
            self.assertEqual(self.statuses(pending), "pending", action)
        live = self.make_listing(status="published")
        for action in ["approve", "request_changes", "reject", "resume", "reopen"]:
            self.act(live, action, message="x")
            self.assertEqual(self.statuses(live), "published", action)

    def test_unknown_action_is_refused(self):
        listing = self.make_listing(status="pending")
        self.assertEqual(self.act(listing, "explode").status_code, 302)
        self.assertEqual(self.statuses(listing), "pending")

    def test_get_is_not_allowed_on_action_urls(self):
        listing = self.make_listing(status="pending")
        self.assertEqual(self.client.get(f"/manage/properties/{listing.pk}/act/").status_code, 405)
        self.assertEqual(self.client.get(f"/manage/properties/{listing.pk}/photos/").status_code, 405)

    def test_duplicate_warning_links_and_can_be_dismissed(self):
        first = self.make_listing(status="published")
        flagged = self.make_listing(status="pending", possible_duplicate_of=first, duplicate_note=f"Same phone as {first.reference}")
        body = self.client.get(f"/manage/pending/{flagged.pk}/").content.decode()
        self.assertIn("Possible duplicate", body)
        self.assertIn(f"/manage/properties/{first.pk}/", body)
        self.act(flagged, "dismiss_duplicate")
        flagged.refresh_from_db()
        self.assertIsNone(flagged.possible_duplicate_of)
        self.assertEqual(flagged.duplicate_note, "")

    def test_admin_notes_are_saved_and_logged(self):
        listing = self.make_listing(status="pending", admin_notes="")
        self.act(listing, "notes", admin_notes="Called the owner, photos are theirs.")
        listing.refresh_from_db()
        self.assertEqual(listing.admin_notes, "Called the owner, photos are theirs.")
        self.assertTrue(AuditLog.objects.filter(object_id=listing.pk, action="note").exists())
        before = AuditLog.objects.count()
        self.act(listing, "notes", admin_notes="Called the owner, photos are theirs.")
        self.assertEqual(AuditLog.objects.count(), before)

    def test_history_is_shown_on_the_page(self):
        listing = self.make_listing(status="pending")
        self.act(listing, "approve")
        body = self.client.get(f"/manage/properties/{listing.pk}/").content.decode()
        self.assertIn("Approved", body)
        self.assertIn("admin: staffer", body)


class LifecycleTests(ModerationBase):
    def test_pause_resume_rented_reopen_archive(self):
        listing = self.make_listing(status="published")
        self.act(listing, "pause", message="Owner travelling")
        self.assertEqual(self.statuses(listing), "paused")
        self.assertEqual(listing.pause_reason, "admin")
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)
        self.act(listing, "resume")
        self.assertEqual(self.statuses(listing), "published")
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 200)
        self.act(listing, "rented")
        self.assertEqual(self.statuses(listing), "rented")
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)
        self.act(listing, "reopen")
        self.assertEqual(self.statuses(listing), "published")
        self.act(listing, "archive")
        self.assertEqual(self.statuses(listing), "archived")
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)
        actions = list(AuditLog.objects.filter(object_id=listing.pk).order_by("id").values_list("action", flat=True))
        self.assertEqual(actions, ["paused", "resumed", "rented", "resumed", "archived"])

    def test_archived_listing_offers_no_actions(self):
        listing = self.make_listing(status="archived")
        body = self.client.get(f"/manage/properties/{listing.pk}/").content.decode()
        self.assertIn("archived", body)
        self.assertNotIn('name="action" value="reissue"', body)
        self.act(listing, "reissue")
        self.assertEqual(self.statuses(listing), "archived")

    def test_admin_can_return_changes_requested_to_review(self):
        listing = self.make_listing(status="changes_requested")
        self.act(listing, "return_to_review")
        self.assertEqual(self.statuses(listing), "pending")

    def test_admin_reconfirm_updates_the_date(self):
        listing = self.make_listing(status="published")
        old = timezone.now() - timedelta(days=40)
        Listing.objects.filter(pk=listing.pk).update(last_confirmed_at=old)
        self.act(listing, "reconfirm")
        listing.refresh_from_db()
        self.assertGreater(listing.last_confirmed_at, old + timedelta(days=39))

    def test_reissue_invalidates_the_old_link_and_shows_the_new_one_once(self):
        listing = self.make_listing(status="published")
        old = listing.issue_manage_token()
        self.assertEqual(self.client.get(f"/manage-listing/{old}/").status_code, 200)
        self.act(listing, "reissue")
        self.assertEqual(self.client.get(f"/manage-listing/{old}/").status_code, 404)
        first = self.client.get(f"/manage/properties/{listing.pk}/").content.decode()
        self.assertIn("New private link", first)
        new = re.search(r"/manage-listing/([\w-]+)/", first).group(1)
        self.assertNotEqual(new, old)
        self.assertEqual(self.client.get(f"/manage-listing/{new}/").status_code, 200)
        listing.refresh_from_db()
        self.assertEqual(listing.manage_token_hash, Listing.hash_token(new))
        self.assertIn("wa.me/263771234567?text=", first)
        second = self.client.get(f"/manage/properties/{listing.pk}/").content.decode()
        self.assertNotIn(new, second)
        self.assertTrue(AuditLog.objects.filter(object_id=listing.pk, action="link_reissued").exists())

    def test_reissued_link_is_not_stored_in_the_audit_log(self):
        listing = self.make_listing(status="published")
        self.act(listing, "reissue")
        token = re.search(r"/manage-listing/([\w-]+)/", self.client.get(f"/manage/properties/{listing.pk}/").content.decode()).group(1)
        self.assertFalse(AuditLog.objects.filter(note__contains=token).exists())


class PhotoTests(ModerationBase):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing(status="pending", with_image=False)
        self.add_photos(self.listing, 3)
        self.ids = list(self.listing.images.values_list("pk", flat=True))

    def photo(self, action, pk):
        return self.client.post(f"/manage/properties/{self.listing.pk}/photos/", {"photo": pk, "action": action})

    def order(self):
        return list(self.listing.images.values_list("pk", flat=True))

    def test_set_cover(self):
        self.photo("cover", self.ids[2])
        self.assertEqual(self.order(), [self.ids[2], self.ids[0], self.ids[1]])
        self.assertEqual(self.listing.cover.pk, self.ids[2])

    def test_move_earlier_and_later(self):
        self.photo("up", self.ids[1])
        self.assertEqual(self.order(), [self.ids[1], self.ids[0], self.ids[2]])
        self.photo("down", self.ids[1])
        self.assertEqual(self.order(), [self.ids[0], self.ids[1], self.ids[2]])

    def test_remove_deletes_the_files(self):
        import os

        image = self.listing.images.get(pk=self.ids[1])
        path = image.image_thumb.path
        self.assertTrue(os.path.exists(path))
        self.photo("remove", self.ids[1])
        self.assertEqual(self.order(), [self.ids[0], self.ids[2]])
        self.assertFalse(os.path.exists(path))
        self.assertEqual(list(self.listing.images.values_list("sort_order", flat=True)), [0, 1])

    def test_a_live_listing_keeps_its_last_photo(self):
        live = self.make_listing(status="published")
        only = live.images.first()
        self.client.post(f"/manage/properties/{live.pk}/photos/", {"photo": only.pk, "action": "remove"})
        self.assertEqual(live.images.count(), 1)

    def test_photo_of_another_listing_cannot_be_touched(self):
        other = self.make_listing(status="pending")
        response = self.client.post(f"/manage/properties/{self.listing.pk}/photos/", {"photo": other.images.first().pk, "action": "remove"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(other.images.count(), 1)

    def test_photo_changes_are_logged(self):
        self.photo("cover", self.ids[2])
        self.assertTrue(AuditLog.objects.filter(object_id=self.listing.pk, action="edited", note="Cover photo changed").exists())


class PropertiesListTests(ModerationBase):
    def setUp(self):
        super().setUp()
        self.a = self.make_listing(status="published", suburb=self.borrowdale, lister_name="Rudo Chinembiri", lister_phone="+263772223333")
        self.b = self.make_listing(status="pending", suburb=self.avondale, lister_name="Farai Dube", lister_phone="+263781112222")
        self.c = self.make_listing(status="rented", suburb=self.greendale, lister_name="Tino Banda", lister_phone="+263712345678")

    def refs(self, query=""):
        response = self.client.get("/manage/properties/" + query)
        self.assertEqual(response.status_code, 200)
        return {l.reference for l in response.context["page"].object_list}

    def test_all_statuses_by_default(self):
        self.assertEqual(self.refs(), {self.a.reference, self.b.reference, self.c.reference})

    def test_status_filter(self):
        self.assertEqual(self.refs("?status=published"), {self.a.reference})
        self.assertEqual(self.refs("?status=pending"), {self.b.reference})
        self.assertEqual(self.refs("?status=nonsense"), {self.a.reference, self.b.reference, self.c.reference})

    def test_search_by_reference_suburb_name_and_phone(self):
        self.assertEqual(self.refs(f"?q={self.a.reference}"), {self.a.reference})
        self.assertEqual(self.refs("?q=avondale"), {self.b.reference})
        self.assertEqual(self.refs("?q=chinembiri"), {self.a.reference})
        self.assertEqual(self.refs("?q=0781112222"), {self.b.reference})
        self.assertEqual(self.refs("?q=%2B263781112222"), {self.b.reference})
        self.assertEqual(self.refs("?q=078 111"), {self.b.reference})
        self.assertEqual(self.refs("?q=0712345678"), {self.c.reference})

    def test_status_and_search_combine(self):
        self.assertEqual(self.refs("?status=pending&q=chinembiri"), set())

    def test_empty_state(self):
        response = self.client.get("/manage/properties/?q=zzzzzz")
        self.assertContains(response, "No properties match")

    def test_pagination(self):
        for _ in range(24):
            self.make_listing(status="published")
        first = self.client.get("/manage/properties/")
        self.assertEqual(len(first.context["page"].object_list), 25)
        self.assertEqual(len(self.client.get("/manage/properties/?page=2").context["page"].object_list), 2)

    def test_sample_chip_is_shown(self):
        self.make_listing(status="published", is_demo=True)
        self.assertContains(self.client.get("/manage/properties/"), "Sample")


class EditTests(ModerationBase):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing(status="published", price_usd=500, bedrooms=3)

    def payload(self, **over):
        data = {
            "lister_name": self.listing.lister_name, "lister_phone": self.listing.lister_phone, "lister_role": "owner",
            "lister_email": self.listing.lister_email, "property_type": "house", "rental_scope": "whole",
            "suburb": self.borrowdale.pk, "address_private": self.listing.address_private, "price_usd": "500",
            "deposit_usd": "", "bedrooms": "3", "bathrooms": "2", "available_from": "", "tenant_preference": "any",
            "house_rules": "", "description": self.listing.description,
        }
        data.update(over)
        return data

    def test_edit_saves_regenerates_title_and_logs_labels_only(self):
        response = self.client.post(f"/manage/properties/{self.listing.pk}/edit/", self.payload(price_usd="600", bedrooms="2"))
        self.assertRedirects(response, f"/manage/properties/{self.listing.pk}/", fetch_redirect_response=False)
        self.listing.refresh_from_db()
        self.assertEqual(str(self.listing.price_usd), "600.00")
        self.assertEqual(self.listing.title, "2 bedroom house in Borrowdale")
        self.assertEqual(self.listing.status, "published")
        note = AuditLog.objects.filter(object_id=self.listing.pk, action="edited").first().note
        self.assertIn("Monthly rent (US$)", note)
        self.assertNotIn("600", note)

    def test_no_change_writes_no_audit_row(self):
        self.client.post(f"/manage/properties/{self.listing.pk}/edit/", self.payload())
        self.assertFalse(AuditLog.objects.filter(object_id=self.listing.pk, action="edited").exists())

    def test_admin_may_include_contact_details_in_the_description(self):
        response = self.client.post(f"/manage/properties/{self.listing.pk}/edit/", self.payload(description="Call 077 123 4567 for a viewing. Close to the shops."))
        self.assertEqual(response.status_code, 302)

    def test_invalid_values_show_errors_and_save_nothing(self):
        response = self.client.post(f"/manage/properties/{self.listing.pk}/edit/", self.payload(price_usd="2"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("price_usd", response.context["form"].errors)
        self.listing.refresh_from_db()
        self.assertEqual(str(self.listing.price_usd), "500.00")

    def test_edit_form_loads_with_current_values(self):
        response = self.client.get(f"/manage/properties/{self.listing.pk}/edit/")
        self.assertContains(response, self.listing.description)
        self.assertNotContains(response, "I agree to the Terms")


class SettingsTests(ModerationBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.boss)

    def payload(self, **over):
        data = {"admin_email": "owner@example.com", "admin_whatsapp": "077 123 4567", "reconfirm_flag_days": "30",
                "auto_pause_days": "60", "auto_pause_enabled": "on"}
        data.update(over)
        return data

    def test_save_normalises_the_whatsapp_number(self):
        response = self.client.post("/manage/settings/", self.payload())
        self.assertRedirects(response, "/manage/settings/", fetch_redirect_response=False)
        row = SiteSettings.load()
        self.assertEqual(row.admin_whatsapp, "263771234567")
        self.assertEqual(row.admin_email, "owner@example.com")
        self.assertContains(self.client.get("/"), "https://wa.me/263771234567")

    def test_other_country_numbers_are_kept_as_digits(self):
        self.client.post("/manage/settings/", self.payload(admin_whatsapp="+27 82 123 4567"))
        self.assertEqual(SiteSettings.load().admin_whatsapp, "27821234567")

    def test_validation(self):
        self.assertEqual(self.client.post("/manage/settings/", self.payload(admin_whatsapp="12")).status_code, 200)
        self.assertEqual(self.client.post("/manage/settings/", self.payload(admin_email="nope")).status_code, 200)
        response = self.client.post("/manage/settings/", self.payload(reconfirm_flag_days="60", auto_pause_days="30"))
        self.assertIn("auto_pause_days", response.context["form"].errors)
        self.assertEqual(SiteSettings.load().reconfirm_flag_days, 30)

    def test_auto_pause_can_be_switched_off(self):
        data = self.payload()
        del data["auto_pause_enabled"]
        self.client.post("/manage/settings/", data)
        self.assertFalse(SiteSettings.load().auto_pause_enabled)


class ActivityTests(ModerationBase):
    def test_activity_lists_changes_with_links(self):
        listing = self.make_listing(status="pending")
        self.act(listing, "approve")
        response = self.client.get("/manage/activity/")
        self.assertContains(response, "Approved")
        self.assertContains(response, f"/manage/properties/{listing.pk}/")
        self.assertContains(response, listing.reference)

    def test_empty_state(self):
        self.assertContains(self.client.get("/manage/activity/"), "No activity yet")

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.utils import timezone
from unittest import mock

from apps.core.models import AuditLog, SiteSettings
from apps.enquiries.models import Enquiry
from apps.listings.models import Listing
from apps.listings.testing import PRIVATE, ZimStayTestCase

User = get_user_model()

CONSENT_TEXT = "I agree that ZimKhaya may share my name and phone number with the lister to arrange this introduction"


class EnquiryBase(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing(status="published", price_usd=450)
        self.url = f"/listings/{self.listing.url_key}/enquire/"

    def payload(self, **over):
        data = {
            "seeker_name": "Chipo Ncube",
            "seeker_phone": "078 222 3333",
            "message": "I would like to view on Saturday.",
            "consent": "on",
            "website_url": "",
        }
        data.update(over)
        return {k: v for k, v in data.items() if v is not None}

    def send(self, listing=None, **over):
        extra = {}
        if "REMOTE_ADDR" in over:
            extra["REMOTE_ADDR"] = over.pop("REMOTE_ADDR")
        listing = listing or self.listing
        return self.client.post(f"/listings/{listing.url_key}/enquire/", self.payload(**over), **extra)

    def send_ok(self, **over):
        response = self.send(**over)
        self.assertEqual(response.status_code, 302, self._why(response, "form"))
        return response

    def latest(self):
        return Enquiry.objects.order_by("-id").first()


class SeekerFlowTests(EnquiryBase):
    def test_form_page_shows_summary_and_exact_consent_wording(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.listing.title)
        self.assertContains(response, "US$450")
        self.assertContains(response, CONSENT_TEXT)
        self.assertContains(response, "Send request")

    def test_valid_enquiry_is_saved_with_reference_and_consent(self):
        response = self.send_ok()
        enquiry = self.latest()
        self.assertEqual(enquiry.reference, f"EQ-{enquiry.pk + 2000}")
        self.assertEqual(enquiry.seeker_phone, "+263782223333")
        self.assertEqual(enquiry.seeker_name, "Chipo Ncube")
        self.assertEqual(enquiry.status, "new")
        self.assertEqual(enquiry.listing, self.listing)
        self.assertLess(abs((timezone.now() - enquiry.consent_share_at).total_seconds()), 30)
        self.assertIsNone(enquiry.first_actioned_at)
        self.assertEqual(response["Location"], f"/introductions/thanks/{enquiry.reference}/")
        self.assertTrue(AuditLog.objects.filter(object_type="enquiry", object_id=enquiry.pk, action="submitted").exists())

    def test_confirmation_shows_reference_and_prefilled_whatsapp(self):
        row = SiteSettings.load()
        row.admin_whatsapp = "263771234567"
        row.save()
        self.send_ok()
        enquiry = self.latest()
        response = self.client.get(f"/introductions/thanks/{enquiry.reference}/")
        self.assertContains(response, enquiry.reference)
        self.assertContains(response, "What happens next")
        body = response.content.decode()
        self.assertIn("https://wa.me/263771234567?text=Hi%20ZimKhaya%2C%20I%20just%20sent%20an%20introduction%20request%20for%20listing%20" + self.listing.reference, body)
        self.assertIn("US%24450%2Fmonth", body)
        self.assertIn(enquiry.reference, body)

    def test_confirmation_has_no_whatsapp_button_without_an_admin_number(self):
        self.send_ok()
        enquiry = self.latest()
        self.assertNotContains(self.client.get(f"/introductions/thanks/{enquiry.reference}/"), "wa.me")

    def test_confirmation_without_the_session_shows_nothing_about_the_request(self):
        self.send_ok()
        enquiry = self.latest()
        self.client.cookies.clear()
        response = self.client.get(f"/introductions/thanks/{enquiry.reference}/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.listing.title)
        self.assertNotContains(response, enquiry.reference)

    def test_wrong_slug_redirects_to_the_canonical_form(self):
        response = self.client.get(f"/listings/{self.listing.reference}-wrong/enquire/")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], self.url)

    def test_listing_page_links_to_the_form(self):
        self.assertContains(self.client.get(self.listing.get_absolute_url()), f'href="{self.url}"')

    def test_enquiry_without_a_message_is_fine(self):
        self.send_ok(message="")
        self.assertEqual(self.latest().message, "")


class ValidationTests(EnquiryBase):
    def assertRejected(self, response, field=None, text=None):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Enquiry.objects.count(), 0)
        if field:
            self.assertIn(field, response.context["form"].errors)
        if text:
            self.assertContains(response, text)

    def test_bad_phone_shows_the_format_hint_and_keeps_answers(self):
        response = self.send(seeker_phone="12345")
        self.assertRejected(response, "seeker_phone", "Enter a Zimbabwe mobile number, for example 077 123 4567.")
        self.assertContains(response, 'value="Chipo Ncube"')
        self.assertContains(response, "I would like to view on Saturday.")
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'id="id_seeker_phone-error"')

    def test_landline_and_foreign_numbers_are_refused(self):
        for phone in ["0242 123 456", "+27 82 123 4567", "0791234567"]:
            self.assertRejected(self.send(seeker_phone=phone), "seeker_phone")

    def test_name_rules(self):
        self.assertRejected(self.send(seeker_name=""), "seeker_name")
        self.assertRejected(self.send(seeker_name="A"), "seeker_name")
        self.assertRejected(self.send(seeker_name="N" * 81), "seeker_name")

    def test_message_limit_is_500(self):
        self.assertRejected(self.send(message="x" * 501), "message", "under 500 characters")
        self.send_ok(message="x" * 500)

    def test_consent_is_required(self):
        self.assertRejected(self.send(consent=None), "consent", "Please tick the box")

    def test_phone_formats_are_normalised(self):
        for index, phone in enumerate(["0782223333", "+263 78 222 3333", "078-222-3333"]):
            self.send_ok(seeker_phone=phone, REMOTE_ADDR=f"10.2.0.{index + 1}")
            self.assertEqual(self.latest().seeker_phone, "+263782223333")
            Enquiry.objects.all().delete()
            from django.core.cache import cache
            cache.clear()


class UnavailableListingTests(EnquiryBase):
    def test_unpublished_listings_are_refused_with_a_friendly_page(self):
        for status in ["pending", "changes_requested", "paused", "rented", "rejected", "archived"]:
            hidden = self.make_listing(status=status)
            url = f"/listings/{hidden.url_key}/enquire/"
            for method in (self.client.get, lambda u: self.client.post(u, self.payload())):
                response = method(url)
                self.assertEqual(response.status_code, 404, status)
                self.assertContains(response, "no longer available", status_code=404)
        self.assertEqual(Enquiry.objects.count(), 0)

    def test_page_offers_similar_listings(self):
        taken = self.make_listing(status="rented")
        response = self.client.get(f"/listings/{taken.url_key}/enquire/")
        self.assertContains(response, self.listing.get_absolute_url(), status_code=404)

    def test_unknown_reference_looks_the_same(self):
        response = self.client.get("/listings/ZS-99999/enquire/")
        self.assertContains(response, "no longer available", status_code=404)

    def test_listing_that_goes_offline_between_form_and_send(self):
        self.client.get(self.url)
        self.listing.transition("rented")
        response = self.client.post(self.url, self.payload())
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Enquiry.objects.count(), 0)


class AbuseTests(EnquiryBase):
    def test_honeypot_looks_successful_but_saves_nothing(self):
        response = self.send(website_url="http://spam.example")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Enquiry.objects.count(), 0)
        self.assertEqual(self.client.get(response["Location"]).status_code, 200)

    def test_hourly_limit_per_ip(self):
        for n in range(5):
            listing = self.make_listing()
            self.send_ok(listing=listing, seeker_phone=f"078 100 000{n}")
        response = self.send(seeker_phone="078 100 0009")
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Please try again later", status_code=429)
        self.assertEqual(Enquiry.objects.count(), 5)

    def test_daily_limit_per_phone_across_listings(self):
        for n in range(3):
            self.send_ok(listing=self.make_listing(), REMOTE_ADDR=f"10.3.0.{n + 1}")
        response = self.send(listing=self.make_listing(), REMOTE_ADDR="10.3.0.99")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(Enquiry.objects.count(), 3)

    def test_one_enquiry_per_listing_per_phone_per_day(self):
        self.send_ok()
        response = self.send(REMOTE_ADDR="10.4.0.1")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already asked about this place today")
        self.assertEqual(Enquiry.objects.count(), 1)
        self.send_ok(listing=self.make_listing(), REMOTE_ADDR="10.4.0.2")
        self.assertEqual(Enquiry.objects.count(), 2)

    def test_invalid_attempts_do_not_use_up_the_limits(self):
        for _ in range(6):
            self.send(seeker_phone="bad")
        self.send_ok()

    def test_attempt_ceiling(self):
        for _ in range(20):
            self.send(seeker_phone="bad")
        self.assertEqual(self.send(seeker_phone="bad").status_code, 429)


class NotificationTests(EnquiryBase):
    def setUp(self):
        super().setUp()
        row = SiteSettings.load()
        row.admin_email = "admin@example.com"
        row.save()

    def test_admin_is_emailed_with_the_enquiry_link(self):
        self.send_ok()
        enquiry = self.latest()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, f"New introduction request {enquiry.reference}: {self.listing.title}")
        self.assertEqual(message.to, ["admin@example.com"])
        self.assertIn("Chipo Ncube", message.body)
        self.assertIn("+263782223333", message.body)
        self.assertIn(f"/manage/enquiries/{enquiry.pk}/", message.body)

    def test_email_failure_never_blocks_the_seeker(self):
        with mock.patch("apps.enquiries.notifications.send_mail", side_effect=OSError("smtp down")):
            self.send_ok()
        self.assertEqual(Enquiry.objects.count(), 1)

    def test_no_email_when_no_admin_address(self):
        row = SiteSettings.load()
        row.admin_email = ""
        row.save()
        self.send_ok()
        self.assertEqual(len(mail.outbox), 0)


class PrivacyTests(EnquiryBase):
    def test_seeker_details_never_appear_on_public_pages(self):
        self.send_ok(seeker_name="Zanele Seekerperson", seeker_phone="078 555 6666", message="Secret seeker message")
        enquiry = self.latest()
        secrets_ = ["Zanele Seekerperson", "+263785556666", "078 555 6666", "0785556666", "Secret seeker message"]
        pages = ["/", "/search/", self.listing.get_absolute_url(), "/favourites/", f"/favourites/cards/?refs={self.listing.reference}", "/sitemap.xml"]
        for url in pages:
            body = self.client.get(url).content.decode()
            for secret in secrets_:
                self.assertNotIn(secret, body, f"{secret!r} on {url}")
        thanks = self.client.get(f"/introductions/thanks/{enquiry.reference}/").content.decode()
        for secret in ["+263785556666", "078 555 6666", "Secret seeker message"] + list(PRIVATE.values()):
            self.assertNotIn(secret, thanks)

    def test_form_page_never_shows_lister_details(self):
        body = self.client.get(self.url).content.decode()
        body = body.replace('placeholder="077 123 4567"', "")  # the empty form's example number is not lister data
        for secret in PRIVATE.values():
            self.assertNotIn(secret, body)

    def test_no_inline_styles_or_scripts(self):
        body = self.client.get(self.url).content.decode()
        self.assertNotIn(' style="', body)
        self.assertNotIn("<script>", body)


class ModelTests(EnquiryBase):
    def make(self, **kw):
        data = dict(listing=self.listing, seeker_name="Test", seeker_phone="+263782223333", consent_share_at=timezone.now())
        data.update(kw)
        return Enquiry.objects.create(**data)

    def test_any_status_can_move_to_any_other_and_each_is_logged(self):
        enquiry = self.make()
        for target in ["contacted", "introduced", "viewing", "closed", "unreachable", "new", "closed"]:
            self.assertTrue(enquiry.set_status(target))
        rows = AuditLog.objects.filter(object_type="enquiry", object_id=enquiry.pk, action="enquiry_status")
        self.assertEqual(rows.count(), 7)

    def test_same_status_is_a_no_op(self):
        enquiry = self.make()
        self.assertFalse(enquiry.set_status("new"))
        self.assertEqual(AuditLog.objects.filter(object_type="enquiry").count(), 0)

    def test_unknown_status_is_refused(self):
        with self.assertRaises(ValueError):
            self.make().set_status("sideways")

    def test_first_action_time_is_set_once(self):
        enquiry = self.make()
        enquiry.set_status("contacted")
        first = enquiry.first_actioned_at
        self.assertIsNotNone(first)
        enquiry.set_status("new")
        enquiry.set_status("introduced")
        enquiry.refresh_from_db()
        self.assertEqual(enquiry.first_actioned_at, first)

    def test_closed_time_follows_the_status(self):
        enquiry = self.make()
        enquiry.set_status("closed")
        self.assertIsNotNone(enquiry.closed_at)
        enquiry.set_status("contacted")
        self.assertIsNone(enquiry.closed_at)


class AdminTests(EnquiryBase):
    def setUp(self):
        super().setUp()
        self.staff = User.objects.create_user("staffer", password="correct-horse-battery", is_staff=True)
        self.send_ok()
        self.enquiry = self.latest()
        self.client.cookies.clear()
        self.client.force_login(self.staff)

    def make(self, status="new", name="Other Seeker", phone="+263771112222", listing=None):
        return Enquiry.objects.create(listing=listing or self.listing, seeker_name=name, seeker_phone=phone,
                                      consent_share_at=timezone.now(), status=status)

    def refs(self, query=""):
        response = self.client.get("/manage/enquiries/" + query)
        self.assertEqual(response.status_code, 200)
        return [e.reference for e in response.context["page"].object_list]

    def test_permissions_anonymous_users_are_redirected(self):
        self.client.logout()
        for url in ["/manage/enquiries/", f"/manage/enquiries/{self.enquiry.pk}/"]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response["Location"].startswith("/manage/login/"))
        response = self.client.post(f"/manage/enquiries/{self.enquiry.pk}/act/", {"action": "status", "status": "closed"})
        self.assertEqual(response.status_code, 302)
        self.enquiry.refresh_from_db()
        self.assertEqual(self.enquiry.status, "new")

    def test_non_staff_users_are_redirected(self):
        self.client.force_login(User.objects.create_user("plain", password="correct-horse-battery"))
        self.assertEqual(self.client.get("/manage/enquiries/").status_code, 302)

    def test_inbox_lists_new_first_then_newest(self):
        old_new = self.make(status="new", name="Old new")
        Enquiry.objects.filter(pk=old_new.pk).update(created_at=timezone.now() - timedelta(days=2))
        handled = self.make(status="contacted", name="Handled")
        refs = self.refs()
        self.assertEqual(refs[:2], [self.enquiry.reference, old_new.reference])
        self.assertEqual(refs[-1], handled.reference)

    def test_inbox_filters_and_search(self):
        other = self.make(status="contacted", name="Tatenda Moyo", phone="+263771112222")
        self.assertEqual(self.refs("?status=contacted"), [other.reference])
        self.assertEqual(self.refs("?status=new"), [self.enquiry.reference])
        self.assertEqual(self.refs("?status=nonsense"), self.refs())
        self.assertEqual(self.refs("?q=tatenda"), [other.reference])
        self.assertEqual(self.refs(f"?q={other.reference}"), [other.reference])
        self.assertEqual(self.refs("?q=0771112222"), [other.reference])
        self.assertEqual(self.refs("?q=%2B263782223333"), [self.enquiry.reference])
        self.assertEqual(self.refs(f"?q={self.listing.reference}"), self.refs())

    def test_inbox_empty_states(self):
        Enquiry.objects.all().delete()
        self.assertContains(self.client.get("/manage/enquiries/"), "No requests yet")
        self.assertContains(self.client.get("/manage/enquiries/?q=zzz"), "No requests match")

    def test_sidebar_badge_and_dashboard_count(self):
        self.make(status="new")
        self.make(status="closed")
        response = self.client.get("/manage/")
        self.assertContains(response, '<span class="badge">2</span>')
        self.assertEqual(response.context["enquiries_today"], 3)
        self.assertEqual(response.context["enquiries_new"], 2)

    def test_dashboard_counts_only_todays_enquiries(self):
        old = self.make()
        Enquiry.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=3))
        self.assertEqual(self.client.get("/manage/").context["enquiries_today"], 1)

    def test_detail_shows_private_details_and_the_two_whatsapp_messages(self):
        body = self.client.get(f"/manage/enquiries/{self.enquiry.pk}/").content.decode()
        self.assertIn("078 222 3333", body)
        self.assertIn("tel:+263782223333", body)
        self.assertIn("I would like to view on Saturday.", body)
        self.assertIn(PRIVATE["phone_national"], body)
        self.assertIn(f"https://wa.me/263771234567?text=Hi%20{PRIVATE['name'].replace(' ', '%20')}%2C%20this%20is%20ZimKhaya.%20Someone%20is%20interested%20in%20your%20listing%20{self.listing.reference}", body)
        self.assertIn("https://wa.me/263782223333?text=Hi%20Chipo%20Ncube%2C%20this%20is%20ZimKhaya%20about%20your%20request%20" + self.enquiry.reference, body)
        self.assertIn("The%20property%20is%20available.%20May%20I%20arrange%20a%20viewing%20for%20you%3F", body)

    def test_detail_warns_when_the_listing_is_no_longer_live(self):
        self.listing.transition("rented")
        self.assertContains(self.client.get(f"/manage/enquiries/{self.enquiry.pk}/"), "not live any more")

    def test_status_change_is_logged_and_records_first_action(self):
        response = self.client.post(f"/manage/enquiries/{self.enquiry.pk}/act/", {"action": "status", "status": "contacted", "note": "Called the lister"})
        self.assertRedirects(response, f"/manage/enquiries/{self.enquiry.pk}/", fetch_redirect_response=False)
        self.enquiry.refresh_from_db()
        self.assertEqual(self.enquiry.status, "contacted")
        self.assertIsNotNone(self.enquiry.first_actioned_at)
        row = AuditLog.objects.get(object_type="enquiry", object_id=self.enquiry.pk, action="enquiry_status")
        self.assertEqual((row.from_value, row.to_value, row.note, row.actor_label), ("new", "contacted", "Called the lister", "admin: staffer"))
        self.assertContains(self.client.get(f"/manage/enquiries/{self.enquiry.pk}/"), "Called the lister")
        self.assertContains(self.client.get(f"/manage/enquiries/{self.enquiry.pk}/"), "first action after")

    def test_every_status_can_be_set(self):
        for value in ["introduced", "viewing", "closed", "unreachable", "new", "contacted"]:
            self.client.post(f"/manage/enquiries/{self.enquiry.pk}/act/", {"action": "status", "status": value})
            self.enquiry.refresh_from_db()
            self.assertEqual(self.enquiry.status, value)

    def test_invalid_status_is_refused(self):
        self.client.post(f"/manage/enquiries/{self.enquiry.pk}/act/", {"action": "status", "status": "sideways"})
        self.enquiry.refresh_from_db()
        self.assertEqual(self.enquiry.status, "new")

    def test_notes_are_saved_and_logged_only_when_changed(self):
        url = f"/manage/enquiries/{self.enquiry.pk}/act/"
        self.client.post(url, {"action": "notes", "admin_notes": "Lister says available from Monday."})
        self.enquiry.refresh_from_db()
        self.assertEqual(self.enquiry.admin_notes, "Lister says available from Monday.")
        self.assertEqual(AuditLog.objects.filter(object_type="enquiry", action="note").count(), 1)
        self.client.post(url, {"action": "notes", "admin_notes": "Lister says available from Monday."})
        self.assertEqual(AuditLog.objects.filter(object_type="enquiry", action="note").count(), 1)

    def test_get_is_not_allowed_on_the_action_url(self):
        self.assertEqual(self.client.get(f"/manage/enquiries/{self.enquiry.pk}/act/").status_code, 405)

    def test_listing_page_in_admin_lists_its_requests(self):
        body = self.client.get(f"/manage/properties/{self.listing.pk}/").content.decode()
        self.assertIn("Introduction requests (1)", body)
        self.assertIn(self.enquiry.reference, body)

    def test_enquiry_logs_do_not_appear_as_listing_history(self):
        body = self.client.get(f"/manage/properties/{self.listing.pk}/").content.decode()
        self.assertNotIn("enquiry status", body.lower())


class PurgeTests(EnquiryBase):
    def test_purge_demo_removes_enquiries_on_sample_listings(self):
        demo = self.make_listing(status="published", is_demo=True)
        Enquiry.objects.create(listing=demo, seeker_name="Test", seeker_phone="+263782223333", consent_share_at=timezone.now())
        keep = Enquiry.objects.create(listing=self.listing, seeker_name="Real", seeker_phone="+263782224444", consent_share_at=timezone.now())
        call_command("purge_demo", verbosity=0)
        self.assertFalse(Listing.objects.filter(pk=demo.pk).exists())
        self.assertEqual(list(Enquiry.objects.values_list("pk", flat=True)), [keep.pk])

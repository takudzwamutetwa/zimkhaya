"""The request lifecycle rules (see services.py). Run with: python manage.py test apps.contactrequests"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import Profile
from apps.core.models import SiteSettings
from apps.listings.models import Listing
from apps.listings.testing import ZimStayTestCase, png_bytes

from . import services
from .models import ContactFee, ContactRequest, ContactUnlock

User = get_user_model()


def make_owner(username="owner@example.com", role="owner", status="none"):
    user = User.objects.create_user(username=username, email=username, password="correct-horse-battery")
    Profile.objects.create(user=user, role=role, display_name="Owner One", phone="+263771234567", agent_status=status)
    return user


class LifecycleCase(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.owner = make_owner()
        self.other = make_owner("other@example.com")
        self.staff = User.objects.create_user(username="staff", password="correct-horse-battery", is_staff=True)
        self.listing = Listing.objects.create(
            property_type="house", city=self.city, suburb=self.borrowdale, price_usd=300, bedrooms=2, description="A tidy two bedroom house.",
            lister_name="Owner One", lister_phone="+263771234567", status=Listing.Status.PUBLISHED, published_at=timezone.now(), owner=self.owner,
        )

    def new_request(self, phone="+263772223333"):
        req, _ = services.create_request(self.listing, "Seeker", phone, "Hello")
        return req

    def accepted_with_reference(self, ref="ECO12345678"):
        req = self.new_request()
        services.accept(req.pk, self.owner)
        fee = services.submit_payer_reference(req.pk, ref)
        return req, fee


class OwnerRules(LifecycleCase):
    def test_only_the_listing_owner_can_accept_or_decline(self):
        req = self.new_request()
        with self.assertRaises(PermissionDenied):
            services.accept(req.pk, self.other)
        with self.assertRaises(PermissionDenied):
            services.decline(req.pk, self.other)
        with self.assertRaises(PermissionDenied):
            services.accept(req.pk, self.staff)
        req.refresh_from_db()
        self.assertEqual(req.status, ContactRequest.Status.PENDING)

    def test_accept_records_one_fee_even_when_repeated(self):
        req = self.new_request()
        services.accept(req.pk, self.owner)
        services.accept(req.pk, self.owner)
        self.assertEqual(ContactFee.objects.filter(request=req).count(), 1)
        self.assertEqual(ContactFee.objects.get(request=req).amount_usd, SiteSettings.load().contact_fee_usd)

    def test_declined_request_cannot_be_accepted_or_unlocked(self):
        req = self.new_request()
        services.decline(req.pk, self.owner)
        with self.assertRaises(services.RequestError):
            services.accept(req.pk, self.owner)
        self.assertFalse(ContactFee.objects.filter(request=req).exists())

    def test_expired_request_cannot_be_accepted(self):
        req = self.new_request()
        ContactRequest.objects.filter(pk=req.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        with self.assertRaises(services.RequestError):
            services.accept(req.pk, self.owner)

    def test_listing_not_live_blocks_accept(self):
        req = self.new_request()
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.RENTED)
        with self.assertRaises(services.RequestError):
            services.accept(req.pk, self.owner)

    def test_listing_without_owner_takes_no_requests(self):
        Listing.objects.filter(pk=self.listing.pk).update(owner=None)
        self.listing.refresh_from_db()
        with self.assertRaises(services.RequestError):
            services.create_request(self.listing, "Seeker", "+263772223333")

    def test_one_open_request_per_phone_per_listing(self):
        self.new_request()
        with self.assertRaises(services.RequestError):
            self.new_request()


class UnlockRules(LifecycleCase):
    def test_contact_needs_acceptance_and_confirmed_payment(self):
        req = self.new_request()
        self.assertFalse(ContactUnlock.objects.filter(request=req).exists())
        services.accept(req.pk, self.owner)
        self.assertFalse(ContactUnlock.objects.filter(request=req).exists())  # accepted but not paid
        fee = services.submit_payer_reference(req.pk, "eco 1234 5678")
        self.assertEqual(fee.payer_reference, "ECO12345678")
        self.assertFalse(ContactUnlock.objects.filter(request=req).exists())  # reference alone unlocks nothing
        unlock, created = services.confirm_payment(fee.pk, self.staff)
        self.assertTrue(created)
        self.assertEqual(unlock.owner_phone, "+263771234567")
        self.assertEqual(unlock.seeker_phone, "+263772223333")
        req.refresh_from_db()
        self.assertEqual(req.status, ContactRequest.Status.UNLOCKED)

    def test_confirming_twice_creates_no_second_unlock(self):
        req, fee = self.accepted_with_reference()
        services.confirm_payment(fee.pk, self.staff)
        unlock, created = services.confirm_payment(fee.pk, self.staff)
        self.assertFalse(created)
        self.assertEqual(ContactUnlock.objects.filter(request=req).count(), 1)

    def test_repeated_payment_notifications_are_idempotent(self):
        req, fee = self.accepted_with_reference("ECOREPEAT01")
        for _ in range(3):
            services.apply_payment_notification("ecorepeat01", fee.amount_usd)
        self.assertEqual(ContactUnlock.objects.filter(request=req).count(), 1)
        self.assertEqual(ContactFee.objects.filter(request=req, status=ContactFee.Status.CONFIRMED).count(), 1)

    def test_short_payment_is_refused(self):
        req, fee = self.accepted_with_reference("ECOSHORT001")
        with self.assertRaises(services.RequestError):
            services.apply_payment_notification("ECOSHORT001", fee.amount_usd - 1)
        self.assertFalse(ContactUnlock.objects.filter(request=req).exists())

    def test_confirm_without_reference_is_refused(self):
        req = self.new_request()
        services.accept(req.pk, self.owner)
        fee = ContactFee.objects.get(request=req)
        with self.assertRaises(services.RequestError):
            services.confirm_payment(fee.pk, self.staff)

    def test_cancelled_or_expired_request_cannot_unlock_even_with_a_reference(self):
        req, fee = self.accepted_with_reference("ECOLATE0001")
        ContactRequest.objects.filter(pk=req.pk).update(status=ContactRequest.Status.EXPIRED)
        with self.assertRaises(services.RequestError):
            services.confirm_payment(fee.pk, self.staff)
        self.assertFalse(ContactUnlock.objects.filter(request=req).exists())

    def test_one_reference_cannot_pay_for_two_requests(self):
        self.accepted_with_reference("ECOSHARED01")
        second_owner_listing = Listing.objects.create(
            property_type="flat", city=self.city, suburb=self.borrowdale, price_usd=200, bedrooms=1, description="A tidy one bedroom flat.",
            lister_name="Owner One", lister_phone="+263771234567", status=Listing.Status.PUBLISHED, published_at=timezone.now(), owner=self.owner,
        )
        req2, _ = services.create_request(second_owner_listing, "Seeker", "+263772223333")
        services.accept(req2.pk, self.owner)
        with self.assertRaises(services.RequestError):
            services.submit_payer_reference(req2.pk, "ECOSHARED01")

    def test_rejected_reference_can_be_resent(self):
        req, fee = self.accepted_with_reference("ECOWRONG001")
        services.reject_payment(fee.pk, self.staff)
        services.submit_payer_reference(req.pk, "ECORIGHT001")
        unlock, created = services.confirm_payment(fee.pk, self.staff)
        self.assertTrue(created)

    def test_database_blocks_a_second_unlock_row(self):
        req, fee = self.accepted_with_reference("ECODBROW001")
        services.confirm_payment(fee.pk, self.staff)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ContactUnlock.objects.create(request=req, owner_name="x", owner_phone="x", seeker_name="x", seeker_phone="x")


class ExpiryAndCancel(LifecycleCase):
    def test_daily_job_lapses_unanswered_and_unpaid(self):
        pending = self.new_request()
        ContactRequest.objects.filter(pk=pending.pk).update(expires_at=timezone.now() - timedelta(hours=1))
        unpaid = services.create_request(self.listing, "Other", "+263773334444")[0]
        services.accept(unpaid.pk, self.owner)
        ContactRequest.objects.filter(pk=unpaid.pk).update(decided_at=timezone.now() - timedelta(days=10))
        counts = services.expire_due()
        self.assertEqual(counts, {"pending": 1, "unpaid": 1})
        pending.refresh_from_db(); unpaid.refresh_from_db()
        self.assertEqual(pending.status, ContactRequest.Status.EXPIRED)
        self.assertEqual(unpaid.status, ContactRequest.Status.EXPIRED)
        self.assertEqual(unpaid.fee.status, ContactFee.Status.VOID)

    def test_seeker_cancel_voids_the_fee(self):
        req = self.new_request()
        services.accept(req.pk, self.owner)
        services.cancel(req.pk)
        req.refresh_from_db()
        self.assertEqual(req.status, ContactRequest.Status.CANCELLED)
        self.assertEqual(req.fee.status, ContactFee.Status.VOID)


class Pages(LifecycleCase):
    def test_private_numbers_stay_hidden_until_unlock(self):
        req = self.new_request()
        token_url = None
        req2, token = services.create_request(self.listing, "Second", "+263774445555")
        page = self.client.get(f"/request/{token}/")
        self.assertNotContains(page, "077 123 4567")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(self.client.get("/request/not-a-real-token/").status_code, 404)

    def test_owner_inbox_requires_sign_in_and_hides_phone_until_unlock(self):
        req = self.new_request()
        self.assertEqual(self.client.get("/account/requests/").status_code, 302)
        self.client.login(username="owner@example.com", password="correct-horse-battery")
        page = self.client.get("/account/requests/")
        self.assertContains(page, "Seeker")
        self.assertNotContains(page, "077 222 3333")

    def test_other_owner_cannot_decide_my_request(self):
        req = self.new_request()
        self.client.login(username="other@example.com", password="correct-horse-battery")
        response = self.client.post(f"/account/requests/{req.pk}/decide/", {"action": "accept"})
        self.assertEqual(response.status_code, 404)
        req.refresh_from_db()
        self.assertEqual(req.status, ContactRequest.Status.PENDING)

    def test_staff_confirm_page_needs_staff_and_tick(self):
        req, fee = self.accepted_with_reference("ECOPAGE0001")
        self.assertEqual(self.client.post(f"/manage/payments/{fee.pk}/act/", {"action": "confirm", "seen": "1"}).status_code, 302)
        fee.refresh_from_db()
        self.assertEqual(fee.status, ContactFee.Status.DUE)
        self.client.force_login(self.staff)
        self.client.post(f"/manage/payments/{fee.pk}/act/", {"action": "confirm"})
        fee.refresh_from_db()
        self.assertEqual(fee.status, ContactFee.Status.DUE)  # no tick, no unlock
        self.client.post(f"/manage/payments/{fee.pk}/act/", {"action": "confirm", "seen": "1"})
        fee.refresh_from_db()
        self.assertEqual(fee.status, ContactFee.Status.CONFIRMED)


class AgentRules(ZimStayTestCase):
    def test_unapproved_agent_cannot_publish_until_approved(self):
        agent = make_owner("agent@example.com", role="agent", status="pending")
        listing = Listing.objects.create(
            property_type="house", city=self.city, suburb=self.borrowdale, price_usd=300, bedrooms=2, description="A tidy two bedroom house.",
            lister_name="Agent", lister_phone="+263771234567", owner=agent,
        )
        from apps.listings.models import InvalidTransition
        from io import BytesIO

        from apps.listings.images import attach_image, process_image

        attach_image(listing, process_image(BytesIO(png_bytes()), "test photo"), 0)
        with self.assertRaises(InvalidTransition):
            listing.transition("published")
        agent.profile.agent_status = "approved"
        agent.profile.save()
        listing = Listing.objects.get(pk=listing.pk)
        listing.transition("published")
        self.assertEqual(listing.status, Listing.Status.PUBLISHED)

    def test_signup_creates_pending_agent_and_signs_in(self):
        response = self.client.post(
            "/account/join/",
            {"role": "agent", "display_name": "Tendai Moyo", "agency_name": "Moyo Properties", "email": "Tendai@Example.com",
             "phone": "0772 223 333", "password": "a-long-passphrase-9", "terms": "on"},
        )
        self.assertEqual(response.status_code, 302)
        profile = Profile.objects.get(user__email="tendai@example.com")
        self.assertEqual(profile.agent_status, Profile.AgentStatus.PENDING)
        self.assertEqual(profile.phone, "+263772223333")
        self.assertEqual(self.client.get("/account/").status_code, 200)

    def test_staff_account_is_not_an_account_session(self):
        User.objects.create_user(username="boss", password="correct-horse-battery", is_staff=True)
        self.client.login(username="boss", password="correct-horse-battery")
        self.assertEqual(self.client.get("/account/").status_code, 302)

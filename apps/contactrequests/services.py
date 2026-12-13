"""The request lifecycle. Every rule lives here so views, staff screens and any future payment callback share it.

1. Only the owner of the listing can accept or decline its requests.
2. A declined, expired or cancelled request can never unlock contact.
3. Contact unlocks only after acceptance AND a payment confirmed by staff.
4. Repeating a confirmation (a double click, a repeated payment notification) changes nothing: no second unlock,
   no second charge. The database backs this with unique constraints; the code backs it with row locks and state checks.
"""
import re
import secrets
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.models import AuditLog, SiteSettings
from apps.listings.models import Listing

from .models import ContactFee, ContactRequest, ContactUnlock

MAX_OPEN_PER_PHONE = 3


class RequestError(Exception):
    """A rule was not met. The message is safe to show to the person."""


def hash_token(token):
    return Listing.hash_token(token)


def normalise_reference(raw):
    return re.sub(r"[^A-Z0-9]", "", (raw or "").upper())


def accepts_requests(listing):
    """Only a live listing with an owner or agent account takes requests. Others use the admin-introduction form."""
    return listing.status == Listing.Status.PUBLISHED and listing.owner_id is not None


def create_request(listing, name, phone, message=""):
    """Returns (request, private_token). The token is shown once; only its hash is stored."""
    if not accepts_requests(listing):
        raise RequestError("This place is not taking requests right now.")
    now = timezone.now()
    open_for_phone = ContactRequest.objects.filter(
        seeker_phone=phone, status__in=(ContactRequest.Status.PENDING, ContactRequest.Status.ACCEPTED)
    )
    if open_for_phone.filter(listing=listing).exists():
        raise RequestError("You already have a request open for this place. Check its status page.")
    if open_for_phone.count() >= MAX_OPEN_PER_PHONE:
        raise RequestError("You have several requests waiting. Please wait for answers before sending more.")
    token = secrets.token_urlsafe(32)
    days = SiteSettings.load().request_expiry_days
    with transaction.atomic():
        req = ContactRequest.objects.create(
            listing=listing,
            seeker_name=name,
            seeker_phone=phone,
            message=message,
            consent_at=now,
            token_hash=hash_token(token),
            expires_at=now + timedelta(days=days),
        )
        AuditLog.record("request", req.pk, "submitted", actor_label="seeker", to_value="pending")
    return req, token


def _lock(request_id):
    return ContactRequest.objects.select_for_update().select_related("listing", "listing__owner").get(pk=request_id)


def _require_owner(req, user):
    if not (user is not None and user.is_authenticated and req.listing.owner_id == user.pk):
        raise PermissionDenied


def _expire_if_due(req, now):
    if req.status == ContactRequest.Status.PENDING and req.expires_at <= now:
        req.status = ContactRequest.Status.EXPIRED
        req.save(update_fields=["status"])
        AuditLog.record("request", req.pk, "expired", from_value="pending", to_value="expired")
        return True
    return False


@transaction.atomic
def accept(request_id, user):
    """The owner confirms the place is still available and agrees to share contact. Records the fee.
    Accepting twice is harmless: it returns the same request and does not create a second fee."""
    req = _lock(request_id)
    _require_owner(req, user)
    if req.status == ContactRequest.Status.ACCEPTED:
        return req
    now = timezone.now()
    if _expire_if_due(req, now):
        raise RequestError("This request has expired.")
    if req.status != ContactRequest.Status.PENDING:
        raise RequestError(f"This request is {req.get_status_display().lower()} and cannot be accepted.")
    if req.listing.status != Listing.Status.PUBLISHED:
        raise RequestError("This listing is not live. Mark it available again before accepting requests.")
    req.status = ContactRequest.Status.ACCEPTED
    req.decided_by = user
    req.decided_at = now
    req.save(update_fields=["status", "decided_by", "decided_at"])
    ContactFee.objects.get_or_create(request=req, defaults={"amount_usd": SiteSettings.load().contact_fee_usd})
    AuditLog.record("request", req.pk, "accepted", actor=user, actor_label=f"owner: {user.get_username()}"[:60], from_value="pending", to_value="accepted")
    return req


@transaction.atomic
def decline(request_id, user):
    req = _lock(request_id)
    _require_owner(req, user)
    if req.status == ContactRequest.Status.DECLINED:
        return req
    if req.status != ContactRequest.Status.PENDING:
        raise RequestError(f"This request is {req.get_status_display().lower()} and cannot be declined.")
    req.status = ContactRequest.Status.DECLINED
    req.decided_by = user
    req.decided_at = timezone.now()
    req.save(update_fields=["status", "decided_by", "decided_at"])
    AuditLog.record("request", req.pk, "declined", actor=user, actor_label=f"owner: {user.get_username()}"[:60], from_value="pending", to_value="declined")
    return req


@transaction.atomic
def cancel(request_id):
    """The seeker withdraws. Allowed before contact is unlocked; a fee already due is voided."""
    req = _lock(request_id)
    if req.status == ContactRequest.Status.CANCELLED:
        return req
    if not req.is_open:
        raise RequestError(f"This request is {req.get_status_display().lower()} and cannot be cancelled.")
    req.status = ContactRequest.Status.CANCELLED
    req.save(update_fields=["status"])
    ContactFee.objects.filter(request=req, status__in=(ContactFee.Status.DUE, ContactFee.Status.REJECTED)).update(status=ContactFee.Status.VOID)
    AuditLog.record("request", req.pk, "cancelled", actor_label="seeker", to_value="cancelled")
    return req


@transaction.atomic
def submit_payer_reference(request_id, raw_reference):
    """The seeker says how they paid: the EcoCash transaction reference. Staff check it against the merchant statement."""
    req = _lock(request_id)
    if req.status != ContactRequest.Status.ACCEPTED:
        raise RequestError("Payment is only needed once the owner has accepted.")
    fee = ContactFee.objects.select_for_update().get(request=req)
    if fee.status == ContactFee.Status.CONFIRMED:
        return fee
    reference = normalise_reference(raw_reference)
    if not (6 <= len(reference) <= 30):
        raise RequestError("Enter the EcoCash transaction reference from your confirmation message (6 to 30 letters and numbers).")
    try:
        with transaction.atomic():
            fee.payer_reference = reference
            fee.status = ContactFee.Status.DUE
            fee.reference_submitted_at = timezone.now()
            fee.save(update_fields=["payer_reference", "status", "reference_submitted_at"])
    except IntegrityError:
        raise RequestError("That reference has already been used. Check the number or contact us.") from None
    AuditLog.record("request", req.pk, "payment_reference", actor_label="seeker", note="EcoCash reference submitted")
    return fee


@transaction.atomic
def confirm_payment(fee_id, staff_user, note=""):
    """Staff have seen the money in the merchant statement. Returns (unlock, created).

    Idempotent: a repeat call, or a repeated payment notification, finds the fee already confirmed and returns the
    existing unlock with created=False. Nothing is charged or unlocked twice."""
    fee = ContactFee.objects.select_for_update().get(pk=fee_id)
    req = _lock(fee.request_id)
    if fee.status == ContactFee.Status.CONFIRMED:
        return ContactUnlock.objects.get(request=req), False
    if not req.can_unlock:
        raise RequestError(f"A {req.get_status_display().lower()} request cannot unlock contact.")
    if not fee.payer_reference:
        raise RequestError("No payment reference has been submitted for this request yet.")
    now = timezone.now()
    fee.status = ContactFee.Status.CONFIRMED
    fee.confirmed_by = staff_user
    fee.confirmed_at = now
    if note:
        fee.staff_note = note[:300]
    fee.save(update_fields=["status", "confirmed_by", "confirmed_at", "staff_note"])
    listing = req.listing
    unlock, created = ContactUnlock.objects.get_or_create(
        request=req,
        defaults={
            "owner_name": listing.lister_name,
            "owner_phone": listing.lister_phone,
            "seeker_name": req.seeker_name,
            "seeker_phone": req.seeker_phone,
        },
    )
    req.status = ContactRequest.Status.UNLOCKED
    req.save(update_fields=["status"])
    label = f"staff: {staff_user.get_username()}"[:60] if staff_user else "payment notification"
    AuditLog.record("request", req.pk, "unlocked", actor=staff_user, actor_label=label, from_value="accepted", to_value="unlocked", note=f"US${fee.amount_usd}")
    return unlock, created


@transaction.atomic
def reject_payment(fee_id, staff_user, note=""):
    """The reference is not in the statement. The seeker may submit another."""
    fee = ContactFee.objects.select_for_update().get(pk=fee_id)
    if fee.status == ContactFee.Status.CONFIRMED:
        raise RequestError("This payment is already confirmed.")
    fee.status = ContactFee.Status.REJECTED
    fee.staff_note = (note or "Reference not found in the merchant statement.")[:300]
    fee.payer_reference = ""
    fee.save(update_fields=["status", "staff_note", "payer_reference"])
    AuditLog.record("request", fee.request_id, "payment_rejected", actor=staff_user, actor_label=f"staff: {staff_user.get_username()}"[:60], note=fee.staff_note)
    return fee


def apply_payment_notification(reference, amount, staff_user=None):
    """Entry point for a future automatic EcoCash callback. Same rules as a staff confirmation, and safe to receive twice."""
    ref = normalise_reference(reference)
    fee = ContactFee.objects.filter(payer_reference=ref).first() if ref else None
    if fee is None:
        raise RequestError("No request is waiting on that payment reference.")
    if Decimal(str(amount)) < fee.amount_usd:
        raise RequestError("The amount received is less than the contact fee.")
    return confirm_payment(fee.pk, staff_user)


def expire_due(now=None):
    """Daily job. Unanswered requests lapse; accepted requests nobody paid for lapse and their fee is voided."""
    now = now or timezone.now()
    site = SiteSettings.load()
    counts = {"pending": 0, "unpaid": 0}
    for req_id in list(ContactRequest.objects.filter(status=ContactRequest.Status.PENDING, expires_at__lte=now).values_list("pk", flat=True)):
        with transaction.atomic():
            req = _lock(req_id)
            if _expire_if_due(req, now):
                counts["pending"] += 1
    cutoff = now - timedelta(days=site.payment_window_days)
    unpaid = ContactRequest.objects.filter(status=ContactRequest.Status.ACCEPTED, decided_at__lte=cutoff).filter(fee__payer_reference="")
    for req_id in list(unpaid.values_list("pk", flat=True)):
        with transaction.atomic():
            req = _lock(req_id)
            if req.status != ContactRequest.Status.ACCEPTED:
                continue
            req.status = ContactRequest.Status.EXPIRED
            req.save(update_fields=["status"])
            ContactFee.objects.filter(request=req).update(status=ContactFee.Status.VOID)
            AuditLog.record("request", req.pk, "expired", from_value="accepted", to_value="expired", note="No payment in time")
            counts["unpaid"] += 1
    return counts

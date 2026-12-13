from django.conf import settings
from django.db import models, transaction
from django.db.models import Q

from apps.core.phone import validate_zw_mobile
from apps.core.references import REQUEST_OFFSET, REQUEST_PREFIX, make_reference
from apps.listings.models import Listing


class ContactRequest(models.Model):
    """A seeker's request to reach the owner of a listing.

    Lifecycle: pending -> accepted (fee recorded) -> unlocked (fee confirmed by staff).
    Dead ends that can never unlock contact: declined, expired, cancelled.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for the owner"
        ACCEPTED = "accepted", "Accepted, contact fee due"
        UNLOCKED = "unlocked", "Contact unlocked"
        DECLINED = "declined", "Declined"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled by the seeker"

    reference = models.CharField(max_length=12, unique=True, null=True, blank=True, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="contact_requests")
    seeker_name = models.CharField(max_length=80)  # PRIVATE until unlocked
    seeker_phone = models.CharField(max_length=16, validators=[validate_zw_mobile])  # PRIVATE until unlocked
    message = models.CharField(max_length=300, blank=True)
    consent_at = models.DateTimeField()
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "expires_at"], name="cr_status_expires_idx"), models.Index(fields=["listing", "status"], name="cr_listing_status_idx")]

    def __str__(self):
        return f"{self.reference or 'new'} for {self.listing_id}"

    def save(self, *args, **kwargs):
        creating = self.pk is None
        super().save(*args, **kwargs)
        if creating and not self.reference:
            self.reference = make_reference(REQUEST_PREFIX, self.pk, REQUEST_OFFSET)
            super().save(update_fields=["reference"])

    @property
    def is_open(self):
        return self.status in (self.Status.PENDING, self.Status.ACCEPTED)

    @property
    def can_unlock(self):
        """Only an accepted request can ever be unlocked."""
        return self.status == self.Status.ACCEPTED


class ContactFee(models.Model):
    """The contact fee for one request, recorded when the owner accepts. Staff confirm the EcoCash payment by hand."""

    class Status(models.TextChoices):
        DUE = "due", "Due"
        CONFIRMED = "confirmed", "Payment confirmed"
        REJECTED = "rejected", "Reference not found"
        VOID = "void", "Void"

    request = models.OneToOneField(ContactRequest, on_delete=models.PROTECT, related_name="fee")
    amount_usd = models.DecimalField(max_digits=6, decimal_places=2)  # disclosed to the seeker before they ask
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DUE)
    payer_reference = models.CharField(max_length=30, blank=True)  # the EcoCash transaction reference the seeker typed
    reference_submitted_at = models.DateTimeField(null=True, blank=True)
    staff_note = models.CharField(max_length=300, blank=True)
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            # One EcoCash reference can pay for one request only. Repeats cannot create a second unlock or charge.
            models.UniqueConstraint(fields=["payer_reference"], condition=~Q(payer_reference=""), name="unique_payer_reference"),
        ]

    def __str__(self):
        return f"Fee for {self.request_id}: {self.status}"


class ContactUnlock(models.Model):
    """The released contact details. One row per request, enforced by the database."""

    request = models.OneToOneField(ContactRequest, on_delete=models.PROTECT, related_name="unlock")
    owner_name = models.CharField(max_length=80)
    owner_phone = models.CharField(max_length=16)
    seeker_name = models.CharField(max_length=80)
    seeker_phone = models.CharField(max_length=16)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Unlock for {self.request_id}"

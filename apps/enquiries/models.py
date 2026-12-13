from django.db import models, transaction
from django.utils import timezone

from apps.core.models import AuditLog
from apps.core.phone import validate_zw_mobile
from apps.core.references import ENQUIRY_OFFSET, ENQUIRY_PREFIX, REPORT_OFFSET, REPORT_PREFIX, make_reference
from apps.listings.models import Listing


class Enquiry(models.Model):
    """A seeker's request to be introduced to a lister (document 04, section 2.7)."""

    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        INTRODUCED = "introduced", "Introduced"
        VIEWING = "viewing", "Viewing arranged"
        CLOSED = "closed", "Closed"
        UNREACHABLE = "unreachable", "Unable to reach"

    reference = models.CharField(max_length=12, unique=True, null=True, blank=True, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="enquiries")
    seeker_name = models.CharField(max_length=80)  # PRIVATE
    seeker_phone = models.CharField(max_length=16, validators=[validate_zw_mobile])  # PRIVATE
    message = models.CharField(max_length=500, blank=True)  # PRIVATE
    consent_share_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    admin_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    first_actioned_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "enquiries"
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.reference or 'new'} for {self.listing_id}"

    def save(self, *args, **kwargs):
        creating = self.pk is None
        super().save(*args, **kwargs)
        if creating and not self.reference:
            self.reference = make_reference(ENQUIRY_PREFIX, self.pk, ENQUIRY_OFFSET)
            super().save(update_fields=["reference"])

    def set_status(self, to, actor=None, note=""):
        """Any status may move to any other. Each change is logged. Returns False when nothing changed."""
        if to not in self.Status.values:
            raise ValueError(f"Unknown enquiry status: {to}")
        current = self.status
        if to == current:
            return False
        now = timezone.now()
        with transaction.atomic():
            self.status = to
            if current == self.Status.NEW and self.first_actioned_at is None:
                self.first_actioned_at = now
            self.closed_at = now if to == self.Status.CLOSED else None
            self.save(update_fields=["status", "first_actioned_at", "closed_at"])
            AuditLog.record("enquiry", self.pk, "enquiry_status", actor=actor, from_value=current, to_value=to, note=note)
        return True


class Report(models.Model):
    """A public report about a listing (document 04, section 2.8)."""

    class Reason(models.TextChoices):
        UNAVAILABLE = "unavailable", "It is already rented or not available"
        WRONG_PRICE = "wrong_price", "The price or details are wrong"
        SUSPICIOUS = "suspicious", "It looks like a scam or a fake"
        DUPLICATE = "duplicate", "It is a duplicate"
        INAPPROPRIATE = "inappropriate", "Inappropriate content or photos"
        OTHER = "other", "Something else"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWING = "reviewing", "Reviewing"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    reference = models.CharField(max_length=12, unique=True, null=True, blank=True, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="reports")
    reason = models.CharField(max_length=20, choices=Reason.choices)
    details = models.CharField(max_length=500, blank=True)  # PRIVATE
    reporter_phone = models.CharField(max_length=16, blank=True, validators=[validate_zw_mobile])  # PRIVATE
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    resolution_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.reference or 'new'} on {self.listing_id}"

    def save(self, *args, **kwargs):
        creating = self.pk is None
        super().save(*args, **kwargs)
        if creating and not self.reference:
            self.reference = make_reference(REPORT_PREFIX, self.pk, REPORT_OFFSET)
            super().save(update_fields=["reference"])

    def set_status(self, to, actor=None, note=""):
        """Any status may move to any other. Each change is logged. Returns False when nothing changed."""
        if to not in self.Status.values:
            raise ValueError(f"Unknown report status: {to}")
        current = self.status
        if to == current and (not note or note == self.resolution_note):
            return False
        with transaction.atomic():
            self.status = to
            closed = to in (self.Status.RESOLVED, self.Status.DISMISSED)
            self.resolved_at = (self.resolved_at or timezone.now()) if closed else None
            if note:
                self.resolution_note = note
            self.save(update_fields=["status", "resolved_at", "resolution_note"])
            AuditLog.record("report", self.pk, "report_status", actor=actor, from_value=current, to_value=to, note=note)
        return True

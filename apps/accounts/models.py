from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.phone import validate_zw_mobile


class Profile(models.Model):
    """Who an owner or agent account is. Staff accounts do not need one.

    An owner lists their own place. An agent lists places for several owners and must be approved by staff
    before any of their listings can go live (enforced in Listing.transition).
    """

    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        AGENT = "agent", "Agent"

    class AgentStatus(models.TextChoices):
        NONE = "none", "Not an agent"
        PENDING = "pending", "Waiting for approval"
        APPROVED = "approved", "Approved"
        SUSPENDED = "suspended", "Suspended"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.OWNER)
    display_name = models.CharField(max_length=80)
    phone = models.CharField(max_length=16, validators=[validate_zw_mobile])  # PRIVATE
    agency_name = models.CharField(max_length=80, blank=True)
    agent_status = models.CharField(max_length=10, choices=AgentStatus.choices, default=AgentStatus.NONE)
    agent_note = models.CharField(max_length=300, blank=True)  # PRIVATE, staff only
    terms_accepted_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.display_name} ({self.get_role_display()})"

    @property
    def is_agent(self):
        return self.role == self.Role.AGENT

    @property
    def is_approved_agent(self):
        return self.is_agent and self.agent_status == self.AgentStatus.APPROVED

    @property
    def can_publish(self):
        return (not self.is_agent) or self.is_approved_agent

    @property
    def public_label(self):
        """What a seeker sees on a listing: a plain fact, never a trust badge."""
        if self.is_agent:
            return f"Listed by an agent{': ' + self.agency_name if self.agency_name else ''}"
        return "Listed by the owner"

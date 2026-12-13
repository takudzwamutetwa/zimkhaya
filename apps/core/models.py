from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

SETTINGS_CACHE_KEY = "core:site_settings"


class SiteSettings(models.Model):
    """Single row of editable site settings (document 04, section 2.1)."""

    site_name = models.CharField(max_length=60, default="ZimKhaya")
    tagline = models.CharField(max_length=120, default="Find. Rent. Live Better.")
    admin_email = models.EmailField(blank=True)
    admin_whatsapp = models.CharField(
        "Admin WhatsApp number",
        max_length=20,
        blank=True,
        validators=[RegexValidator(r"^\d{8,15}$", "Digits only, international format, for example 263771234567.")],
        help_text="International format, digits only, for example 263771234567.",
    )
    reconfirm_flag_days = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(1)])
    auto_pause_days = models.PositiveSmallIntegerField(default=60, validators=[MinValueValidator(1)])
    auto_pause_enabled = models.BooleanField(default=True)
    zig_per_usd = models.DecimalField(
        "ZiG per US$1",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text="Optional. When set, visitors can switch prices to approximate ZiG.",
    )

    contact_fee_usd = models.DecimalField(
        "Contact fee (US$)",
        max_digits=6,
        decimal_places=2,
        default=Decimal("2.00"),
        validators=[MinValueValidator(0)],
        help_text="Paid by the seeker after the owner accepts a request. Recorded on each request when it is accepted. Pilot placeholder: set the real fee before launch.",
    )
    ecocash_number = models.CharField(
        "EcoCash merchant number",
        max_length=20,
        blank=True,
        validators=[RegexValidator(r"^\d{8,15}$", "Digits only, for example 0771234567.")],
        help_text="Shown to seekers who owe the contact fee. Staff confirm each payment by hand.",
    )
    request_expiry_days = models.PositiveSmallIntegerField(
        "Days an owner has to answer a request", default=3, validators=[MinValueValidator(1)]
    )
    payment_window_days = models.PositiveSmallIntegerField(
        "Days a seeker has to pay after acceptance", default=3, validators=[MinValueValidator(1)]
    )

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(SETTINGS_CACHE_KEY)

    def delete(self, *args, **kwargs):  # the single row cannot be removed
        return (0, {})

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @classmethod
    def load_cached(cls):
        obj = cache.get(SETTINGS_CACHE_KEY)
        if obj is None:
            obj = cls.load()
            cache.set(SETTINGS_CACHE_KEY, obj, 60)
        return obj


class AuditLog(models.Model):
    """Append-only record of who did what (document 04, section 2.2)."""

    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_label = models.CharField(max_length=60, blank=True)
    object_type = models.CharField(max_length=30)
    object_id = models.PositiveIntegerField()
    action = models.CharField(max_length=40)
    from_value = models.CharField(max_length=60, blank=True)
    to_value = models.CharField(max_length=60, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["object_type", "object_id"])]

    def __str__(self):
        return f"{self.object_type} {self.object_id}: {self.action}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionError("Audit log rows cannot be edited.")
        super().save(*args, **kwargs)

    @classmethod
    def record(cls, object_type, object_id, action, actor=None, actor_label="", from_value="", to_value="", note=""):
        if actor is not None and not actor_label:
            actor_label = f"admin: {actor.get_username()}"
        return cls.objects.create(
            actor=actor,
            actor_label=(actor_label or "system")[:60],
            object_type=object_type,
            object_id=object_id,
            action=action,
            from_value=from_value,
            to_value=to_value,
            note=note,
        )


class StaffTotp(models.Model):
    """One authenticator-app key per staff account (two-step login for the staff console)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="totp")
    secret = models.CharField(max_length=64)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_step = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Two-step login for {self.user}"


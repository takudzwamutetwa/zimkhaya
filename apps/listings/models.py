import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from apps.core.models import AuditLog
from apps.core.phone import validate_zw_mobile
from apps.core.references import LISTING_OFFSET, LISTING_PREFIX, make_reference


class LocationQuerySet(models.QuerySet):
    def approved(self):
        return self.filter(is_active=True, is_approved=True)


class City(models.Model):
    """A city or town. A lister can suggest a new one; it stays hidden until a person approves it."""

    name = models.CharField(max_length=60)
    slug = models.SlugField(unique=True)
    province = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=True)
    source = models.CharField(max_length=10, default="seed")
    merged_into = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="merged_from")
    sort_order = models.PositiveSmallIntegerField(default=0)

    objects = LocationQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "cities"

    def __str__(self):
        return self.name

    @property
    def is_pending(self):
        return not self.is_approved and self.merged_into_id is None

    @property
    def province_label(self):
        from .constants import PROVINCE_LABELS

        return PROVINCE_LABELS.get(self.province, "")


class Suburb(models.Model):
    """A suburb, township or area inside a city or town. Same suggest-and-approve rule as City."""

    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name="suburbs")
    name = models.CharField(max_length=80)
    slug = models.SlugField()
    is_active = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=True)
    source = models.CharField(max_length=10, default="seed")
    merged_into = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="merged_from")
    sort_order = models.PositiveSmallIntegerField(default=0)

    objects = LocationQuerySet.as_manager()

    class Meta:
        ordering = ["city__sort_order", "sort_order", "name"]
        constraints = [models.UniqueConstraint(fields=["city", "slug"], name="unique_suburb_slug_per_city")]

    def __str__(self):
        return f"{self.name}, {self.city.name}"

    @property
    def is_pending(self):
        return not self.is_approved and self.merged_into_id is None

    @property
    def is_public(self):
        return self.is_active and self.is_approved and self.city.is_active and self.city.is_approved


class Amenity(models.Model):
    key = models.SlugField(unique=True)
    label = models.CharField(max_length=60)
    icon = models.CharField(max_length=30, blank=True)
    is_filter = models.BooleanField(default=False)
    filter_group = models.CharField(max_length=20, blank=True, help_text="water, power, parking or security")
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "label"]
        verbose_name_plural = "amenities"

    def __str__(self):
        return self.label


class InvalidTransition(ValueError):
    pass


class ListingQuerySet(models.QuerySet):
    def public(self):
        """The only queryset public views may use."""
        return self.filter(status=Listing.Status.PUBLISHED)


class Listing(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        PUBLISHED = "published", "Published"
        PAUSED = "paused", "Paused"
        RENTED = "rented", "Rented"
        REJECTED = "rejected", "Rejected"
        ARCHIVED = "archived", "Archived"

    class PropertyType(models.TextChoices):
        ROOM = "room", "Room"
        COTTAGE = "cottage", "Cottage"
        FLAT = "flat", "Flat"
        HOUSE = "house", "House"
        BOARDING_HOUSE = "boarding_house", "Boarding house"

    class Scope(models.TextChoices):
        WHOLE = "whole", "Whole property"
        ROOM = "room", "Room or part"

    class TenantPreference(models.TextChoices):
        ANY = "any", "Anyone"
        FAMILY = "family", "Family"
        WORKING = "working", "Working people"
        STUDENTS = "students", "Students"
        SINGLE = "single", "Single person"

    class ListerRole(models.TextChoices):
        OWNER = "owner", "Owner"
        AGENT = "agent", "Agent"
        CARETAKER = "caretaker", "Caretaker"

    # Allowed status moves (document 04, section 4). "any except archived -> archived" is handled in code.
    ALLOWED_MOVES = {
        ("pending", "published"),
        ("pending", "changes_requested"),
        ("pending", "rejected"),
        ("changes_requested", "pending"),
        ("published", "paused"),
        ("published", "rented"),
        ("paused", "published"),
        ("rented", "published"),
        ("rejected", "pending"),
    }

    reference = models.CharField(max_length=12, unique=True, null=True, blank=True, editable=False)
    slug = models.SlugField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    pause_reason = models.CharField(max_length=20, blank=True)
    is_demo = models.BooleanField(default=False)

    title = models.CharField(max_length=120, blank=True)
    property_type = models.CharField(max_length=20, choices=PropertyType.choices)
    rental_scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.WHOLE)
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="listings")
    suburb = models.ForeignKey(Suburb, on_delete=models.PROTECT, related_name="listings")
    address_private = models.CharField(max_length=200, blank=True)  # PRIVATE

    price_usd = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(10), MaxValueValidator(20000)])
    currency = models.CharField(max_length=3, default="USD", editable=False)
    rental_period = models.CharField(max_length=10, default="month", editable=False)
    deposit_usd = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)

    bedrooms = models.PositiveSmallIntegerField(default=1, validators=[MaxValueValidator(12)])
    bathrooms = models.PositiveSmallIntegerField(default=1, validators=[MaxValueValidator(12)])
    furnished = models.BooleanField(default=False)
    available_from = models.DateField(null=True, blank=True)
    tenant_preference = models.CharField(max_length=20, choices=TenantPreference.choices, default=TenantPreference.ANY)
    description = models.TextField()
    house_rules = models.TextField(blank=True)
    amenities = models.ManyToManyField(Amenity, blank=True, related_name="listings")

    lister_name = models.CharField(max_length=80)  # PRIVATE
    lister_phone = models.CharField(max_length=16, validators=[validate_zw_mobile])  # PRIVATE
    lister_email = models.EmailField(blank=True)  # PRIVATE
    lister_role = models.CharField(max_length=10, choices=ListerRole.choices, default=ListerRole.OWNER)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_listings"
    )  # the owner or agent account that manages this listing and answers its requests
    authority_confirmed_at = models.DateTimeField(null=True, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)

    manage_token_hash = models.CharField(max_length=64, blank=True, editable=False)
    possible_duplicate_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")  # PRIVATE
    duplicate_note = models.CharField(max_length=200, blank=True)  # PRIVATE
    admin_notes = models.TextField(blank=True)  # PRIVATE

    submitted_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True, blank=True)
    last_confirmed_at = models.DateTimeField(null=True, blank=True)
    paused_at = models.DateTimeField(null=True, blank=True)
    rented_at = models.DateTimeField(null=True, blank=True)
    view_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ListingQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["status", "suburb"]),
            models.Index(fields=["status", "price_usd"]),
            models.Index(fields=["status", "bedrooms"]),
            models.Index(fields=["status", "published_at"]),
            models.Index(fields=["lister_phone"]),
        ]

    def __str__(self):
        return f"{self.reference or 'new'} {self.title}"

    # ---- construction -------------------------------------------------

    def generate_title(self):
        type_label = self.get_property_type_display().lower()
        place = self.suburb.name if self.suburb_id else ""
        if self.bedrooms == 0:
            base = f"Bedsitter {type_label}" if self.property_type != "room" else "Bedsitter room"
        else:
            base = f"{self.bedrooms} bedroom {type_label}"
        return f"{base} in {place}".strip() if place else base

    def save(self, *args, **kwargs):
        creating = self.pk is None
        if not self.title.strip():
            self.title = self.generate_title()
        self.slug = slugify(self.title)[:80]
        super().save(*args, **kwargs)
        if creating and not self.reference:
            self.reference = make_reference(LISTING_PREFIX, self.pk, LISTING_OFFSET)
            super().save(update_fields=["reference"])

    @staticmethod
    def hash_token(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def issue_manage_token(self):
        """Create a new private manage token, store only its hash, and return the token once."""
        token = secrets.token_urlsafe(32)
        self.manage_token_hash = self.hash_token(token)
        self.save(update_fields=["manage_token_hash", "updated_at"])
        return token

    # ---- display helpers ---------------------------------------------

    @property
    def url_key(self):
        return f"{self.reference}-{self.slug}" if self.slug else self.reference

    def get_absolute_url(self):
        return reverse("listings:detail", args=[self.url_key])

    @property
    def cover(self):
        images = list(self.images.all())
        return images[0] if images else None

    @property
    def is_new(self):
        return bool(self.published_at and self.published_at >= timezone.now() - timedelta(days=7))

    @property
    def amenity_keys(self):
        return {a.key for a in self.amenities.all()}

    @property
    def location_label(self):
        return f"{self.suburb.name}, {self.city.name}"

    # ---- status changes: the only place status is assigned ---------------

    def transition(self, to, actor=None, note="", actor_label="", pause_reason=""):
        to = str(to)
        current = self.status
        if to == current:
            raise InvalidTransition(f"Listing is already {current}.")
        allowed = (current, to) in self.ALLOWED_MOVES or (to == "archived" and current != "archived")
        if not allowed:
            raise InvalidTransition(f"A {current} listing cannot become {to}.")
        if to == "published" and current in ("pending", "rejected") and not self.images.exists():
            raise InvalidTransition("A listing needs at least one photo before it can be published.")
        if to == "published" and self.owner_id:
            profile = getattr(self.owner, "profile", None)
            if profile is not None and profile.is_agent and not profile.is_approved_agent:
                raise InvalidTransition("This agent has not been approved yet.")
        if to in ("changes_requested", "rejected") and not note.strip():
            raise InvalidTransition("A message or reason is required.")

        now = timezone.now()
        with transaction.atomic():
            self.status = to
            if to == "published":
                if not self.published_at:
                    self.published_at = now
                self.last_confirmed_at = now
                self.pause_reason = ""
                self.paused_at = None
                self.rented_at = None
            elif to == "paused":
                self.paused_at = now
                self.pause_reason = pause_reason or "admin"
            elif to == "rented":
                self.rented_at = now
            self.save()
            action = {
                "pending": "submitted" if current == "changes_requested" else "reopened",
                "published": "approved" if current in ("pending", "rejected") else "resumed",
                "changes_requested": "changes_requested",
                "rejected": "rejected",
                "paused": "paused",
                "rented": "rented",
                "archived": "archived",
            }[to]
            AuditLog.record("listing", self.pk, action, actor=actor, actor_label=actor_label, from_value=current, to_value=to, note=note)

    def reconfirm(self, actor=None, actor_label=""):
        """The lister or admin confirms the place is still available."""
        if self.status == self.Status.PAUSED:
            self.transition("published", actor=actor, actor_label=actor_label, note="Reconfirmed")
            return
        if self.status != self.Status.PUBLISHED:
            raise InvalidTransition("Only a live or paused listing can be reconfirmed.")
        self.last_confirmed_at = timezone.now()
        self.save(update_fields=["last_confirmed_at", "updated_at"])
        AuditLog.record("listing", self.pk, "reconfirmed", actor=actor, actor_label=actor_label)


def listing_image_path(instance, filename):
    now = timezone.now()
    return f"listings/{now:%Y}/{now:%m}/{filename}"


class ListingImage(models.Model):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="images")
    image_large = models.ImageField(upload_to=listing_image_path, max_length=200)
    image_medium = models.ImageField(upload_to=listing_image_path, max_length=200)
    image_thumb = models.ImageField(upload_to=listing_image_path, max_length=200)
    sort_order = models.PositiveSmallIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True, db_index=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"Image {self.sort_order} of {self.listing_id}"

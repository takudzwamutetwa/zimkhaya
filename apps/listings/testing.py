"""Helpers shared by tests."""
import shutil
import tempfile
from io import BytesIO

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from apps.listings.images import attach_image, process_image
from apps.listings.models import Amenity, City, Listing, Suburb

PRIVATE = {
    "phone_e164": "+263771234567",
    "phone_national": "077 123 4567",
    "phone_local": "0771234567",
    "email": "secret.lister@example.com",
    "address": "14 Hidden Road Private",
    "notes": "ADMIN-ONLY-NOTE-XYZ",
    "name": "Privateperson Hiddenname",
}

_TMP_MEDIA = tempfile.mkdtemp(prefix="zimstay-test-media-")


def png_bytes(size=(900, 600), color=(30, 120, 80), mode="RGB"):
    buffer = BytesIO()
    Image.new(mode, size, color).save(buffer, "PNG")
    return buffer.getvalue()


class ZimStayTestCase(TestCase):
    """Isolates media files and the cache for each test class."""

    @staticmethod
    def _why(response, key):
        """Failure detail for a status assertion. Never raises (a redirect can render an email template)."""
        try:
            value = response.context[key]
            return getattr(value, "errors", value)
        except Exception:  # noqa: BLE001
            return None

    @classmethod
    def setUpClass(cls):
        cls._override = override_settings(MEDIA_ROOT=_TMP_MEDIA)
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(_TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.city, _ = City.objects.get_or_create(slug="harare", defaults={"name": "Harare"})
        self.borrowdale, _ = Suburb.objects.get_or_create(city=self.city, slug="borrowdale", defaults={"name": "Borrowdale"})
        self.avondale, _ = Suburb.objects.get_or_create(city=self.city, slug="avondale", defaults={"name": "Avondale"})
        self.greendale, _ = Suburb.objects.get_or_create(city=self.city, slug="greendale", defaults={"name": "Greendale"})
        self.msasa, _ = Suburb.objects.get_or_create(city=self.city, slug="msasa", defaults={"name": "Msasa"})
        for key, label, group in [("borehole", "Borehole", "water"), ("council_water", "Council water", "water"),
                                  ("solar", "Solar or backup power", "power"), ("parking", "Parking", "parking"),
                                  ("secure", "Walled or secure", "security"), ("wifi", "Wi-Fi", "")]:
            Amenity.objects.get_or_create(key=key, defaults={"label": label, "is_filter": bool(group), "filter_group": group})

    def make_listing(self, status="published", with_image=True, amenities=(), **overrides):
        data = dict(
            status=status,
            property_type="house",
            rental_scope="whole",
            city=self.city,
            suburb=self.borrowdale,
            price_usd=500,
            bedrooms=3,
            bathrooms=2,
            description="A tidy family home in a quiet street with plenty of space.",
            lister_name=PRIVATE["name"],
            lister_phone=PRIVATE["phone_e164"],
            lister_email=PRIVATE["email"],
            address_private=PRIVATE["address"],
            admin_notes=PRIVATE["notes"],
        )
        data.update(overrides)
        if data["status"] == "published":
            data.setdefault("published_at", timezone.now())
            data.setdefault("last_confirmed_at", timezone.now())
        listing = Listing.objects.create(**data)
        if amenities:
            listing.amenities.set(Amenity.objects.filter(key__in=amenities))
        if with_image:
            attach_image(listing, process_image(BytesIO(png_bytes()), "test photo"), 0)
        return listing

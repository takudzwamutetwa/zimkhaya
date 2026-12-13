import random
from datetime import timedelta
from io import BytesIO

from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from apps.listings.images import attach_image, process_image
from apps.listings.models import Amenity, City, Listing, Suburb

# (suburb, type, scope, beds, baths, price, furnished, amenities, preference, days_ago_published, days_since_confirmed, available_in_days or None, blurb)
DEMO = [
    ("borrowdale", "house", "whole", 4, 3, 1200, False, ["borehole", "solar", "parking", "secure", "fenced_garden"], "family", 3, 3, None, "Large family home with a garden, double garage and a borehole."),
    ("borrowdale", "flat", "whole", 2, 1, 450, True, ["council_water", "parking", "secure", "wifi"], "working", 1, 1, None, "Furnished two bedroom flat in a secure complex."),
    ("avondale", "cottage", "whole", 1, 1, 280, True, ["borehole", "parking", "prepaid_meter"], "working", 6, 6, None, "Quiet garden cottage with its own entrance."),
    ("avondale", "house", "whole", 3, 2, 700, False, ["council_water", "solar", "parking", "secure"], "family", 12, 12, 10, "Three bedroom house close to shops and schools."),
    ("mount-pleasant", "room", "room", 1, 1, 150, True, ["wifi", "council_water", "secure"], "students", 2, 2, None, "Furnished room in a shared house, close to the university."),
    ("mount-pleasant", "flat", "whole", 1, 1, 320, False, ["council_water", "parking", "prepaid_meter"], "single", 9, 9, None, "One bedroom flat on the first floor."),
    ("highlands", "house", "whole", 5, 4, 1100, False, ["borehole", "solar", "parking", "secure", "fenced_garden"], "family", 20, 20, None, "Spacious five bedroom house with staff quarters."),
    ("highlands", "cottage", "whole", 2, 1, 380, False, ["borehole", "parking"], "any", 15, 15, None, "Two bedroom cottage on a large stand."),
    ("greendale", "boarding_house", "room", 1, 1, 90, False, ["council_water", "prepaid_meter"], "working", 4, 4, None, "Single room in a boarding house with shared kitchen."),
    ("greendale", "house", "whole", 3, 2, 600, False, ["borehole", "parking", "secure"], "family", 25, 25, 20, "Three bedroom house in a quiet street."),
    ("mabelreign", "room", "room", 1, 1, 100, False, ["council_water"], "any", 7, 7, None, "Room to rent in a family home."),
    ("mabelreign", "flat", "whole", 2, 1, 350, False, ["council_water", "parking"], "any", 30, 22, None, "Two bedroom flat, ground floor."),
    ("msasa", "boarding_house", "room", 1, 1, 80, False, ["council_water"], "students", 10, 10, None, "Bed space in a clean boarding house."),
    ("msasa", "cottage", "whole", 1, 1, 220, False, ["council_water", "prepaid_meter"], "single", 18, 18, None, "Compact cottage for one or two people."),
    ("waterfalls", "house", "whole", 3, 1, 450, False, ["council_water", "parking"], "family", 35, 28, None, "Three bedroom house with a small garden."),
    ("waterfalls", "room", "room", 0, 1, 70, False, ["council_water"], "any", 5, 5, None, "Bedsitter with a private entrance."),
    ("borrowdale", "boarding_house", "room", 1, 1, 120, True, ["wifi", "borehole", "secure"], "working", 14, 14, None, "Furnished room with Wi-Fi in a secure house."),
    ("avondale", "flat", "whole", 3, 2, 600, True, ["council_water", "solar", "parking", "secure", "wifi"], "working", 8, 8, 5, "Furnished three bedroom flat with backup power."),
]

PALETTES = [(31, 107, 79), (46, 125, 98), (92, 140, 110), (126, 160, 120), (60, 100, 120), (150, 125, 80)]


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def make_placeholder(seed, label):
    """A neutral picture that says 'Sample photo'. Never a real property photo."""
    rng = random.Random(seed)
    base = PALETTES[rng.randrange(len(PALETTES))]
    image = Image.new("RGB", (1600, 1200), base)
    draw = ImageDraw.Draw(image)
    for i in range(0, 1200, 4):  # soft vertical gradient
        shade = int(40 * i / 1200)
        draw.line([(0, i), (1600, i)], fill=tuple(max(0, c - shade) for c in base))
    draw.polygon([(450, 620), (800, 330), (1150, 620)], fill=(250, 241, 214))
    draw.rectangle([520, 620, 1080, 900], fill=(255, 255, 255))
    draw.rectangle([760, 740, 840, 900], fill=(246, 174, 60))
    draw.text((800, 1020), "Sample photo", fill=(255, 255, 255), font=_font(72), anchor="mm")
    draw.text((800, 1100), label, fill=(231, 243, 234), font=_font(44), anchor="mm")
    buffer = BytesIO()
    image.save(buffer, "PNG")
    buffer.seek(0)
    return buffer


class Command(BaseCommand):
    help = "Create 18 clearly labelled sample listings for Harare. Remove them with purge_demo."

    def handle(self, *args, **options):
        if not City.objects.filter(slug="harare").exists():
            call_command("seed_locations")
        if Listing.objects.filter(is_demo=True).exists():
            self.stdout.write("Sample listings already exist. Run purge_demo first to recreate them.")
            return

        city = City.objects.get(slug="harare")
        amenity_map = {a.key: a for a in Amenity.objects.all()}
        now = timezone.now()
        today = timezone.localdate()

        for index, row in enumerate(DEMO, start=1):
            (suburb_slug, ptype, scope, beds, baths, price, furnished, amenity_keys, pref, pub_days, conf_days, avail, blurb) = row
            suburb = Suburb.objects.get(city=city, slug=suburb_slug)
            listing = Listing(
                is_demo=True,
                status=Listing.Status.PUBLISHED,
                property_type=ptype,
                rental_scope=scope,
                city=city,
                suburb=suburb,
                price_usd=price,
                bedrooms=beds,
                bathrooms=baths,
                furnished=furnished,
                tenant_preference=pref,
                available_from=(today + timedelta(days=avail)) if avail else None,
                description=f"{blurb} This is a sample listing used to show how ZimKhaya looks. It is not a real property.",
                lister_name="Sample Lister",
                lister_phone=f"+2637710{index:05d}",
                lister_role="owner",
                submitted_at=now - timedelta(days=pub_days + 1),
                published_at=now - timedelta(days=pub_days),
                last_confirmed_at=now - timedelta(days=conf_days),
                deposit_usd=price if ptype in ("house", "flat", "cottage") else None,
            )
            listing.save()
            listing.amenities.set([amenity_map[k] for k in amenity_keys if k in amenity_map])
            listing.issue_manage_token()
            count = 3 if index % 3 else 4
            for n in range(count):
                processed = process_image(make_placeholder(index * 10 + n, f"{n + 1} of {count}"), "Sample photo")
                attach_image(listing, processed, sort_order=n)

        cache.delete_many(["listings:popular_suburbs", "listings:popular_cities"])
        self.stdout.write(self.style.SUCCESS(f"Created {len(DEMO)} sample listings."))

"""Cities, suburbs and the suggest-and-approve flow for places that are not in the list yet.

A lister who cannot find their suburb or town types it. We create a pending row (hidden from the public lists and
search filters) and attach the listing to it. A person approves the new place, or merges it into an existing one,
before the listing goes live. Typed names that match an existing place are reused, so the same place is not created
twice.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from django.db import transaction
from django.db.models import Count, Q
from django.utils.text import slugify

from apps.core.models import AuditLog

from .constants import PROVINCE_LABELS
from .models import City, Listing, Suburb

NAME_MAX = {"city": 60, "suburb": 80}
SIMILAR_RATIO = 0.84
_WORD_FIXES = {"extension": "ext", "extn": "ext", "ext.": "ext", "saint": "st", "st.": "st", "mt": "mount"}
_DROP_WORDS = {"suburb", "area", "the"}


def clean_name(value):
    """Tidy a typed place name: single spaces, no stray symbols, readable capitals."""
    value = unicodedata.normalize("NFKC", value or "")
    value = re.sub(r"[^\w\s'’.\-/&()]", " ", value)
    value = " ".join(value.split()).strip(" -./")
    if value.islower() or value.isupper():
        value = " ".join(w[:1].upper() + w[1:].lower() if w.lower() not in ("of", "and", "on") else w.lower() for w in value.split())
    return value


def normalize(name):
    """A comparison key. "North Mabelreign" and "Mabelreign North", or "Hatfield Extension" and "Hatfield Ext", match."""
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text.replace("'", ""))
    words = []
    for word in text.split():
        word = _WORD_FIXES.get(word, word)
        if word not in _DROP_WORDS:
            words.append(word)
    return " ".join(sorted(words))


def _plain(name):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower())


def same_place(a, b):
    return normalize(a) == normalize(b) and normalize(a) != ""


def similar_places(name, rows, limit=3):
    """Rows (cities or suburbs) with a name close to the given one, best first. Exact matches come first."""
    key = normalize(name)
    plain = _plain(name)
    if not key:
        return []
    scored = []
    for row in rows:
        other_key, other_plain = normalize(row.name), _plain(row.name)
        if other_key == key:
            score = 1.0
        else:
            score = max(SequenceMatcher(None, plain, other_plain).ratio(), SequenceMatcher(None, key, other_key).ratio())
            if len(plain) >= 5 and (plain in other_plain or other_plain in plain) and min(len(plain), len(other_plain)) >= 5:
                score = max(score, 0.86)
        if score >= SIMILAR_RATIO:
            scored.append((score, row))
    scored.sort(key=lambda item: (-item[0], item[1].name))
    return [row for _score, row in scored[:limit]]


def _unique_slug(model, name, **scope):
    base = slugify(name)[:50] or "area"
    slug, n = base, 2
    while model.objects.filter(slug=slug, **scope).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


def find_city(name):
    """An existing city (any status, not merged away) whose name matches the typed one."""
    for city in City.objects.filter(merged_into__isnull=True):
        if same_place(city.name, name):
            return city
    return None


def find_suburb(city, name):
    for suburb in Suburb.objects.filter(city=city, merged_into__isnull=True):
        if same_place(suburb.name, name):
            return suburb
    return None


def get_or_create_pending_city(name, province):
    name = clean_name(name)[: NAME_MAX["city"]]
    existing = find_city(name)
    if existing:
        return existing
    return City.objects.create(
        name=name, slug=_unique_slug(City, name), province=province, is_approved=False, source="lister", sort_order=500
    )


def get_or_create_pending_suburb(city, name):
    name = clean_name(name)[: NAME_MAX["suburb"]]
    existing = find_suburb(city, name)
    if existing:
        return existing
    # A suggestion for a city that is itself pending is approved or merged together with the city.
    return Suburb.objects.create(
        city=city, name=name, slug=_unique_slug(Suburb, name, city=city), is_approved=False, source="lister", sort_order=500
    )


# ---- What people can see ---------------------------------------------------------

def public_cities():
    return City.objects.approved()


def public_suburbs(city=None):
    qs = Suburb.objects.approved().filter(city__is_active=True, city__is_approved=True)
    return qs.filter(city=city) if city is not None else qs


def cities_with_counts():
    """Public cities with the number of live listings, busiest first, empty ones after in their own order."""
    rows = list(
        public_cities().annotate(n=Count("listings", filter=Q(listings__status=Listing.Status.PUBLISHED), distinct=True))
    )
    rows.sort(key=lambda c: (-c.n if c.n else 0, c.sort_order, c.name))
    return rows


def suburbs_with_counts(city):
    rows = list(
        public_suburbs(city).annotate(n=Count("listings", filter=Q(listings__status=Listing.Status.PUBLISHED), distinct=True))
    )
    rows.sort(key=lambda s: (-s.n, s.sort_order, s.name))
    return rows


def pending_counts():
    return {
        "cities": City.objects.filter(is_approved=False, merged_into__isnull=True).count(),
        "suburbs": Suburb.objects.filter(is_approved=False, merged_into__isnull=True).count(),
    }


# ---- Admin actions -----------------------------------------------------------------

@transaction.atomic
def approve_suburb(suburb, actor=None):
    if not suburb.city.is_approved:
        approve_city(suburb.city, actor=actor)
    suburb.is_approved = True
    suburb.is_active = True
    suburb.save(update_fields=["is_approved", "is_active"])
    AuditLog.record("suburb", suburb.pk, "location_approved", actor=actor, note=str(suburb))


@transaction.atomic
def approve_city(city, actor=None):
    city.is_approved = True
    city.is_active = True
    city.save(update_fields=["is_approved", "is_active"])
    AuditLog.record("city", city.pk, "location_approved", actor=actor, note=city.name)


@transaction.atomic
def merge_suburb(source, target, actor=None):
    """Move every listing from source to target (same or other city) and retire source."""
    if source.pk == target.pk:
        return 0
    if not target.is_approved:
        raise ValueError("Merge into an approved suburb.")
    moved = 0
    for listing in Listing.objects.filter(suburb=source):
        listing.suburb = target
        listing.city = target.city
        listing.title = ""  # rebuilt from the new suburb name on save
        listing.save()
        moved += 1
    source.merged_into = target
    source.is_active = False
    source.save(update_fields=["merged_into", "is_active"])
    AuditLog.record("suburb", source.pk, "location_merged", actor=actor, note=f"{source} into {target} ({moved} listings)")
    return moved


@transaction.atomic
def merge_city(source, target, actor=None):
    """Move a city's listings and suburbs into another city. Suburbs with the same name are merged."""
    if source.pk == target.pk:
        return 0
    if not target.is_approved:
        raise ValueError("Merge into an approved city.")
    moved = 0
    for suburb in list(source.suburbs.filter(merged_into__isnull=True)):
        twin = find_suburb(target, suburb.name)
        if twin and twin.pk != suburb.pk:
            if not twin.is_approved:
                twin.is_approved = True
                twin.save(update_fields=["is_approved"])
            moved += merge_suburb(suburb, twin, actor=actor)
        else:
            suburb.city = target
            suburb.slug = _unique_slug(Suburb, suburb.name, city=target)
            suburb.save(update_fields=["city", "slug"])
            moved += Listing.objects.filter(suburb=suburb).update(city=target)
    moved += Listing.objects.filter(city=source).update(city=target)
    source.merged_into = target
    source.is_active = False
    source.save(update_fields=["merged_into", "is_active"])
    AuditLog.record("city", source.pk, "location_merged", actor=actor, note=f"{source.name} into {target.name}")
    return moved


def purge_unused_pending():
    """Delete pending places that no listing uses any more (for example after a rejection). Returns how many."""
    removed = 0
    for suburb in Suburb.objects.filter(is_approved=False, merged_into__isnull=True, listings__isnull=True):
        suburb.delete()
        removed += 1
    for city in City.objects.filter(is_approved=False, merged_into__isnull=True, listings__isnull=True, suburbs__isnull=True):
        city.delete()
        removed += 1
    return removed


def add_suburbs_bulk(city, names, actor=None):
    """Add approved suburbs from a pasted list, one per line. Returns (added, skipped_names)."""
    added, skipped = 0, []
    order = (Suburb.objects.filter(city=city).count() or 0) + 1
    for raw in names:
        name = clean_name(raw)[: NAME_MAX["suburb"]]
        if not name:
            continue
        existing = find_suburb(city, name)
        if existing:
            if not existing.is_approved or not existing.is_active:
                existing.is_approved = True
                existing.is_active = True
                existing.save(update_fields=["is_approved", "is_active"])
                added += 1
            else:
                skipped.append(name)
            continue
        Suburb.objects.create(city=city, name=name, slug=_unique_slug(Suburb, name, city=city), sort_order=order)
        order += 1
        added += 1
    if added:
        AuditLog.record("city", city.pk, "suburbs_added", actor=actor, note=f"{added} suburbs added to {city.name}")
    return added, skipped


def province_label(slug):
    return PROVINCE_LABELS.get(slug, "")

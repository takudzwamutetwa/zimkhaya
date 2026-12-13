"""Search parameters and filtering (document 03 section 3, document 04 section 11).

Invalid values are ignored, never an error.
"""
from dataclasses import dataclass, field
from urllib.parse import urlencode

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from .constants import AMENITY_GROUP_LABELS, BUDGETS, SORTS
from . import locations
from .models import Listing, Suburb

VALID_TYPES = {value for value, _ in Listing.PropertyType.choices}
VALID_SCOPES = {value for value, _ in Listing.Scope.choices}
VALID_SORTS = {value for value, _ in SORTS}
VALID_BEDS = {"1", "2", "3", "4"}
MAX_PRICE = 1_000_000


def _int(value):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= MAX_PRICE else None


def _unique(items):
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


@dataclass
class Params:
    city: str = ""
    suburbs: list = field(default_factory=list)
    types: list = field(default_factory=list)
    scope: str = ""
    beds: str = ""
    min: int | None = None
    max: int | None = None
    available: bool = False
    furnished: bool = False
    amenities: list = field(default_factory=list)
    sort: str = "new"
    q: str = ""
    page: int = 1

    def pairs(self, skip=None, page=None):
        """Canonical (key, value) pairs. skip is a key, or a (key, value) pair to leave out."""
        out = []

        def keep(key, value):
            if skip == key or skip == (key, value):
                return False
            return True

        if self.city and keep("city", self.city):
            out.append(("city", self.city))
        for s in self.suburbs:
            if keep("suburb", s):
                out.append(("suburb", s))
        for t in self.types:
            if keep("type", t):
                out.append(("type", t))
        if self.scope and keep("scope", self.scope):
            out.append(("scope", self.scope))
        if self.beds and keep("beds", self.beds):
            out.append(("beds", self.beds))
        if self.min is not None and keep("min", self.min):
            out.append(("min", self.min))
        if self.max is not None and keep("max", self.max):
            out.append(("max", self.max))
        if self.available and keep("available", "now"):
            out.append(("available", "now"))
        if self.furnished and keep("furnished", "1"):
            out.append(("furnished", "1"))
        for a in self.amenities:
            if keep("amenity", a):
                out.append(("amenity", a))
        if self.q and keep("q", self.q):
            out.append(("q", self.q))
        if self.sort != "new" and keep("sort", self.sort):
            out.append(("sort", self.sort))
        if page and page > 1:
            out.append(("page", page))
        return out

    def querystring(self, skip=None, page=None):
        return urlencode(self.pairs(skip=skip, page=page))

    @property
    def has_filters(self):
        return any(k != "sort" for k, _ in self.pairs())


def parse_params(get):
    """Build Params from request.GET (a QueryDict)."""
    p = Params()
    city = get.get("city", "").strip()[:60]
    if city and locations.public_cities().filter(slug=city).exists():
        p.city = city
    public = locations.public_suburbs()
    if p.city:
        public = public.filter(city__slug=p.city)
    valid_suburbs = set(public.values_list("slug", flat=True))
    p.suburbs = _unique([s for s in get.getlist("suburb") if s in valid_suburbs])
    p.types = _unique([t for t in get.getlist("type") if t in VALID_TYPES])
    scope = get.get("scope", "")
    p.scope = scope if scope in VALID_SCOPES else ""
    beds = get.get("beds", "")
    p.beds = beds if beds in VALID_BEDS else ""
    p.min = _int(get.get("min"))
    p.max = _int(get.get("max"))
    budget = get.get("budget", "")
    if budget and p.min is None and p.max is None:
        for value, _label, low, high in BUDGETS:
            if value == budget:
                p.min, p.max = low, high
    if p.min is not None and p.max is not None and p.min > p.max:
        p.min, p.max = p.max, p.min
    p.available = get.get("available") == "now"
    p.furnished = get.get("furnished") == "1"
    p.amenities = _unique([a for a in get.getlist("amenity") if a in AMENITY_GROUP_LABELS])
    sort = get.get("sort", "new")
    p.sort = sort if sort in VALID_SORTS else "new"
    p.q = get.get("q", "").strip()[:80]
    try:
        p.page = max(1, int(get.get("page", 1)))
    except (TypeError, ValueError):
        p.page = 1
    return p


def apply_filters(qs, p, today=None):
    today = today or timezone.localdate()
    if p.city:
        qs = qs.filter(city__slug=p.city)
    if p.suburbs:
        qs = qs.filter(suburb__slug__in=p.suburbs)
    if p.types:
        qs = qs.filter(property_type__in=p.types)
    if p.scope:
        qs = qs.filter(rental_scope=p.scope)
    if p.beds:
        qs = qs.filter(bedrooms__gte=4) if p.beds == "4" else qs.filter(bedrooms=int(p.beds))
    if p.min is not None:
        qs = qs.filter(price_usd__gte=p.min)
    if p.max is not None:
        qs = qs.filter(price_usd__lte=p.max)
    if p.available:
        qs = qs.filter(Q(available_from__isnull=True) | Q(available_from__lte=today))
    if p.furnished:
        qs = qs.filter(furnished=True)
    through = Listing.amenities.through
    for group in p.amenities:  # same group: any; different groups: all
        qs = qs.filter(
            Exists(through.objects.filter(listing_id=OuterRef("pk"), amenity__filter_group=group))
        )
    if p.q:
        qs = qs.filter(
            Q(suburb__name__icontains=p.q) | Q(city__name__icontains=p.q) | Q(title__icontains=p.q) | Q(description__icontains=p.q)
        )
    if p.sort == "price_asc":
        return qs.order_by("price_usd", "-published_at", "-id")
    if p.sort == "price_desc":
        return qs.order_by("-price_usd", "-published_at", "-id")
    return qs.order_by("-published_at", "-id")


def chips(p):
    """Removable active-filter chips: [(label, querystring-without-this-filter)]."""
    type_labels = dict(Listing.PropertyType.choices)
    out = []
    if p.city:
        city = locations.public_cities().filter(slug=p.city).first()
        # Removing the city also removes its suburbs, which would be meaningless without it.
        out.append((city.name if city else p.city, urlencode([(k, v) for k, v in p.pairs() if k not in ("city", "suburb")])))
    suburb_rows = Suburb.objects.filter(slug__in=p.suburbs).select_related("city")
    if p.city:
        suburb_rows = suburb_rows.filter(city__slug=p.city)
    suburb_labels = {}
    for row in suburb_rows:
        suburb_labels.setdefault(row.slug, row.name if p.city else f"{row.name}, {row.city.name}")
    for s in p.suburbs:
        out.append((suburb_labels.get(s, s), p.querystring(skip=("suburb", s))))
    for t in p.types:
        out.append((type_labels[t], p.querystring(skip=("type", t))))
    if p.scope:
        out.append((dict(Listing.Scope.choices)[p.scope], p.querystring(skip="scope")))
    if p.beds:
        out.append((("4+ bedrooms" if p.beds == "4" else f"{p.beds} bedroom" + ("s" if p.beds != "1" else "")), p.querystring(skip="beds")))
    if p.min is not None or p.max is not None:
        if p.min is not None and p.max is not None:
            label = f"US${p.min} to US${p.max}"
        elif p.max is not None:
            label = f"Up to US${p.max}"
        else:
            label = f"US${p.min} and above"
        out.append((label, _without_price(p)))
    if p.available:
        out.append(("Available now", p.querystring(skip="available")))
    if p.furnished:
        out.append(("Furnished", p.querystring(skip="furnished")))
    for a in p.amenities:
        out.append((AMENITY_GROUP_LABELS[a], p.querystring(skip=("amenity", a))))
    if p.q:
        out.append((f"“{p.q}”", p.querystring(skip="q")))
    return out


def _without_price(p):
    pairs = [(k, v) for k, v in p.pairs() if k not in ("min", "max")]
    return urlencode(pairs)

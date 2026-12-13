"""Staff screens for places: approve or merge the ones listers suggest, add towns and suburbs, tidy names."""
from django.contrib import messages
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.core.models import AuditLog
from apps.listings import locations
from apps.listings.constants import PROVINCE_LABELS, PROVINCES
from apps.listings.models import City, Listing, Suburb

from .decorators import staff_required

# A suggestion only needs attention while a listing that uses it is still in play.
LIVE_STATUSES = ["pending", "changes_requested", "published", "paused"]
MAX_BULK = 300


def pending_suburbs():
    return (
        Suburb.objects.filter(is_approved=False, merged_into__isnull=True, listings__status__in=LIVE_STATUSES)
        .select_related("city")
        .annotate(n=Count("listings", filter=Q(listings__status__in=LIVE_STATUSES), distinct=True))
        .order_by("city__name", "name")
    )


def pending_cities():
    return (
        City.objects.filter(is_approved=False, merged_into__isnull=True)
        .filter(Q(listings__status__in=LIVE_STATUSES) | Q(suburbs__listings__status__in=LIVE_STATUSES))
        .annotate(n=Count("listings", filter=Q(listings__status__in=LIVE_STATUSES), distinct=True))
        .distinct()
        .order_by("name")
    )


def pending_total():
    return pending_cities().count() + pending_suburbs().count()


def listing_location_review(listing):
    """What the review screen needs when a listing sits on a place nobody has approved yet. None when all is fine."""
    city, suburb = listing.city, listing.suburb
    city_pending = not city.is_approved
    suburb_pending = not suburb.is_approved
    if not (city_pending or suburb_pending):
        return None
    approved_cities = City.objects.approved().exclude(pk=city.pk)
    return {
        "city_pending": city_pending,
        "suburb_pending": suburb_pending,
        "city": city,
        "suburb": suburb,
        "city_matches": locations.similar_places(city.name, approved_cities) if city_pending else [],
        "all_cities": list(approved_cities),
        "suburb_matches": (
            locations.similar_places(suburb.name, Suburb.objects.approved().filter(city=city).exclude(pk=suburb.pk))
            if suburb_pending and not city_pending
            else []
        ),
        "city_suburbs": list(Suburb.objects.approved().filter(city=city).exclude(pk=suburb.pk)) if not city_pending else [],
    }


def location_is_public(listing):
    return listing.city.is_approved and listing.suburb.is_approved and listing.city.is_active and listing.suburb.is_active


# ---- Screens ---------------------------------------------------------------------------

@staff_required
@require_GET
def index(request):
    p_cities = list(pending_cities())
    p_suburbs = list(pending_suburbs())
    for suburb in p_suburbs:
        pool = Suburb.objects.approved().filter(city=suburb.city).exclude(pk=suburb.pk) if suburb.city.is_approved else Suburb.objects.none()
        suburb.matches = locations.similar_places(suburb.name, pool)
        suburb.refs = list(Listing.objects.filter(suburb=suburb, status__in=LIVE_STATUSES).values_list("pk", "reference")[:4])
    approved_all = list(City.objects.approved())
    for city in p_cities:
        city.matches = locations.similar_places(city.name, [c for c in approved_all if c.pk != city.pk])
    cities = list(
        City.objects.filter(is_approved=True, merged_into__isnull=True)
        .annotate(
            live=Count("listings", filter=Q(listings__status="published"), distinct=True),
            areas=Count("suburbs", filter=Q(suburbs__is_approved=True, suburbs__merged_into__isnull=True), distinct=True),
        )
        .order_by("sort_order", "name")
    )
    for city in cities:
        city.province_name = PROVINCE_LABELS.get(city.province, "")
    return render(
        request,
        "manage/locations.html",
        {
            "active": "locations",
            "page_title": "Locations",
            "pending_count": len(p_cities) + len(p_suburbs),
            "pending_cities": p_cities,
            "pending_suburbs": p_suburbs,
            "cities": cities,
            "approved_cities": approved_all,
            "provinces": PROVINCES,
        },
    )


@staff_required
@require_GET
def city_detail(request, pk):
    city = get_object_or_404(City, pk=pk, merged_into__isnull=True)
    suburbs = list(
        Suburb.objects.filter(city=city, merged_into__isnull=True)
        .annotate(live=Count("listings", filter=Q(listings__status="published"), distinct=True))
        .order_by("name")
    )
    return render(
        request,
        "manage/location_city.html",
        {
            "active": "locations",
            "page_title": city.name,
            "city": city,
            "province_name": PROVINCE_LABELS.get(city.province, ""),
            "suburbs": suburbs,
            "other_cities": City.objects.approved().exclude(pk=city.pk),
            "provinces": PROVINCES,
        },
    )


# ---- Actions ---------------------------------------------------------------------------

def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _city(request, name="city_id", approved=False):
    qs = City.objects.filter(merged_into__isnull=True)
    if approved:
        qs = qs.filter(is_approved=True)
    obj = qs.filter(pk=_int(request.POST.get(name))).first()
    if obj is None:
        raise Http404
    return obj


def _suburb(request, name="suburb_id", approved=False):
    qs = Suburb.objects.filter(merged_into__isnull=True).select_related("city")
    if approved:
        qs = qs.filter(is_approved=True)
    obj = qs.filter(pk=_int(request.POST.get(name))).first()
    if obj is None:
        raise Http404
    return obj


def _name(request, key="name", limit=80):
    return locations.clean_name(request.POST.get(key, ""))[:limit]


def _add_city(request):
    name, province = _name(request, limit=60), request.POST.get("province", "")
    if len(name) < 2 or province not in PROVINCE_LABELS:
        messages.error(request, "Enter the town or city name and choose its province.")
        return
    existing = locations.find_city(name)
    if existing:
        messages.error(request, f"{existing.name} already exists.")
        return
    city = City.objects.create(name=name, slug=locations._unique_slug(City, name), province=province, source="admin", sort_order=300)
    AuditLog.record("city", city.pk, "location_added", actor=request.user, note=name)
    messages.success(request, f"{name} added.")


def _approve_city(request):
    locations.approve_city(_city(request), actor=request.user)
    messages.success(request, "Town added to the site.")


def _merge_city(request):
    source, target = _city(request), _city(request, "target_id", approved=True)
    if source.pk == target.pk:
        messages.error(request, "Choose a different town to merge into.")
        return
    moved = locations.merge_city(source, target, actor=request.user)
    messages.success(request, f"{source.name} merged into {target.name} ({moved} listings moved).")


def _rename_city(request):
    city, name = _city(request), _name(request, limit=60)
    other = locations.find_city(name)
    if len(name) < 2 or (other and other.pk != city.pk):
        messages.error(request, "Enter a new name that is not already used.")
        return
    old, city.name = city.name, name
    city.save(update_fields=["name"])
    AuditLog.record("city", city.pk, "location_renamed", actor=request.user, note=f"{old} to {name}")
    messages.success(request, "Renamed.")


def _set_province(request):
    city, province = _city(request), request.POST.get("province", "")
    if province not in PROVINCE_LABELS:
        messages.error(request, "Choose a province.")
        return
    city.province = province
    city.save(update_fields=["province"])
    messages.success(request, "Province saved.")


def _toggle_city(request):
    city = _city(request)
    city.is_active = not city.is_active
    city.save(update_fields=["is_active"])
    AuditLog.record("city", city.pk, "location_shown" if city.is_active else "location_hidden", actor=request.user, note=city.name)
    messages.success(request, f"{city.name} is now {'shown' if city.is_active else 'hidden'}.")


def _add_suburbs(request):
    city = _city(request, approved=True)
    names = request.POST.get("names", "").splitlines()[:MAX_BULK]
    added, skipped = locations.add_suburbs_bulk(city, names, actor=request.user)
    msg = f"{added} suburb{'s' if added != 1 else ''} added to {city.name}."
    if skipped:
        msg += f" Already there: {', '.join(skipped[:8])}{'…' if len(skipped) > 8 else ''}."
    (messages.success if added else messages.error)(request, msg if added else "Nothing new to add. " + msg)


def _approve_suburb(request):
    locations.approve_suburb(_suburb(request), actor=request.user)
    messages.success(request, "Suburb added to the site.")


def _merge_suburb(request):
    source, target = _suburb(request), _suburb(request, "target_id", approved=True)
    if source.pk == target.pk:
        messages.error(request, "Choose a different suburb to merge into.")
        return
    moved = locations.merge_suburb(source, target, actor=request.user)
    messages.success(request, f"{source.name} merged into {target.name} ({moved} listings moved).")


def _rename_suburb(request):
    suburb, name = _suburb(request), _name(request)
    other = locations.find_suburb(suburb.city, name)
    if len(name) < 2 or (other and other.pk != suburb.pk):
        messages.error(request, "Enter a new name that is not already used in this town.")
        return
    old, suburb.name = suburb.name, name
    suburb.save(update_fields=["name"])
    AuditLog.record("suburb", suburb.pk, "location_renamed", actor=request.user, note=f"{old} to {name}")
    messages.success(request, "Renamed. Listing titles update the next time each listing is saved.")


def _toggle_suburb(request):
    suburb = _suburb(request)
    suburb.is_active = not suburb.is_active
    suburb.save(update_fields=["is_active"])
    AuditLog.record("suburb", suburb.pk, "location_shown" if suburb.is_active else "location_hidden", actor=request.user, note=str(suburb))
    messages.success(request, f"{suburb.name} is now {'shown' if suburb.is_active else 'hidden'}.")


ACTIONS = {
    "add_city": _add_city,
    "approve_city": _approve_city,
    "merge_city": _merge_city,
    "rename_city": _rename_city,
    "set_province": _set_province,
    "toggle_city": _toggle_city,
    "add_suburbs": _add_suburbs,
    "approve_suburb": _approve_suburb,
    "merge_suburb": _merge_suburb,
    "rename_suburb": _rename_suburb,
    "toggle_suburb": _toggle_suburb,
}


@staff_required
@require_POST
def act(request):
    handler = ACTIONS.get(request.POST.get("action", ""))
    if handler is None:
        messages.error(request, "That action is not available.")
        return redirect("manage:locations")
    try:
        handler(request)
    except ValueError as exc:
        messages.error(request, str(exc))
    city_id = _int(request.POST.get("back_city"))
    if city_id and City.objects.filter(pk=city_id, merged_into__isnull=True).exists():
        return redirect("manage:location_city", pk=city_id)
    return redirect("manage:locations")


@staff_required
@require_POST
def resolve_for_listing(request, pk):
    """Approve or merge the place a listing sits on, from the listing's review screen."""
    listing = get_object_or_404(Listing.objects.select_related("city", "suburb"), pk=pk)
    back = redirect("manage:review", pk=pk) if listing.status == "pending" else redirect("manage:detail", pk=pk)
    try:
        city = listing.city
        if not city.is_approved:
            if request.POST.get("city_action") == "merge":
                target = City.objects.approved().filter(pk=_int(request.POST.get("city_target"))).first()
                if target is None:
                    messages.error(request, "Choose the town it is the same as.")
                    return back
                locations.merge_city(city, target, actor=request.user)
                messages.success(request, f"Merged into {target.name}. Check the suburb below.")
                return back
            locations.approve_city(city, actor=request.user)
            if not listing.suburb.is_approved:
                locations.approve_suburb(listing.suburb, actor=request.user)
            messages.success(request, "Town and suburb added to the site.")
            return back
        suburb = listing.suburb
        if not suburb.is_approved:
            if request.POST.get("suburb_action") == "merge":
                target = Suburb.objects.approved().filter(city=city, pk=_int(request.POST.get("suburb_target"))).first()
                if target is None:
                    messages.error(request, "Choose the suburb it is the same as.")
                    return back
                locations.merge_suburb(suburb, target, actor=request.user)
                messages.success(request, f"Merged into {target.name}. The listing now uses it.")
            else:
                locations.approve_suburb(suburb, actor=request.user)
                messages.success(request, f"{suburb.name} added to {city.name}.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return back

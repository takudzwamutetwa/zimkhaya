import re
from decimal import Decimal
from urllib.parse import quote, quote_plus

from django.conf import settings
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Count, F, Max
from django.http import Http404, HttpResponse, JsonResponse
from django.utils.html import escape
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.core.models import SiteSettings
from apps.core.whatsapp import wa_link

from .constants import AMENITY_GROUP_LABELS, BUDGETS, SORTS
from . import locations
from .models import Amenity, Listing
from . import seo
from .search import apply_filters, chips, parse_params

REF_SLUG = re.compile(r"^(ZS-\d+)(?:-(.*))?$")
REF_ONLY = re.compile(r"^ZS-\d{1,9}$")
MAX_FAVOURITES = 50


def cards_queryset():
    """Published listings with what a card needs. Public views use only this and Listing.objects.public()."""
    return (
        Listing.objects.public()
        .select_related("suburb", "city", "owner__profile")
        .prefetch_related("images", "amenities")
    )


AMENITY_SECTIONS = [("water", "Water"), ("power", "Power"), ("parking", "Parking"), ("security", "Security"), ("", "Also included")]


def amenity_sections(amenities):
    """Group a listing's amenities for the detail page: [(heading, [amenity, ...])], empty groups left out."""
    known = {key for key, _ in AMENITY_SECTIONS if key}
    out = []
    for key, heading in AMENITY_SECTIONS:
        rows = [a for a in amenities if a.filter_group == key] if key else [a for a in amenities if a.filter_group not in known]
        if rows:
            out.append((heading, rows))
    return out


def similar_listings(listing, limit=4):
    """Other live places in the same town at a similar price, same suburb first."""
    low, high = listing.price_usd * Decimal("0.7"), listing.price_usd * Decimal("1.3")
    base = cards_queryset().exclude(pk=listing.pk).filter(city=listing.city, price_usd__gte=low, price_usd__lte=high)
    rows = list(base.filter(suburb=listing.suburb).order_by("-published_at", "-id")[:limit])
    if len(rows) < limit:
        rows += list(base.exclude(suburb=listing.suburb).order_by("-published_at", "-id")[: limit - len(rows)])
    return rows


def absolute_url(request, path):
    base = settings.SITE_URL
    return f"{base}{path}" if base else request.build_absolute_uri(path)


def popular_suburbs():
    """Suburbs with live listings, highest count first. Cached for 10 minutes."""
    data = cache.get("listings:popular_suburbs")
    if data is None:
        rows = (
            Listing.objects.public()
            .values("suburb__name", "suburb__slug", "city__name", "city__slug")
            .annotate(n=Count("id"))
            .order_by("-n", "suburb__name")[:8]
        )
        data = [
            {"name": r["suburb__name"], "slug": r["suburb__slug"], "city": r["city__name"], "city_slug": r["city__slug"], "n": r["n"]}
            for r in rows
        ]
        cache.set("listings:popular_suburbs", data, 600)
    return data if len(data) >= 3 else []


def popular_cities():
    """Cities with live listings, busiest first. Only shown once at least two cities have places."""
    data = cache.get("listings:popular_cities")
    if data is None:
        data = [{"name": c.name, "slug": c.slug, "n": c.n} for c in locations.cities_with_counts() if c.n][:8]
        cache.set("listings:popular_cities", data, 600)
    return data if len(data) >= 2 else []


HERO_PHOTO = "img/hero/hero.jpg"  # optional: drop a photo here and it becomes the home page hero


def _static_if_exists(path):
    from django.contrib.staticfiles.storage import staticfiles_storage

    try:
        return staticfiles_storage.url(path) if staticfiles_storage.exists(path) else ""
    except ValueError:  # manifest storage does not know the file yet (collectstatic not run)
        return ""


def _hero_photo_url():
    return _static_if_exists(HERO_PHOTO)


@require_GET
def home(request):
    site_settings = SiteSettings.load_cached()
    return render(
        request,
        "listings/home.html",
        {
            "page_title": "Houses, flats, cottages & rooms to rent in Zimbabwe",
            "meta_description": "Find rooms, cottages, flats and houses to rent in Harare, Bulawayo and across Zimbabwe. Every listing is checked by a person before it goes live. Free to browse.",
            "canonical": seo.absolute(request, "/"),
            "jsonld": [seo.ld_script(block) for block in seo.site_ld(request, site_settings)],
            "recent": list(cards_queryset().order_by("-published_at", "-id")[:8]),
            "popular": popular_suburbs(),
            "popular_cities": popular_cities(),
            "cities": locations.cities_with_counts(),
            "types": Listing.PropertyType.choices,
            "budgets": BUDGETS,
            "hero_photo": _hero_photo_url(),
            "hero_photo_small": _static_if_exists("img/hero/hero-800.jpg"),
        },
    )


def _filter_context(params):
    amenity_groups = [
        (key, label) for key, label in AMENITY_GROUP_LABELS.items()
    ]
    # Suburbs are listed for one city at a time. The city is the chosen one, or the city of a chosen suburb.
    city = None
    if params.city:
        city = locations.public_cities().filter(slug=params.city).first()
    elif params.suburbs:
        first = locations.public_suburbs().filter(slug__in=params.suburbs).select_related("city").first()
        city = first.city if first else None
    return {
        "cities": locations.cities_with_counts(),
        "selected_city": city,
        "suburbs": locations.suburbs_with_counts(city) if city else [],
        "types": Listing.PropertyType.choices,
        "scopes": Listing.Scope.choices,
        "amenity_groups": amenity_groups,
        "sorts": SORTS,
    }


def _place_name(params):
    """The heading for the results: the suburb and city, the city, or the whole country."""
    city = locations.public_cities().filter(slug=params.city).first() if params.city else None
    if len(params.suburbs) == 1:
        rows = locations.public_suburbs().filter(slug=params.suburbs[0]).select_related("city")
        if city:
            rows = rows.filter(city=city)
        suburb = rows.first()
        if suburb:
            return f"{suburb.name}, {suburb.city.name}"
    return city.name if city else "Zimbabwe"


def _results_context(params, per_page=None):
    qs = apply_filters(cards_queryset(), params)
    paginator = Paginator(qs, settings.LISTINGS_PER_PAGE)
    page = paginator.get_page(params.page)
    place = _place_name(params)
    ctx = {
        "params": params,
        "page": page,
        "count": paginator.count,
        "chips": chips(params),
        "hidden_pairs": params.pairs(skip="sort"),
        "base_qs": params.querystring(),
        "place": place,
        "heading": f"Rentals in {place}",
        "page_title": f"Rentals in {place}",
    }
    ctx.update(_filter_context(params))
    return ctx


@require_GET
def search(request):
    """The filter tool. Its many query-string pages are for people, so search engines are told to follow links but not index them.
    The clean /rentals/... pages are the ones that get indexed."""
    params = parse_params(request.GET)
    ctx = _results_context(params)
    ctx["robots"] = "noindex, follow"
    return render(request, "listings/search.html", ctx)


def _landing(request, kind, city=None, suburb=None, type_slug=""):
    get = request.GET.copy()
    implied = set()
    if city:
        get["city"] = city.slug
        implied.add(("city", city.slug))
    if suburb:
        get["suburb"] = suburb.slug
        implied.add(("suburb", suburb.slug))
    if type_slug:
        value = seo.TYPE_PAGES[type_slug][0]
        get["type"] = value
        implied.add(("type", value))
    params = parse_params(get)
    ctx = _results_context(params)

    crumbs = [("Rentals", reverse("listings:rentals"))]
    path = reverse("listings:rentals")
    if city:
        path = seo.city_url(city.slug)
        crumbs.append((city.name, path))
    if suburb:
        path = seo.place_url(city.slug, suburb.slug)
        crumbs.append((suburb.name, path))
    if type_slug:
        path = seo.place_url(city.slug, type_slug)
        crumbs.append((seo.TYPE_LABEL_BY_SLUG[type_slug], path))

    clean = not seo.strip_implied(params, implied)  # nothing beyond what the address already says
    live = apply_filters(Listing.objects.public(), params)
    stats = seo.landing_stats(live)
    name = suburb.name if suburb else seo.TYPE_LABEL_BY_SLUG.get(type_slug, city.name if city else "")
    title, heading, description = seo.landing_text(kind, name, city.name if city else "", stats)
    page = ctx["page"]

    extras = seo.strip_implied(params, implied)
    ctx["base_qs"] = extras
    if clean and not ctx["count"] or (clean and not apply_filters(seo.indexable_listings(), params).exists()):
        robots = "noindex, follow"  # an empty page, or one with only sample listings, is thin
    elif clean:
        robots = "index, follow"
    else:
        robots = "noindex, follow"
    canonical_path = path + (f"?page={page.number}" if clean and page.number > 1 else "")
    seo_title = title + (f" (page {page.number})" if page.number > 1 else "")
    base = SiteSettings.load_cached().site_name

    suburb_links, type_links, city_links = [], [], []
    if city:
        suburb_links = [s_ for s_ in locations.suburbs_with_counts(city) if s_.n and (not suburb or s_.pk != suburb.pk)][:16]
        present = {r["property_type"] for r in Listing.objects.public().filter(city=city).values("property_type").distinct()}
        type_links = [(slug, label) for slug, (value, label) in seo.TYPE_PAGES.items() if value in present and slug != type_slug]
    else:
        city_links = [c for c in locations.cities_with_counts() if c.n]

    ld = [seo.ld_script(seo.breadcrumb_ld(request, [("Home", "/")] + crumbs))]
    if clean and page.object_list:
        ld.append(seo.ld_script(seo.listing_list_ld(request, list(page.object_list))))

    ctx.update(
        {
            "heading": heading,
            "place": ctx["place"],
            "page_title": title,
            "seo_title": f"{seo_title} | {base}",
            "meta_description": description,
            "canonical": seo.absolute(request, canonical_path),
            "robots": robots,
            "crumbs": crumbs,
            "jsonld": ld,
            "landing": {
                "kind": kind,
                "name": name,
                "city": city,
                "suburb": suburb,
                "type_slug": type_slug,
                "stats": stats,
                "suburb_links": suburb_links,
                "type_links": type_links,
                "city_links": city_links,
            },
        }
    )
    return render(request, "listings/search.html", ctx)


@require_GET
def rentals(request):
    return _landing(request, "all")


@require_GET
def city_page(request, city):
    row = locations.public_cities().filter(slug=city).first()
    if not row:
        raise Http404
    return _landing(request, "city", city=row)


@require_GET
def place_page(request, city, segment):
    row = locations.public_cities().filter(slug=city).first()
    if not row:
        raise Http404
    if segment in seo.TYPE_PAGES:
        return _landing(request, "type", city=row, type_slug=segment)
    suburb = locations.public_suburbs(row).filter(slug=segment).first()
    if not suburb:
        raise Http404
    return _landing(request, "suburb", city=row, suburb=suburb)


@require_GET
def search_count(request):
    params = parse_params(request.GET)
    count = apply_filters(Listing.objects.public(), params).count()
    response = JsonResponse({"count": count})
    response["Cache-Control"] = "no-store"
    return response


def _split(ref_slug):
    match = REF_SLUG.match(ref_slug)
    if not match:
        raise Http404
    return match.group(1), (match.group(2) or "")


@require_GET
def detail(request, ref_slug):
    ref, slug = _split(ref_slug)
    listing = get_object_or_404(cards_queryset(), reference=ref)
    if ref_slug != listing.url_key:
        return redirect(listing.get_absolute_url(), permanent=True)
    if not (request.user.is_authenticated and request.user.is_staff):
        Listing.objects.filter(pk=listing.pk).update(view_count=F("view_count") + 1)

    keys = listing.amenity_keys
    url = absolute_url(request, listing.get_absolute_url())
    share_text = f"{listing.title} - US${listing.price_usd:.0f} / month, {listing.location_label}. {url}"
    cover = listing.cover
    amenities = list(listing.amenities.all())
    admin_wa = SiteSettings.load_cached().admin_whatsapp
    ctx = {
        "listing": listing,
        "images": list(listing.images.all()),
        "amenities": amenities,
        "amenity_sections": amenity_sections(amenities),
        "similar": similar_listings(listing),
        "whatsapp_url": wa_link(admin_wa, f"Hi ZimKhaya, I am interested in {listing.title} ({listing.reference}). {url}") if admin_wa else "",
        "maps_url": "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{listing.suburb.name}, {listing.city.name}, Zimbabwe"),
        "checked_on": listing.last_confirmed_at or listing.published_at,
        "has_parking": "parking" in keys,
        "has_wifi": "wifi" in keys,
        "share_url": wa_link("", share_text),
        "canonical": url,
        "og_image": absolute_url(request, cover.image_medium.url) if cover else "",
        "page_title": listing.title,
        "seo_title": f"{seo.listing_title(listing)} | {SiteSettings.load_cached().site_name}",
        "meta_description": seo.listing_description(listing, amenities),
        "robots": "noindex, follow" if listing.is_demo else "index, follow, max-image-preview:large",
        "jsonld": [
            seo.ld_script(seo.listing_ld(request, listing, list(listing.images.all()), amenities, url)),
            seo.ld_script(seo.breadcrumb_ld(request, [
                ("Home", "/"),
                (listing.city.name, seo.city_url(listing.city.slug)),
                (listing.suburb.name, seo.place_url(listing.city.slug, listing.suburb.slug)),
                (listing.title, listing.get_absolute_url()),
            ])),
        ],
        "enquire_url": reverse("contactrequests:request", args=[listing.url_key]) if listing.owner_id else reverse("enquiries:enquire", args=[listing.url_key]),
        "direct_requests": bool(listing.owner_id),
        "lister_label": listing.owner.profile.public_label if listing.owner_id and hasattr(listing.owner, "profile") else "",
        "report_url": reverse("enquiries:report", args=[listing.url_key]),
    }
    return render(request, "listings/detail.html", ctx)


@require_GET
def favourites(request):
    return render(request, "listings/favourites.html", {"page_title": "Saved places"})


@require_GET
def favourites_cards(request):
    raw = request.GET.get("refs", "")
    refs = []
    for item in raw.split(",")[:MAX_FAVOURITES]:
        item = item.strip().upper()
        if REF_ONLY.match(item) and item not in refs:
            refs.append(item)
    found = {l.reference: l for l in cards_queryset().filter(reference__in=refs)}
    listings = [found[r] for r in refs if r in found]
    response = render(request, "listings/_card_grid.html", {"listings": listings})
    response["Cache-Control"] = "no-store"
    return response


# ---- Placeholders for later modules -------------------------------------

def _stub(request, title, body, status=200):
    return render(request, "pages/stub.html", {"page_title": title, "stub_body": body}, status=status)


@require_GET
def sitemap(request):
    """Clean landing pages and live listings (with photos). Sample listings and empty places are left out."""
    from xml.sax.saxutils import escape as xml_escape

    base = seo.base_url(request)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">',
    ]

    def add(path, lastmod=None, images=()):
        row = f"<url><loc>{xml_escape(base + path)}</loc>"
        if lastmod:
            row += f"<lastmod>{lastmod:%Y-%m-%d}</lastmod>"
        for img in images:
            row += f"<image:image><image:loc>{xml_escape(base + img)}</image:loc></image:image>"
        out.append(row + "</url>")

    for path in ["/", "/rentals/", "/for-agents/", "/help/", "/safety/", "/privacy/", "/terms/"]:
        add(path)

    places = {}
    rows = (
        seo.indexable_listings()
        .values("city__slug", "suburb__slug", "property_type")
        .annotate(last=Max("updated_at"))
    )
    for r in rows:
        paths = [seo.city_url(r["city__slug"]), seo.place_url(r["city__slug"], r["suburb__slug"])]
        slug = seo.TYPE_SLUG_BY_VALUE.get(r["property_type"])
        if slug:
            paths.append(seo.place_url(r["city__slug"], slug))
        for path in paths:
            places[path] = max(places.get(path, r["last"]), r["last"])
    for path in sorted(places):
        add(path, places[path])

    listings = seo.indexable_listings().select_related("city", "suburb").prefetch_related("images").order_by("-published_at", "-id")
    for listing in listings:
        add(listing.get_absolute_url(), listing.updated_at, [i.image_large.url for i in list(listing.images.all())[:8]])
    out.append("</urlset>")
    response = HttpResponse("\n".join(out), content_type="application/xml")
    response["Cache-Control"] = "public, max-age=3600"
    return response

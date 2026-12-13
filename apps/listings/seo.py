"""Search-engine helpers: absolute URLs, JSON-LD, landing-page stats, titles and descriptions.

Sample (demo) listings are never indexed or put in the sitemap.
"""
import json
from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Avg, Count, Max, Min
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.text import Truncator

from .models import Listing

# URL slug -> (Listing.PropertyType value, plural label)
TYPE_PAGES = {
    "rooms": ("room", "Rooms"),
    "cottages": ("cottage", "Cottages"),
    "flats": ("flat", "Flats"),
    "houses": ("house", "Houses"),
    "boarding-houses": ("boarding_house", "Boarding houses"),
}
TYPE_SLUG_BY_VALUE = {value: slug for slug, (value, _label) in TYPE_PAGES.items()}
TYPE_LABEL_BY_SLUG = {slug: label for slug, (_value, label) in TYPE_PAGES.items()}
DEFAULT_OG_IMAGE = "img/og-default.jpg"

_JSON_ESCAPES = {ord(">"): "\\u003E", ord("<"): "\\u003C", ord("&"): "\\u0026", 0x2028: "\\u2028", 0x2029: "\\u2029"}


def base_url(request):
    return settings.SITE_URL or request.build_absolute_uri("/").rstrip("/")


def absolute(request, path):
    return f"{base_url(request)}{path}"


def ld_script(data):
    """A <script type="application/ld+json"> block. A data block is not executed, so the script CSP does not apply."""
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).translate(_JSON_ESCAPES)
    return mark_safe(f'<script type="application/ld+json">{body}</script>')


def indexable_listings():
    return Listing.objects.public().filter(is_demo=False)


def city_url(city_slug):
    return reverse("listings:city", args=[city_slug])


def place_url(city_slug, segment):
    return reverse("listings:place", args=[city_slug, segment])


def breadcrumb_ld(request, crumbs):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": absolute(request, path)}
            for i, (name, path) in enumerate(crumbs, 1)
        ],
    }


def money(value):
    value = Decimal(value)
    return f"US${int(value):,}" if value == value.to_integral_value() else f"US${value:,.2f}"


def clip(text, limit=158):
    return Truncator(" ".join((text or "").split())).chars(limit)


# ---- listing page ---------------------------------------------------------------------------------------------

def listing_title(listing):
    title = listing.title
    place = f", {listing.city.name}" if listing.city.name.lower() not in title.lower() else ""
    return f"To rent: {title}{place} - {money(listing.price_usd)}/month"


def listing_description(listing, amenities):
    bits = [f"{listing.title} to rent in {listing.location_label} for {money(listing.price_usd)} a month."]
    beds = "bedsitter" if listing.bedrooms == 0 else f"{listing.bedrooms} bed"
    facts = [beds, f"{listing.bathrooms} bath"]
    if listing.furnished:
        facts.append("furnished")
    bits.append(", ".join(facts).capitalize() + ".")
    extra = [a.label for a in amenities[:3]]
    if extra:
        bits.append(", ".join(extra) + ".")
    return clip(" ".join(bits), 158)


def listing_ld(request, listing, images, amenities, url):
    kind = {"house": "House", "flat": "Apartment", "cottage": "House", "room": "Room", "boarding_house": "Accommodation"}
    about = {
        "@type": kind.get(listing.property_type, "Accommodation"),
        "name": listing.title,
        "numberOfBedrooms": listing.bedrooms,
        "numberOfBathroomsTotal": listing.bathrooms,
        "petsAllowed": None,
        "address": {
            "@type": "PostalAddress",
            "addressLocality": listing.suburb.name,
            "addressRegion": listing.city.name,
            "addressCountry": "ZW",
        },
    }
    about.pop("petsAllowed")
    if listing.furnished:
        about["amenityFeature"] = [{"@type": "LocationFeatureSpecification", "name": "Furnished", "value": True}]
    feats = [{"@type": "LocationFeatureSpecification", "name": a.label, "value": True} for a in amenities]
    if feats:
        about.setdefault("amenityFeature", []).extend(feats)
    photos = [absolute(request, img.image_large.url) for img in images[:8]]
    data = {
        "@context": "https://schema.org",
        "@type": "RealEstateListing",
        "name": listing.title,
        "url": url,
        "description": clip(listing.description, 300),
        "datePosted": (listing.published_at or listing.created_at).date().isoformat(),
        "dateModified": listing.updated_at.date().isoformat(),
        "about": about,
        "offers": {
            "@type": "Offer",
            "price": f"{listing.price_usd:.2f}",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
            "priceSpecification": {
                "@type": "UnitPriceSpecification",
                "price": f"{listing.price_usd:.2f}",
                "priceCurrency": "USD",
                "unitCode": "MON",
                "unitText": "month",
            },
        },
    }
    if photos:
        data["image"] = photos
    return data


# ---- landing pages (city, suburb, type) -------------------------------------------------------------------------

def landing_stats(qs):
    """Honest numbers from the live listings: range, and averages by bedroom count when there are at least two."""
    agg = qs.aggregate(n=Count("id"), low=Min("price_usd"), high=Max("price_usd"), avg=Avg("price_usd"), newest=Max("updated_at"))
    if not agg["n"]:
        return {"n": 0}
    by_beds = []
    for label, flt in (("Bedsitter", {"bedrooms": 0}), ("1 bedroom", {"bedrooms": 1}), ("2 bedrooms", {"bedrooms": 2}),
                       ("3 bedrooms", {"bedrooms": 3}), ("4+ bedrooms", {"bedrooms__gte": 4})):
        row = qs.filter(**flt).aggregate(n=Count("id"), avg=Avg("price_usd"))
        if row["n"] >= 2:
            by_beds.append({"label": label, "n": row["n"], "avg": round(row["avg"])})
    types = {r["property_type"]: r["n"] for r in qs.values("property_type").annotate(n=Count("id"))}
    return {"n": agg["n"], "low": agg["low"], "high": agg["high"], "avg": round(agg["avg"]), "by_beds": by_beds,
            "types": types, "newest": agg["newest"]}


def landing_text(kind, name, city_name, stats):
    """(title, heading, description) for a landing page. name is the suburb, city or type label."""
    if kind == "suburb":
        place = f"{name}, {city_name}"
        title = f"Houses, flats & rooms to rent in {place}"
        heading = f"Rentals in {place}"
    elif kind == "type":
        place = city_name
        title = f"{name} to rent in {city_name}"
        heading = f"{name} to rent in {city_name}"
    elif kind == "city":
        place = city_name
        title = f"Houses, flats & rooms to rent in {city_name}"
        heading = f"Rentals in {city_name}"
    else:
        place = "Zimbabwe"
        title = "Houses, flats, cottages & rooms to rent in Zimbabwe"
        heading = "Rentals in Zimbabwe"
    if stats.get("n"):
        noun = name.lower() if kind == "type" else "places"
        if stats["low"] == stats["high"]:
            price = f"at {money(stats['low'])} a month"
        else:
            price = f"from {money(stats['low'])} to {money(stats['high'])} a month"
        desc = (f"{stats['n']} {noun if stats['n'] != 1 else noun.rstrip('s')} to rent in {place}, {price}. "
                "Every listing is checked by a person before it goes live. Free to browse, no account needed.")
    else:
        desc = f"Rentals in {place}. New places are added every week. Free to browse, no account needed."
    return title, heading, clip(desc, 160)


def listing_list_ld(request, listings):
    return {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "url": absolute(request, l.get_absolute_url())}
            for i, l in enumerate(listings, 1)
        ],
    }


def site_ld(request, site):
    base = base_url(request)
    return [
        {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": site.site_name,
            "url": base + "/",
            "logo": base + "/static/img/icons/icon-512.png",
            "description": "Rooms, cottages, flats and houses to rent in Zimbabwe, each checked by a person before it goes live.",
            "areaServed": {"@type": "Country", "name": "Zimbabwe"},
        },
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": site.site_name,
            "url": base + "/",
            "inLanguage": "en-ZW",
            "potentialAction": {
                "@type": "SearchAction",
                "target": {"@type": "EntryPoint", "urlTemplate": base + "/search/?q={search_term_string}"},
                "query-input": "required name=search_term_string",
            },
        },
    ]


def strip_implied(params, implied):
    """Querystring for pagination on a landing page, leaving out what the path already says."""
    pairs = [(k, v) for k, v in params.pairs() if (k, str(v)) not in implied]
    return urlencode(pairs)

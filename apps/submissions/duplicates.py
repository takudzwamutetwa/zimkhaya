"""Duplicate detection (document 04, section 8). Flags a listing for the admin; never blocks a submission."""
import re

from apps.listings.models import Listing, ListingImage

INACTIVE = ["rejected", "archived"]


def normalise_address(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def find_duplicate(listing):
    """Return (other_listing, note) or (None, ""). Call after the photos are attached."""
    others = Listing.objects.exclude(status__in=INACTIVE).exclude(pk=listing.pk)

    match = others.filter(
        lister_phone=listing.lister_phone,
        suburb=listing.suburb,
        property_type=listing.property_type,
        bedrooms=listing.bedrooms,
    ).first()
    if match:
        return match, f"Same phone, suburb, type and bedrooms as {match.reference}"

    checksums = [c for c in listing.images.values_list("checksum", flat=True) if c]
    if checksums:
        image = (
            ListingImage.objects.filter(checksum__in=checksums)
            .exclude(listing=listing)
            .exclude(listing__status__in=INACTIVE)
            .select_related("listing")
            .first()
        )
        if image:
            return image.listing, f"Same photo as {image.listing.reference}"

    address = normalise_address(listing.address_private)
    if address:
        for pk, stored in others.exclude(address_private="").values_list("pk", "address_private"):
            if normalise_address(stored) == address:
                other = Listing.objects.get(pk=pk)
                return other, f"Same address as {other.reference}"
    return None, ""


def apply_duplicate_flag(listing):
    other, note = find_duplicate(listing)
    listing.possible_duplicate_of = other
    listing.duplicate_note = note[:200]
    listing.save(update_fields=["possible_duplicate_of", "duplicate_note", "updated_at"])
    return other

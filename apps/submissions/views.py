import hashlib
import secrets

from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.core.models import AuditLog, SiteSettings
from apps.core.ratelimit import client_ip, over_limit, rate_limit, record
from apps.core.whatsapp import wa_link
from apps.listings.images import attach_image
from apps.listings.models import Listing, ListingImage

from .duplicates import apply_duplicate_flag
from .forms import ListingForm
from .notifications import notify_admin_new_listing
from .photos import MAX_PHOTOS, process_uploads

LISTER_LABEL = "lister via manage link"
IP_HOURLY, IP_DAILY, PHONE_DAILY = 3, 6, 3


def _private(response):
    """Pages that carry a manage link must not be cached, indexed or leak the URL in a Referer header."""
    response["Referrer-Policy"] = "same-origin"  # not no-referrer: that makes browsers send "Origin: null" on same-site POSTs and Django rejects them (CSRF 403)
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


def _phone_key(phone):
    return "submit-p:" + hashlib.sha256(phone.encode()).hexdigest()[:24]


def _rate_limited(request):
    response = render(request, "pages/rate_limited.html", status=429)
    response["Retry-After"] = "3600"
    return response


def _absolute(request, path):
    from django.conf import settings

    return f"{settings.SITE_URL}{path}" if settings.SITE_URL else request.build_absolute_uri(path)


# ---- Public submission -----------------------------------------------------

@never_cache
@rate_limit("submit-try", 20, 3600)
@require_http_methods(["GET", "POST"])
def submit(request):
    if request.method == "GET":
        return _render_submit(request, ListingForm(initial=_account_initial(request.user)), [])

    form = ListingForm(request.POST)
    files = request.FILES.getlist("photos")
    ip = client_ip(request)

    if form.data.get("website_url", "").strip():  # honeypot: look successful, save nothing
        record(f"submit-h:{ip}", 3600)
        record(f"submit-d:{ip}", 86400)
        fake_ref = f"ZS-{secrets.randbelow(9000) + 1000}"
        request.session["new_listing"] = {"ref": fake_ref, "token": secrets.token_urlsafe(32)}
        return redirect("submissions:thanks", ref=fake_ref)

    valid = form.is_valid()
    if valid:
        phone = form.cleaned_data["lister_phone"]
        if over_limit(f"submit-h:{ip}", IP_HOURLY) or over_limit(f"submit-d:{ip}", IP_DAILY) or over_limit(_phone_key(phone), PHONE_DAILY):
            return _rate_limited(request)

    processed, photo_errors = process_uploads(files)
    if not valid or photo_errors:
        return _render_submit(request, form, photo_errors)

    now = timezone.now()
    with transaction.atomic():
        listing = form.save(commit=False)
        listing.title = ""  # generated from the details
        listing.city = listing.suburb.city
        listing.status = Listing.Status.PENDING
        listing.authority_confirmed_at = now
        listing.terms_accepted_at = now
        listing.submitted_at = now
        _attach_owner(listing, request.user)
        listing.save()
        form.save_m2m()
        for order, image in enumerate(processed):
            attach_image(listing, image, sort_order=order)
        token = listing.issue_manage_token()
        apply_duplicate_flag(listing)
        AuditLog.record("listing", listing.pk, "submitted", actor_label="lister", to_value="pending")

    record(f"submit-h:{ip}", 3600)
    record(f"submit-d:{ip}", 86400)
    record(_phone_key(listing.lister_phone), 86400)
    notify_admin_new_listing(listing)

    request.session["new_listing"] = {"ref": listing.reference, "token": token}
    return redirect("submissions:thanks", ref=listing.reference)


def _account_profile(user):
    if user.is_authenticated and not user.is_staff:
        return getattr(user, "profile", None)
    return None


def _account_initial(user):
    """A signed-in owner or agent does not retype their own details."""
    profile = _account_profile(user)
    if profile is None:
        return None
    return {"lister_name": profile.display_name, "lister_phone": profile.phone, "lister_email": user.email, "lister_role": profile.role}


def _attach_owner(listing, user):
    """Link the listing to the signed-in account so its requests reach that owner or agent."""
    profile = _account_profile(user)
    if profile is not None:
        listing.owner = user
        listing.lister_role = profile.role


def _render_submit(request, form, photo_errors):
    form.decorate()
    error_items = _error_items(form, photo_errors)
    response = render(
        request,
        "submissions/form.html",
        {
            "form": form,
            "photo_errors": photo_errors,
            "error_items": error_items,
            "editing": False,
            "existing_images": [],
            "max_photos": MAX_PHOTOS,
            "page_title": "List your rental property for free",
            "meta_description": "List a room, cottage, flat or house to rent in Zimbabwe. It is free, takes a few minutes, and a person checks it before it goes live.",
        },
    )
    return _private(response)


def _error_items(form, photo_errors):
    items = []
    for name, errors in form.errors.items():
        if name in form.fields:
            items.append((f"id_{name}", form.fields[name].label or name, errors[0]))
        else:
            items.append(("", "", errors[0]))
    for message in photo_errors:
        items.append(("id_photos", "Photos", message))
    return items


@never_cache
@require_http_methods(["GET"])
def thanks(request, ref):
    token = ""
    data = request.session.get("new_listing")
    if data and data.get("ref") == ref:
        token = data.get("token", "")
        del request.session["new_listing"]  # shown once
    manage_url = _absolute(request, reverse("submissions:manage", args=[token])) if token else ""
    site = SiteSettings.load_cached()
    save_text = f"My private ZimKhaya link for listing {ref}: {manage_url}" if manage_url else ""
    response = render(
        request,
        "submissions/thanks.html",
        {
            "ref": ref,
            "manage_url": manage_url,
            "save_link": wa_link("", save_text) if manage_url else "",
            "lost_link_url": wa_link(site.admin_whatsapp, f"Hi ZimKhaya, I need a new private link for listing {ref}.") if site.admin_whatsapp else "",
            "page_title": "Thank you",
        },
    )
    return _private(response)


# ---- Lister manage link ----------------------------------------------------

def _admin_message(listing):
    row = AuditLog.objects.filter(
        object_type="listing", object_id=listing.pk, action__in=["changes_requested", "rejected"]
    ).first()
    return row.note if row else ""


def _lookup(token):
    return (
        Listing.objects.filter(manage_token_hash=Listing.hash_token(token))
        .select_related("suburb", "city")
        .prefetch_related("images", "amenities")
        .first()
    )


def _can_reconfirm(listing):
    return listing.status == Listing.Status.PUBLISHED or (
        listing.status == Listing.Status.PAUSED and listing.pause_reason == "auto_unconfirmed"
    )


@never_cache
@rate_limit("manage", 30, 3600, methods=("GET", "POST"))
@require_http_methods(["GET", "POST"])
def manage(request, token):
    listing = _lookup(token)
    if listing is None:
        return _private(render(request, "submissions/manage_invalid.html", {"page_title": "Link not valid"}, status=404))

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "reconfirm" and _can_reconfirm(listing):
            listing.reconfirm(actor_label=LISTER_LABEL)
            messages.success(request, "Thank you. We have updated the date your listing was last confirmed.")
            return redirect("submissions:manage", token=token)
        if action == "rented" and listing.status == Listing.Status.PUBLISHED:
            listing.transition("rented", actor_label=LISTER_LABEL)
            messages.success(request, "Thank you. Your listing is marked as rented and is no longer shown.")
            return redirect("submissions:manage", token=token)
        if action == "resubmit" and listing.status == Listing.Status.CHANGES_REQUESTED:
            return _resubmit(request, listing, token)
        messages.error(request, "That action is not available for this listing right now.")
        return redirect("submissions:manage", token=token)

    return _render_manage(request, listing, token)


def _render_manage(request, listing, token, form=None, photo_errors=None):
    site = SiteSettings.load_cached()
    editing = listing.status == Listing.Status.CHANGES_REQUESTED
    if editing and form is None:
        form = ListingForm(instance=listing, editing=True)
    photo_errors = photo_errors or []
    if form is not None:
        form.decorate()
    change_text = render_to_string("messages/lister_request_change.txt", {"listing": listing}).strip()
    ctx = {
        "listing": listing,
        "token": token,
        "admin_message": _admin_message(listing) if listing.status in ("changes_requested", "rejected") else "",
        "can_reconfirm": _can_reconfirm(listing),
        "change_url": wa_link(site.admin_whatsapp, change_text + " ") if site.admin_whatsapp else "",
        "editing": editing,
        "form": form,
        "photo_errors": photo_errors,
        "error_items": _error_items(form, photo_errors) if form is not None and (form.errors or photo_errors) else [],
        "existing_images": list(listing.images.all()) if editing else [],
        "max_photos": MAX_PHOTOS,
        "public_url": listing.get_absolute_url(),
        "page_title": "Manage my listing",
    }
    return _private(render(request, "submissions/manage.html", ctx))


def _resubmit(request, listing, token):
    form = ListingForm(request.POST, instance=listing, editing=True)
    remove_ids = {int(v) for v in request.POST.getlist("remove_photo") if v.isdigit()}
    existing = list(listing.images.all())
    kept = [img for img in existing if img.pk not in remove_ids]
    files = request.FILES.getlist("photos")

    valid = form.is_valid()
    processed, photo_errors = process_uploads(files, existing_count=len(kept))
    if not valid or photo_errors:
        return _render_manage(request, listing, token, form=form, photo_errors=photo_errors)

    with transaction.atomic():
        edited = form.save(commit=False)
        edited.title = ""
        edited.city = edited.suburb.city
        edited.save()
        form.save_m2m()
        ListingImage.objects.filter(listing=edited, pk__in=remove_ids).delete()
        for order, img in enumerate(kept):
            if img.sort_order != order:
                img.sort_order = order
                img.save(update_fields=["sort_order"])
        for offset, image in enumerate(processed):
            attach_image(edited, image, sort_order=len(kept) + offset)
        edited.transition("pending", actor_label=LISTER_LABEL, note="Resubmitted after changes")
        apply_duplicate_flag(edited)
    notify_admin_new_listing(edited, resubmitted=True)
    messages.success(request, "Thank you. Your changes were sent and your listing is waiting for review again.")
    return redirect("submissions:manage", token=token)

import hashlib
import re
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.core import totp as totp_codes
from apps.core.models import AuditLog, SiteSettings, StaffTotp
from apps.core.phone import normalise_phone, whatsapp_digits
from apps.core.ratelimit import client_ip, over_limit, record
from apps.core.whatsapp import wa_link
from apps.enquiries.models import Enquiry, Report
from apps.listings.freshness import stale_listings
from apps.listings.images import attach_image
from apps.listings.models import InvalidTransition, Listing, ListingImage

from apps.submissions.duplicates import apply_duplicate_flag
from apps.submissions.photos import MAX_PHOTOS, process_uploads

from . import twofactor
from .decorators import staff_required, superuser_required
from .forms import AdminListingForm, SettingsForm, StaffAuthenticationForm
from .location_views import listing_location_review, location_is_public

PAGE_SIZE = 25
LOGIN_FAILS, LOGIN_WINDOW = 5, 15 * 60


# ---- Login -----------------------------------------------------------------

def _user_key(username):
    return "login-user:" + hashlib.sha256(username.strip().lower().encode()).hexdigest()[:24]


class StaffLoginView(LoginView):
    template_name = "manage/login.html"
    authentication_form = StaffAuthenticationForm
    redirect_authenticated_user = True
    extra_context = {"page_title": "Staff sign in"}

    def post(self, request, *args, **kwargs):
        ip = client_ip(request)
        username = request.POST.get("username", "")[:150]
        if over_limit(f"login-ip:{ip}", LOGIN_FAILS) or (username and over_limit(_user_key(username), LOGIN_FAILS)):
            response = render(request, "pages/rate_limited.html", status=429)
            response["Retry-After"] = str(LOGIN_WINDOW)
            return response
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        record(f"login-ip:{client_ip(self.request)}", LOGIN_WINDOW)
        username = self.request.POST.get("username", "")[:150]
        if username:
            record(_user_key(username), LOGIN_WINDOW)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(f"rl:login-ip:{client_ip(self.request)}")
        cache.delete("rl:" + _user_key(form.get_user().get_username()))
        return super().form_valid(form)


@never_cache
@require_http_methods(["GET", "POST"])
def verify(request):
    """Second step of staff sign-in: the 6-digit code from the authenticator app."""
    user = request.user
    if not (user.is_authenticated and user.is_active and user.is_staff):
        return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
    target = twofactor.safe_next(request)
    if twofactor.verified(request):
        return redirect(target)
    enrolment = StaffTotp.objects.filter(user=user, confirmed_at__isnull=False).first()
    error = ""
    if request.method == "POST" and enrolment:
        key = f"otp:{user.pk}"
        if over_limit(key, LOGIN_FAILS):
            response = render(request, "pages/rate_limited.html", status=429)
            response["Retry-After"] = str(LOGIN_WINDOW)
            return response
        step = totp_codes.verify(enrolment.secret, request.POST.get("code", ""), enrolment.last_step)
        if step and StaffTotp.objects.filter(pk=enrolment.pk, last_step__lt=step).update(last_step=step):
            twofactor.mark_verified(request)
            cache.delete("rl:" + key)
            return redirect(target)
        record(key, LOGIN_WINDOW)
        error = "That code was not right, or it was already used. Wait for the next code and try again."
    response = render(request, "manage/verify.html", {"page_title": "Two-step check", "enrolled": bool(enrolment), "error": error, "next": target})
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


# ---- Helpers -----------------------------------------------------------------

def _absolute(request, path):
    return f"{settings.SITE_URL}{path}" if settings.SITE_URL else request.build_absolute_uri(path)


def _with_photos(qs):
    return qs.select_related("suburb", "city", "possible_duplicate_of").prefetch_related("images")


def _mark_inline(listings):
    """Inline Approve needs a photo and no duplicate flag (FR-A3)."""
    for listing in listings:
        listing.can_inline = listing.cover is not None and listing.possible_duplicate_of_id is None
    return listings


def _latest_note(listing, actions):
    row = AuditLog.objects.filter(object_type="listing", object_id=listing.pk, action__in=actions).first()
    return row.note if row else ""


def _msg(template, **ctx):
    return render_to_string(f"messages/{template}.txt", ctx).strip()


def _wa_buttons(request, listing):
    """Prefilled WhatsApp messages to the lister that make sense for the listing's current status."""
    number = whatsapp_digits(listing.lister_phone)
    base = {"listing": listing, "name": listing.lister_name, "ref": listing.reference}
    buttons = []
    if listing.status == "published":
        buttons.append(("Tell the lister it is live", _msg("lister_approved", **base, listing_url=_absolute(request, listing.get_absolute_url()))))
        buttons.append(("Ask the lister to reconfirm", _msg("lister_reconfirm", **base)))
    elif listing.status == "changes_requested":
        buttons.append(("Send the requested changes", _msg("lister_changes_requested", **base, message=_latest_note(listing, ["changes_requested"]))))
    elif listing.status == "rejected":
        buttons.append(("Send the reason", _msg("lister_rejected", **base, message=_latest_note(listing, ["rejected"]))))
    elif listing.status == "paused":
        buttons.append(("Ask the lister to reconfirm", _msg("lister_reconfirm", **base)))
    buttons.append(("Message the lister", _msg("lister_generic", **base)))
    return [(label, wa_link(number, text)) for label, text in buttons]


def _back(request, listing):
    target = request.POST.get("next", "")
    if target.startswith("/" + settings.MANAGE_PREFIX) and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect("manage:detail", pk=listing.pk)


def phone_search_q(q, field):
    """Q object matching a phone number typed in any common format, or None when q is not phone-like."""
    cond = None
    normalised = normalise_phone(q)
    if normalised:
        cond = Q(**{field: normalised})
    digits = re.sub(r"\D", "", q)
    digits = digits[1:] if digits.startswith("0") else digits
    digits = digits[3:] if digits.startswith("263") else digits
    if len(digits) >= 4:
        extra = Q(**{f"{field}__contains": digits})
        cond = extra if cond is None else cond | extra
    return cond


def _text(request, name, limit=1000):
    return request.POST.get(name, "").strip()[:limit]


# ---- Dashboard and queues ----------------------------------------------------------

@staff_required
@require_GET
def dashboard(request):
    by_status = dict(Listing.objects.values_list("status").annotate(n=Count("id")))
    today_start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    recent = _mark_inline(list(_with_photos(Listing.objects.filter(status="pending")).order_by("-submitted_at")[:8]))
    return render(
        request,
        "manage/dashboard.html",
        {
            "active": "dashboard",
            "page_title": "Dashboard",
            "published": by_status.get("published", 0),
            "pending": by_status.get("pending", 0),
            "paused": by_status.get("paused", 0),
            "changes": by_status.get("changes_requested", 0),
            "enquiries_today": Enquiry.objects.filter(created_at__gte=today_start).count(),
            "enquiries_new": Enquiry.objects.filter(status=Enquiry.Status.NEW).count(),
            "reports_open": Report.objects.filter(status=Report.Status.OPEN).count(),
            "needs_reconfirm": stale_listings(SiteSettings.load_cached().reconfirm_flag_days).count(),
            "recent": recent,
        },
    )


@staff_required
@require_GET
def pending(request):
    qs = _with_photos(Listing.objects.filter(status="pending")).order_by("submitted_at", "id")
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    _mark_inline(list(page.object_list))
    return render(request, "manage/pending.html", {"active": "pending", "page_title": "Pending listings", "page": page})


@staff_required
@require_GET
def properties(request):
    qs = _with_photos(Listing.objects.all())
    status = request.GET.get("status", "")
    if status in dict(Listing.Status.choices):
        qs = qs.filter(status=status)
    else:
        status = ""
    q = request.GET.get("q", "").strip()[:80]
    if q:
        cond = (
            Q(reference__icontains=q) | Q(suburb__name__icontains=q) | Q(lister_name__icontains=q) | Q(title__icontains=q)
        )
        phone_cond = phone_search_q(q, "lister_phone")
        if phone_cond is not None:
            cond |= phone_cond
        qs = qs.filter(cond)
    qs = qs.order_by("-created_at", "-id")
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    keep = urlencode([(k, v) for k, v in (("status", status), ("q", q)) if v])
    return render(
        request,
        "manage/properties.html",
        {
            "active": "properties",
            "page_title": "Properties",
            "page": page,
            "status": status,
            "q": q,
            "statuses": Listing.Status.choices,
            "keep": keep,
            "count": page.paginator.count,
        },
    )


# ---- One listing -------------------------------------------------------------------

def _detail_response(request, pk):
    listing = get_object_or_404(_with_photos(Listing.objects.all()), pk=pk)
    reissued = request.session.get("reissued")
    manage_url, reissue_wa = "", ""
    if reissued and reissued.get("id") == listing.pk:
        manage_url = _absolute(request, reverse("submissions:manage", args=[reissued["token"]]))
        reissue_wa = wa_link(
            whatsapp_digits(listing.lister_phone),
            _msg("lister_new_link", name=listing.lister_name, ref=listing.reference, manage_url=manage_url),
        )
        del request.session["reissued"]  # shown once
    images = list(listing.images.all())
    trail = AuditLog.objects.filter(object_type="listing", object_id=listing.pk)[:40]
    return render(
        request,
        "manage/detail.html",
        {
            "active": "pending" if listing.status == "pending" else "properties",
            "page_title": f"{listing.reference} {listing.title}",
            "listing": listing,
            "images": images,
            "has_photo": bool(images),
            "trail": trail,
            "wa_buttons": _wa_buttons(request, listing),
            "lister_tel": normalise_phone(listing.lister_phone) or listing.lister_phone,
            "manage_url": manage_url,
            "reissue_wa": reissue_wa,
            "public_url": listing.get_absolute_url() if listing.status == "published" else "",
            "can_inline": bool(images) and listing.possible_duplicate_of_id is None,
            "enquiries": list(listing.enquiries.all()[:10]),
            "loc_review": listing_location_review(listing),
        },
    )


@staff_required
@require_GET
def review(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    if listing.status != "pending":
        return redirect("manage:detail", pk=pk)
    return _detail_response(request, pk)


@staff_required
@require_GET
def detail(request, pk):
    return _detail_response(request, pk)


# ---- Actions -------------------------------------------------------------------------

def _approve(request, listing):
    if request.POST.get("inline") and listing.possible_duplicate_of_id:
        messages.error(request, "This listing has a possible duplicate. Open Review and check it first.")
        return
    if not location_is_public(listing):
        messages.error(request, "This listing is on a new place that has not been added yet. Add it or merge it in the Location box first.")
        return
    listing.transition("published", actor=request.user)
    messages.success(request, f"{listing.reference} is now live. You can message the lister below.")


def _request_changes(request, listing):
    message = _text(request, "message")
    listing.transition("changes_requested", actor=request.user, note=message)
    messages.success(request, "Changes requested. The lister will see your message on their private page. You can also send it on WhatsApp below.")


def _reject(request, listing):
    listing.transition("rejected", actor=request.user, note=_text(request, "message"))
    messages.success(request, "Listing rejected. You can send the reason on WhatsApp below.")


def _simple(to, success, with_note=False):
    def handler(request, listing):
        listing.transition(to, actor=request.user, note=_text(request, "message") if with_note else "")
        messages.success(request, success)

    return handler


def _pause(request, listing):
    listing.transition("paused", actor=request.user, note=_text(request, "message"), pause_reason="admin")
    messages.success(request, "Listing paused. It is hidden from the website.")


def _reconfirm(request, listing):
    listing.reconfirm(actor=request.user)
    messages.success(request, "Availability confirmed as of today.")


def _reissue(request, listing):
    token = listing.issue_manage_token()
    AuditLog.record("listing", listing.pk, "link_reissued", actor=request.user, note="The old private link no longer works")
    request.session["reissued"] = {"id": listing.pk, "token": token}
    messages.success(request, "A new private link was created. The old one no longer works.")


def _notes(request, listing):
    text = request.POST.get("admin_notes", "").strip()[:2000]
    if text != listing.admin_notes:
        listing.admin_notes = text
        listing.save(update_fields=["admin_notes", "updated_at"])
        AuditLog.record("listing", listing.pk, "note", actor=request.user, note=text[:500] or "Notes cleared")
    messages.success(request, "Notes saved.")


def _dismiss_duplicate(request, listing):
    if listing.possible_duplicate_of_id:
        listing.possible_duplicate_of = None
        listing.duplicate_note = ""
        listing.save(update_fields=["possible_duplicate_of", "duplicate_note", "updated_at"])
        AuditLog.record("listing", listing.pk, "note", actor=request.user, note="Duplicate flag dismissed")
    messages.success(request, "Duplicate flag dismissed.")


def _reminded(request, listing):
    AuditLog.record("listing", listing.pk, "reminder_sent", actor=request.user, note="Reconfirmation reminder sent")
    messages.success(request, "Marked as reminded.")


ACTIONS = {
    "reminded": _reminded,
    "approve": _approve,
    "request_changes": _request_changes,
    "reject": _reject,
    "return_to_review": _simple("pending", "Listing moved back to the review queue."),
    "pause": _pause,
    "resume": _simple("published", "Listing is live again and marked as confirmed today."),
    "rented": _simple("rented", "Marked as rented. It is hidden from the website."),
    "reopen": _simple("published", "Listing is live again and marked as confirmed today."),
    "archive": _simple("archived", "Listing archived. It is kept for records and hidden everywhere."),
    "reconfirm": _reconfirm,
    "reissue": _reissue,
    "notes": _notes,
    "dismiss_duplicate": _dismiss_duplicate,
}


# Which statuses each action may start from. Anything else is refused.
ALLOWED_FROM = {
    "approve": {"pending"},
    "request_changes": {"pending"},
    "reject": {"pending"},
    "return_to_review": {"changes_requested", "rejected"},
    "pause": {"published"},
    "resume": {"paused"},
    "rented": {"published"},
    "reopen": {"rented"},
    "reconfirm": {"published", "paused"},
    "reminded": {"published", "paused"},
    "reissue": {"pending", "changes_requested", "published", "paused", "rented", "rejected"},
}


@staff_required
@require_POST
def act(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    name = request.POST.get("action", "")
    handler = ACTIONS.get(name)
    if handler is None or listing.status not in ALLOWED_FROM.get(name, {s for s, _ in Listing.Status.choices}):
        messages.error(request, "That action is not available for this listing right now.")
        return redirect("manage:detail", pk=pk)
    try:
        handler(request, listing)
    except InvalidTransition as exc:
        messages.error(request, str(exc))
    return _back(request, listing)


@staff_required
@require_POST
def photos(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    try:
        photo_id = int(request.POST.get("photo", ""))
    except ValueError:
        raise Http404
    photo = get_object_or_404(ListingImage, pk=photo_id, listing=listing)
    action = request.POST.get("action", "")
    ordered = list(listing.images.all())
    index = ordered.index(photo)
    note = ""
    if action == "cover" and index > 0:
        ordered.insert(0, ordered.pop(index))
        note = "Cover photo changed"
    elif action == "up" and index > 0:
        ordered[index - 1], ordered[index] = ordered[index], ordered[index - 1]
        note = "Photo order changed"
    elif action == "down" and index < len(ordered) - 1:
        ordered[index + 1], ordered[index] = ordered[index], ordered[index + 1]
        note = "Photo order changed"
    elif action == "remove":
        if listing.status == "published" and len(ordered) == 1:
            messages.error(request, "A live listing needs at least one photo. Pause it first, or add a photo through the lister.")
            return redirect("manage:detail", pk=pk)
        ordered.pop(index)
        photo.delete()  # a signal removes the three files
        note = "Photo removed"
    for order, image in enumerate(ordered):
        if image.sort_order != order:
            image.sort_order = order
            image.save(update_fields=["sort_order"])
    if note:
        AuditLog.record("listing", listing.pk, "edited", actor=request.user, note=note)
        messages.success(request, note + ".")
    return redirect("manage:detail", pk=pk)


@staff_required
@require_http_methods(["GET", "POST"])
def create(request):
    """Staff put up a listing directly: same fields as the lister's form, photos included, optionally live at once."""
    publish_now = request.POST.get("publish_now") == "1" if request.method == "POST" else True
    form = AdminListingForm(request.POST or None)
    photo_errors = []
    if request.method == "POST":
        valid = form.is_valid()
        files = request.FILES.getlist("photos")
        processed, photo_errors = process_uploads(files) if (files or publish_now) else ([], [])
        if valid and not photo_errors:
            now = timezone.now()
            with transaction.atomic():
                listing = form.save(commit=False)
                listing.title = ""
                listing.city = listing.suburb.city
                listing.status = Listing.Status.PENDING
                listing.authority_confirmed_at = now
                listing.terms_accepted_at = now
                listing.submitted_at = now
                listing.save()
                form.save_m2m()
                for order, image in enumerate(processed):
                    attach_image(listing, image, sort_order=order)
                apply_duplicate_flag(listing)
                AuditLog.record("listing", listing.pk, "submitted", actor=request.user, to_value="pending", note="Created by admin")
            return _finish_create(request, listing, publish_now)
    form.decorate()
    return render(
        request,
        "manage/create.html",
        {"active": "create", "page_title": "Add a listing", "form": form, "photo_errors": photo_errors, "publish_now": publish_now, "max_photos": MAX_PHOTOS},
    )


def _finish_create(request, listing, publish_now):
    if not publish_now:
        messages.success(request, f"{listing.reference} is saved and waiting in Pending Listings.")
    elif listing.possible_duplicate_of_id:
        messages.warning(request, f"{listing.reference} is saved but not live: it may duplicate another listing. Check it, then approve.")
    elif not location_is_public(listing):
        messages.warning(request, f"{listing.reference} is saved but not live: its suburb or town is new. Add it in the Location box, then approve.")
    else:
        try:
            listing.transition("published", actor=request.user, note="Published when created by admin")
        except InvalidTransition as exc:
            messages.warning(request, f"{listing.reference} is saved but not live: {exc}")
        else:
            messages.success(request, f"{listing.reference} is now live.")
    return redirect("manage:detail", pk=listing.pk)


@staff_required
@require_POST
def add_photos(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    files = request.FILES.getlist("photos")
    if not files:
        messages.error(request, "Choose at least one photo to add.")
        return redirect("manage:detail", pk=pk)
    existing = listing.images.count()
    processed, errors = process_uploads(files, existing_count=existing)
    if errors:
        for message in errors:
            messages.error(request, message)
        return redirect("manage:detail", pk=pk)
    for order, image in enumerate(processed, start=existing):
        attach_image(listing, image, sort_order=order)
    note = f"Added {len(processed)} photo{'s' if len(processed) != 1 else ''}"
    AuditLog.record("listing", listing.pk, "edited", actor=request.user, note=note)
    messages.success(request, note + ".")
    return redirect("manage:detail", pk=pk)


@staff_required
@require_http_methods(["GET", "POST"])
def edit(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    form = AdminListingForm(request.POST or None, instance=listing)
    if request.method == "POST" and form.is_valid():
        changed = [str(form.fields[name].label) for name in form.changed_data if name in form.fields]
        edited = form.save(commit=False)
        edited.title = ""
        edited.city = edited.suburb.city
        edited.save()
        form.save_m2m()
        if changed:
            AuditLog.record("listing", listing.pk, "edited", actor=request.user, note="Changed: " + ", ".join(changed))
        messages.success(request, "Changes saved.")
        return redirect("manage:detail", pk=pk)
    form.decorate()
    return render(request, "manage/edit.html", {"active": "properties", "page_title": f"Edit {listing.reference}", "listing": listing, "form": form})


# ---- Settings and activity ------------------------------------------------------------

@superuser_required
@require_http_methods(["GET", "POST"])
def site_settings(request):
    form = SettingsForm(request.POST or None, instance=SiteSettings.load())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("manage:settings")
    form.fields["admin_whatsapp"].widget.attrs["inputmode"] = "tel"
    return render(request, "manage/settings.html", {"active": "settings", "page_title": "Settings", "form": form})


@staff_required
@require_GET
def activity(request):
    page = Paginator(AuditLog.objects.select_related("actor"), 50).get_page(request.GET.get("page"))
    ids = [row.object_id for row in page.object_list if row.object_type == "listing"]
    refs = dict(Listing.objects.filter(pk__in=ids).values_list("pk", "reference"))
    for row in page.object_list:
        row.ref = refs.get(row.object_id, "") if row.object_type == "listing" else ""
    return render(request, "manage/activity.html", {"active": "activity", "page_title": "Activity log", "page": page})

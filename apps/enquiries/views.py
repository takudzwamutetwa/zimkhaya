import hashlib
import re
import secrets

from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from apps.core.models import AuditLog, SiteSettings
from apps.core.ratelimit import client_ip, over_limit, rate_limit, record
from apps.core.templatetags.zimstay import usd
from apps.core.whatsapp import wa_link
from apps.listings.models import Listing

from .forms import EnquiryForm, ReportForm
from .models import Enquiry, Report
from .notifications import notify_admin_new_enquiry, notify_admin_new_report

REF_SLUG = re.compile(r"^(ZS-\d+)(?:-(.*))?$")
IP_HOURLY, PHONE_DAILY, LISTING_PHONE_DAILY = 5, 3, 1


def _phone_hash(phone):
    return hashlib.sha256(phone.encode()).hexdigest()[:24]


def _rate_limited(request):
    response = render(request, "pages/rate_limited.html", status=429)
    response["Retry-After"] = "3600"
    return response


def _unavailable(request):
    """The same page for a listing that is taken, hidden or never existed, so nothing leaks."""
    similar = (
        Listing.objects.public().select_related("suburb", "city").prefetch_related("images").order_by("-published_at", "-id")[:4]
    )
    return render(request, "enquiries/unavailable.html", {"similar": list(similar), "page_title": "No longer available"}, status=404)


@never_cache
@rate_limit("enquire-try", 20, 3600)
@require_http_methods(["GET", "POST"])
def enquire(request, ref_slug):
    match = REF_SLUG.match(ref_slug)
    if not match:
        raise Http404
    listing = (
        Listing.objects.public().select_related("suburb", "city").prefetch_related("images").filter(reference=match.group(1)).first()
    )
    if listing is None:
        return _unavailable(request)
    if ref_slug != listing.url_key:
        return redirect(reverse("enquiries:enquire", args=[listing.url_key]), permanent=True)

    if request.method == "GET":
        return _render_form(request, listing, EnquiryForm())

    form = EnquiryForm(request.POST)
    ip = client_ip(request)

    if form.data.get("website_url", "").strip():  # honeypot: look successful, save nothing
        record(f"enq-h:{ip}", 3600)
        fake_ref = f"EQ-{secrets.randbelow(7000) + 2001}"
        request.session["new_enquiry"] = {"ref": fake_ref, "listing": listing.reference}
        return redirect("enquiries:thanks", ref=fake_ref)

    if not form.is_valid():
        return _render_form(request, listing, form)

    phone = form.cleaned_data["seeker_phone"]
    phone_key = _phone_hash(phone)
    if over_limit(f"enq-h:{ip}", IP_HOURLY) or over_limit(f"enq-p:{phone_key}", PHONE_DAILY):
        return _rate_limited(request)
    if over_limit(f"enq-lp:{listing.pk}:{phone_key}", LISTING_PHONE_DAILY):
        form.add_error(None, "You have already asked about this place today. We will be in touch soon by phone or WhatsApp.")
        return _render_form(request, listing, form)

    with transaction.atomic():
        enquiry = Enquiry.objects.create(
            listing=listing,
            seeker_name=form.cleaned_data["seeker_name"],
            seeker_phone=phone,
            message=form.cleaned_data["message"],
            consent_share_at=timezone.now(),
        )
        AuditLog.record("enquiry", enquiry.pk, "submitted", actor_label="seeker", to_value="new")

    record(f"enq-h:{ip}", 3600)
    record(f"enq-p:{phone_key}", 86400)
    record(f"enq-lp:{listing.pk}:{phone_key}", 86400)
    notify_admin_new_enquiry(enquiry)

    request.session["new_enquiry"] = {"ref": enquiry.reference, "listing": listing.reference}
    return redirect("enquiries:thanks", ref=enquiry.reference)


def _render_form(request, listing, form):
    form.decorate()
    return render(
        request,
        "enquiries/form.html",
        {
            "form": form,
            "listing": listing,
            "error_items": [(f"id_{n}", form.fields[n].label, e[0]) for n, e in form.errors.items() if n in form.fields],
            "page_title": "Request Introduction",
        },
    )


@never_cache
@require_GET
def thanks(request, ref):
    data = request.session.get("new_enquiry")
    listing = None
    wa_url = ""
    if data and data.get("ref") == ref:
        listing = Listing.objects.select_related("suburb").filter(reference=data.get("listing")).first()
    site = SiteSettings.load_cached()
    if listing and site.admin_whatsapp:
        text = render_to_string(
            "messages/seeker_to_admin.txt",
            {"listing": listing, "price": usd(listing.price_usd), "enquiry_ref": ref},
        ).strip()
        wa_url = wa_link(site.admin_whatsapp, text)
    return render(
        request,
        "enquiries/thanks.html",
        {"ref": ref, "listing": listing, "known": listing is not None, "wa_url": wa_url, "page_title": "Request sent"},
    )


# ---- Report this listing ------------------------------------------------------

REPORT_HOURLY = 5


@never_cache
@rate_limit("report-try", 20, 3600)
@require_http_methods(["GET", "POST"])
def report(request, ref_slug):
    match = REF_SLUG.match(ref_slug)
    if not match:
        raise Http404
    listing = Listing.objects.public().select_related("suburb", "city").filter(reference=match.group(1)).first()
    if listing is None:
        return _unavailable(request)
    if ref_slug != listing.url_key:
        return redirect(reverse("enquiries:report", args=[listing.url_key]), permanent=True)
    if request.method == "GET":
        return _render_report(request, listing, ReportForm())

    form = ReportForm(request.POST)
    ip = client_ip(request)
    if form.data.get("website_url", "").strip():  # honeypot
        record(f"rep-h:{ip}", 3600)
        fake_ref = f"RP-{secrets.randbelow(7000) + 3001}"
        request.session["new_report"] = {"ref": fake_ref}
        return redirect("enquiries:report_thanks", ref=fake_ref)
    if not form.is_valid():
        return _render_report(request, listing, form)
    if over_limit(f"rep-h:{ip}", REPORT_HOURLY):
        return _rate_limited(request)

    with transaction.atomic():
        item = Report.objects.create(
            listing=listing,
            reason=form.cleaned_data["reason"],
            details=form.cleaned_data["details"],
            reporter_phone=form.cleaned_data["reporter_phone"],
        )
        AuditLog.record("report", item.pk, "submitted", actor_label="public", to_value="open")
    record(f"rep-h:{ip}", 3600)
    notify_admin_new_report(item)
    request.session["new_report"] = {"ref": item.reference}
    return redirect("enquiries:report_thanks", ref=item.reference)


def _render_report(request, listing, form):
    form.decorate()
    return render(
        request,
        "enquiries/report_form.html",
        {
            "form": form,
            "listing": listing,
            "error_items": [(f"id_{n}", form.fields[n].label, e[0]) for n, e in form.errors.items() if n in form.fields],
            "page_title": "Report this listing",
        },
    )


@never_cache
@require_GET
def report_thanks(request, ref):
    data = request.session.get("new_report")
    known = bool(data and data.get("ref") == ref)
    return render(request, "enquiries/report_thanks.html", {"ref": ref, "known": known, "page_title": "Thank you"})

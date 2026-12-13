import re
import secrets

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.accounts.decorators import account_required
from apps.core.models import SiteSettings
from apps.core.ratelimit import client_ip, over_limit, rate_limit, record
from apps.core.whatsapp import wa_link
from apps.listings.models import Listing

from . import services
from .forms import ReferenceForm, RequestForm
from .models import ContactFee, ContactRequest
from .notifications import notify_admin_payment_reference, notify_owner_new_request

REF_SLUG = re.compile(r"^(ZS-\d+)(?:-[a-z0-9-]*)?$")
IP_HOURLY = 5


def _private(response):
    response["Referrer-Policy"] = "same-origin"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


def _by_token(token):
    req = ContactRequest.objects.select_related("listing", "listing__suburb", "listing__city").filter(token_hash=services.hash_token(token)).first()
    if req is None:
        raise Http404
    return req


# ---- Seeker -----------------------------------------------------------------

@never_cache
@rate_limit("request-try", 20, 3600)
@require_http_methods(["GET", "POST"])
def request_contact(request, ref_slug):
    match = REF_SLUG.match(ref_slug)
    if not match:
        raise Http404
    listing = Listing.objects.public().select_related("suburb", "city", "owner__profile").filter(reference=match.group(1)).first()
    if listing is None:
        return render(request, "enquiries/unavailable.html", {"page_title": "No longer available"}, status=404)
    if not services.accepts_requests(listing):
        return redirect(reverse("enquiries:enquire", args=[listing.url_key]))
    site = SiteSettings.load_cached()
    form = RequestForm(request.POST or None)
    ip = client_ip(request)
    if request.method == "POST":
        if form.data.get("website_url", "").strip():  # honeypot
            record(f"req-h:{ip}", 3600)
            return redirect("contactrequests:sent", token=secrets.token_urlsafe(32))
        if form.is_valid():
            if over_limit(f"req-h:{ip}", IP_HOURLY):
                response = render(request, "pages/rate_limited.html", status=429)
                response["Retry-After"] = "3600"
                return response
            try:
                req, token = services.create_request(listing, form.cleaned_data["seeker_name"], form.cleaned_data["seeker_phone"], form.cleaned_data["message"])
            except services.RequestError as exc:
                form.add_error(None, str(exc))
            else:
                record(f"req-h:{ip}", 3600)
                notify_owner_new_request(req)
                request.session["new_request_token"] = token
                return redirect("contactrequests:sent", token=token)
    form.decorate()
    error_items = [(f"id_{n}", form.fields[n].label, e[0]) for n, e in form.errors.items() if n in form.fields]
    return render(
        request,
        "contactrequests/form.html",
        {"form": form, "listing": listing, "fee": site.contact_fee_usd, "error_items": error_items, "page_title": "Send a request"},
    )


@never_cache
@require_http_methods(["GET", "POST"])
def status(request, token):
    """The seeker's private page. Bookmark it: it is the only way back to the request."""
    req = _by_token(token)
    site = SiteSettings.load_cached()
    fee = getattr(req, "fee", None)
    unlock = getattr(req, "unlock", None) if req.status == ContactRequest.Status.UNLOCKED else None
    form = ReferenceForm(request.POST or None)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "cancel":
                services.cancel(req.pk)
                messages.success(request, "Your request is cancelled.")
                return redirect("contactrequests:status", token=token)
            if action == "reference" and form.is_valid():
                services.submit_payer_reference(req.pk, form.cleaned_data["reference"])
                notify_admin_payment_reference(req)
                messages.success(request, "Thanks. We will check your payment and unlock the contact details.")
                return redirect("contactrequests:status", token=token)
        except services.RequestError as exc:
            form.add_error(None, str(exc))
    wa_url = ""
    if unlock:
        wa_url = wa_link(unlock.owner_phone.lstrip("+"), f"Hi {unlock.owner_name}, I asked about {req.listing.title} on ZimKhaya ({req.reference}).")
    response = render(
        request,
        "contactrequests/status.html",
        {"req": req, "fee": fee, "unlock": unlock, "form": form, "site": site, "wa_url": wa_url, "page_title": f"Request {req.reference}"},
    )
    return _private(response)


@never_cache
def sent(request, token):
    if not ContactRequest.objects.filter(token_hash=services.hash_token(token)).exists():
        return render(request, "contactrequests/sent.html", {"known": False, "page_title": "Request sent"})
    req = _by_token(token)
    link = request.build_absolute_uri(reverse("contactrequests:status", args=[token]))
    return _private(render(request, "contactrequests/sent.html", {"known": True, "req": req, "link": link, "token": token, "page_title": "Request sent"}))


# ---- Owner or agent -----------------------------------------------------------

@account_required
def inbox(request):
    requests_ = (
        ContactRequest.objects.filter(listing__owner=request.user)
        .select_related("listing", "listing__suburb", "unlock", "fee")
        .order_by("-created_at")[:100]
    )
    return render(request, "contactrequests/inbox.html", {"requests": requests_, "page_title": "Requests", "active": "requests"})


@account_required
@require_POST
def decide(request, pk):
    req = get_object_or_404(ContactRequest, pk=pk, listing__owner=request.user)  # not yours: 404
    action = request.POST.get("action")
    try:
        if action == "accept":
            services.accept(req.pk, request.user)
            messages.success(request, "Accepted. The seeker now pays the contact fee, then you both receive each other's details.")
        elif action == "decline":
            services.decline(req.pk, request.user)
            messages.success(request, "Declined. No contact details were shared.")
        else:
            messages.error(request, "That action is not available.")
    except services.RequestError as exc:
        messages.error(request, str(exc))
    except PermissionDenied:
        raise Http404 from None
    return redirect("contactrequests:inbox")

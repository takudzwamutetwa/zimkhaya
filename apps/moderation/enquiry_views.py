from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Case, IntegerField, Q, When
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_GET, require_POST

from apps.core.models import AuditLog
from apps.core.phone import normalise_phone, whatsapp_digits
from apps.core.templatetags.zimstay import usd
from apps.core.whatsapp import wa_link
from apps.enquiries.models import Enquiry

from .decorators import staff_required
from .views import PAGE_SIZE, phone_search_q


def _msg(template, **ctx):
    return render_to_string(f"messages/{template}.txt", ctx).strip()


@staff_required
@require_GET
def inbox(request):
    qs = Enquiry.objects.select_related("listing", "listing__suburb").prefetch_related("listing__images")
    status = request.GET.get("status", "")
    if status in Enquiry.Status.values:
        qs = qs.filter(status=status)
    else:
        status = ""
    q = request.GET.get("q", "").strip()[:80]
    if q:
        cond = (
            Q(reference__icontains=q)
            | Q(seeker_name__icontains=q)
            | Q(listing__reference__icontains=q)
            | Q(listing__title__icontains=q)
        )
        phone_cond = phone_search_q(q, "seeker_phone")
        if phone_cond is not None:
            cond |= phone_cond
        qs = qs.filter(cond)
    qs = qs.annotate(
        unread=Case(When(status=Enquiry.Status.NEW, then=0), default=1, output_field=IntegerField())
    ).order_by("unread", "-created_at", "-id")
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/enquiries.html",
        {
            "active": "enquiries",
            "page_title": "Enquiries",
            "page": page,
            "status": status,
            "q": q,
            "statuses": Enquiry.Status.choices,
            "keep": urlencode([(k, v) for k, v in (("status", status), ("q", q)) if v]),
            "count": page.paginator.count,
            "new_count": Enquiry.objects.filter(status=Enquiry.Status.NEW).count(),
        },
    )


@staff_required
@require_GET
def detail(request, pk):
    enquiry = get_object_or_404(Enquiry.objects.select_related("listing", "listing__suburb", "listing__city"), pk=pk)
    listing = enquiry.listing
    seeker_wa = wa_link(
        whatsapp_digits(enquiry.seeker_phone), _msg("admin_to_seeker_intro", enquiry=enquiry, listing=listing)
    )
    lister_wa = wa_link(whatsapp_digits(listing.lister_phone), _msg("admin_to_lister_check", listing=listing))
    responded = enquiry.first_actioned_at - enquiry.created_at if enquiry.first_actioned_at else None
    return render(
        request,
        "manage/enquiry_detail.html",
        {
            "active": "enquiries",
            "page_title": f"{enquiry.reference} {listing.title}",
            "enquiry": enquiry,
            "listing": listing,
            "statuses": Enquiry.Status.choices,
            "seeker_wa": seeker_wa,
            "lister_wa": lister_wa,
            "seeker_tel": normalise_phone(enquiry.seeker_phone) or enquiry.seeker_phone,
            "lister_tel": normalise_phone(listing.lister_phone) or listing.lister_phone,
            "price": usd(listing.price_usd),
            "responded_minutes": int(responded.total_seconds() // 60) if responded else None,
            "trail": AuditLog.objects.filter(object_type="enquiry", object_id=enquiry.pk)[:40],
            "listing_live": listing.status == "published",
        },
    )


@staff_required
@require_POST
def act(request, pk):
    enquiry = get_object_or_404(Enquiry, pk=pk)
    action = request.POST.get("action", "")
    if action == "status":
        new = request.POST.get("status", "")
        note = request.POST.get("note", "").strip()[:500]
        if new not in Enquiry.Status.values:
            messages.error(request, "Choose a status from the list.")
        elif enquiry.set_status(new, actor=request.user, note=note):
            messages.success(request, f"Status changed to {enquiry.get_status_display()}.")
        else:
            messages.info(request, "The status was already set to that.")
    elif action == "notes":
        text = request.POST.get("admin_notes", "").strip()[:2000]
        if text != enquiry.admin_notes:
            enquiry.admin_notes = text
            enquiry.save(update_fields=["admin_notes"])
            AuditLog.record("enquiry", enquiry.pk, "note", actor=request.user, note=text[:500] or "Notes cleared")
        messages.success(request, "Notes saved.")
    else:
        messages.error(request, "That action is not available.")
    return redirect("manage:enquiry", pk=pk)

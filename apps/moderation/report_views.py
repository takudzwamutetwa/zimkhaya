from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Case, IntegerField, Q, When
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.core.models import AuditLog
from apps.core.phone import normalise_phone
from apps.core.templatetags.zimstay import usd
from apps.enquiries.models import Report

from .decorators import staff_required
from .views import PAGE_SIZE, phone_search_q


@staff_required
@require_GET
def inbox(request):
    qs = Report.objects.select_related("listing", "listing__suburb")
    status = request.GET.get("status", "")
    if status in Report.Status.values:
        qs = qs.filter(status=status)
    else:
        status = ""
    q = request.GET.get("q", "").strip()[:80]
    if q:
        cond = Q(reference__icontains=q) | Q(listing__reference__icontains=q) | Q(listing__title__icontains=q) | Q(details__icontains=q)
        phone_cond = phone_search_q(q, "reporter_phone")
        if phone_cond is not None:
            cond |= phone_cond
        qs = qs.filter(cond)
    qs = qs.annotate(
        closed=Case(When(status__in=["resolved", "dismissed"], then=1), default=0, output_field=IntegerField())
    ).order_by("closed", "-created_at", "-id")
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/reports.html",
        {
            "active": "reports",
            "page_title": "Reports",
            "page": page,
            "status": status,
            "q": q,
            "statuses": Report.Status.choices,
            "keep": urlencode([(k, v) for k, v in (("status", status), ("q", q)) if v]),
            "count": page.paginator.count,
            "open_count": Report.objects.filter(status=Report.Status.OPEN).count(),
        },
    )


@staff_required
@require_GET
def detail(request, pk):
    report = get_object_or_404(Report.objects.select_related("listing", "listing__suburb"), pk=pk)
    listing = report.listing
    return render(
        request,
        "manage/report_detail.html",
        {
            "active": "reports",
            "page_title": f"{report.reference} {listing.title}",
            "report": report,
            "listing": listing,
            "statuses": Report.Status.choices,
            "price": usd(listing.price_usd),
            "reporter_tel": normalise_phone(report.reporter_phone) or report.reporter_phone,
            "trail": AuditLog.objects.filter(object_type="report", object_id=report.pk)[:40],
            "other_open": Report.objects.filter(listing=listing, status__in=["open", "reviewing"]).exclude(pk=report.pk).count(),
        },
    )


@staff_required
@require_POST
def act(request, pk):
    report = get_object_or_404(Report, pk=pk)
    if request.POST.get("action") != "status":
        messages.error(request, "That action is not available.")
        return redirect("manage:report", pk=pk)
    new = request.POST.get("status", "")
    note = request.POST.get("note", "").strip()[:1000]
    if new not in Report.Status.values:
        messages.error(request, "Choose a status from the list.")
    elif report.set_status(new, actor=request.user, note=note):
        messages.success(request, f"Report marked {report.get_status_display().lower()}.")
    else:
        messages.info(request, "Nothing changed.")
    return redirect("manage:report", pk=pk)

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.models import SiteSettings
from apps.moderation.decorators import staff_required

from . import services
from .models import ContactFee, ContactRequest


@staff_required
def payments(request):
    """Manual EcoCash confirmation. Waiting payments first; then recent history."""
    waiting = ContactFee.objects.filter(status=ContactFee.Status.DUE).exclude(payer_reference="").select_related("request__listing").order_by("reference_submitted_at")
    awaiting_reference = ContactFee.objects.filter(status__in=(ContactFee.Status.DUE, ContactFee.Status.REJECTED), payer_reference="", request__status=ContactRequest.Status.ACCEPTED).select_related("request__listing")
    recent = ContactFee.objects.filter(status=ContactFee.Status.CONFIRMED).select_related("request__listing", "confirmed_by").order_by("-confirmed_at")[:25]
    return render(
        request,
        "manage/payments.html",
        {"waiting": waiting, "awaiting_reference": awaiting_reference, "recent": recent, "site": SiteSettings.load_cached(), "page_title": "Payments", "active": "payments"},
    )


@staff_required
@require_POST
def payment_act(request, pk):
    fee = get_object_or_404(ContactFee, pk=pk)
    action = request.POST.get("action")
    note = request.POST.get("note", "").strip()[:300]
    try:
        if action == "confirm":
            if request.POST.get("seen") != "1":
                messages.error(request, "Tick the box to say you have seen this payment in the EcoCash statement.")
            else:
                _, created = services.confirm_payment(fee.pk, request.user, note)
                messages.success(request, "Contact unlocked for both people." if created else "Already confirmed earlier. Nothing changed.")
        elif action == "reject":
            services.reject_payment(fee.pk, request.user, note)
            messages.success(request, "Marked as not found. The seeker can send another reference.")
        else:
            messages.error(request, "That action is not available.")
    except services.RequestError as exc:
        messages.error(request, str(exc))
    return redirect("manage:payments")

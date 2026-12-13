from django.core.paginator import Paginator
from django.views.decorators.http import require_GET
from django.shortcuts import render
from django.template.loader import render_to_string

from apps.core.models import AuditLog, SiteSettings
from apps.core.phone import whatsapp_digits
from apps.core.whatsapp import wa_link
from apps.listings.freshness import auto_paused_listings, days_since, stale_listings

from .decorators import staff_required
from .views import PAGE_SIZE


def _last_reminders(listing_ids):
    """Most recent 'reminder_sent' time for each listing id."""
    latest = {}
    for row in AuditLog.objects.filter(object_type="listing", object_id__in=listing_ids, action="reminder_sent").order_by("created_at"):
        latest[row.object_id] = row.created_at
    return latest


def _decorate(listings):
    reminders = _last_reminders([l.pk for l in listings])
    for listing in listings:
        text = render_to_string(
            "messages/lister_reconfirm.txt", {"name": listing.lister_name, "ref": listing.reference, "listing": listing}
        ).strip()
        listing.reminder_url = wa_link(whatsapp_digits(listing.lister_phone), text)
        listing.last_reminder = reminders.get(listing.pk)
        confirmed = getattr(listing, "last_ok", None) or listing.last_confirmed_at or listing.published_at or listing.submitted_at
        listing.confirmed_on = confirmed
        listing.days_unconfirmed = days_since(confirmed)
    return listings


@staff_required
@require_GET
def reconfirm(request):
    site = SiteSettings.load_cached()
    stale = (
        stale_listings(site.reconfirm_flag_days)
        .select_related("suburb")
        .prefetch_related("images")
        .order_by("last_ok", "id")
    )
    page = Paginator(stale, PAGE_SIZE).get_page(request.GET.get("page"))
    _decorate(list(page.object_list))
    paused = list(auto_paused_listings().select_related("suburb").prefetch_related("images").order_by("paused_at", "id")[:PAGE_SIZE])
    _decorate(paused)
    return render(
        request,
        "manage/reconfirm.html",
        {
            "active": "reconfirm",
            "page_title": "Needs reconfirmation",
            "page": page,
            "paused": paused,
            "flag_days": site.reconfirm_flag_days,
            "pause_days": site.auto_pause_days,
            "auto_pause_enabled": site.auto_pause_enabled,
        },
    )

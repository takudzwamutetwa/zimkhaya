"""Keeping listings current (document 01 FR-F1, FR-F2).

A published listing is *stale* when it has not been confirmed for `reconfirm_flag_days`. There is no stored flag:
the Needs reconfirmation queue is computed from the dates, so changing a setting takes effect straight away.
At `auto_pause_days` (when switched on) the listing is paused: hidden, never deleted, and it returns when the
lister or admin reconfirms. Sample listings are ignored so the test site does not empty itself.
"""
from datetime import timedelta

from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.models import SiteSettings

from .models import Listing

AUTO_PAUSE_REASON = "auto_unconfirmed"


def with_last_confirmed(qs):
    """Annotate last_ok: the date the listing was last known to be available."""
    return qs.annotate(last_ok=Coalesce("last_confirmed_at", "published_at", "submitted_at"))


def stale_listings(days, now=None):
    """Published, non-sample listings not confirmed for `days` or more."""
    now = now or timezone.now()
    return with_last_confirmed(Listing.objects.public().filter(is_demo=False)).filter(last_ok__lte=now - timedelta(days=days))


def auto_paused_listings():
    return Listing.objects.filter(status=Listing.Status.PAUSED, pause_reason=AUTO_PAUSE_REASON, is_demo=False)


def days_since(moment, now=None):
    return ((now or timezone.now()) - moment).days


def run_freshness(now=None, dry_run=False):
    """Pause listings past the auto-pause limit, then count what is still waiting for a reminder."""
    now = now or timezone.now()
    site = SiteSettings.load()
    paused = 0
    if site.auto_pause_enabled:
        for listing in list(stale_listings(site.auto_pause_days, now)):
            if not dry_run:
                listing.transition(
                    "paused",
                    actor_label="system",
                    pause_reason=AUTO_PAUSE_REASON,
                    note=f"Not confirmed for {days_since(listing.last_ok, now)} days",
                )
            paused += 1
    flagged = stale_listings(site.reconfirm_flag_days, now).count()
    if dry_run:
        flagged -= paused  # these would no longer be published
    return {
        "paused": paused,
        "flagged": max(flagged, 0),
        "auto_pause_enabled": site.auto_pause_enabled,
        "flag_days": site.reconfirm_flag_days,
        "pause_days": site.auto_pause_days,
    }

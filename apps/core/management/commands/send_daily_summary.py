import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.template.loader import render_to_string
from django.utils import timezone

from apps.core.models import AuditLog, SiteSettings

logger = logging.getLogger(__name__)


def build_summary():
    from apps.enquiries.models import Enquiry, Report
    from apps.listings.freshness import stale_listings
    from apps.listings.models import Listing

    site = SiteSettings.load()
    since = timezone.now() - timedelta(hours=24)
    return {
        "pending": Listing.objects.filter(status=Listing.Status.PENDING).count(),
        "new_enquiries": Enquiry.objects.filter(status=Enquiry.Status.NEW).count(),
        "open_reports": Report.objects.filter(status=Report.Status.OPEN).count(),
        "needs_reconfirm": stale_listings(site.reconfirm_flag_days).count(),
        "auto_paused_24h": AuditLog.objects.filter(
            object_type="listing", action="paused", actor_label="system", created_at__gte=since
        ).count(),
        "dashboard_url": f"{settings.SITE_URL}/{settings.MANAGE_PREFIX}",
    }


class Command(BaseCommand):
    help = "Email the admin the daily summary (counts only, no personal details)."

    def handle(self, *args, **options):
        admin_email = SiteSettings.load().admin_email
        summary = build_summary()
        body = render_to_string("emails/daily_summary.txt", summary)
        if not admin_email:
            self.stdout.write("No admin email is set in Settings, so nothing was sent. Summary:\n" + body)
            return
        try:
            send_mail("ZimKhaya daily summary", body, settings.DEFAULT_FROM_EMAIL, [admin_email], fail_silently=False)
        except Exception:  # noqa: BLE001 - a mail problem must not stop the other daily jobs
            logger.exception("Could not send the daily summary")
            self.stderr.write("The daily summary could not be emailed. See the error log.")
            return
        self.stdout.write("Daily summary sent.")

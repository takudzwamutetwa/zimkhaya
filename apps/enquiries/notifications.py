import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from apps.core.models import SiteSettings

logger = logging.getLogger(__name__)


def notify_admin_new_enquiry(enquiry):
    """Plain-text email to the admin. A failure is logged and never blocks the seeker."""
    admin_email = SiteSettings.load().admin_email
    if not admin_email:
        return False
    listing = enquiry.listing
    body = render_to_string(
        "emails/new_enquiry.txt",
        {"enquiry": enquiry, "listing": listing, "enquiry_url": f"{settings.SITE_URL}/{settings.MANAGE_PREFIX}enquiries/{enquiry.pk}/"},
    )
    subject = f"New introduction request {enquiry.reference}: {listing.title}"
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [admin_email], fail_silently=False)
    except Exception:  # noqa: BLE001 - email trouble must never stop an enquiry
        logger.exception("Could not email the admin about enquiry %s", enquiry.reference)
        return False
    return True


def notify_admin_new_report(report):
    """Plain-text email to the admin. A failure is logged and never blocks the reporter."""
    admin_email = SiteSettings.load().admin_email
    if not admin_email:
        return False
    body = render_to_string(
        "emails/new_report.txt",
        {"report": report, "listing": report.listing, "report_url": f"{settings.SITE_URL}/{settings.MANAGE_PREFIX}reports/{report.pk}/"},
    )
    try:
        send_mail(f"Listing reported: {report.listing.reference}", body, settings.DEFAULT_FROM_EMAIL, [admin_email], fail_silently=False)
    except Exception:  # noqa: BLE001
        logger.exception("Could not email the admin about report %s", report.reference)
        return False
    return True

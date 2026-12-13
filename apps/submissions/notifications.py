import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from apps.core.models import SiteSettings

logger = logging.getLogger(__name__)


def notify_admin_new_listing(listing, resubmitted=False):
    """Plain-text email to the admin. A failure is logged and never blocks the lister."""
    admin_email = SiteSettings.load().admin_email
    if not admin_email:
        return False
    review_url = f"{settings.SITE_URL}/{settings.MANAGE_PREFIX}pending/{listing.pk}/"
    subject = (
        f"Listing resubmitted for review: {listing.reference} {listing.title}"
        if resubmitted
        else f"New listing to review: {listing.reference} {listing.title}"
    )
    body = render_to_string("emails/new_listing.txt", {"listing": listing, "review_url": review_url, "resubmitted": resubmitted})
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [admin_email], fail_silently=False)
    except Exception:  # noqa: BLE001 - email trouble must never stop a submission
        logger.exception("Could not email the admin about listing %s", listing.reference)
        return False
    return True

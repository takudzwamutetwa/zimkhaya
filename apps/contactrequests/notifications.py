import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from apps.core.models import SiteSettings

logger = logging.getLogger(__name__)


def _send(subject, body, to):
    if not to:
        return False
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to], fail_silently=False)
    except Exception:  # noqa: BLE001 - email trouble must never block a request
        logger.exception("Could not send email: %s", subject)
        return False
    return True


def notify_owner_new_request(req):
    """The owner or agent is told a request is waiting. No seeker details are in the email."""
    owner = req.listing.owner
    if owner is None:
        return False
    body = render_to_string("emails/owner_new_request.txt", {"req": req, "listing": req.listing, "url": f"{settings.SITE_URL}/account/requests/"})
    return _send(f"New request for {req.listing.title}", body, owner.email)


def notify_admin_payment_reference(req):
    admin_email = SiteSettings.load().admin_email
    body = render_to_string("emails/admin_payment_reference.txt", {"req": req, "url": f"{settings.SITE_URL}/{settings.MANAGE_PREFIX}payments/"})
    return _send(f"EcoCash reference to check: {req.reference}", body, admin_email)

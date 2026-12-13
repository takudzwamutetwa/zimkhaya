from django.conf import settings

from apps.accounts.models import Profile
from apps.contactrequests.models import ContactFee
from apps.core.models import SiteSettings
from apps.enquiries.models import Enquiry, Report
from apps.listings.freshness import stale_listings
from apps.listings.models import Listing

from . import location_views


def counts(request):
    """Sidebar badge counts. Only runs for signed-in staff on /manage/ pages."""
    user = getattr(request, "user", None)
    if not request.path.startswith("/" + settings.MANAGE_PREFIX) or not (user and user.is_authenticated and user.is_staff):
        return {}
    return {
        "nav_pending": Listing.objects.filter(status=Listing.Status.PENDING).count(),
        "nav_enquiries": Enquiry.objects.filter(status=Enquiry.Status.NEW).count(),
        "nav_reports": Report.objects.filter(status=Report.Status.OPEN).count(),
        "nav_payments": ContactFee.objects.filter(status=ContactFee.Status.DUE).exclude(payer_reference="").count(),
        "nav_agents": Profile.objects.filter(role=Profile.Role.AGENT, agent_status=Profile.AgentStatus.PENDING).count(),
        "nav_locations": location_views.pending_total(),
        "nav_reconfirm": stale_listings(SiteSettings.load_cached().reconfirm_flag_days).count(),
    }

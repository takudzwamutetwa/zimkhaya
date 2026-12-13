from django.conf import settings
from django.templatetags.static import static

from .models import SiteSettings
from .whatsapp import wa_link


# Pages for people with an account or a private link: never put in search results.
NOINDEX_PREFIXES = ("/account/", "/request/", "/introductions/", "/reports/", "/favourites/", "/list-accommodation/", "/manage-listing/")


def site(request):
    site_settings = SiteSettings.load_cached()
    base = settings.SITE_URL or request.build_absolute_uri("/").rstrip("/")
    path = request.path
    return {
        "canonical_url": f"{base}{path}",
        "default_og_image": f"{base}{static('img/og-default.jpg')}",
        "google_verification": settings.GOOGLE_SITE_VERIFICATION,
        "bing_verification": settings.BING_SITE_VERIFICATION,
        "robots": "noindex, follow" if path.startswith(NOINDEX_PREFIXES) else "",
        "site": site_settings,
        "admin_wa_url": wa_link(site_settings.admin_whatsapp, "Hi ZimKhaya, ") if site_settings.admin_whatsapp else "",
        "zig_rate": f"{site_settings.zig_per_usd:.2f}" if site_settings.zig_per_usd else "",
        "SITE_URL": settings.SITE_URL,
    }

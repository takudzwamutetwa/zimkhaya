"""Two-step login state for the staff console. Off unless MANAGE_REQUIRE_2FA is set."""
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme


def required():
    return bool(getattr(settings, "MANAGE_REQUIRE_2FA", False))


def verified(request):
    """True when two-step login is off, or this signed-in person has passed it in this session."""
    if not required():
        return True
    user = getattr(request, "user", None)
    stamp = request.session.get("otp_user")
    return bool(user and user.is_authenticated and stamp is not None and stamp == user.pk)


def mark_verified(request):
    request.session["otp_user"] = request.user.pk
    request.session.cycle_key()


def verify_url(request):
    return reverse("manage:verify") + "?" + urlencode({"next": request.get_full_path()})


def safe_next(request):
    target = request.POST.get("next") or request.GET.get("next") or ""
    prefixes = ("/" + settings.MANAGE_PREFIX, "/" + settings.DJANGO_ADMIN_PATH.lstrip("/"))
    if target.startswith(prefixes) and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return target
    return reverse("manage:dashboard")

import functools

from django.contrib.auth.views import redirect_to_login
from django.urls import reverse
from django.views.decorators.cache import never_cache


def account_required(view):
    """Owner and agent pages. Staff use the staff console, so a staff session is not an account session."""

    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not (user.is_authenticated and user.is_active and not user.is_staff and hasattr(user, "profile")):
            return redirect_to_login(request.get_full_path(), reverse("accounts:login"))
        response = view(request, *args, **kwargs)
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response

    return never_cache(wrapper)

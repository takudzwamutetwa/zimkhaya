from django.conf import settings
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path, re_path
from django.views.static import serve

from apps.moderation import twofactor

# The emergency Django admin needs the same two-step check as the staff console.
_has_permission = admin.site.has_permission
_login = admin.site.login


def _has_permission_2fa(request):
    return _has_permission(request) and twofactor.verified(request)


def _login_2fa(request, extra_context=None):
    if request.user.is_authenticated and request.user.is_staff and not twofactor.verified(request):
        return redirect(twofactor.verify_url(request))
    return _login(request, extra_context)


admin.site.has_permission = _has_permission_2fa
admin.site.login = _login_2fa

urlpatterns = [
    path(settings.DJANGO_ADMIN_PATH, admin.site.urls),
    path("", include("apps.core.urls")),
    path("", include("apps.moderation.urls")),
    path("", include("apps.submissions.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.contactrequests.urls")),
    path("", include("apps.enquiries.urls")),
    path("", include("apps.listings.urls")),
]

if settings.SERVE_MEDIA:
    # Images only: the pattern refuses every other file type.
    urlpatterns += [
        re_path(
            r"^media/(?P<path>.+\.jpg)$",
            serve,
            {"document_root": settings.MEDIA_ROOT},
        ),
    ]

from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponsePermanentRedirect

CSP = (
    "default-src 'self'; "
    "img-src 'self' data: blob:; "
    "style-src 'self'; "
    "script-src 'self'; "
    "font-src 'self'; "
    "form-action 'self'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


class SecurityHeadersMiddleware:
    """Content security policy for every response (off in DEBUG so Django's error pages still render)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not settings.DEBUG:
            response.headers.setdefault("Content-Security-Policy", CSP)
            response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response


class CanonicalHostMiddleware:
    """www.example.com and example.com are the same site. Send the one that is not SITE_URL's to the one that is, so search
    engines see one address per page. Only that www difference is handled; any other host is left alone."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.host = urlsplit(settings.SITE_URL).netloc.lower() if settings.SITE_URL else ""

    def __call__(self, request):
        if self.host and request.method in ("GET", "HEAD"):
            current = request.get_host().lower()
            if current != self.host and current.removeprefix("www.") == self.host.removeprefix("www."):
                return HttpResponsePermanentRedirect(f"{settings.SITE_URL}{request.get_full_path()}")
        return self.get_response(request)

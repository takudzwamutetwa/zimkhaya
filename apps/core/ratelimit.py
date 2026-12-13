"""Small cache-based rate limiting (document 04, section 7)."""
import functools

from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    proxies = getattr(settings, "NUM_PROXIES", 0)
    if proxies and forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= proxies:
            return parts[-proxies]
    return request.META.get("REMOTE_ADDR", "unknown")


def allow(key, limit, window_seconds):
    """Count this attempt. Returns True while under the limit."""
    cache_key = f"rl:{key}"
    if cache.add(cache_key, 1, window_seconds):
        return True
    try:
        count = cache.incr(cache_key)
    except ValueError:  # key expired between add and incr
        cache.add(cache_key, 1, window_seconds)
        return True
    return count <= limit


def over_limit(key, limit):
    """True when the counter for key has already reached the limit (does not count)."""
    return (cache.get(f"rl:{key}") or 0) >= limit


def record(key, window_seconds):
    """Count one event against key without checking the limit."""
    cache_key = f"rl:{key}"
    if cache.add(cache_key, 1, window_seconds):
        return
    try:
        cache.incr(cache_key)
    except ValueError:
        cache.add(cache_key, 1, window_seconds)


def rate_limit(name, limit, window_seconds, methods=("POST",)):
    """Decorator limiting a view per client IP."""

    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method in methods and not allow(f"{name}:{client_ip(request)}", limit, window_seconds):
                response = render(request, "pages/rate_limited.html", status=429)
                response["Retry-After"] = str(window_seconds)
                return response
            return view(request, *args, **kwargs)

        return wrapper

    return decorator

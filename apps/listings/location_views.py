"""Small JSON endpoints that power the city and suburb pickers. Public, read only, approved places only."""
from django.http import JsonResponse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from . import locations
from .models import City


def _city(value):
    value = (value or "").strip()[:60]
    if not value:
        return None
    city = locations.public_cities().filter(slug=value).first()
    if city is None and value.isdigit():
        city = locations.public_cities().filter(pk=int(value)).first()
    return city


@require_GET
@cache_control(private=True, max_age=60)
def suburbs(request):
    city = _city(request.GET.get("city"))
    if city is None:
        return JsonResponse({"suburbs": []})
    rows = [{"id": s.pk, "slug": s.slug, "name": s.name, "n": s.n} for s in locations.suburbs_with_counts(city)]
    return JsonResponse({"suburbs": rows})


@require_GET
@cache_control(private=True, max_age=30)
def similar(request):
    """Existing places with a name close to the one being typed, so people pick instead of adding a duplicate."""
    name = request.GET.get("name", "").strip()[:80]
    if len(name) < 3:
        return JsonResponse({"matches": []})
    if request.GET.get("kind") == "city":
        rows = locations.similar_places(name, locations.public_cities())
    else:
        city = _city(request.GET.get("city"))
        rows = locations.similar_places(name, locations.public_suburbs(city)) if city else []
    return JsonResponse({"matches": [{"id": r.pk, "slug": r.slug, "name": r.name} for r in rows]})

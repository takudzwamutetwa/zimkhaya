from django.urls import path, register_converter

from . import location_views, views
from .converters import ListingRefSlugConverter

register_converter(ListingRefSlugConverter, "refslug")

app_name = "listings"

urlpatterns = [
    path("", views.home, name="home"),
    path("search/", views.search, name="search"),
    path("rentals/", views.rentals, name="rentals"),
    path("rentals/<slug:city>/", views.city_page, name="city"),
    path("rentals/<slug:city>/<slug:segment>/", views.place_page, name="place"),
    path("search/count/", views.search_count, name="search_count"),
    path("listings/<refslug:ref_slug>/", views.detail, name="detail"),
    path("locations/suburbs/", location_views.suburbs, name="location_suburbs"),
    path("locations/similar/", location_views.similar, name="location_similar"),
    path("favourites/", views.favourites, name="favourites"),
    path("favourites/cards/", views.favourites_cards, name="favourites_cards"),
    path("sitemap.xml", views.sitemap, name="sitemap"),
]

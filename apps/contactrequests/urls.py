from django.urls import path, register_converter

from apps.listings.converters import ListingRefSlugConverter

from . import views

register_converter(ListingRefSlugConverter, "refslug")

app_name = "contactrequests"

urlpatterns = [
    path("listings/<refslug:ref_slug>/request/", views.request_contact, name="request"),
    path("request/<str:token>/", views.status, name="status"),
    path("request/<str:token>/sent/", views.sent, name="sent"),
    path("account/requests/", views.inbox, name="inbox"),
    path("account/requests/<int:pk>/decide/", views.decide, name="decide"),
]

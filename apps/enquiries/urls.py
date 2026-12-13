from django.urls import path, register_converter

from apps.listings.converters import ListingRefSlugConverter

from . import views

register_converter(ListingRefSlugConverter, "refslug")

app_name = "enquiries"

urlpatterns = [
    path("listings/<refslug:ref_slug>/enquire/", views.enquire, name="enquire"),
    path("introductions/thanks/<str:ref>/", views.thanks, name="thanks"),
    path("listings/<refslug:ref_slug>/report/", views.report, name="report"),
    path("reports/thanks/<str:ref>/", views.report_thanks, name="report_thanks"),
]

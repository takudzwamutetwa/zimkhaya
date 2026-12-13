from django.conf import settings
from django.contrib.auth.views import LogoutView
from django.urls import path

from apps.accounts import staff_views as agent_views
from apps.contactrequests import staff_views as payment_views

from . import enquiry_views, freshness_views, location_views, report_views, views

app_name = "manage"
P = settings.MANAGE_PREFIX

urlpatterns = [
    path(P + "login/", views.StaffLoginView.as_view(), name="login"),
    path(P + "logout/", LogoutView.as_view(), name="logout"),
    path(P + "verify/", views.verify, name="verify"),
    path(P, views.dashboard, name="dashboard"),
    path(P + "pending/", views.pending, name="pending"),
    path(P + "pending/<int:pk>/", views.review, name="review"),
    path(P + "properties/", views.properties, name="properties"),
    path(P + "properties/new/", views.create, name="create"),
    path(P + "properties/<int:pk>/", views.detail, name="detail"),
    path(P + "properties/<int:pk>/edit/", views.edit, name="edit"),
    path(P + "properties/<int:pk>/act/", views.act, name="act"),
    path(P + "properties/<int:pk>/photos/", views.photos, name="photos"),
    path(P + "properties/<int:pk>/photos/add/", views.add_photos, name="photos_add"),
    path(P + "enquiries/", enquiry_views.inbox, name="enquiries"),
    path(P + "enquiries/<int:pk>/", enquiry_views.detail, name="enquiry"),
    path(P + "enquiries/<int:pk>/act/", enquiry_views.act, name="enquiry_act"),
    path(P + "payments/", payment_views.payments, name="payments"),
    path(P + "payments/<int:pk>/act/", payment_views.payment_act, name="payment_act"),
    path(P + "agents/", agent_views.agents, name="agents"),
    path(P + "agents/<int:pk>/act/", agent_views.agent_act, name="agent_act"),
    path(P + "reconfirm/", freshness_views.reconfirm, name="reconfirm"),
    path(P + "reports/", report_views.inbox, name="reports"),
    path(P + "reports/<int:pk>/", report_views.detail, name="report"),
    path(P + "reports/<int:pk>/act/", report_views.act, name="report_act"),
    path(P + "properties/<int:pk>/location/", location_views.resolve_for_listing, name="listing_location"),
    path(P + "locations/", location_views.index, name="locations"),
    path(P + "locations/act/", location_views.act, name="location_act"),
    path(P + "locations/<int:pk>/", location_views.city_detail, name="location_city"),
    path(P + "activity/", views.activity, name="activity"),
    path(P + "settings/", views.site_settings, name="settings"),
]

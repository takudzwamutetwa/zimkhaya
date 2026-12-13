from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = "accounts"

urlpatterns = [
    path("for-agents/", views.for_agents, name="for_agents"),
    path("account/join/", views.signup, name="signup"),
    path("account/login/", views.AccountLoginView.as_view(), name="login"),
    path("account/password/reset/", views.AccountPasswordResetView.as_view(), name="password_reset"),
    path("account/password/reset/sent/", TemplateView.as_view(template_name="accounts/password_reset_done.html", extra_context={"page_title": "Check your email"}), name="password_reset_done"),
    path("account/password/reset/<uidb64>/<token>/", views.AccountPasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("account/password/reset/complete/", TemplateView.as_view(template_name="accounts/password_reset_complete.html", extra_context={"page_title": "Password changed"}), name="password_reset_complete"),
    path("account/logout/", views.sign_out, name="logout"),
    path("account/", views.dashboard, name="dashboard"),
    path("account/listings/<int:pk>/act/", views.listing_action, name="listing_action"),
]

from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("help/", views.StaticPage.as_view(template_name="pages/help.html", title="Help and how renting works", description="How to find, request and rent a place on ZimKhaya, what it costs, and what to do if something is not right."), name="help"),
    path("safety/", views.StaticPage.as_view(template_name="pages/safety.html", title="Safety tips for renting in Zimbabwe", description="Simple steps to rent safely: see the place first, never pay before you do, and how to spot rental scams."), name="safety"),
    path("privacy/", views.StaticPage.as_view(template_name="pages/privacy.html", title="Privacy", description="How ZimKhaya keeps your phone number and personal details private."), name="privacy"),
    path("terms/", views.StaticPage.as_view(template_name="pages/terms.html", title="Terms of use", description="The terms for using ZimKhaya to find or list a place to rent."), name="terms"),
    path("robots.txt", views.robots_txt, name="robots"),
]

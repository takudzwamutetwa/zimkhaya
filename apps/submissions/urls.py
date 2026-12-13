from django.urls import path

from . import views

app_name = "submissions"

urlpatterns = [
    path("list-accommodation/", views.submit, name="submit"),
    path("list-accommodation/thanks/<str:ref>/", views.thanks, name="thanks"),
    path("manage-listing/<str:token>/", views.manage, name="manage"),
]

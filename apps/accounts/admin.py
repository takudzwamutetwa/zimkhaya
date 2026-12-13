from django.contrib import admin

from .models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "role", "agency_name", "agent_status", "created_at")
    list_filter = ("role", "agent_status")
    search_fields = ("display_name", "agency_name", "user__username", "user__email")

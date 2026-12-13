from django.contrib import admin

from .models import AuditLog, SiteSettings

# The emergency back office is for superusers only (document 04, section 5).
admin.site.has_permission = lambda request: request.user.is_active and request.user.is_superuser
admin.site.site_header = "ZimKhaya back office"
admin.site.site_title = "ZimKhaya"


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_label", "object_type", "object_id", "action", "from_value", "to_value")
    list_filter = ("object_type", "action")
    search_fields = ("note", "actor_label")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

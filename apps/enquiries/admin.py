from django.contrib import admin

from .models import Enquiry, Report


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = ("reference", "listing", "seeker_name", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("reference", "seeker_name", "seeker_phone")
    readonly_fields = ("reference", "status", "consent_share_at", "created_at", "first_actioned_at", "closed_at")  # status changes go through set_status()


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("reference", "listing", "reason", "status", "created_at")
    list_filter = ("status", "reason")
    readonly_fields = ("reference", "status", "created_at", "resolved_at")

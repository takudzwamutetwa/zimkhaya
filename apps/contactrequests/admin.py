from django.contrib import admin

from .models import ContactFee, ContactRequest, ContactUnlock


@admin.register(ContactRequest)
class ContactRequestAdmin(admin.ModelAdmin):
    list_display = ("reference", "listing", "status", "created_at", "expires_at")
    list_filter = ("status",)
    readonly_fields = ("token_hash",)


@admin.register(ContactFee)
class ContactFeeAdmin(admin.ModelAdmin):
    list_display = ("request", "amount_usd", "status", "payer_reference", "confirmed_at")
    list_filter = ("status",)


@admin.register(ContactUnlock)
class ContactUnlockAdmin(admin.ModelAdmin):
    list_display = ("request", "created_at")

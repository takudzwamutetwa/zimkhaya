from django.contrib import admin

from .models import Amenity, City, Listing, ListingImage, Suburb


class ListingImageInline(admin.TabularInline):
    model = ListingImage
    extra = 0
    readonly_fields = ("checksum",)


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "suburb", "price_usd", "status", "is_demo")
    list_filter = ("status", "is_demo", "property_type", "city")
    search_fields = ("reference", "title", "lister_name", "lister_phone")
    readonly_fields = ("reference", "status", "manage_token_hash", "view_count", "created_at", "updated_at")  # status changes go through Listing.transition()
    inlines = [ListingImageInline]


admin.site.register(City)
admin.site.register(Suburb, admin.ModelAdmin)
admin.site.register(Amenity)

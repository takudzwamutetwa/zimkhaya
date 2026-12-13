from django.core.management.base import BaseCommand
from django.core.cache import cache

from apps.listings.models import Listing


class Command(BaseCommand):
    help = "Delete every sample listing and its photo files. Launch is blocked until this has run."

    def handle(self, *args, **options):
        from apps.enquiries.models import Enquiry, Report

        Enquiry.objects.filter(listing__is_demo=True).delete()  # test enquiries and reports on sample listings go too
        Report.objects.filter(listing__is_demo=True).delete()
        demo = Listing.objects.filter(is_demo=True)
        count = demo.count()
        demo.delete()  # image rows cascade; a signal removes the files
        cache.delete_many(["listings:popular_suburbs", "listings:popular_cities"])
        self.stdout.write(self.style.SUCCESS(f"Removed {count} sample listings."))

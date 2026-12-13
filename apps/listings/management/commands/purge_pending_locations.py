from django.core.management.base import BaseCommand

from apps.listings import locations


class Command(BaseCommand):
    help = "Delete suggested towns and suburbs that no listing uses any more (for example after a rejection)."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"Removed {locations.purge_unused_pending()} unused suggestions."))

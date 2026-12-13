from django.core.management.base import BaseCommand

from apps.contactrequests.services import expire_due


class Command(BaseCommand):
    help = "Lapse requests the owner never answered and accepted requests nobody paid for."

    def handle(self, *args, **options):
        counts = expire_due()
        self.stdout.write(f"Expired {counts['pending']} unanswered and {counts['unpaid']} unpaid requests.")

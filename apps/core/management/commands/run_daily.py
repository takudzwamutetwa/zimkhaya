import logging

from django.core.management import call_command
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "The one command to schedule once a day: pause stale listings, enforce retention, then email the summary."

    def handle(self, *args, **options):
        failures = 0
        for name in ("flag_stale_listings", "expire_requests", "send_reconfirm_reminders", "purge_expired", "send_daily_summary"):
            try:
                self.stdout.write(f"--- {name}")
                call_command(name, stdout=self.stdout, stderr=self.stderr)
            except Exception:  # noqa: BLE001 - one failing job must not stop the others
                failures += 1
                logger.exception("Daily job %s failed", name)
                self.stderr.write(f"{name} failed. See the error log.")
        self.stdout.write("Daily jobs finished." if not failures else f"Daily jobs finished with {failures} failure(s).")

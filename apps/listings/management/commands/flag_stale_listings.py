from django.core.management.base import BaseCommand

from apps.listings.freshness import run_freshness


class Command(BaseCommand):
    help = "Pause listings not confirmed for the auto-pause limit and count those that need a reminder. Safe to run daily."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Show what would happen without changing anything.")

    def handle(self, *args, **options):
        result = run_freshness(dry_run=options["dry_run"])
        prefix = "Would pause" if options["dry_run"] else "Paused"
        if result["auto_pause_enabled"]:
            self.stdout.write(f"{prefix} {result['paused']} listing(s) not confirmed for {result['pause_days']} days or more.")
        else:
            self.stdout.write("Automatic pausing is switched off in Settings.")
        self.stdout.write(f"{result['flagged']} published listing(s) need reconfirmation (not confirmed for {result['flag_days']} days or more).")

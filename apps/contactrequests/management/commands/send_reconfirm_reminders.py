from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand

from apps.core.models import SiteSettings
from apps.listings.freshness import stale_listings


class Command(BaseCommand):
    help = "Email owners and agents whose live listings are due for reconfirmation (7 days in the pilot policy)."

    def handle(self, *args, **options):
        site = SiteSettings.load()
        by_owner = {}
        for listing in stale_listings(site.reconfirm_flag_days).filter(owner__isnull=False).select_related("owner"):
            by_owner.setdefault(listing.owner, []).append(listing)
        sent = 0
        for owner, listings in by_owner.items():
            if not owner.email:
                continue
            lines = "\n".join(f"- {l.title} ({l.reference})" for l in listings)
            body = (
                "Please confirm these places are still available:\n\n" + lines
                + f"\n\nSign in and press Still available: {settings.SITE_URL}/account/\n"
                + f"Places not confirmed for {site.auto_pause_days} days are hidden from the site until you confirm them.\n\nZimKhaya"
            )
            try:
                send_mail("Please reconfirm your listings", body, settings.DEFAULT_FROM_EMAIL, [owner.email])
                sent += 1
            except Exception:  # noqa: BLE001
                self.stderr.write(f"Could not email {owner.pk}")
        self.stdout.write(f"Sent {sent} reminder emails.")

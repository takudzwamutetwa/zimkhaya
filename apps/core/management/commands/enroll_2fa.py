from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core import totp
from apps.core.models import SiteSettings, StaffTotp


class Command(BaseCommand):
    help = "Set up (or remove) two-step login for a staff account. Run this on the server, not in the browser."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--remove", action="store_true", help="Remove the authenticator instead (for a lost phone, then enrol again).")

    def handle(self, *args, **options):
        User = get_user_model()
        try:
            user = User.objects.get(**{User.USERNAME_FIELD: options["username"]})
        except User.DoesNotExist:
            raise CommandError(f"No account called {options['username']!r}.")
        if not user.is_staff:
            raise CommandError("Only staff accounts use the staff console.")

        if options["remove"]:
            removed, _ = StaffTotp.objects.filter(user=user).delete()
            self.stdout.write(self.style.SUCCESS("Authenticator removed." if removed else "That account had no authenticator."))
            return

        secret = totp.new_secret()
        StaffTotp.objects.update_or_create(user=user, defaults={"secret": secret, "confirmed_at": timezone.now(), "last_step": 0})
        issuer = SiteSettings.load().site_name
        grouped = " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))
        self.stdout.write(self.style.SUCCESS(f"Two-step login is set up for {user.get_username()}."))
        self.stdout.write("")
        self.stdout.write("In an authenticator app (Google Authenticator, Microsoft Authenticator, Authy, 2FAS):")
        self.stdout.write("  add an account, choose 'Enter a setup key', and type:")
        self.stdout.write("")
        self.stdout.write(f"    Account : {issuer} ({user.get_username()})")
        self.stdout.write(f"    Key     : {grouped}")
        self.stdout.write("    Type    : time based, 6 digits")
        self.stdout.write("")
        self.stdout.write(f"  Or open this link on the phone: {totp.provisioning_uri(secret, user.get_username(), issuer)}")
        self.stdout.write("")
        self.stdout.write(self.style.WARNING("Anyone who sees this key can make codes for this account. Clear the screen when you are done."))

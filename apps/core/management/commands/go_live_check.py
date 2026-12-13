from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import checks
from django.core.management.base import BaseCommand, CommandError

from apps.core.models import SiteSettings, StaffTotp
from apps.listings.models import Listing

# Django's deployment check also reports these two. They are choices, not faults, for this site.
ACCEPTED_CHECKS = {"security.W005", "security.W021"}


class Command(BaseCommand):
    help = "Check that this installation is ready for real visitors. Run it on the live server with production settings."

    def handle(self, *args, **options):
        lines = []

        def ok(text):
            lines.append(("OK  ", text))

        def warn(text):
            lines.append(("WARN", text))

        def fail(text):
            lines.append(("FAIL", text))

        # --- settings ---
        if settings.DEBUG:
            fail("DEBUG is on. Use DJANGO_SETTINGS_MODULE=config.settings.prod.")
        else:
            ok("DEBUG is off.")

        key = settings.SECRET_KEY or ""
        if len(key) < 50 or key.lower().startswith("change-me"):
            fail("DJANGO_SECRET_KEY is missing, short or still the example value. Use 50 or more random characters.")
        else:
            ok("Secret key is long and not the example value.")

        hosts = [h for h in settings.ALLOWED_HOSTS if h]
        if not hosts or "*" in hosts or any(h in ("localhost", "127.0.0.1", "[::1]") for h in hosts):
            fail(f"DJANGO_ALLOWED_HOSTS must list only your real domain (now: {', '.join(hosts) or 'empty'}).")
        else:
            ok(f"Allowed hosts: {', '.join(hosts)}.")

        if not settings.SITE_URL.startswith("https://"):
            fail("SITE_URL must start with https:// (links, link previews and CSRF depend on it).")
        else:
            ok(f"SITE_URL is {settings.SITE_URL}.")

        if not settings.SECURE_SSL_REDIRECT:
            fail("SECURE_SSL_REDIRECT is off, so http:// pages are not sent to https://.")
        else:
            ok("HTTP is redirected to HTTPS.")

        if not (settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE):
            fail("Session and CSRF cookies are not marked secure.")
        else:
            ok("Session and CSRF cookies are secure.")

        if (settings.SECURE_HSTS_SECONDS or 0) < 31536000:
            warn("HSTS is shorter than a year. Raise DJANGO_HSTS_SECONDS to 31536000 once HTTPS is confirmed working.")
        else:
            ok("HSTS is set for a year.")

        if not settings.MANAGE_REQUIRE_2FA:
            fail("Two-step login is off. Run `python manage.py enroll_2fa USERNAME` for each staff account, then set MANAGE_REQUIRE_2FA=1.")
        else:
            ok("Two-step login is required for the staff console and the Django admin.")
            enrolled = set(StaffTotp.objects.filter(confirmed_at__isnull=False).values_list("user_id", flat=True))
            missing = [u.get_username() for u in get_user_model().objects.filter(is_staff=True, is_active=True) if u.pk not in enrolled]
            if missing:
                fail(f"These staff accounts have no authenticator and would be locked out: {', '.join(missing)}. Run: python manage.py enroll_2fa USERNAME")
            else:
                ok("Every staff account has an authenticator.")

        if settings.MANAGE_PREFIX == "manage/":
            warn("The staff console is at the well-known /manage/ address. Set MANAGE_PREFIX in .env to a private path.")
        else:
            ok("The staff console is on a private address.")

        if settings.DJANGO_ADMIN_PATH.strip("/") in ("admin", "django-admin"):
            fail("DJANGO_ADMIN_PATH is a guessable default. Choose a private path such as kx-7f3q-office/.")
        else:
            ok("The emergency Django admin is on a private path.")

        # --- data ---
        demo = Listing.objects.filter(is_demo=True).count()
        if demo:
            fail(f"Sample listings found: {demo}. Run: python manage.py purge_demo")
        else:
            ok("No sample listings.")

        users = get_user_model().objects
        supers = users.filter(is_superuser=True, is_active=True).count()
        staff = users.filter(is_staff=True, is_active=True).count()
        if not supers:
            fail("There is no active superuser. Run: python manage.py createsuperuser")
        else:
            ok(f"{supers} active superuser(s), {staff} active staff account(s).")
        if staff < 2:
            warn("Only one admin account. Add a second staff account so approvals do not depend on one person.")

        site = SiteSettings.load()
        if not (site.admin_whatsapp or site.admin_email):
            fail("Settings has no admin WhatsApp number or email. Visitors would have no way to reach you.")
        else:
            ok("Admin contact details are set.")
        if site.site_name == "ZimStay":
            warn("The saved site name is still ZimStay. Run: python manage.py migrate")

        # --- infrastructure ---
        if not settings.EMAIL_HOST:
            warn("EMAIL_HOST is empty: emails are printed to the log, not sent. You will not be emailed about new listings.")
        else:
            ok("Email is configured.")

        engine = settings.DATABASES["default"]["ENGINE"]
        if "sqlite" in engine:
            warn("The database is SQLite. That is fine to start, but schedule `python manage.py backup_site` every day.")
        else:
            ok("The database is not SQLite.")

        if "locmem" in settings.CACHES["default"]["BACKEND"]:
            warn("Rate limits and login lockouts are counted per worker. With several workers set DJANGO_CACHE=db and run: python manage.py createcachetable")
        else:
            ok("Rate limits use a shared cache.")

        media = Path(settings.MEDIA_ROOT)
        if not media.exists():
            fail(f"The media folder does not exist: {media}")
        else:
            ok(f"Photos are stored in {media}.")
        if settings.SERVE_MEDIA:
            warn("SERVE_MEDIA is on. On a real host let the web server serve /media/ and set SERVE_MEDIA=0.")

        # --- Django's own deployment checks ---
        for message in checks.run_checks(include_deployment_checks=True):
            if message.id in ACCEPTED_CHECKS or message.level < checks.WARNING:
                continue
            warn(f"Django check {message.id}: {message.msg}")

        for level, text in lines:
            style = {"OK  ": self.style.SUCCESS, "WARN": self.style.WARNING, "FAIL": self.style.ERROR}[level]
            self.stdout.write(style(f"{level}  {text}"))

        failures = sum(1 for level, _ in lines if level == "FAIL")
        warnings = sum(1 for level, _ in lines if level == "WARN")
        self.stdout.write("")
        if failures:
            raise CommandError(f"{failures} problem(s) must be fixed before launch ({warnings} warning(s)).")
        self.stdout.write(self.style.SUCCESS(f"Ready. {warnings} warning(s) to read."))

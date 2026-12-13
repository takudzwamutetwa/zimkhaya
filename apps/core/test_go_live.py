import shutil
import tempfile
import zipfile
from io import StringIO
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from apps.core.models import StaffTotp
from apps.core.totp import new_secret

from apps.listings.testing import ZimStayTestCase

LIVE = dict(
    DEBUG=False,
    SECRET_KEY="k" * 64,
    ALLOWED_HOSTS=["zimkhaya.example"],
    SITE_URL="https://zimkhaya.example",
    SECURE_SSL_REDIRECT=True,
    SESSION_COOKIE_SECURE=True,
    CSRF_COOKIE_SECURE=True,
    SECURE_HSTS_SECONDS=31536000,
    DJANGO_ADMIN_PATH="private-office-x7/",
    MANAGE_REQUIRE_2FA=True,
    MANAGE_PREFIX="office-x7/",
)


class GoLiveCheckTests(ZimStayTestCase):
    def run_check(self):
        out = StringIO()
        try:
            call_command("go_live_check", stdout=out)
            failed = False
        except CommandError:
            failed = True
        return out.getvalue(), failed

    def test_sample_listings_block_launch(self):
        User.objects.create_superuser("boss", password="correct-horse-battery")
        self.make_listing(is_demo=True)
        with override_settings(**LIVE):
            text, failed = self.run_check()
        self.assertTrue(failed)
        self.assertIn("Sample listings found: 1", text)

    def test_clean_install_passes_with_warnings_only(self):
        boss = User.objects.create_superuser("boss", password="correct-horse-battery")
        StaffTotp.objects.create(user=boss, secret=new_secret(), confirmed_at=timezone.now())
        from apps.core.models import SiteSettings

        site = SiteSettings.load()
        site.admin_whatsapp = "263771234567"
        site.save()
        with override_settings(**LIVE):
            text, failed = self.run_check()
        self.assertFalse(failed, text)
        self.assertIn("No sample listings.", text)

    def test_staff_without_an_authenticator_block_launch(self):
        User.objects.create_superuser("boss", password="correct-horse-battery")
        with override_settings(**LIVE):
            text, failed = self.run_check()
        self.assertTrue(failed)
        self.assertIn("no authenticator", text)

    def test_default_settings_fail(self):
        text, failed = self.run_check()
        self.assertTrue(failed)
        self.assertIn("FAIL", text)


class BackupTests(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        self.media = Path(tempfile.mkdtemp(prefix="zk-media-"))
        self.dest = Path(tempfile.mkdtemp(prefix="zk-backup-"))
        (self.media / "listings").mkdir()
        (self.media / "listings" / "a.jpg").write_bytes(b"photo")
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.dest, ignore_errors=True)

    def test_backup_contains_photos_and_old_ones_are_pruned(self):
        with override_settings(MEDIA_ROOT=self.media):
            for _ in range(4):
                call_command("backup_site", dir=str(self.dest), keep=2, stdout=StringIO())
        archives = sorted(self.dest.glob("zimkhaya-*.zip"))
        self.assertEqual(len(archives), 2)
        with zipfile.ZipFile(archives[-1]) as z:
            self.assertIn("media/listings/a.jpg", z.namelist())

import base64
from io import StringIO

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone

from apps.core import totp
from apps.core.models import StaffTotp
from apps.listings.testing import ZimStayTestCase

PASSWORD = "correct-horse-battery"


class TotpMathTests(SimpleTestCase):
    # RFC 6238 test key "12345678901234567890"; the RFC lists 8-digit codes, we show the last 6.
    SECRET = base64.b32encode(b"12345678901234567890").decode()

    def test_matches_the_rfc_test_vectors(self):
        self.assertEqual(totp.code_for(self.SECRET, 59 // 30), "287082")
        self.assertEqual(totp.code_for(self.SECRET, 1111111109 // 30), "081804")

    def test_accepts_one_step_of_drift_and_no_more(self):
        step = 1111111109 // 30
        code = totp.code_for(self.SECRET, step)
        self.assertEqual(totp.verify(self.SECRET, code, now=step * 30), step)
        self.assertEqual(totp.verify(self.SECRET, code, now=(step + 1) * 30), step)
        self.assertIsNone(totp.verify(self.SECRET, code, now=(step + 2) * 30))

    def test_a_used_code_cannot_be_replayed(self):
        step = 1111111109 // 30
        code = totp.code_for(self.SECRET, step)
        self.assertIsNone(totp.verify(self.SECRET, code, last_step=step, now=step * 30))

    def test_rejects_junk(self):
        self.assertIsNone(totp.verify(self.SECRET, "", now=0))
        self.assertIsNone(totp.verify(self.SECRET, "12345", now=0))
        self.assertIsNone(totp.verify(self.SECRET, "abcdef", now=0))

    def test_new_secrets_are_random_and_usable(self):
        a, b = totp.new_secret(), totp.new_secret()
        self.assertNotEqual(a, b)
        self.assertEqual(len(totp.code_for(a, 1)), 6)


@override_settings(MANAGE_REQUIRE_2FA=True)
class TwoStepLoginTests(ZimStayTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.staff = User.objects.create_user("clerk", password=PASSWORD, is_staff=True)
        self.secret = totp.new_secret()
        StaffTotp.objects.create(user=self.staff, secret=self.secret, confirmed_at=timezone.now())
        self.client.force_login(self.staff)

    def good_code(self):
        return totp.code_for(self.secret, totp.current_step())

    def wrong_code(self):
        valid = {totp.code_for(self.secret, totp.current_step() + n) for n in (-1, 0, 1)}
        return next(c for c in ("000000", "111111", "222222") if c not in valid)

    def test_a_password_alone_is_not_enough(self):
        for url in ["/manage/", "/manage/pending/", "/manage/properties/new/", "/manage/settings/", "/manage/activity/"]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response["Location"].startswith("/manage/verify/"), url)

    def test_posting_without_the_code_changes_nothing(self):
        response = self.client.post("/manage/properties/new/", {"lister_name": "x"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/manage/verify/"))

    def test_wrong_code_is_refused(self):
        response = self.client.post("/manage/verify/", {"code": self.wrong_code(), "next": "/manage/pending/"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not right")
        self.assertEqual(self.client.get("/manage/").status_code, 302)

    def test_right_code_opens_the_console_and_returns_to_the_page(self):
        response = self.client.post("/manage/verify/", {"code": self.good_code(), "next": "/manage/pending/"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/manage/pending/")
        self.assertEqual(self.client.get("/manage/").status_code, 200)
        self.assertEqual(self.client.get("/manage/pending/").status_code, 200)

    def test_a_code_cannot_be_used_twice(self):
        code = self.good_code()
        self.assertEqual(self.client.post("/manage/verify/", {"code": code}).status_code, 302)
        other = Client()
        other.force_login(self.staff)
        response = other.post("/manage/verify/", {"code": code})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(other.get("/manage/").status_code, 302)

    def test_codes_can_have_a_space_in_the_middle(self):
        code = self.good_code()
        response = self.client.post("/manage/verify/", {"code": code[:3] + " " + code[3:]})
        self.assertEqual(response.status_code, 302)

    def test_an_account_without_an_authenticator_cannot_pass(self):
        clerk = User.objects.create_user("newbie", password=PASSWORD, is_staff=True)
        client = Client()
        client.force_login(clerk)
        page = client.get("/manage/verify/")
        self.assertContains(page, "no authenticator")
        self.assertEqual(client.post("/manage/verify/", {"code": "123456"}).status_code, 200)
        self.assertEqual(client.get("/manage/").status_code, 302)

    def test_signed_out_and_non_staff_still_go_to_the_password_page(self):
        client = Client()
        self.assertTrue(client.get("/manage/").headers["Location"].startswith("/manage/login/"))
        self.assertTrue(client.get("/manage/verify/").headers["Location"].startswith("/manage/login/"))
        member = User.objects.create_user("visitor", password=PASSWORD)
        client.force_login(member)
        self.assertTrue(client.get("/manage/").headers["Location"].startswith("/manage/login/"))

    def test_next_cannot_point_off_the_console(self):
        response = self.client.post("/manage/verify/", {"code": self.good_code(), "next": "https://evil.example/"})
        self.assertEqual(response["Location"], "/manage/")

    def test_repeated_wrong_codes_are_throttled(self):
        statuses = [self.client.post("/manage/verify/", {"code": self.wrong_code()}).status_code for _ in range(8)]
        self.assertIn(429, statuses)

    def test_sign_out_ends_the_verified_session(self):
        self.client.post("/manage/verify/", {"code": self.good_code()})
        self.assertEqual(self.client.get("/manage/").status_code, 200)
        self.client.post("/manage/logout/")
        self.assertEqual(self.client.get("/manage/").status_code, 302)

    def test_the_django_admin_needs_the_second_step_too(self):
        boss = User.objects.create_superuser("boss", password=PASSWORD)
        StaffTotp.objects.create(user=boss, secret=self.secret, confirmed_at=timezone.now())
        self.client.force_login(boss)
        response = self.client.get("/django-admin/", follow=True)
        self.assertIn("/manage/verify/", response.redirect_chain[-1][0])
        self.client.post("/manage/verify/", {"code": self.good_code(), "next": "/django-admin/"})
        self.assertEqual(self.client.get("/django-admin/").status_code, 200)


class TwoStepOffByDefaultTests(ZimStayTestCase):
    def test_nothing_changes_when_the_setting_is_off(self):
        staff = User.objects.create_user("clerk", password=PASSWORD, is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/manage/").status_code, 200)


class EnrolCommandTests(ZimStayTestCase):
    def test_enrol_saves_a_key_and_prints_it(self):
        User.objects.create_user("clerk", password=PASSWORD, is_staff=True)
        out = StringIO()
        call_command("enroll_2fa", "clerk", stdout=out)
        entry = StaffTotp.objects.get(user__username="clerk")
        self.assertIsNotNone(entry.confirmed_at)
        self.assertIn(entry.secret[:4], out.getvalue())
        self.assertIn("6 digits", out.getvalue())

    def test_enrolling_again_replaces_the_key(self):
        User.objects.create_user("clerk", password=PASSWORD, is_staff=True)
        call_command("enroll_2fa", "clerk", stdout=StringIO())
        first = StaffTotp.objects.get().secret
        call_command("enroll_2fa", "clerk", stdout=StringIO())
        self.assertNotEqual(StaffTotp.objects.get().secret, first)

    def test_remove(self):
        User.objects.create_user("clerk", password=PASSWORD, is_staff=True)
        call_command("enroll_2fa", "clerk", stdout=StringIO())
        call_command("enroll_2fa", "clerk", remove=True, stdout=StringIO())
        self.assertFalse(StaffTotp.objects.exists())

    def test_refuses_unknown_and_non_staff_accounts(self):
        User.objects.create_user("visitor", password=PASSWORD)
        with self.assertRaises(CommandError):
            call_command("enroll_2fa", "nobody", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("enroll_2fa", "visitor", stdout=StringIO())

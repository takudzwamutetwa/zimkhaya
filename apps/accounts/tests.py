from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase

from .models import Profile

User = get_user_model()


def make_owner(email="owner@example.com", password="a-long-passphrase-9"):
    user = User.objects.create_user(username=email, email=email, password=password)
    Profile.objects.create(user=user, role="owner", display_name="Owner One", phone="+263772223333")
    return user


class AuthPagesTests(TestCase):
    def test_pages_render_with_password_toggle(self):
        for url in ("/account/login/", "/account/join/", "/account/password/reset/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
        self.assertContains(self.client.get("/account/login/"), "data-pw-toggle")
        signup = self.client.get("/account/join/")
        self.assertContains(signup, "data-pw-check")
        self.assertContains(signup, "data-rule=\"length\"")

    def test_failed_login_keeps_email(self):
        make_owner()
        r = self.client.post("/account/login/", {"username": "owner@example.com", "password": "wrong"})
        self.assertContains(r, 'value="owner@example.com"')
        self.assertNotContains(r, "wrong")

    def test_signup_duplicate_email_offers_sign_in(self):
        make_owner()
        r = self.client.post("/account/join/", {"role": "owner", "display_name": "Sam Dube", "email": "owner@example.com",
                                                "phone": "0772 223 334", "password": "a-long-passphrase-9", "terms": "on"})
        self.assertContains(r, "Sign in instead")

    def test_signup_weak_password_rejected(self):
        r = self.client.post("/account/join/", {"role": "owner", "display_name": "Sam Dube", "email": "sam@example.com",
                                                "phone": "0772 223 334", "password": "short", "terms": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(email="sam@example.com").exists())

    def test_signup_honours_safe_next_only(self):
        data = {"role": "owner", "display_name": "Sam Dube", "email": "sam@example.com", "phone": "0772 223 334",
                "password": "a-long-passphrase-9", "terms": "on"}
        r = self.client.post("/account/join/", {**data, "next": "https://evil.example/"})
        self.assertEqual(r["Location"], "/account/")

    def test_password_reset_flow(self):
        make_owner()
        r = self.client.post("/account/password/reset/", {"email": "owner@example.com"})
        self.assertRedirects(r, "/account/password/reset/sent/")
        self.assertEqual(len(mail.outbox), 1)
        link = [w for w in mail.outbox[0].body.split() if "/account/password/reset/" in w][0]
        path = "/" + link.split("/", 3)[3]
        r = self.client.get(path, follow=True)  # token redirects to the set-password form
        self.assertContains(r, "New password")
        form_url = r.redirect_chain[-1][0]
        r = self.client.post(form_url, {"new_password1": "another-long-pass-77"})
        self.assertRedirects(r, "/account/password/reset/complete/")
        self.assertTrue(User.objects.get(email="owner@example.com").check_password("another-long-pass-77"))

    def test_reset_sends_nothing_for_unknown_or_staff(self):
        User.objects.create_user(username="boss", email="boss@example.com", password="x-long-pass-123", is_staff=True)
        for email in ("nobody@example.com", "boss@example.com"):
            r = self.client.post("/account/password/reset/", {"email": email})
            self.assertRedirects(r, "/account/password/reset/sent/")
        self.assertEqual(len(mail.outbox), 0)

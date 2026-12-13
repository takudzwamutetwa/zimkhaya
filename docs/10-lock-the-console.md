# 10. Lock the staff console

Do these in order. Steps 1 to 3 take about 10 minutes and need no code changes.

## 1. Contain it today (PythonAnywhere Bash console)

```
workon zimkhaya            # or: source ~/.virtualenvs/zimkhaya/bin/activate
cd ~/zimkhaya
export DJANGO_SETTINGS_MODULE=config.settings.prod
```

**Find out who can sign in.** Your laptop database came with its accounts.
```
python manage.py shell
```
```
from django.contrib.auth import get_user_model
U = get_user_model()
for u in U.objects.all(): print(u.pk, u.username, "staff" if u.is_staff else "-", "super" if u.is_superuser else "-", "active" if u.is_active else "off", u.last_login)
```
- Any account you do not recognise, or a test or demo account: switch it off with `U.objects.filter(username="NAME").update(is_active=False, is_staff=False, is_superuser=False)`.
- Every account you keep: leave the shell (`exit()`), then run `python manage.py changepassword NAME` and choose a new long password (12+ characters, not used anywhere else).

**Sign everyone out** (in the shell):
```
from django.contrib.sessions.models import Session
Session.objects.all().delete()
```

**Remove sample data:** `python manage.py purge_demo`

**Change the secret key:** in `.env` replace `DJANGO_SECRET_KEY` with a new one from `python -c "import secrets; print(secrets.token_urlsafe(60))"`. This also signs out anyone still holding an old session.

Press **Reload** on the Web tab.

## 2. Add the new files (only these changed)

Copy the files from `zimkhaya_security_patch.zip` over the same paths in `~/zimkhaya` (Files tab, Upload, or unzip in a console). Then:
```
python manage.py migrate
```
It should say `Applying core.0003_stafftotp... OK`.

## 3. Enrol your authenticator

On your phone, install Google Authenticator, Microsoft Authenticator, Authy or 2FAS. In the console, for each staff account:
```
python manage.py enroll_2fa YOURUSERNAME
```
It prints a key. In the app choose **Add account > Enter a setup key**, type the account name and the key, **time based**, 6 digits. Clear the console afterwards (type `clear`).

Do this for every staff account, **including your own, before the next step**: once two-step login is on, an account with no authenticator cannot open the console.

## 4. Turn it on and move the console

In `.env` add:
```
MANAGE_REQUIRE_2FA=1
MANAGE_PREFIX=pick-a-private-word-7f3q
```
Press **Reload**. Now:
- `https://yourdomain/manage/` no longer exists (404).
- Your console is `https://yourdomain/pick-a-private-word-7f3q/login/`. Bookmark it; do not share it.
- Signing in takes your username and password, then the 6-digit code from the app.
- The emergency Django admin (your `DJANGO_ADMIN_PATH`) asks for the same code.

## 5. Check

```
python manage.py go_live_check
```
There should be no FAIL. Then try it: open the old `/manage/` address (expect "page not found"), sign in at the new address, and confirm the code is asked for. Open a private window, type the new address, sign in with a wrong password and confirm it is refused.

## If the phone is lost or replaced

On the server console: `python manage.py enroll_2fa USERNAME` makes a new key (the old one stops working). `python manage.py enroll_2fa USERNAME --remove` switches that account's authenticator off (it then cannot sign in while two-step login is required).

## What this protects against, and what it does not

- **Stolen or guessed password:** the attacker also needs the code from your phone. Codes change every 30 seconds and each can be used once.
- **Someone finding the console address:** the old address is gone, the private one is not listed anywhere, and failed attempts are throttled.
- **Not covered:** a phone that is itself taken over, or someone with access to your hosting account or the server files. Keep two-step login on your hosting, email and domain accounts too.

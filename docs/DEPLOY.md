# 06 - Deployment Guide (test host)

> **Going live with real visitors?** Use `docs/09-go-live.md` instead. This file is for the free test copy.

Written 13 Nov 2026 for **module 4**, extended for **module 5**. Covers a free test copy so the product owner can open ZimKhaya on a phone. **Not for real listings.** The production host is still to be chosen (section 8).

## 1. Why PythonAnywhere for the test copy

Limits were checked on 13 Nov 2026 from the providers' own documentation and independent summaries. They change often, so look at each host's pricing page before relying on this table.

| | PythonAnywhere free (Beginner) | Render free |
|---|---|---|
| Keeps uploaded photos and the SQLite file | **Yes** (persistent files, 512 MB) | **No.** The filesystem is wiped on every restart, redeploy and idle spin-down |
| Idle behaviour | Always reachable | Spins down after 15 minutes, about a minute to wake |
| Database | SQLite file | Free Postgres expires after 30 days |
| Outbound email (SMTP) | Blocked (allowlist only) | Ports 25, 465 and 587 blocked |
| Custom domain | No (`USERNAME.pythonanywhere.com`) | Yes |
| CPU allowance | **100 CPU-seconds a day** | 0.1 CPU, 512 MB RAM |
| Web apps | 1 | Several |

Render's free plan cannot hold test listings with photos, so it is not suitable. PythonAnywhere free is suitable for testing, with the limits in section 6.

## 2. Before you start

Deploy from **your working project folder**, not from the delivery zips. Your folder contains the `migrations/` files that `makemigrations` created on your machine. The zips never contain them.

Run the tests on your own machine first (`python manage.py test`). Do not deploy a module whose tests fail.

## 3. Set up

Replace `USERNAME` with your PythonAnywhere username everywhere.

1. **Create the account** at pythonanywhere.com (Beginner, free). Your site will be `https://USERNAME.pythonanywhere.com`.
2. **Upload the project.** Zip your project folder without `venv`, `db.sqlite3`, `media`, `staticfiles` and `.env`. In the **Files** tab, upload the zip to your home folder. Open a **Bash console** and run:
   ```
   unzip zimstay.zip -d zimstay
   cd zimstay
   ```
   (If your project is on GitHub you can `git clone` it instead.)
3. **Create the virtual environment** (use a Python version the Web tab offers, 3.11 or newer):
   ```
   mkvirtualenv zimstay --python=python3.12
   pip install -r requirements.txt
   ```
   Later visits: `workon zimstay`.
4. **Create `.env`** in the project folder (`nano .env`), based on `.env.example`:
   ```
   DJANGO_SECRET_KEY=<a long random string, 50 or more characters>
   DJANGO_ALLOWED_HOSTS=USERNAME.pythonanywhere.com
   SITE_URL=https://USERNAME.pythonanywhere.com
   SERVE_MEDIA=0
   DJANGO_ADMIN_PATH=pick-a-private-path/
   ```
   Leave `EMAIL_HOST` empty (section 6). Leave `DATABASE_URL` empty so SQLite is used.
   Generate a key with: `python -c "import secrets; print(secrets.token_urlsafe(50))"`
5. **Prepare the database and files** (still in the Bash console, with the environment active):
   ```
   export DJANGO_SETTINGS_MODULE=config.settings.prod
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py seed_locations
   python manage.py collectstatic --noinput
   ```
   Optional sample listings: `python manage.py seed_demo`. It resizes about 54 images and can use a large share of the 100 CPU-seconds you get each day. Run it once, on a day you are not testing photo uploads, or skip it and add a few real-looking listings through the form.
6. **Create the web app.** Web tab, **Add a new web app**, **Manual configuration**, the same Python version. Then set:
   - **Source code:** `/home/USERNAME/zimstay`
   - **Virtualenv:** `/home/USERNAME/.virtualenvs/zimstay`
   - **Static files:** URL `/static/` to directory `/home/USERNAME/zimstay/staticfiles`, and URL `/media/` to directory `/home/USERNAME/zimstay/media`
   - **Force HTTPS:** on
7. **Edit the WSGI file** (link on the Web tab). Replace everything with:
   ```python
   import os
   import sys

   path = "/home/USERNAME/zimstay"
   if path not in sys.path:
       sys.path.insert(0, path)

   os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.prod"

   from django.core.wsgi import get_wsgi_application

   application = get_wsgi_application()
   ```
8. Press **Reload**.

## 4. First checks

- `https://USERNAME.pythonanywhere.com/` shows the home page with styling.
- `https://USERNAME.pythonanywhere.com/manage/` asks you to sign in. Sign in with the superuser.
- **Settings** (sidebar): set the admin WhatsApp number. Email stays blank on the free plan.
- Submit a listing through `/list-accommodation/` with two small photos. Approve it in `/manage/`. Open it, then send a Request Introduction. Check it appears under **Enquiries**.
- Open the site on a phone. Check the filter sheet, the gallery and the form.

If the page keeps redirecting, set `DJANGO_SSL_REDIRECT=0` in `.env` and reload. Look in the **error log** (Web tab) for any other problem.

## 5. Updating the test copy

Follow the rule in the build notes: ship only the files that changed, and never overwrite configured files.

1. Upload or `git pull` only the changed files. **Never overwrite** `.env`, `db.sqlite3` or the `media/` folder.
2. If a module added or changed models, upload your new `migrations/` files too, then run `python manage.py migrate`.
3. Run `python manage.py collectstatic --noinput`.
4. Press **Reload** on the Web tab.

## 6. What the free plan cannot do

| Limit | Effect on ZimKhaya | What to do |
|---|---|---|
| Outbound internet is limited to an allowlist | The admin is **not emailed** about new listings or enquiries | Rely on the dashboard counts and sidebar badges. Check them each visit. Emails appear in the error log only |
| 100 CPU-seconds a day | Photo processing is the heavy part (my estimate: a second or more of CPU per large phone photo, not measured). Testing with many photos can use it up, and the site then slows or stops until tomorrow | Test with small photos and few uploads. Watch the usage figure on the Account page |
| 512 MB storage | Photos fill it quickly on real use | Fine for testing |
| No custom domain | Link previews and sharing use the `pythonanywhere.com` address | Fine for testing |
| Scheduled tasks | Sources disagree on whether the free plan has one daily task. Check the **Tasks** tab | Needed only for module 5 |
| Free apps may need a periodic confirmation to stay up | The site can be switched off if you ignore the prompt | Look for a button on the Web tab and use it when asked |
| Single worker | Rate limits are counted in memory by one process, which is correct here | On a host with several workers, switch the cache to the database before launch |

## 6b. The daily job (module 5)

One command does all the daily work: it pauses listings not confirmed for the auto-pause limit, enforces the retention periods, and emails the daily summary. Each part runs even if another fails.

```
python manage.py run_daily
```

Try it by hand first. `python manage.py flag_stale_listings --dry-run` and `python manage.py purge_expired --dry-run` show what would happen without changing anything.

**PythonAnywhere:** open the **Tasks** tab and, if a daily task is offered on your plan, set it to run once a day (early morning) with this command, replacing `USERNAME`:

```
DJANGO_SETTINGS_MODULE=config.settings.prod /home/USERNAME/.virtualenvs/zimstay/bin/python /home/USERNAME/zimstay/manage.py run_daily
```

If your plan has no scheduled task, run `run_daily` yourself from a Bash console once a week while testing. On the free plan the summary email cannot be sent (see section 6); the command prints the summary instead. Add the output of the last run to your launch notes (AC5.7).

**Other hosts:** use the host's scheduler or cron to run the same command once a day, with `DJANGO_SETTINGS_MODULE=config.settings.prod`.

## 6a. Keep manage links out of logs

Every lister's private link is a URL path, so any server log that records paths contains working links. On PythonAnywhere the access log is private to your account, but **do not share or paste logs**. On a server you run yourself, stop logging that path. For nginx:

```
location /manage-listing/ {
    access_log off;
    proxy_pass http://127.0.0.1:8000;
}
```

## 7. Test-host acceptance (AC4.8)

- [ ] The site opens over HTTPS from a phone
- [ ] A listing can be submitted with photos and approved
- [ ] Photos still show after you press Reload on the Web tab
- [ ] A Request Introduction is saved and appears in Enquiries
- [ ] The private manage link works once, and reissuing it stops the old link
- [ ] `/django-admin/` is at the private path you chose, and `/admin/` does not exist
- [ ] `python manage.py run_daily` runs without errors (and, once a scheduler exists, runs daily)
- [ ] A listing aged past the flag limit appears under Reconfirm, and one aged past the pause limit is hidden and returns when confirmed
- [ ] A report sent from a listing page appears under Reports

## 8. Production host (to decide before launch)

Record the choice in document 05, section 6. Requirements: runs Django (WSGI), HTTPS, persistent storage or object storage for photos, outbound SMTP, a scheduled task, PostgreSQL with daily backups, one custom domain, acceptable speed from Zimbabwe, low monthly cost. Prices and limits for paid plans were **not** checked for this guide. Check them when you choose.

Before real traffic also complete the security checklist in document 05, section 5, run `purge_demo`, and set `DATABASE_URL` to PostgreSQL (install with `pip install -r requirements-prod.txt`).

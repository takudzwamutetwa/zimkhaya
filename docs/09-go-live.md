# 09. Going live with ZimKhaya

Written 17 Nov 2026. This replaces `DEPLOY.md` (the free test copy) for real visitors. Prices and limits below were checked on that date and change often, so look at each provider's own page before you pay.

## 1. What you need before you start

| Item | Why | Notes |
|---|---|---|
| A domain name | Real address, HTTPS, link previews | `.co.zw` or `.com`. Buy from a registrar you can reach and turn on two-step login on that account |
| A hosting plan | Runs the site | Section 2 |
| A way to pay the host | | Check that your card or payment method works for international USD or GBP charges before you rely on it |
| An email sender | New-listing and enquiry alerts to you | Any provider that gives SMTP details (host, port, username, app password) |
| The admin WhatsApp number | Shown as "Ask us on WhatsApp" | Entered in Settings after launch |
| A POTRAZ data-controller licence | The site stores names and phone numbers | Section 8 |
| Your project folder from your laptop | The code | Never upload `db.sqlite3`, `media/`, `venv/` or `.env` |

## 2. Choosing a host

| | PythonAnywhere (paid) | A small VPS (your own server) |
|---|---|---|
| Effort | Lowest. Web tab, no server maintenance | Highest. You install and patch everything |
| Cost | Developer plan about US$10 a month in the sources I found; it adds a custom domain, 20 scheduled tasks and 5 GB storage | Provider dependent. I have not checked VPS prices |
| Database | SQLite works. PostgreSQL appears to need a custom plan (one comparison site says so; confirm on their pricing page) | PostgreSQL available |
| Scheduled jobs | Tasks tab | cron |
| Photos | Served by a static-files mapping | nginx |

**Recommendation: PythonAnywhere Developer plan with SQLite and daily backups.** It is the least work, it matches the guide you already followed for the test copy, and one admin plus modest traffic suits SQLite. Move to a VPS with PostgreSQL later if traffic grows. The free plan is **not** suitable for launch: no custom domain, no scheduled tasks, and outbound email is blocked.

## 3. Put the code on the server (clean data)

The live site must start with an empty database. **Do not copy your laptop's `db.sqlite3`**: it holds your sample listings, test enquiries and development passwords.

Replace `USERNAME` with your host username and `yourdomain.co.zw` with your domain.

1. **Zip the project** without `venv`, `db.sqlite3`, `media`, `staticfiles`, `backups`, `.env` and `__pycache__`. Upload it in the **Files** tab and unzip in a **Bash console**:
   ```
   unzip zimkhaya.zip -d zimkhaya
   cd zimkhaya
   ```
2. **Create the environment:**
   ```
   mkvirtualenv zimkhaya --python=python3.12
   pip install -r requirements.txt
   ```
3. **Create `.env`.** Copy `docs/env.production.example` to `.env`, fill in every line, then lock it:
   ```
   cp docs/env.production.example .env
   nano .env
   chmod 600 .env
   ```
   Make the secret key with `python -c "import secrets; print(secrets.token_urlsafe(60))"`. Choose your own `DJANGO_ADMIN_PATH`.
4. **Build the empty site:**
   ```
   export DJANGO_SETTINGS_MODULE=config.settings.prod
   python manage.py migrate
   python manage.py createcachetable
   python manage.py seed_locations
   python manage.py createsuperuser
   python manage.py collectstatic --noinput
   ```
   `seed_locations` adds the real cities and suburbs. **Do not run `seed_demo`.** If you ever did on this server, run `python manage.py purge_demo`.
5. **Create the web app** (Web tab, Manual configuration, same Python version):
   - Source code `/home/USERNAME/zimkhaya`, virtualenv `/home/USERNAME/.virtualenvs/zimkhaya`
   - Static files: `/static/` to `/home/USERNAME/zimkhaya/staticfiles`, and `/media/` to `/home/USERNAME/zimkhaya/media`
   - **Force HTTPS**: on
   - Edit the WSGI file exactly as in `DEPLOY.md` step 7, but with the paths above.
6. **Connect your domain.** Add your domain in the Web tab, then create the DNS record the host tells you to (usually a CNAME) at your registrar, and turn on the host's HTTPS certificate for it. DNS can take from minutes to a day.
7. Press **Reload**.

## 4. How the admin gets in when the site is live

There are two doors. Neither is linked from the public pages, and search engines are told to stay away (`robots.txt`).

| Door | Address | Who | Used for |
|---|---|---|---|
| **Staff console** | `https://yourdomain.co.zw/manage/login/` | Staff and superusers | Everything day to day: pending listings, add a listing, approve, enquiries, reports, reconfirm |
| **Settings** | `https://yourdomain.co.zw/manage/settings/` | Superuser only | Admin WhatsApp and email, freshness days, ZiG rate |
| **Emergency Django admin** | `https://yourdomain.co.zw/` + your private `DJANGO_ADMIN_PATH` | Superuser only | Creating or disabling staff accounts, fixing data |

Do this once, right after the first sign-in:

1. Sign in at `/manage/login/` with the superuser you created.
2. **Settings**: enter the admin WhatsApp number (any common format, for example 077 123 4567) and your admin email. Optionally enter the ZiG rate. Save.
3. **A second admin**: open the emergency Django admin, **Users, Add user**, set a long password, tick **Staff status** (leave Superuser off), save. A staff user can do everything in the console except Settings, so approvals do not depend on one person.
4. **Bookmark** `/manage/login/` on your phone and laptop. On a phone, "Add to home screen" gives you an app-style icon.
5. **Add a listing**: the console sidebar has **Add a listing**. Fill it in, add photos, tick **Publish straight away**.

Built-in protections on the login: a limit of five failed attempts in 15 minutes, password rules (at least 10 characters, not common, not all numbers), and no staff page is reachable when signed out. **Two-step login** (password plus a 6-digit authenticator-app code) and a **private console address** are set up in `docs/10-lock-the-console.md`; do that before announcing the site. With `MANAGE_PREFIX` set, replace `/manage/` in this guide with your private address.

## 5. Security measures

### Already in the code (you do not need to build these)
- HTTPS enforced, secure and HttpOnly cookies, one-year HSTS, no content sniffing, no framing, strict referrer policy
- A content security policy that allows scripts, styles and fonts only from your own site
- CSRF protection on every form, and a honeypot on public forms
- Rate limits on listing submissions, introduction requests and staff login
- Uploaded photos are re-encoded as images, so a disguised file cannot run; only `.jpg` files are served from `/media/`
- Lister manage links are stored only as hashes, pages carrying them are not cached or indexed, and old links stop working when a new one is issued
- Public pages never show phone numbers, emails, private addresses or notes (covered by automated tests)
- Staff pages are blocked for signed-out users and for non-staff accounts (tested)
- The Django admin sits on a private path you choose

### What only you can do
| Task | How |
|---|---|
| Keep secrets secret | `.env` is only on the server, mode 600, never emailed or pasted into chats |
| Check readiness | `python manage.py go_live_check` on the server. Fix every FAIL; read every WARN |
| Backups | Section 6 |
| Shared rate-limit cache | `DJANGO_CACHE=db` and `python manage.py createcachetable` (needed when the host runs more than one worker) |
| Correct visitor IPs | Section 7, "Check the rate limit" |
| Updates | About once a month, `pip install -U -r requirements.txt` in a console, run the tests on your laptop first, then Reload. Apply Django security releases quickly |
| Account security | Two-step login on the hosting account, the domain registrar and the email account |
| Logs | Do not share or paste server logs: manage links appear in them |
| Least privilege | Give people Staff, not Superuser, unless they need Settings |

## 6. Backups

The database file and the photos are the whole business. They also contain private phone numbers, so treat backups as confidential.

1. In `.env` set `BACKUP_DIR=/home/USERNAME/zimkhaya-backups` (outside the website folders).
2. Run it once by hand: `python manage.py backup_site`. It saves a dated zip (database plus photos) and keeps the newest 14.
3. **Schedule it daily** (Tasks tab):
   ```
   DJANGO_SETTINGS_MODULE=config.settings.prod /home/USERNAME/.virtualenvs/zimkhaya/bin/python /home/USERNAME/zimkhaya/manage.py backup_site
   ```
   Also schedule the daily job from `DEPLOY.md` section 6b: `... manage.py run_daily`.
4. **Copy a backup off the server every week** (download it in the Files tab and keep it somewhere private). A backup on the same account does not protect you if the account is lost.
5. **Test a restore once, before launch**: on a spare folder, unzip a backup, check `db.sqlite3` opens and `media/` has photos. To restore for real: stop the app, replace `db.sqlite3` and the `media` folder from the zip, Reload.
6. If you move to PostgreSQL, `backup_site` saves only the photos; add a `pg_dump` step.

## 7. Launch day

1. `python manage.py go_live_check` shows no FAIL.
2. Open `https://yourdomain.co.zw/` on a phone: styling loads, the padlock shows, `http://` redirects to `https://`.
3. Sign in at `/manage/login/`. Settings are saved.
4. **Check the rate limit.** Submit the public listing form from your phone on mobile data, then from a laptop on a different network. If the second device is blocked straight away, the site sees everyone as one visitor: change `NUM_PROXIES` in `.env` (try 1, then 2) and Reload.
5. Send yourself a test introduction request. It appears under Enquiries, and the alert email arrives. If email does not arrive, test SMTP from a console: `python manage.py shell`, then `from django.core.mail import send_mail; send_mail("test","hello","no-reply@yourdomain.co.zw",["you@example.com"])`.
6. **Add your first real listings with Add a listing.** Aim for at least 20 so that visitors find something.
7. Confirm `https://yourdomain.co.zw/robots.txt` disallows `/manage/` and `/manage-listing/`. Your private admin path should **not** appear there or anywhere public.
8. Soft launch to a small group, fix what they find, then announce.

## 8. Legal: personal data (not legal advice)

ZimKhaya stores names and phone numbers, which Zimbabwe's Cyber and Data Protection Act treats as personal information. POTRAZ is the Data Protection Authority. What I found, which you should confirm with POTRAZ or a lawyer:
- Data controllers need a **licence from POTRAZ** (Form DP1) and must appoint a **Data Protection Officer**.
- Sources disagree on cost: one gives an application fee of US$30, another a licence fee between US$50 and US$2,000, so ask POTRAZ for the current figure for a business of your size.
- POTRAZ announced mandatory compliance inspections from 1 September 2026.
- Before launch, read your **Privacy** and **Terms** pages against what you actually do, including how long you keep data (the daily job enforces the retention periods).

## 9. After launch: weekly rhythm

- Daily: open the dashboard, clear Pending, answer Enquiries.
- Weekly: download a backup, check Reconfirm and Reports, skim the error log.
- Monthly: apply updates (section 5), review who has staff access.

## 10. Launch checklist

- [ ] Hosting plan paid, domain connected, HTTPS padlock showing
- [ ] `.env` filled in from `docs/env.production.example`, mode 600
- [ ] Empty database built with `migrate`, `seed_locations`, `createsuperuser`; no sample data (`go_live_check` clean)
- [ ] Private `DJANGO_ADMIN_PATH` chosen and written down safely
- [ ] Settings: admin WhatsApp, admin email, (optional) ZiG rate
- [ ] Second staff account created
- [ ] Email alerts tested; daily job and daily backup scheduled
- [ ] Restore tested once; first off-server copy taken
- [ ] Rate limit checked from two networks
- [ ] POTRAZ licence application made and DPO named
- [ ] Privacy, Terms, Safety and Help pages read and correct
- [ ] 20 or more real listings added

# ZimKhaya

Find. Rent. Live Better. Zimbabwe's accommodation marketplace, covering every province.
Django, server-rendered. Public browsing needs no account; owners and agents sign in. Project documents are in `docs/` (read `docs/README.md` first).

## Status

| Module | State |
|---|---|
| 0 Foundation | Delivered |
| 1 Public marketplace | Delivered (home, search, listing detail, favourites, static pages, sample data) |
| 2 Submission and manage link | Delivered (four-step listing form, photos, duplicate flags, admin email, private manage link) |
| 3 Admin workspace | Delivered (staff login, dashboard, pending queue, review, properties, activity log, settings) |
| 4 Enquiries | Delivered (Request Introduction form, confirmation, admin inbox and detail, email notification, deployment guide) |
| 5 Freshness and reports | Delivered (daily freshness job, Reconfirm queue, Report form and inbox, daily summary email, retention purge) |
| 6 Agents and requests | Delivered (owner and agent accounts, staff-approved agents, request, accept, fee, manual EcoCash confirmation, unlock; see `docs/11-agents-and-requests.md`) |


## First run (Windows, PowerShell or Command Prompt)

```
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_locations
python manage.py seed_demo
python manage.py test
python manage.py runserver
```

Then open http://127.0.0.1:8000/ . The admin workspace is at http://127.0.0.1:8000/manage/ (sign in with the superuser you created). The emergency back office is at /django-admin/ (superuser only). Settings such as the admin WhatsApp number and email are in the back office under Core, Site settings.

Migration files for `core`, `listings` and `enquiries` are included. If you later change a model, run `python manage.py makemigrations` and commit the new files.

## Commands

| Command | What it does |
|---|---|
| `seed_locations` | All provinces' towns, starter suburbs, amenities, and the settings row. Safe to repeat |
| `import_locations` | Import `city,province,suburb` rows from a CSV (`--dry-run` available) |
| `purge_pending_locations` | Remove lister-suggested places no listing uses |
| `seed_demo` | 18 labelled sample listings with "Sample photo" pictures |
| `purge_demo` | Removes every sample listing, its photo files, and any test enquiries and reports on it. Must be run before launch |
| `flag_stale_listings` | Pauses live listings not confirmed for the auto-pause limit (default 60 days). `--dry-run` shows what would happen |
| `purge_expired` | Enforces the retention periods in document 04, section 9. `--dry-run` shows the counts |
| `send_daily_summary` | Emails the admin the daily counts (no personal details) |
| `run_daily` | Runs the three commands above in order. This is the one to schedule once a day |

## Deploying a test copy

See `docs/DEPLOY.md` (step by step for a free PythonAnywhere account).

## Configuration

Everything comes from `.env` (see `.env.example`). Development uses `config.settings.dev` (set in `manage.py`); `config/wsgi.py` uses `config.settings.prod`, which refuses to start without a secret key and allowed hosts. Photos are served by Django from `/media/` only when `SERVE_MEDIA=1` (images only).

## Rules that matter

- Public views use `Listing.objects.public()` and nothing else.
- Listing status is changed only through `listing.transition(...)`, which writes the audit log.
- No inline scripts or style attributes anywhere: the content security policy blocks them. Put CSS in `static/css/zimstay.css` and JavaScript in `static/js/`.
- Private fields (lister name, phone, email, address, admin notes, manage token) must never appear in a public template. `test_privacy_public_pages` checks this.

## Known gaps in this delivery

- Tests and code were written without being able to run Django in the build environment. Run `python manage.py test` first and send the output of anything that fails.
- Inter is shipped as three subset WOFF files (about 73 KB). The design document asked for one variable woff2 of about 30 KB; swap it later.
- Privacy page retention periods are the proposed ones from document 04 and need your confirmation before launch.

## Hosting on your own server (zimkhaya.co.zw behind Cloudflare)

See `docs/12-self-hosted-cloudflare.md`. In short: unzip on an Ubuntu server and run `sudo bash deploy/setup.sh zimkhaya.co.zw tunnel` (or `direct`).
Home page picture: the built-in illustration is used until you add a photo at `static/img/hero/hero.jpg` (about 2400 x 1100 px, under 400 KB), then run `collectstatic`.

## Getting found on Google

The site ships with the technical SEO done. What is left is telling Google it exists.

1. Make sure `SITE_URL=https://zimkhaya.co.zw` is set in `.env` (canonical links, the sitemap and structured data all use it).
2. Open https://search.google.com/search-console and add the **Domain** property for `zimkhaya.co.zw`. Verify with the DNS TXT record
   (or choose the URL-prefix property and put the token in `GOOGLE_SITE_VERIFICATION` in `.env`, then restart).
3. In Search Console, Sitemaps, submit `https://zimkhaya.co.zw/sitemap.xml`. Do the same in Bing Webmaster Tools (`BING_SITE_VERIFICATION`).
4. In the URL Inspection box, paste the home page and press Request indexing.
5. Run `python manage.py purge_demo` before launch: sample listings are kept out of Google, but real listings are what rank.

What is indexed: the home page, `/rentals/`, city pages (`/rentals/harare/`), suburb pages (`/rentals/harare/avondale/`),
property type pages (`/rentals/harare/houses/`), every live listing, and the help and safety pages. Filtered and sorted
search results, account pages and request forms are kept out. A place page with no listings is kept out until it has one.

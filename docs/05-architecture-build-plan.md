# 05 - Technical Architecture and Build Plan

---

## 1. Stack decisions

| Area | Decision | Reason |
|---|---|---|
| Language and framework | Python 3.11+ and **Django 5.2 LTS** (or the current stable release at build time) | Proven for this builder; built-in auth, forms and permissions |
| Pages | Server-rendered Django templates | Fast on slow phones; link previews work; works without JavaScript |
| Styling | **One hand-written stylesheet using CSS variables** from document 02 | No Node or build step on a Windows machine. This replaces the earlier idea of Tailwind and can be revisited later |
| JavaScript | Small vanilla JS files, progressive enhancement only | Gallery, favourites, form steps, filter sheet |
| Database | SQLite in development and test; **PostgreSQL in production** | Same code on both; no database-specific features |
| Images | Pillow, resized and re-encoded on upload | Data savings and safety |
| Static files | WhiteNoise | No extra server needed |
| Email | Django SMTP backend; console backend in development | Admin notifications |
| Config | Environment variables from a `.env` file (`python-dotenv`) | Secrets stay out of code |
| Server | gunicorn behind the host's HTTPS | Standard |

Python packages: `Django`, `Pillow`, `python-dotenv`, `whitenoise`, `gunicorn`, `dj-database-url`, `psycopg[binary]` (production only). No other runtime dependencies at launch.

## 2. Repository layout

```
zimstay/
  manage.py
  requirements.txt
  .env.example            # template only; the real .env is never shipped or overwritten
  config/                 # settings (base, dev, prod), urls, wsgi
  apps/
    core/                 # settings model, audit log, helpers, base templates
    listings/             # locations, listings, images, public catalogue
    submissions/          # submission form, manage link
    moderation/           # /manage/ workspace
    enquiries/            # enquiries, reports
  templates/              # base.html, partials, messages/, emails/
  static/
    css/zimstay.css
    js/                   # gallery.js, favourites.js, stepper.js, filters.js
    img/                  # logo files, placeholders
    fonts/                # Inter variable woff2
  media/                  # uploaded photos (never in git)
  docs/                   # these documents
  tests/ (or per-app tests.py)
```

## 3. Configuration

`.env.example` documents every variable; the user's own `.env` is never replaced when files are delivered.

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | required, long random string |
| `DJANGO_DEBUG` | `1` in development only |
| `DJANGO_ALLOWED_HOSTS` | comma list |
| `SITE_URL` | public base URL, used in emails and link previews |
| `DATABASE_URL` | blank means SQLite file; otherwise a PostgreSQL URL |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | production email |
| `MEDIA_ROOT` | where photos are stored |
| `DJANGO_ADMIN_PATH` | path of the emergency Django admin, default is not `admin/` |

Production settings turn on: secure cookies, HSTS, `SECURE_SSL_REDIRECT`, `X-Frame-Options: DENY`, `SECURE_CONTENT_TYPE_NOSNIFF`, and a content security policy that allows only same-origin scripts, styles and images.

## 4. Image pipeline

1. Validate file size and type, then open with Pillow, call `verify()`, reopen, and check pixel count (reject above 30 megapixels).
2. Apply EXIF orientation, convert to RGB, strip metadata.
3. Save three JPEG renditions (long edge 1600, 800 and 400 px, quality 78) with random file names under `listings/<yyyy>/<mm>/`.
4. Compute the SHA-256 of the uploaded bytes for duplicate detection.
5. Store nothing of the original.

HEIC is not supported at launch; the form says "Please use JPG, PNG or WebP. On iPhone, choose Most Compatible in camera settings or share the photo as JPG." Card images use `thumb` or `medium` with `loading="lazy"` and explicit width and height to prevent layout shift; the first gallery image on a detail page loads eagerly.

## 5. Security checklist (must pass before any real traffic)

- [ ] `DEBUG` off, strong secret key, correct allowed hosts
- [ ] HTTPS enforced, secure and HttpOnly cookies, HSTS on
- [ ] CSRF on every form; no `csrf_exempt`
- [ ] Public templates never render private fields (automated test, section 7)
- [ ] `/manage/` and settings protected by decorators (automated test)
- [ ] Admin URL and Django admin path are not guessable defaults
- [ ] Uploaded files re-encoded; media directory serves images only and cannot execute anything
- [ ] Manage tokens hashed, never logged, pages not cached or indexed
- [ ] Rate limits and honeypots active and tested
- [ ] Password validators on; admin password is long and unique
- [ ] Error pages leak no internals; logs contain no phone numbers or tokens
- [ ] Daily backup of the database and photos, and a restore tested once
- [ ] `robots.txt` blocks `/manage/`, `/manage-listing/`, `/django-admin/`

## 6. Hosting plan

**Requirements:** runs Django (WSGI), HTTPS, persistent storage for photos or object storage, SMTP, a scheduled task (needed for module 5), reasonable speed from Zimbabwe, and low monthly cost.

| Stage | Plan |
|---|---|
| Test (this week) | A free tier of a Python host, using SQLite and local media, so the product owner can open it on a phone. Not for real listings |
| Launch | Cheapest paid plan that satisfies the requirements, PostgreSQL, daily backups, one custom domain |

Provider names, prices and free-tier limits change often. **Before deployment, check the current free-tier limits (outbound email, storage, scheduled tasks, custom domain, sleeping) of the shortlisted hosts and record the choice here.** The product owner has deployed Django on a shared Python host before; the deployment guide (`docs/DEPLOY.md`, written during module 4) will be step-by-step for the chosen host.

**Chosen test host:** PythonAnywhere free (Beginner) account, proposed on 13 Nov 2026 after checking current limits; see `docs/DEPLOY.md`. Confirm or replace.
**Chosen production host and monthly cost:** to be recorded.

## 7. Testing strategy

Automated tests (Django `TestCase`) are part of every module. A module is not delivered if its tests fail.

| Test | Proves |
|---|---|
| `test_privacy_public_pages` | Home, search, detail, favourites HTML and link-preview tags never contain lister phone, lister email, private address, admin notes, or manage token |
| `test_visibility` | Only `published` listings appear in search and detail; every other status returns 404 |
| `test_search_filters` | Each filter, combinations, sort, pagination, invalid values ignored |
| `test_phone_normalisation` | Accepted and rejected formats |
| `test_submission_flow` | Valid submission creates `pending`; invalid shows errors; honeypot saves nothing; rate limit blocks |
| `test_image_pipeline` | Resizing, metadata removal, rejection of corrupt, oversized and wrong-type files |
| `test_transitions` | Every allowed move works and logs; every other move is refused |
| `test_permissions` | Anonymous users are redirected from `/manage/`; staff cannot open settings; manage token of one listing cannot touch another |
| `test_duplicates` | Phone, address and image-checksum duplicates are flagged and block inline approve |
| `test_enquiry_flow` | Valid enquiry saved with reference and consent; unpublished listing refused; rate limits |
| `test_freshness` (module 5) | 30-day flag, 60-day auto-pause, resume on reconfirm, setting off disables auto-pause |

Manual checks per module: 360 px phone width with no horizontal scroll; browser with JavaScript disabled for core flows; throttled to "Slow 3G" for the home page and a listing page; keyboard-only use of forms.

## 8. Modules, deliverables and acceptance criteria

A module is **done** when every acceptance criterion passes, its tests pass, and it has been delivered as a zip.

### Module 0 - Foundation
Project skeleton, settings split, `.env.example`, base template, stylesheet with all design tokens, logo and favicon wired in, `core` models (SiteSettings, AuditLog), helpers (phone, references, rate limit, WhatsApp link), Inter font, icon sprite, 404 and 500 pages, `README` with Windows setup steps.
**Accept:** `python manage.py runserver` shows a styled placeholder home page; migrations run; the tests directory runs green.

### Module 1 - Public marketplace
Models: City, Suburb, Amenity, Listing, ListingImage. Seed commands: `seed_locations`, `seed_demo`, `purge_demo`. Views: home, search, detail, favourites, static pages, robots, sitemap.
**Accept:**
- AC1.1 Home matches section 7.1 of document 02: hero search, popular suburbs only when 3 or more qualify, 8 recent cards, how it works, list band, footer.
- AC1.2 Search supports every parameter in document 03 section 3, shows a result count, 12 per page, correct empty state.
- AC1.3 Filter panel is a left column at 1024 px and wider and a full-screen sheet on mobile with an Apply button.
- AC1.4 Detail page shows every element in document 02 section 7.3; Request Introduction links to the enquiry form URL.
- AC1.5 Availability line reads `Availability confirmed N days ago` with the exact date on hover or tap; no badge anywhere.
- AC1.6 Sample listings show the gold "Sample listing" label.
- AC1.7 Page source and link-preview tags contain no private fields (`test_privacy_public_pages`).
- AC1.8 Favourites persist across page loads on the same device and render on `/favourites/`.
- AC1.9 No horizontal scroll at 360 px; core flows work with JavaScript off.
- AC1.10 Home page HTML plus CSS plus JavaScript is under 150 KB uncompressed.

### Module 2 - Submission and manage link
Public submission wizard, image pipeline, duplicate detection, manage page, admin email.
**Accept:**
- AC2.1 A valid four-step submission creates a `pending` listing with 1 to 8 processed images and a unique `ZS-` reference.
- AC2.2 The confirmation page shows the reference and a manage link once; the stored token is a hash.
- AC2.3 Validation errors appear next to fields, keep typed answers, and the first error receives focus.
- AC2.4 Rate limits and the honeypot behave as document 04 section 7.
- AC2.5 A pending submission is not visible anywhere publicly.
- AC2.6 The manage page shows status and the admin message and allows reconfirm and mark rented only for a valid link.
- AC2.7 In Changes requested the lister can edit and resubmit, returning the listing to `pending`.
- AC2.8 The admin receives an email on each submission (console output in development).

### Module 3 - Admin workspace
`/manage/` shell, dashboard, pending queue, review screen, properties list, audit log, settings, reissue link.
**Accept:**
- AC3.1 Staff login works; anonymous users are redirected; settings page is superuser only.
- AC3.2 Dashboard shows the four cards and recent submissions as document 02 section 8.2.
- AC3.3 Inline Approve appears only with a photo and no duplicate flag.
- AC3.4 Review shows private contact details with tap-to-call and WhatsApp, and lets the admin reorder, remove and set the cover photo.
- AC3.5 Approve, Request changes and Reject follow the transition table, require their message or reason, and write audit rows.
- AC3.6 Each action offers the correct prefilled WhatsApp message from document 03 section 7.
- AC3.7 Properties list filters by status and searches by reference, suburb, lister name and phone.
- AC3.8 Pause, resume, mark rented, archive and reissue link work, and reissuing invalidates the old link.

### Module 4 - Enquiries
Request Introduction, confirmation, admin inbox and detail, notifications, rate limits.
**Accept:**
- AC4.1 The form validates name, phone and consent, saves an `EQ-` enquiry, and refuses unpublished listings.
- AC4.2 The confirmation shows the reference and the optional prefilled WhatsApp link.
- AC4.3 The admin is emailed and the sidebar and dashboard counts update.
- AC4.4 The Enquiries inbox filters by status; the detail page supports status change and notes, both logged.
- AC4.5 First action time is recorded.
- AC4.6 The two prefilled WhatsApp buttons (seeker and lister) use the right templates.
- AC4.7 Rate limits apply; the honeypot works.
- AC4.8 `docs/DEPLOY.md` and a working test-host deployment exist.

### Module 5 - Freshness and reports (after Friday, before real traffic)
**Accept:** AC5.1 `flag_stale_listings` flags and pauses per settings; AC5.2 Needs reconfirmation queue with one-tap reminders; AC5.3 lister reconfirmation resumes an auto-paused listing; AC5.4 Report form and inbox; AC5.5 daily summary email; AC5.6 `purge_expired` enforces retention; AC5.7 scheduled task configured on the host.

## 9. Delivery schedule (target: Friday 13 Nov 2026)

| Day | Target |
|---|---|
| Wednesday 11 Nov (today) | Documents. Module 0 and the start of Module 1 delivered as `zimstay_module0_1.zip` |
| Thursday 12 Nov | Module 1 finished. Module 2 delivered. Start of Module 3 |
| Friday 13 Nov | Module 3 delivered. Module 4 delivered. Test-host deployment steps |
| After Friday | Module 5, content, real listings, domain, production hosting, launch checklist |

This schedule is tight. If it slips, the order of sacrifice is: polish and extra content first, then Module 4's second WhatsApp button, then Module 4 itself. **Security rules, privacy rules and tests are never cut.**

## 10. How code is delivered

- One zip per module for the first delivery. After that, **only the files that changed**, listed in the message, so edited files on the product owner's machine are never overwritten.
- `.env`, the SQLite database, the `media/` folder and any key files are never included in a zip.
- Each delivery includes: the file list, the commands to run (`pip install -r requirements.txt` only when it changed, `python manage.py makemigrations` and `migrate` when models changed), and what to click to test it.
- Migrations are committed and never edited after delivery; changes go in a new migration.

## 11. Launch checklist (real launch, after module 5)

- [ ] All five modules accepted and tests green
- [ ] Security checklist (section 5) complete
- [ ] `purge_demo` run; no sample data on the live site
- [ ] Suburb list confirmed by the product owner
- [ ] Settings filled in: admin email, admin WhatsApp, freshness days
- [ ] Domain connected, HTTPS working, email sending verified
- [ ] Backup and restore tested
- [ ] Privacy, Terms, Safety and Help pages final, with the retention periods confirmed
- [ ] At least 20 real, permitted listings entered through the submission form
- [ ] Admin has rehearsed: approve, request changes, reject, enquiry, rented, reconfirm
- [ ] Soft launch to a small group, then official launch

## 12. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Two-day schedule is aggressive | Modules slip | Modules are independent; order of sacrifice defined above |
| Lister forgets to report a place as taken | Stale listings return | 30-day flag, 60-day auto-pause, report form |
| One admin is a single point of failure | Slow approvals and enquiries | Targets of 24 hours and 4 working hours; a second admin account can be added in minutes (staff group) |
| Slow connections and failed photo uploads | Abandoned submissions | Client-side resize before upload is an enhancement to add after launch if needed; clear retry messages |
| Free test host limits | Email or storage not working in test | Console email in test; confirm host limits before deployment |
| Scam listings | Loss of trust | Human review, safety note, report button, no money handled |

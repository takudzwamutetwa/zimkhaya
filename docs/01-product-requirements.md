# 01 - Product Requirements

**Product:** ZimKhaya (working name) | **Tagline:** Find. Rent. Live Better.
**Status:** Agreed, ready to build | **Written:** 11 Nov 2026 | **Audience:** developer and partners

This document supersedes the Project Blueprint and the Partner Launch Brief wherever they disagree. Section 9 lists every change.

---

## 1. What ZimKhaya is

A fast, mobile-first website where people in Zimbabwe find rooms, cottages, flats, houses and boarding houses to rent, and where property owners and agents list them for free. It starts in **Harare** and is built in modules so it can expand to other cities without a rewrite.

It replaces the scattered WhatsApp groups and Facebook posts that are slow to search, full of stale listings, and hard to trust.

**It is not** a booking engine, a payments system, a lease or legal service, or a social network. No money moves through ZimKhaya.

## 2. The problem and the promise

| Seeker problem | ZimKhaya answer |
|---|---|
| Listings are scattered and unsearchable | One searchable catalogue with filters |
| Listings are already taken | Availability date on every listing; stale listings are flagged and paused |
| Agents and scammers hide behind WhatsApp | Every listing is reviewed by a person; all contact goes through the admin |
| No clear price or location | Price (USD per month) and suburb are required on every listing |

| Lister problem | ZimKhaya answer |
|---|---|
| Posts get buried in groups | A permanent, well-presented listing with photos |
| Time-wasting enquiries | The admin screens and introduces genuine seekers |
| Complicated sign-up | A 2-minute form, no account |

**Promise:** every published listing was reviewed by a person, shows a real price, a real suburb and photos, and shows when its availability was last confirmed.

## 3. Users

1. **Seeker** - anyone browsing. No account. Mostly on a phone, often on slow or expensive data.
2. **Lister** - owner, agent or caretaker submitting a property. No account. Uses a private manage link.
3. **Admin** - one person at launch. Approves listings, handles enquiries, keeps data fresh.

## 4. Launch scope

### In scope (launch core, modules 1-4)
- Public marketplace: home, search with filters, listing detail, favourites on the visitor's device
- Public listing submission with photos
- Lister manage link (status, mark rented, reconfirm)
- Admin workspace: dashboard, pending queue, review, properties, enquiries, settings
- Request Introduction: in-site enquiry form that notifies the admin
- Safety note and plain "availability confirmed" date on every listing
- Sample data for Harare, clearly labelled

### In scope immediately after Friday (module 5, required before real traffic)
- Stale-listing flag at 30 days, auto-pause at 60 days (both adjustable)
- Public "Report this listing" form and admin Reports inbox
- Reconfirm queue and one-tap reminder messages

### Out of scope at launch
Accounts and logins for seekers or listers, online payments, in-app chat, map view, saved searches and alerts, reviews and ratings, ZiG or other currencies, weekly or daily rates, trust or verification badges, Shona and Ndebele translations, analytics beyond dashboard counts, Landlords and Analytics admin sections, direct seeker-to-lister contact, other cities.

## 5. Functional requirements

IDs are used by acceptance tests in document 05.

### 5.1 Marketplace (module 1)
- **FR-M1** Home page: hero search (suburb, property type, budget), popular suburbs (only those with live listings), recently added listings, how it works, list-your-property call to action.
- **FR-M2** Search results page with filters, sort, result count, pagination (12 per page) and shareable URLs.
- **FR-M3** Filters: suburb, property type, rental type (whole property / room or part), bedrooms (1, 2, 3, 4+), price range in USD, available now, furnished, amenities (water, backup power, parking, security).
- **FR-M4** Sort: newest first (default), price low to high, price high to low.
- **FR-M5** Listing detail: photo gallery, price, location, facts row, description, amenities, availability confirmed date, safety note, Request Introduction button, share on WhatsApp, report link.
- **FR-M6** Only published listings are visible. Any other status returns "not found".
- **FR-M7** Lister phone, lister email, private address and admin notes never appear on any public page, in page source, or in link previews.
- **FR-M8** Favourites: heart on cards, stored on the visitor's own device, listed on a Favourites page.
- **FR-M9** Link previews: share links show title, price, suburb and cover photo.
- **FR-M10** Sample listings show a visible "Sample listing" label and can be removed with one command.

### 5.2 Submission (module 2)
- **FR-S1** Public form, no account, in four steps: Your details, The property, Photos, Review.
- **FR-S2** Required: lister name, phone, role (owner / agent / caretaker), property type, rental type, suburb, price (USD per month), bedrooms, bathrooms, description, at least 1 photo, authority and consent tick boxes.
- **FR-S3** Optional: email, private street address, deposit, available-from date, furnished, amenities, tenant preference, house rules.
- **FR-S4** Photos: 1 to 8, jpg/png/webp, 10 MB each before processing. Photos are resized and compressed on upload.
- **FR-S5** On success the lister sees a reference (ZS-####) and a private manage link, shown once, with a prompt to save it.
- **FR-S6** A submission is saved as Pending Review and is never visible publicly until approved.
- **FR-S7** The admin is emailed on every submission.
- **FR-S8** Abuse protection: hidden honeypot field and rate limits (document 04, section 7).
- **FR-S9** Duplicate detection flags (never blocks) likely duplicates for the admin.

### 5.3 Lister manage link (module 2)
- **FR-L1** The link shows the listing's status and any message from the admin.
- **FR-L2** The lister can mark the listing rented, or reconfirm it is still available.
- **FR-L3** When the admin requests changes, the lister can edit and resubmit through the same link.
- **FR-L4** For anything else the page offers a prefilled WhatsApp message to the admin.
- **FR-L5** The admin can reissue a link, which invalidates the old one.

### 5.4 Admin workspace (module 3)
- **FR-A1** Staff-only login at `/manage/`. Public visitors cannot see or guess admin pages.
- **FR-A2** Dashboard cards: Published, Pending, Enquiries today, Paused. Recent submissions with Approve and Review buttons.
- **FR-A3** Inline Approve works only when the listing has at least one photo and no duplicate flag; otherwise only Review is offered.
- **FR-A4** Review screen shows every field including private contact details, photos, duplicate warnings and an admin notes box.
- **FR-A5** Review actions: Approve, Request changes (with a message to the lister), Reject (with a reason).
- **FR-A6** Properties list with search and status filters; actions: edit, pause, resume, mark rented, archive, reissue manage link.
- **FR-A7** Every status change and edit is written to an audit log with who, when and why.
- **FR-A8** Settings page (superuser only): admin email, admin WhatsApp number, freshness days.

### 5.5 Enquiries (module 4)
- **FR-E1** "Request Introduction" opens a short in-site form: name, phone, optional message (500 characters), consent tick.
- **FR-E2** Saving creates an enquiry with a reference (EQ-####) and shows a confirmation with the reference.
- **FR-E3** The confirmation page offers an optional prefilled WhatsApp message to the admin.
- **FR-E4** The admin is emailed on every enquiry and sees it in the Enquiries inbox with an unread count.
- **FR-E5** Enquiry statuses: New, Contacted, Introduced, Viewing arranged, Closed, Unable to reach. Notes allowed on each.
- **FR-E6** One-tap prefilled WhatsApp messages for the admin to contact the seeker or the lister.
- **FR-E7** Rate limits stop one person flooding the inbox.

### 5.6 Freshness and reports (module 5)
- **FR-F1** A daily command flags published listings not confirmed for 30 days (Needs reconfirmation queue) and pauses them at 60 days. Paused listings are hidden, not deleted, and return when reconfirmed.
- **FR-F2** Thresholds and the auto-pause switch are settings.
- **FR-F3** Public Report form (reason, details, optional phone) and admin Reports inbox with statuses.

## 6. Non-functional requirements

- **Mobile first.** Designed at 360 px width first. No horizontal scrolling at 360 px.
- **Light on data.** Home page HTML, CSS and JavaScript together under 150 KB. Card thumbnails about 40 KB or less. Images lazy-loaded below the fold.
- **Works on weak connections.** Core pages work without JavaScript. JavaScript only improves the gallery, favourites and form steps.
- **Privacy.** Contact details are admin-only. Consent is recorded. Retention rules are in document 04.
- **Accessibility.** Text contrast at least 4.5:1, tap targets at least 44 px, visible focus, labelled form fields, alt text on photos.
- **Reliability.** Daily database backup and photo backup, with a tested restore.
- **Modular.** Each module is its own Django app. Location is data, not code, so adding a city is data entry.

## 7. Trust and safety rules

1. A person reviews every listing before it appears.
2. Private contact details are never public.
3. ZimKhaya never asks for or handles money, and every listing page carries the safety note: *"Never pay a deposit or rent before you have seen the property and met the person you are renting from."*
4. Each listing shows a plain date: *"Availability confirmed on 10 Nov 2026"*. This is a date, not a badge.
5. There are no verification or trust badges at launch. Nothing on the site may imply a check that did not happen.
6. Sample data is labelled. Photos from the infographic are never used as listings.
7. Rejected or reported listings are handled and logged by the admin.

## 8. Success measures (first 8 weeks after real launch)

- 50 or more live Harare listings from real listers
- The admin reviews 90% of submissions within 24 hours
- The admin first responds to 90% of enquiries within 4 working hours
- Fewer than 10% of enquiries concern a listing that was already taken
- Median listing detail page loads in under 3 seconds on a mid-range phone on 3G throttling

## 9. Changes made to the Blueprint, Partner Brief and infographic

| Original | Now | Why |
|---|---|---|
| Next.js, Supabase, Vercel | **Django**, SQLite in development, PostgreSQL in production | The builder's proven stack; built-in permissions; server-rendered share links |
| Lister accounts and portal (Brief) | **No accounts**; private manage link | Decision: public, no accounts for now |
| WhatsApp Lister button, direct contact | **All contact via the admin** | Protects listers' numbers; one admin controls quality |
| Verified badge on listings | **No badges**; plain availability date | Decision: no trust labels at launch |
| Multiple currencies | **USD only, monthly** | Decision |
| Pilot cities: several | **Harare only**, location modelled for expansion | Decision |
| Listing expiry on a short clock | **Stays until confirmed taken**; flag at 30 days, pause at 60 days | Decision, with a safety net so stale listings cannot return |
| Login and Sign Up buttons | **Removed** | No accounts |
| Landlords and Analytics admin pages | **Deferred** | Not needed for launch |
| House-and-pin logo | **New logo**: Z with a roof-ridge top stroke and a gold doorway | Decision |
| Generated property photos | **Never used as real listings** | Honesty; sample data labelled |
| Six-role team chart | **One person**; roles are hats, not people | Reality |

## 10. Open items (owner: product owner)

1. Final domain name
2. Admin WhatsApp number and admin email address
3. Production hosting choice and monthly spend (see document 05, section 8)
4. The list of Harare suburbs (starter list in document 04, section 9, to be corrected)
5. First real listings and who supplies them, with permission to publish their photos
6. Whether the name ZimKhaya is final

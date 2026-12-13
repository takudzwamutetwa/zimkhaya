# ZimKhaya - Project Documents

Zimbabwe's accommodation marketplace, covering every province. Find. Rent. Live Better.

These documents drive the build. Read them in order before writing code, and re-read the relevant one at the start of every build session.

| # | Document | Read it for |
|---|---|---|
| 01 | `01-product-requirements.md` | What we are building, scope, requirement IDs, trust rules, what changed from the original Blueprint and Brief |
| 02 | `02-design-system.md` | Colours sampled from the infographic, type, components, every screen, differences from the infographic |
| 03 | `03-information-architecture.md` | URLs, navigation, search parameters, user flows, message and email templates |
| 04 | `04-data-model-permissions.md` | Models, validation, status rules, permissions, abuse limits, retention, seed data |
| 05 | `05-architecture-build-plan.md` | Stack, config, image pipeline, security checklist, tests, module acceptance criteria, schedule, launch checklist |
| - | `assets/` | Logo mark (light and dark), lockup and favicon |
| - | `ZimKhaya_Partner_Brief_v2.docx` | Plain-English summary for partners |

## Decisions at a glance

- Django, server-rendered; SQLite in development, PostgreSQL in production
- Public site, **no accounts**; listers use a private manage link; one admin
- **All contact goes through the admin** via an in-site Request Introduction form
- **USD only**, monthly rent; **Harare first**, location modelled for other cities
- **No trust or verification labels**; a plain "availability confirmed" date and a safety note
- Listings stay live until confirmed taken, with a 30-day flag and a 60-day auto-pause
- Look taken from the infographic (deep green and gold); new Z-roof logo
- Built in modules 0 to 5; modules 1 to 4 targeted for Friday 13 Nov 2026 on a test host

## Assumptions made while writing (please check)

These were not discussed explicitly. Change them here and in the relevant document if you disagree.

1. **Plain CSS instead of Tailwind** (no build step on Windows).
2. **Custom admin workspace** at `/manage/` to match the infographic dashboard, with Django's own admin kept as an emergency back office.
3. **Retention periods** in document 04 section 9 (rejected 90 days, enquiries 12 months, audit log 24 months).
4. **Rate limits** and the honeypot values in document 04 section 7.
5. **Mobile numbers only** for phone validation at launch.
6. **No URLs allowed in descriptions** at launch (anti-spam).
7. **HEIC photos not supported** at launch.
8. **12 listings per page**; Popular locations hidden until 3 suburbs have live listings.
9. **Admin approval message is sent by the admin** through a prefilled WhatsApp message (no automatic messaging to listers).
10. The 30-day and 60-day freshness values.

## Open items

1. Final domain name and whether ZimKhaya is the final name
2. Admin WhatsApp number and admin email
3. Test host and production host, with monthly cost (check current free-tier limits first)
4. Corrected Harare suburb list
5. First real listings, their sources, and permission to publish their photos
6. Confirmation of retention periods for the Privacy page

## Working rules

- Delivery is one zip per module first, then only changed files. `.env`, databases, `media/` and key files are never shipped or overwritten.
- A module is done when its acceptance criteria and automated tests pass.
- Security and privacy rules are never cut to save time.
- If a decision changes, update the document first, then the code.

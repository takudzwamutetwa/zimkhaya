# 04 - Data Model and Permissions

Django models, rules and access control. All code must work on SQLite (development and test) and PostgreSQL (production): no database-specific features.

---

## 1. App layout

| App | Responsibility |
|---|---|
| `core` | Settings singleton, base templates, helpers (phone, references, rate limit, WhatsApp links), audit log |
| `listings` | Locations, listings, images, amenities, public catalogue views |
| `submissions` | Public submission form and lister manage link |
| `moderation` | Admin workspace (`/manage/`) |
| `enquiries` | Enquiries and reports |

## 2. Models

Field types are Django types. "Private" fields must never be rendered in public templates.

### 2.1 `core.SiteSettings` (singleton, one row)

| Field | Type | Notes |
|---|---|---|
| `site_name` | Char(60) | default `ZimKhaya` |
| `tagline` | Char(120) | default `Find. Rent. Live Better.` |
| `admin_email` | Email | receives notifications |
| `admin_whatsapp` | Char(20) | international digits, e.g. `263771234567` |
| `reconfirm_flag_days` | PositiveSmallInt | default 30 |
| `auto_pause_days` | PositiveSmallInt | default 60 |
| `auto_pause_enabled` | Bool | default True |

### 2.2 `core.AuditLog`

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTime | auto |
| `actor` | FK User, null | null for system or lister |
| `actor_label` | Char(60) | `admin: <username>`, `lister via manage link`, `system` |
| `object_type` | Char(30) | `listing`, `enquiry`, `report`, `settings` |
| `object_id` | PositiveInt | |
| `action` | Char(40) | `submitted`, `approved`, `changes_requested`, `rejected`, `edited`, `paused`, `resumed`, `rented`, `archived`, `reconfirmed`, `link_reissued`, `enquiry_status`, `note` |
| `from_value`, `to_value` | Char(60) | status transitions |
| `note` | Text | reason or message |

Audit rows are append-only. No edit or delete in the UI.

### 2.3 `listings.City` and `listings.Suburb`

`City`: `name`, `slug` (unique), `is_active`, `sort_order`. Seed: Harare.
`Suburb`: `city` FK, `name`, `slug` (unique per city), `is_active`, `sort_order`. Seed list in section 9.

### 2.4 `listings.Amenity`

`key` (unique slug), `label`, `icon`, `is_filter` Bool, `filter_group` (`water`, `power`, `parking`, `security`, blank), `sort_order`.

Seed:

| key | label | filter group |
|---|---|---|
| `borehole` | Borehole | water |
| `council_water` | Council water | water |
| `solar` | Solar or backup power | power |
| `parking` | Parking | parking |
| `secure` | Walled or secure | security |
| `wifi` | Wi-Fi | none |
| `fenced_garden` | Garden | none |
| `prepaid_meter` | Prepaid electricity meter | none |

The search filters are the four groups; a listing matches `amenity=water` if it has any amenity in the `water` group.

### 2.5 `listings.Listing`

| Field | Type | Notes |
|---|---|---|
| `reference` | Char(12), unique | `ZS-` plus id offset by 1000, set after first save |
| `slug` | Slug(80) | from title, not unique, display only |
| `status` | Char(20) | see section 4 |
| `pause_reason` | Char(20), blank | `admin`, `auto_unconfirmed` |
| `is_demo` | Bool | sample data flag |
| `title` | Char(120) | generated if blank |
| `property_type` | Char(20) | `room`, `cottage`, `flat`, `house`, `boarding_house` |
| `rental_scope` | Char(10) | `whole`, `room` |
| `city` | FK City | |
| `suburb` | FK Suburb | |
| `address_private` | Char(200), blank | **Private** |
| `price_usd` | Decimal(8,2) | monthly rent, validated 10 to 20000 |
| `currency` | Char(3) | default `USD`; not shown in forms |
| `rental_period` | Char(10) | default `month`; not shown in forms |
| `deposit_usd` | Decimal(8,2), null | |
| `bedrooms` | PositiveSmallInt | 0 to 12 (0 means studio or bedsitter) |
| `bathrooms` | PositiveSmallInt | 0 to 12 |
| `furnished` | Bool | |
| `available_from` | Date, null | null means available now |
| `tenant_preference` | Char(20) | `any`, `family`, `working`, `students`, `single` |
| `description` | Text | 20 to 2000 characters |
| `house_rules` | Text, blank | up to 500 characters |
| `amenities` | M2M Amenity | |
| `lister_name` | Char(80) | **Private** |
| `lister_phone` | Char(16) | **Private**; E.164, e.g. `+263771234567` |
| `lister_email` | Email, blank | **Private** |
| `lister_role` | Char(10) | `owner`, `agent`, `caretaker` |
| `authority_confirmed_at` | DateTime | consent timestamp |
| `terms_accepted_at` | DateTime | consent timestamp |
| `manage_token_hash` | Char(64) | SHA-256 hex of the token |
| `possible_duplicate_of` | FK self, null | **Private** |
| `duplicate_note` | Char(200), blank | **Private** |
| `admin_notes` | Text, blank | **Private** |
| `submitted_at` | DateTime | |
| `published_at` | DateTime, null | first approval |
| `last_confirmed_at` | DateTime, null | set on approval and every reconfirmation |
| `paused_at`, `rented_at` | DateTime, null | |
| `view_count` | PositiveInt | incremented with `F()` on detail view; excludes staff |
| `created_at`, `updated_at` | DateTime | |

**Indexes:** `(status, suburb)`, `(status, price_usd)`, `(status, bedrooms)`, `(status, published_at)`, `lister_phone`, `reference` (unique).

**Manager:** `Listing.objects.public()` returns only `status = published`. Public views must use it exclusively.

### 2.6 `listings.ListingImage`

| Field | Type | Notes |
|---|---|---|
| `listing` | FK, cascade | |
| `image_large` | Image | long edge 1600 px, JPEG quality 78 |
| `image_medium` | Image | long edge 800 px |
| `image_thumb` | Image | long edge 400 px |
| `sort_order` | PositiveSmallInt | 0 is the cover |
| `checksum` | Char(64) | SHA-256 of the uploaded bytes, for duplicate detection |
| `uploaded_at` | DateTime | |

Original upload bytes are not stored. File names are random. Image metadata (EXIF, GPS) is removed by re-encoding.

### 2.7 `enquiries.Enquiry`

| Field | Type | Notes |
|---|---|---|
| `reference` | Char(12), unique | `EQ-` plus id offset by 2000 |
| `listing` | FK, PROTECT | |
| `seeker_name` | Char(80) | |
| `seeker_phone` | Char(16) | E.164 |
| `message` | Char(500), blank | |
| `consent_share_at` | DateTime | required |
| `status` | Char(20) | `new`, `contacted`, `introduced`, `viewing`, `closed`, `unreachable` |
| `admin_notes` | Text, blank | |
| `created_at` | DateTime | |
| `first_actioned_at` | DateTime, null | set when status first leaves `new` |
| `closed_at` | DateTime, null | |

### 2.8 `enquiries.Report` (module 5)

`reference` (`RP-` plus offset 3000), `listing` FK, `reason` (`unavailable`, `wrong_price`, `suspicious`, `duplicate`, `inappropriate`, `other`), `details` Char(500), `reporter_phone` blank, `status` (`open`, `reviewing`, `resolved`, `dismissed`), `resolution_note`, `created_at`, `resolved_at`.

## 3. Validation rules

| Item | Rule |
|---|---|
| Phone | Accept `07X XXX XXXX`, `+2637XXXXXXXX`, `2637XXXXXXXX`, spaces and dashes ignored. Normalise to `+2637XXXXXXXX`. Mobile numbers only at launch (`071` to `078`). Anything else: "Enter a Zimbabwe mobile number, for example 077 123 4567." |
| Price | Whole or two-decimal USD, 10 to 20000 |
| Photos | 1 to 8; jpg, png or webp; 10 MB each; at most 30 megapixels; opened and re-encoded with Pillow; anything that fails is rejected |
| Description | 20 to 2000 characters; no more than 10 consecutive capital letters in a row; no URLs at launch |
| Title | 0 to 120 characters; generated when blank |
| Name | 2 to 80 characters |
| Enquiry message | 0 to 500 characters |

Normalisation happens in one helper (`core.phone`) used by every form and by search in the admin.

## 4. Status transitions (the only allowed moves)

**Listing**

| From | To | Who | Required |
|---|---|---|---|
| (new) | `pending` | Submission | |
| `pending` | `published` | Admin | at least 1 image |
| `pending` | `changes_requested` | Admin | message |
| `pending` | `rejected` | Admin | reason |
| `changes_requested` | `pending` | Lister (resubmit) | |
| `published` | `paused` | Admin, or system at auto-pause | |
| `published` | `rented` | Lister or admin | |
| `published` | `archived` | Admin | |
| `paused` | `published` | Admin, or lister reconfirm | sets `last_confirmed_at` |
| `rented` | `published` | Admin | sets `last_confirmed_at` |
| `rejected` | `pending` | Admin | |
| any except `archived` | `archived` | Admin | |

Every move creates an `AuditLog` row. A function `listing.transition(to, actor, note)` is the only place status changes; views never assign `status` directly.

**Enquiry:** any status may move to any other, each change logged. `first_actioned_at` is set on the first move away from `new`.

**Reconfirmation (module 5):** reconfirming sets `last_confirmed_at = now`. A published listing with `now - last_confirmed_at >= reconfirm_flag_days` appears in Needs reconfirmation. With `auto_pause_enabled`, one at or beyond `auto_pause_days` moves to `paused` with `pause_reason = auto_unconfirmed`.

## 5. Permissions matrix

| Action | Visitor | Lister (valid manage link) | Staff | Superuser |
|---|---|---|---|---|
| View published listings and search | Yes | Yes | Yes | Yes |
| View unpublished listings publicly | No (404) | Only own, on the manage page | Yes, in `/manage/` | Yes |
| See lister phone, email, private address | No | Own only | Yes | Yes |
| See seeker phone and enquiry | No | No | Yes | Yes |
| Submit a listing | Yes (rate limited) | | | |
| Reconfirm, mark rented | No | Own listing only | Yes | Yes |
| Edit listing details | No | Own, only while Changes requested | Yes | Yes |
| Approve, reject, request changes | No | No | Yes | Yes |
| Create or edit enquiry notes and status | No | No | Yes | Yes |
| Reissue manage link | No | No | Yes | Yes |
| Edit settings | No | No | No | Yes |
| Use `/django-admin/` | No | No | No | Yes |
| View audit log | No | No | Yes | Yes |

Implementation: a `staff_required` decorator on every `/manage/` view; a `superuser_required` decorator on settings. Manage-link views look up the listing by `manage_token_hash` computed from the URL token and return 404 for any mismatch. The `/manage/` views never return a 403 to anonymous users; they redirect to the login page.

## 6. Manage link security

- Token: `secrets.token_urlsafe(32)`. Only its SHA-256 hash is stored.
- The token is shown once on the confirmation page, and is only recoverable by the admin reissuing a new one.
- Manage pages send `Referrer-Policy: same-origin` (never `no-referrer`: it makes browsers send `Origin: null` on form POSTs and Django then fails CSRF) and `Cache-Control: no-store`, and are excluded from `robots.txt` and the sitemap.
- Tokens are never logged. Server logs strip the manage path.
- Rate limit: 30 manage-page requests per hour per IP.

## 7. Abuse controls (initial values; tune after launch)

| Action | Limit |
|---|---|
| Submit listing | 3 per hour and 6 per day per IP; 3 per day per phone |
| Request Introduction | 5 per hour per IP; 3 per day per phone; 1 per listing per phone per day |
| Report listing | 5 per hour per IP |
| Admin login | 5 failed attempts per 15 minutes per IP and per username |
| Manage link | 30 per hour per IP |

Implemented with Django's cache and a small decorator. A hidden honeypot field is on the submission, enquiry and report forms; a filled honeypot returns the normal confirmation and saves nothing.

## 8. Duplicate detection

On submission, flag (do not block) when another listing that is not rejected or archived has any of:
- the same normalised `lister_phone` and the same suburb, property type and bedrooms
- an identical image checksum
- the same normalised `address_private` (lowercase, no spaces or punctuation) when both are filled

The flag sets `possible_duplicate_of` and `duplicate_note`. Inline Approve is hidden while a flag exists; Review shows a side-by-side link.

## 9. Retention (proposed, to be confirmed before launch)

| Data | Keep | Then |
|---|---|---|
| Published and paused listings | While in use | Archive on request |
| Rejected submissions and their photos | 90 days | Delete |
| Rented and archived listings | 12 months | Delete photos; keep a stripped record |
| Enquiries | 12 months after closing | Delete seeker name, phone and message |
| Audit log | 24 months | Delete |

The Privacy page states these periods. A management command `python manage.py purge_expired` enforces them (module 5).

## 10. Seed data

### Harare starter suburb list (to be corrected by the product owner)
Alexandra Park, Arcadia, Ardbennie, Arlington, Ashbrittle, Avondale, Avonlea, Ballantyne Park, Belgravia, Belvedere, Bluff Hill, Borrowdale, Borrowdale Brooke, Braeside, Budiriro, Chadcombe, Cranborne, Dzivaresekwa, Eastlea, Emerald Hill, Glen Lorne, Glen Norah, Glen View, Greencroft, Greendale, Greystone Park, Hatfield, Highfield, Highlands, Hillside, Hogerty Hill, Kambanji, Kambuzuma, Kensington, Kuwadzana, Lochinvar, Mabelreign, Mabvuku, Mandara, Marimba Park, Marlborough, Mbare, Milton Park, Mount Pleasant, Msasa, Mufakose, Newlands, Pomona, Prospect, Rhodesville, Ridgeview, Rugare, Sentosa, Southerton, Strathaven, Sunridge, Tafara, Tynwald, Vainona, Warren Park, Waterfalls, Westgate, Westlea, Workington, Zimre Park.

Greater Harare towns (Chitungwiza, Epworth, Ruwa, Norton) are added later as their own cities when listings exist.

### Demo data
`python manage.py seed_demo` creates 18 sample listings (`is_demo=True`) across 8 suburbs and all five property types, using neutral generated placeholder images that say "Sample photo". `python manage.py purge_demo` deletes every demo listing and its images. Launch is blocked until `purge_demo` has run.

## 11. Search implementation notes

Queryset: `Listing.objects.public().select_related('suburb', 'city').prefetch_related('amenities')` plus a cover-image subquery. Text input (`q`) matches suburb name, title and description using `icontains`. All filters are additive `AND`; `amenity` values in the same group are `OR`, different groups `AND`. Pagination uses Django's `Paginator` with 12 per page. Counts for Popular locations are cached for 10 minutes.

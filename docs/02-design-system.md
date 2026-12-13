# 02 - Design System and Screen Specs

**Reference:** `ZimKhaya_Launch_Plan_Infographic.png`. The deep green and gold palette, section headers, card style and dashboard layout are the target look. The logo and the changes in section 9 are deliberate exceptions.

Colours below were sampled from the infographic. Do not introduce new colours without updating this file.

---

## 1. Principles

1. **Calm and confident.** Deep green surfaces, white cards, generous space. Gold is a small accent, never a background for long text.
2. **Phone first.** Design at 360 px wide. Wider screens add columns, not new features.
3. **Honest.** Nothing looks like a check that did not happen. No badges implying verification.
4. **Fast.** No web-font downloads from third parties, no heavy libraries. One stylesheet, small JavaScript.

## 2. Colour tokens

| Token | Value | Use |
|---|---|---|
| `--green-900` | `#073B2D` | Section header bars, footer, hero overlay, dark panels |
| `--green-700` | `#00663A` | Primary buttons, links, active states, icons |
| `--green-800` | `#004D2C` | Button hover and pressed |
| `--green-100` | `#E7F3EA` | Secondary button fill, soft chips, success tint |
| `--green-050` | `#F3F7F5` | Subtle panel background, table stripes |
| `--gold-500` | `#F6AE3C` | Accent: key icons, highlights, goal panel, logo doorway |
| `--gold-100` | `#FDF1D6` | Gold tint panels, safety note background |
| `--slate-900` | `#182A36` | Admin sidebar |
| `--ink-900` | `#0F1A16` | Body text and headings |
| `--ink-600` | `#5B6B64` | Secondary text, captions |
| `--line-200` | `#E3E8E5` | Borders and dividers |
| `--bg-page` | `#FAFBFB` | Page background |
| `--white` | `#FFFFFF` | Cards, inputs |
| `--red-600` | `#EB211B` | Error text, destructive actions, count badges |
| `--red-100` | `#FDE8E7` | Error panel background |
| `--amber-600` | `#B45309` | Warning text (pending, expiring) |
| `--amber-100` | `#FEF3C7` | Warning panel background |

**Contrast rules:** white on `--green-700` is about 7:1 and passes. `--ink-900` on `--gold-500` passes. **Never set gold text on white.** Secondary text uses `--ink-600` on white (about 5.5:1).

## 3. Typography

- **Font:** Inter, self-hosted (latin subset, variable woff2, one file, about 30 KB). Fallback stack: `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`. No Google Fonts requests.
- **Weights:** 400 body, 500 labels, 600 buttons and card titles, 700 headings.

| Style | Mobile | Desktop | Weight | Line height |
|---|---|---|---|---|
| Display (hero) | 32 px | 48 px | 700 | 1.1 |
| H1 | 28 px | 36 px | 700 | 1.15 |
| H2 | 22 px | 28 px | 700 | 1.2 |
| H3 | 18 px | 20 px | 600 | 1.3 |
| Body | 16 px | 16 px | 400 | 1.55 |
| Small | 14 px | 14 px | 400 | 1.45 |
| Caption | 12 px | 12 px | 500 | 1.4 |

Price figures use tabular numbers (`font-variant-numeric: tabular-nums`).

## 4. Spacing, shape, elevation

- **Spacing scale (px):** 4, 8, 12, 16, 24, 32, 48, 64. Page gutters: 16 on mobile, 24 on tablet, 32 on desktop. Content max width 1120 px.
- **Radius:** inputs and buttons 8; cards 12; panels 16; pills and chips 999.
- **Shadow:** `--shadow-card: 0 1px 2px rgba(7,59,45,.06), 0 4px 12px rgba(7,59,45,.06)`. Hover lifts to `0 2px 4px ..., 0 8px 20px ...`.
- **Breakpoints:** 480, 768, 1024, 1280. Mobile base, then `min-width` queries.
- **Motion:** 150 ms ease for hover and focus, 250 ms for panels. Everything respects `prefers-reduced-motion`.
- **Theme:** light only at launch. No dark mode.

## 5. Logo

A bold **Z** whose top stroke is a pitched roof ridge, with a small **gold doorway** in the lower right. Green on light backgrounds, white mark with gold doorway on dark.

Files in `docs/assets/`:
- `zimstay-mark.svg` - mark only, green, for light backgrounds
- `zimstay-mark-light.svg` - white mark, for dark backgrounds
- `zimstay-lockup.svg` - mark plus "ZimKhaya" wordmark
- `favicon.svg` - mark on a green rounded square

In page headers the mark is an inline SVG and "ZimKhaya" is live text in Inter 700. Minimum mark size 24 px. Clear space around the mark equals the door width. Never recolour, stretch, or add effects.

## 6. Components

### Buttons
| Variant | Style | Use |
|---|---|---|
| Primary | `--green-700` fill, white text, 8 radius, 44 px tall (48 on mobile primary CTAs), weight 600 | Search, View Details, Request Introduction, Submit |
| Secondary | `--green-100` fill, `--green-700` text | Review, Cancel, Back |
| Outline | White fill, 1 px `--green-700` border and text | Share, Save |
| Accent | `--gold-500` fill, `--ink-900` text | List accommodation in the header only |
| Danger | `--red-600` fill, white text | Reject |
| Ghost | No fill, `--green-700` text | Inline actions |

States: hover darkens one step; focus shows a 3 px `--green-700` outline at 40% with a 2 px offset; disabled is 50% opacity with `not-allowed`; loading disables the button and shows "Saving..." text.

### Form fields
White fill, 1 px `--line-200` border, 8 radius, 44 px tall, 16 px text (prevents mobile zoom). Label above in 500 weight. Help text below in small `--ink-600`. Error state: 1 px `--red-600` border, message below with an icon, and the error summary at the top of the form. Selects and number steppers use native controls. Checkboxes and radios are at least 24 px.

### Listing card
White, 12 radius, `--shadow-card`. Cover photo 4:3 on top with a heart button (top right, 40 px circle, white at 90%). Optional "New" chip (top left, green fill, listings under 7 days old) and "Sample listing" chip for demo data (gold fill). Below: price `US$450 / month` (H3 weight 700), a location line with pin icon `Borrowdale, Harare`, a facts row with bed and bath icons (`3  2`), then a full-width primary **View Details** button. Entire card is one link target; the button is visual.

Layout: 1 column at 360 px, 2 at 768 px, 3 at 1024 px, 4 on home Recently Added at 1280 px.

### Filter panel
Desktop: left column 280 px with grouped filters in the infographic's order (Location, Property Type, Price Range, Availability, then bedrooms, rental type, furnished, amenities). Mobile: a **Filters** button opens a full-screen sheet with an Apply button showing the live result count. Active filters appear as removable chips above results.

### Chips and tags
Pills with `--green-100` fill and `--green-700` text. Popular-location chips use a white fill and 1 px border. Amenity chips on listings include a small icon.

### Panels
- **Safety note:** `--gold-100` fill, 1 px gold border, shield icon, ink text.
- **Section header bar** (infographic style, used on home and admin cards): `--green-900` fill, white text, 16 px bold, small icon in a white circle at left.
- **Alert:** success uses `--green-100`, warning `--amber-100`, error `--red-100`, each with an icon, never colour alone.

### Gallery
Swipeable on touch, arrow buttons on desktop, a counter pill `1 / 6` at bottom right, thumbnails strip on desktop, tap to open full-screen. Works as a plain scroll-snap row without JavaScript.

### Stepper (submission form)
Four labelled steps with a progress bar: Your details, The property, Photos, Review. Completed steps show a check. Back and Next buttons sit in a bar fixed to the bottom on mobile.

### Icons
Simple 24 px outline icons, 1.75 px stroke, inline SVG sprite (Lucide-style, ISC licensed). Needed: search, pin, bed, bath, car, wifi, shield, check, heart, share, chevron, filter, home, clock, chat, warning, phone, image, upload, menu, close, star-free (no ratings).

## 7. Public screens

### 7.1 Home (`/`)
1. **Header:** mark and "ZimKhaya" at left; nav `Browse`, `List accommodation` (accent button), `Help`. On mobile a menu button opens a sheet. No Login or Sign Up.
2. **Hero:** photo-style full-width banner with a dark-green gradient overlay. Headline "Find somewhere to call home." Sub: "Browse rooms, flats and houses across Harare." Search bar in a white panel: suburb input with list, property type select, budget select, Search button. Stacks vertically on mobile.
3. **Popular locations:** chips for suburbs that have live listings (highest count first, up to 8). If fewer than 3 suburbs qualify, hide the section.
4. **Recently added:** up to 8 cards, `View all` link.
5. **How it works:** four numbered steps - Submit listing, Admin review, Go live, Connect (seeker requests an introduction).
6. **List your property band:** green-900 panel with short copy and an accent button.
7. **Footer:** `--green-900`, mark, tagline, links (Browse, List accommodation, Help, Safety tips, Privacy, Terms), admin contact line.

The hero photo is a neutral placeholder until a real, licensed Harare photo is supplied. It is not taken from the infographic.

### 7.2 Search results (`/search/`)
Header, page title "Rentals in Harare", result count, sort select (Newest first, Price low to high, Price high to low), filter panel or sheet, card grid, pagination. Empty state: illustration-free message, "No matches yet", a Clear filters button, and a List accommodation link.

### 7.3 Listing detail (`/listings/<ref-slug>/`)
- Breadcrumb: Home / Harare / Suburb
- Gallery (section 6)
- Title (H1), price `US$450 / month`, location with pin
- Line: `Availability confirmed 2 days ago` (hover/tap shows the exact date). No badge, no tick icon.
- Facts row: bedrooms, bathrooms, parking, Wi-Fi (as present)
- Description, deposit, available-from, tenant preference, house rules
- Amenities as chips
- **Interest panel** (right column on desktop, sticky bottom bar on mobile): price, primary button **Request Introduction**, outline button **Share on WhatsApp**, safety note
- Footer links: Report this listing
- Sample listings carry a gold "Sample listing" strip across the top of the gallery

### 7.4 Request Introduction (`/listings/<ref-slug>/enquire/`)
Listing summary strip (cover thumbnail, title, price, location), then name, phone, message (optional, 500 characters, live counter), consent checkbox "I agree that ZimKhaya may share my name and phone number with the lister to arrange this introduction", Send button. Confirmation page shows the reference `EQ-####`, "What happens next", and an optional prefilled WhatsApp button.

### 7.5 List accommodation (`/list-accommodation/`)
Stepper form per section 6. Step 4 Review shows all answers with Edit links, the consent tick boxes, and Submit. Confirmation page: reference `ZS-####`, "What happens next" (review within one working day), and the private manage link with a Copy button and a bold prompt to save it.

### 7.6 Manage my listing (`/manage-listing/<token>/`)
Status panel (Pending review / Live / Changes requested / Paused / Rented), admin message if any, summary of the listing, action buttons: **It is still available**, **Mark as rented**, **Request a change** (prefilled WhatsApp). In Changes requested the page shows the edit form.

### 7.7 Other pages
Favourites, Help (how it works and FAQ), Safety tips, Privacy, Terms, 404, 500 and a maintenance page, all in the same shell with plain copy.

## 8. Admin screens (`/manage/`)

### 8.1 Shell
Left sidebar `--slate-900`, 240 px on desktop: mark and wordmark, then nav items with 20 px icons: Dashboard, Pending Listings, Properties, Enquiries, Reports, Settings, and Logout at the bottom. Active item has `--green-050` fill and `--green-700` text. Count badges (`--red-600`, white text) on Pending Listings and Enquiries. On mobile the sidebar becomes a top bar with a menu sheet.

### 8.2 Dashboard
Title "Dashboard". Four stat cards in a row (2x2 on mobile): **Published** (green house icon), **Pending** (orange clock icon), **Enquiries today** (green chat icon), **Paused** (red warning icon). Below: **Recent submissions** list. Each row: thumbnail, title, suburb, **Approve** (green-100 fill, green text) and **Review** (white outline) buttons, and a `View all` link. Approve is hidden on rows with no photo or with a duplicate flag.

### 8.3 Pending Listings and Review
Table or card list sorted oldest first with waiting time. Review screen: two columns on desktop. Left: photos (reorder, remove, set cover), all fields, private contact block with Call and WhatsApp buttons, duplicate warnings with links. Right: admin notes, audit trail, and the action bar: Approve (primary), Request changes (secondary, opens a message box), Reject (danger, requires a reason).

### 8.4 Properties, Enquiries, Reports, Settings
Filterable tables with status chips; on mobile each row becomes a card. Enquiry detail shows the listing summary, seeker details, status select, notes, and the two prefilled WhatsApp buttons (to seeker, to lister). Settings is a single form.

## 9. Deliberate differences from the infographic

| Infographic | Build |
|---|---|
| Green "Verified" badge on cards and detail | Removed; plain availability date instead |
| Login and Sign Up in the header | Removed |
| "WhatsApp Lister" button | Removed; Request Introduction only |
| "or" divider between two contact options | Removed |
| Landlords and Analytics sidebar items | Deferred |
| Expired stat card | Replaced by Paused |
| House-and-pin logo | New Z-roof logo |
| Generated property and hero photos | Labelled placeholders until real photos exist |
| Handwritten script slogan | Not used |
| `$250/month` | `US$250 / month` with the currency spelled out |

## 10. Accessibility checklist (applies to every screen)

- One H1 per page, headings in order
- Every input has a visible label and an error message in text
- Colour is never the only signal
- Focus order matches visual order; visible focus ring
- Tap targets at least 44 x 44 px
- All photos have alt text (listing title plus "photo 2 of 6")
- Gallery and filter sheet are keyboard operable and trap focus when open
- Form errors move focus to the error summary

## Visual identity v2 (green and gold, photography-led)

This section supersedes colour and shape details above where they differ. Class names and markup hooks are unchanged, so existing tests and scripts still apply.

| Token | Value | Use |
|---|---|---|
| `--green-950` | #04261D | Footer, admin sidebar base, hero overlay |
| `--green-900` | #073B2D | Header, admin sidebar, price text, section bars |
| `--green-800` | #004D2C | Primary buttons |
| `--green-700` | #00663A | Links, icons, focus |
| `--gold-500` | #F6AE3C | Accents, rules, active nav, "List accommodation" button. Never used as text colour on white. |
| `--gold-600` | #C98A1B | Small rules on light backgrounds only |
| `--bg-page` | #F7F5EE | Warm cream page background |
| `--cream-100` | #F1EDE0 | Safety note, quiet panels |

- Type: Lora (self-hosted, 500/600 and 500 italic) for headings, prices and the brand name; Inter for everything else. The gold italic phrase in the hero is the only italic accent.
- Photography leads. Cards are 3:2 with a soft bottom gradient. The home hero uses the newest live listing's large photo, so it is always a real property. When there are no listings it falls back to a green and gold gradient. A licensed Harare hero photograph can replace this later.
- Cards, panels and borders are allowed when deliberate: 16px radius cards, a 3px gold top rule on key panels and stat cards, hairline borders.
- Trust indicators are factual only (reviewed before publishing, availability confirmed date, introduction through ZimKhaya). There are no verification badges.
- Admin: deep-green sidebar with a gold left marker on the active item, gold-topped stat cards, same card language as the public site.
- Mobile: popular locations scroll horizontally, filters open as a full-screen sheet, detail pages keep the fixed price and "Request Introduction" bar.

### v2.1 additions

- Layout is centred on public pages. Cards, forms and long text stay left-aligned.
- Glass surfaces: `rgba(255,255,255,.80)` or `rgba(7,59,45,.80)` with a 16 to 18px blur, a 1px light edge and a soft shadow. Used for the header, hero search, bottom bar, sticky bars, panels and chips over photos. Solid fallback for no `backdrop-filter` and for `prefers-reduced-transparency`.
- Trackers: `.track` (post-submit status, four stages) and `.stepper` (listing form). Done is green with a tick, current is gold, not yet is a white ring.
- Bottom bar (`.tabbar`) on phones: Home, Browse, Saved, List. Hidden on pages with their own fixed bar.
- See `06-ux-review.md` for the full review.

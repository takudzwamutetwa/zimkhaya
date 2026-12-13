# 08. Modern web platform changes

This release replaces hand-built UI behaviour with native browser features, using the Modern Web Guidance guides. No models, views, URLs or Python changed. The rules in the README still hold (no inline scripts or styles; public templates stay free of private fields).

## What changed

| Area | Before | Now | Guide |
|---|---|---|---|
| Filter sheet (phones) | `:target` full-screen overlay plus about 25 lines of JS for focus trapping and Escape | Native `<dialog closedby="any">` opened with `command="show-modal"`. Browser handles focus, Escape, inert page, click outside. On desktop the same element is the sticky sidebar | dialog, declarative-dialog-popover-control, light-dismiss-a-dialog, prevent-page-scroll-under-modal-dialog |
| Site menu and admin sidebar (phones) | `:target` overlay, no Escape, no focus return | `popover` with `popovertarget` buttons. Escape, click outside and focus return are native. Browsers without Popover show the links inline | dialog (Rule 3), declarative-dialog-popover-control |
| Copy link button | Click listener, input lookup, `execCommand` fallback | `command="--copy" commandfor="manage-link"` and a `command` event handler, `navigator.clipboard`, polite status line. Click fallback where Invoker Commands are missing | copy-button |
| Photo gallery | Counter updated on every scroll event, arrow keys captured from anywhere in the track | Counter updates when you choose a photo, `scrollend` for the spoken "Photo N of M", reduced-motion respected, region/carousel labelling, arrow keys only when the track itself has focus | carousel |
| Photo viewer | Custom click-outside handler | `closedby="any"`, close button is a `<form method="dialog">`, scroll containment on the backdrop | dialog |
| Text sizes | Fixed `px` font sizes and `px` breakpoints | `rem` font sizes, `em` breakpoints, fluid headings with `clamp()`, `<meta name="text-scale">` so phone text-size settings apply. Root font size is not overridden | respect-os-text-scale, fluid-scaling |
| Page navigation | Hard cut between pages | Cross-document view transition (soft fade). Header and tab bar stay still. Off for reduced motion. `rel="expect"` waits for `<main>` before the fade | consistent-cross-document-transitions |
| Fonts | Fallback font shifts when Inter loads | `font-size-adjust: from-font`, Inter Regular preloaded | visually-stable-font-fallbacks |
| Gallery hero image | Eager only | `fetchpriority="high"` on the first photo (the LCP image) | performance |
| Misc CSS | `100vh`, always-on smooth scroll | `100dvh`, smooth scroll only without reduced motion, `text-wrap: balance` on headings, `pretty` on paragraphs | css |

## Browser support

- Invoker Commands (`command`/`commandfor`): Baseline since Dec 2025. `filters.js` and `copy.js` include a small click fallback for older browsers.
- `closedby`: Chrome, Edge, Firefox. Safari ignores it, so a short fallback closes the sheet on an outside press. Escape works everywhere.
- Popover: Baseline since Jan 2025. Where missing, the menu links show inline and the Menu button is hidden.
- `overscroll-behavior` on the dialog backdrop is an enhancement only. Where unsupported the page can scroll behind the sheet but stays inert.

## Test checklist (not run in the build environment)

1. Phone width: tap Filters. Sheet opens full screen. Escape closes it. Tapping outside is not possible full screen, so use the X. Focus returns to the Filters button.
2. Desktop width: Filters appear as the left sidebar and the Filters button is hidden. Narrowing and re-widening the window with the sheet open closes it.
3. Phone width: Menu opens the full-screen menu. Escape closes it. A link in it navigates.
4. Admin on a phone: same for the sidebar. On desktop the sidebar is always visible.
5. Thank-you page: Copy link shows "Link copied" and the clipboard holds the full manage URL. Try over HTTP as well; the failure message should appear.
6. Listing with several photos: arrows, thumbnails, swipe and the counter agree. Tap a photo to open the viewer. Escape and clicking the dark area close it.
7. Browser or phone text size at 150%: headings and body grow and nothing overlaps or is cut off.
8. OS "reduce motion" on: no page fade and no smooth scrolling.
9. Run `python manage.py test`. The changes are template, CSS and JS only, so no test should change.

## Not done

- Inter is still three `.woff` files. Converting to a single variable `.woff2` needs a font tool that was not available here.
- The photo gallery keeps button-based arrows. The newer `::scroll-button()` and `::scroll-marker` features are not used because the guide advises against them for now.

# Round 2: project-wide pass against the overview guides

The same guides were then applied to everything else (HTML, CSS, forms, accessibility, performance).

| Area | Change | Guide |
|---|---|---|
| Motion | The blanket `*{transition:none!important}` rule is gone. Every transition now sits in one `prefers-reduced-motion: no-preference` block, so with "reduce" nothing animates and nothing is forced | motion, css |
| Focus ring | Was 40% green (about 1.8:1). Now solid green (about 6:1), gold on the dark header, footer and admin sidebar | accessibility |
| Honeypot fields | The wrapper used `aria-hidden` around a focusable input. Now `inert` (3 forms) | accessibility, html |
| Breadcrumbs | Real `<ol>` lists, slash separators generated in CSS and hidden from screen readers, current page is a link with `aria-current="page"`. The two "Back to the listing" links are no longer labelled as breadcrumbs | breadcrumbs |
| Search landmarks | Filters and the home search are wrapped in `<search>` | forms, html |
| Sort control | No longer submits when the select changes; the Sort button is always visible | forms |
| Validation | `:user-invalid` styling (errors only after interaction); new `validation.js` keeps `aria-invalid` in step with native validation | validate-input-after-interaction, required-field-feedback |
| Email field | `autocapitalize`, `autocorrect` and `spellcheck` off on the lister email (one line in `apps/submissions/forms.py`) | forms |
| Images | `srcset` and `sizes` on cards, the home hero and gallery slides (400/800/1600 renditions that already exist) | html (resource prioritization) |
| CSS | Physical `left/right` properties became logical (`inline-start/end`), `font:` shorthands in `rem`, `color-scheme: light` and a matching meta tag, `content-visibility` on the footer, forced-colors rules for the tab bar, cards and chips | css, color |

## Deliberate deviations

- `box-sizing:border-box` is still set on `*`. The CSS guide discourages global resets, but this one is the universal convention and changing it would touch every layout.
- No Trusted Types CSP. Several scripts (`stepper.js`, `locations.js`, `favourites.js`) assign `innerHTML` from same-origin server HTML or constants. Enabling the policy would break them; moving them to DOM methods is a separate job.
- The four-step listing form keeps its script. Its logic (step state, review page, photo previews) is app behaviour, not something the platform provides. It already validates natively and focuses the first error.
- Icons stay as the inline SVG sprite. The CSS-driven icon approach in the guide would be a large rewrite for little gain here.

## Extra checks for round 2

1. Tab through a page: the focus ring is clearly visible on cream, on the green header and in the footer.
2. Turn on reduce motion: hover and press states change instantly, the progress bar jumps, no page fade.
3. Search page: pick a sort order, press Sort. Nothing should submit before that.
4. Listing form: leave a required field empty and tab away; it turns red only then. Submit with an error and confirm the field has `aria-invalid="true"` in dev tools, and that it clears once fixed.
5. Breadcrumbs: screen reader reads "Breadcrumbs, list of 2 items" and does not read the slashes.
6. Honeypot: it cannot be reached with Tab or a screen reader, and the form still submits normally.

# Round 3: visual refresh

Appended as one clearly marked block at the end of `static/css/zimstay.css` ("Visual refresh v2"), so it can be tuned or removed in one place. Tokens: `--r-sm/--r-md/--r-lg` (corner radii), `--shadow-soft`, `--shadow-pop`, `--header-h`.

- **Hero:** muddy olive overlay replaced by a clean green wash. A sample listing's photo is no longer used as the hero background (`home.html`); real listing photos still are.
- **Search:** one soft bar with segments (a pill on desktop, a stacked rounded card on phones). This also fixes the Search button wrapping onto its own row.
- **Header:** transparent over the home hero and turns solid after about 140 px of scrolling. Needs scroll timelines (Chrome, Edge, Safari 26); elsewhere the header stays solid.
- **Shapes:** pill buttons, 20 px card and panel corners, softer layered shadows, rounded footer top.
- **Cards:** price moved onto the photo as a chip, serif two-line title, the duplicate "View Details" button removed. The whole card is still the link.
- **Sections:** more spacing, and "Why ZimKhaya" sits on a full-width cream band.
- **Motion:** cards ease in on scroll (only with motion allowed and where view timelines exist).

# Round 4: variety and consistency (CSS block "Visual refresh v3")

- **Home:** the newest listing is shown as a large 2x2 feature card on wide screens (64em and up); the rest follow in the grid.
- **Colour:** gold is now only the "List accommodation" action. Gold borders on stat cards, the listing panel and the selected thumbnail became green or neutral. Tints use `color-mix` (`--green-tint`, `--green-wash`). Page background is a slightly warmer cream.
- **Labels and headings:** filter group legends are no longer upper-case; section, search and listing headings use the serif display face with fluid sizes.
- **Search page:** header band with a soft gold glow and rounded bottom, results bar as a floating pill card, friendlier empty state (dashed tinted card, new copy).
- **Listing page:** larger rounded gallery, facts as pills, larger serif price, rounded interest panel and mobile bar.

# Round 5: ZimKhaya, admin listings, and the eight upgrades

## Rename
- Every visible "ZimStay" is now "ZimKhaya": templates, emails and WhatsApp messages, terms and privacy pages, help, README, docs, email sender name, the admin back office title.
- Migration `core/0002_rename_site_zimkhaya` renames the saved site name in existing databases (only if it still says "ZimStay") and changes the default for new installs. Run `python manage.py migrate`.
- Internal names are unchanged on purpose: `zimstay.css`, the `zimstay` template-tag library, `ZimStayTestCase`, the `ZS-` listing reference prefix, and the `zimstay:favs` storage key (so saved places survive).
- New logo: a roof over a K with a gold sun (`static/img/*`, `partials/_mark.html`), plus app icons in `static/img/icons/`.
- Not changed: `docs/ZimStay_Partner_Brief_v2.docx` (a Word file; update it by hand).

## Admin can put up a listing
- **Manage > Add a listing** (also on the dashboard and the Properties page): `/manage/properties/new/`.
- Same fields as the lister's form, minus the consent boxes and honeypot, plus photo upload (up to 8) and a "Publish straight away" box.
- Published at once when it has a photo, a known suburb and is not a possible duplicate. Otherwise it is saved as Pending with a message saying why.
- Everything is written to the history ("Created by admin"). The owner's name and phone stay private, as for any listing.
- Listing page in the admin now has an **Add photos** box (listings created without photos, or needing more).
- Tests: `apps/moderation/test_admin_create.py`.

## The eight upgrades
1. **Brand and photos.** New logo, app icons, two illustrations for empty states. Photo guidance on the admin form (cover first, landscape, 1200 px wide, daylight). The home hero uses the newest real listing photo, never a sample one.
2. **Trust you can see.** "Checked 12 Nov" on every card. On the listing page a trust strip ("Checked by ZimKhaya on ...") with a **How we check** popover that says exactly what is and is not checked.
3. **Zimbabwe first.** "Ask us on WhatsApp" with a prefilled message about the listing. A US$/ZiG switch (footer): set **Settings > ZiG per US$1**; leave it empty and the switch is hidden. A **Data saver** switch (also automatic when the browser asks for it) that loads smaller images and drops blur effects.
4. **Motion with meaning.** The card photo grows into the listing's first photo (cross-document view transition). The heart pops when saved. Filter chips ease in.
5. **A fuller listing page.** Sticky section nav, amenities grouped (Water, Power, Parking, Security), "The area" with a Google Maps link, collapsible house rules, **Similar places**, and a full-screen viewer with arrows, keys, swipe and a thumbnail strip.
6. **Smarter search.** **Save this search** (kept on the device) with a saved list, and skeleton cards while saved places load.
7. **Type and icons.** Icons are now sized in `rem` so they scale with text size; type-size tokens for new components. Fonts were already Latin-only subsets, so there is nothing more to gain without a variable woff2 tool.
8. **Extras.** Dark theme (footer: Light, Dark, or match device; light is the default), installable app (manifest, icons, "Install the app" button where the browser offers it), print layout for listings, and per-listing share previews (already present, kept).

## Honest limits
- **No map or list/map toggle.** Suburbs have no coordinates and a map needs tiles from an outside service. The listing page links to Google Maps instead.
- **No suburb autocomplete.** The suburb picker is a native list for the chosen town, which already supports type-to-jump.
- **ZiG is approximate** and uses the rate you type in; rent is still agreed in US$.
- **Installing** works through the browser's own prompt. There is no offline mode yet (that needs a service worker).
- **Dark theme** is new and untested on every screen. If a screen looks wrong in dark, switch back to Light and tell me which one.
- **Real photography** has to come from you. The layout is ready for it.

## Extra checks for round 5
1. `python manage.py migrate`, then `python manage.py test`.
2. Admin: Add a listing with two photos and "Publish straight away". It should be live, with history entries "Created by admin" and "Approved".
3. Admin: add a listing with a brand-new suburb. It should be saved as Pending with a message.
4. Settings: enter a ZiG rate. The footer then shows "Show prices in ZiG"; prices switch and the choice is remembered.
5. Listing page: How we check opens and closes with Escape; section nav jumps; photos open the viewer with arrows and thumbnails.
6. Search: Save this search, reload, open it from Saved searches.
7. Footer: Dark theme, Data saver (images get smaller, page reloads when turned off), print preview of a listing.

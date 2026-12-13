# 06. UX review and changes

A heuristic review of the public site and admin against Nielsen's ten usability heuristics and common mobile practice. "Fixed" means changed in this release. "Open" means a deliberate gap or future work.

## Findings

| # | Area | Finding | Heuristic | Status |
|---|---|---|---|---|
| 1 | Listing form | The step tracker only appeared with JavaScript and only said where you were, not what was done or missing. | Visibility of system status | Fixed. Tracker always shows. Steps tick when complete. A live line says "Step 2 of 4 · 10 things left to fill in". The Review step lists every missing item as a button that jumps to it. |
| 2 | Listing form | Earlier steps could not be revisited except with Back. | User control and freedom | Fixed. Each step in the tracker is a button. Jumping forward stops at the first incomplete step. |
| 3 | After submitting | No sense of what happens next or where the listing is. | Visibility of system status | Fixed. A four-stage tracker (Submitted, In review, Live, Rented) on the thank-you page and the manage page. It turns amber for "Changes needed" and "Paused". |
| 4 | Seeker after enquiry | Plain text list of next steps. | Visibility of system status | Fixed. Tracker: Request sent, We check availability, Introduction, Viewing. |
| 5 | Getting home | Home was only the logo. Nothing on phones except the menu. | Navigation, recognition over recall | Fixed. "Home" link in the header, a glass bottom bar on phones (Home, Browse, Saved, List), breadcrumbs starting with Home on inner pages, Home button on 403, 404 and 500 pages, Home in the footer. |
| 6 | Where am I | No active state in navigation. | Visibility of system status | Fixed. Active item underlined in gold with `aria-current="page"` in the header and bottom bar. |
| 7 | Layout | Left-aligned headings and sparse centred content felt uneven. | Aesthetic and minimalist design | Fixed. Public pages are centred (hero, section heads, forms, status pages, footer). Cards and forms stay left-aligned for reading. The admin stays left-aligned because it is data-dense. |
| 8 | Depth | Flat cream surfaces. | Aesthetic design | Fixed. Glass surfaces (header, hero search, bottom bar, sticky bars, panels, chips over photos) with a soft ambient background. Solid fallback where `backdrop-filter` is missing or the user prefers reduced transparency. |
| 9 | Saved places | Only one place showed the saved count. | Consistency | Fixed. Count shows in the header and bottom bar. |
| 10 | Error recovery | 404 offered Browse and Home as equal buttons. | Help users recover from errors | Fixed. Home is primary, Browse secondary, on every error page. |
| 11 | Forms | Optional fields are marked "(optional)", required are not. | Consistency and standards | Kept. This is the clearer convention when most fields are required. |
| 12 | Forms | No draft saving. A lost phone connection loses the form. | Error prevention | Open. Saving a draft in the browser would store a phone number on the device. Needs a decision on privacy. |
| 13 | Search | No keyword search, and no "clear all filters" shortcut beyond removing chips. | Flexibility and efficiency | Open. |
| 14 | Admin | Dashboard shows counts but no single "next thing to do". | Recognition over recall | Open. The attention links under the stats are the starting point. |
| 15 | Hero photo | Placeholder behaviour until a licensed Harare photo is supplied. | | Open. See the design system doc. |

## Practices applied

- One primary action per screen, in green. Gold is reserved for "List accommodation" and active markers.
- Touch targets are at least 44px. The bottom bar items are 48px.
- Status is shown with an icon, text and colour, never colour alone. Each tracker step has hidden text ("done", "in progress", "not yet") for screen readers.
- Progress is saved in the page, not hidden: nothing is lost when moving between steps.
- Content over chrome: the bottom bar is hidden on the property page and the listing form, where a fixed action bar already sits at the bottom.
- Glass is used where text sits on a photo or a moving page, never on body text without a near-opaque layer.

## Test checklist

1. On a phone, open any page and confirm Home is reachable in one tap.
2. Start a listing. Fill step 1 and press Next. The first tracker dot ticks. The line shows the number left.
3. Press the Review dot early. You are taken to the first incomplete step, not the end.
4. On the Review step, tap an item in "Still to do". You land on the right field.
5. Open a manage link for a pending listing. The tracker shows In review. After approval it shows Live.
6. Turn on "reduce transparency" in the operating system. Surfaces become solid.

# 03 - Information Architecture and User Flows

---

## 1. Sitemap

```
Public
  /                                   Home
  /search/                            Search results (all filters in the query string)
  /listings/<ref>-<slug>/             Listing detail
  /listings/<ref>-<slug>/enquire/     Request Introduction form
  /enquiries/<EQ-ref>/thanks/         Enquiry confirmation
  /listings/<ref>-<slug>/report/      Report this listing (module 5)
  /list-accommodation/                Submission form
  /list-accommodation/thanks/<ref>/   Submission confirmation
  /manage-listing/<token>/            Lister manage page
  /favourites/                        Saved on this device
  /favourites/cards/?refs=            HTML fragment used by the favourites page
  /help/  /safety/  /privacy/  /terms/
  /robots.txt  /sitemap.xml

Admin (staff login required)
  /manage/login/
  /manage/                            Dashboard
  /manage/pending/                    Pending Listings
  /manage/pending/<id>/               Review
  /manage/properties/                 Properties
  /manage/properties/<id>/            Property detail and edit
  /manage/enquiries/                  Enquiries inbox
  /manage/enquiries/<id>/             Enquiry detail
  /manage/reports/                    Reports inbox (module 5)
  /manage/reconfirm/                  Needs reconfirmation (module 5)
  /manage/settings/                   Settings (superuser)
  /django-admin/                      Emergency back office (superuser only, non-default path)
```

Reference formats: listing `ZS-1042`, enquiry `EQ-2007`, report `RP-3001`. A listing URL uses its reference plus a readable slug, for example `/listings/ZS-1042-3-bedroom-house-borrowdale/`. The reference alone identifies the listing; a wrong slug redirects to the right one.

## 2. Navigation

**Public header:** logo, Browse (`/search/`), List accommodation (button), Help. Favourites is a heart icon with a count when there are saved items.
**Footer:** Browse, List accommodation, Help, Safety tips, Privacy, Terms, admin contact line.
**Admin sidebar:** Dashboard, Pending Listings, Properties, Enquiries, Reports, Settings, Logout.

## 3. Search query string

| Parameter | Values | Example |
|---|---|---|
| `suburb` | suburb slug; repeatable | `suburb=borrowdale` |
| `type` | `room`, `cottage`, `flat`, `house`, `boarding_house`; repeatable | `type=flat&type=house` |
| `scope` | `whole`, `room` | `scope=whole` |
| `beds` | `1`, `2`, `3`, `4` (4 means 4 or more) | `beds=3` |
| `min`, `max` | whole USD amounts | `min=100&max=300` |
| `available` | `now` | `available=now` |
| `furnished` | `1` | `furnished=1` |
| `amenity` | `water`, `power`, `parking`, `security`; repeatable | `amenity=water` |
| `sort` | `new` (default), `price_asc`, `price_desc` | `sort=price_asc` |
| `page` | number | `page=2` |

Invalid values are ignored, never an error. The home page hero search maps its budget select to `min` and `max`: Any, up to 100, 100 to 200, 200 to 300, 300 to 500, 500 and above.

## 4. Flows

### 4.1 Seeker finds and enquires

1. Seeker lands on Home (from a WhatsApp share link they arrive directly at step 4).
2. Uses the hero search or Popular locations, arriving at `/search/` with filters.
3. Refines filters, sorts, and saves favourites with the heart.
4. Opens a listing and views photos, price, facts and the availability date.
5. Taps **Request Introduction**.
6. Fills name, phone, optional message, consent, and sends.
7. Sees the confirmation with `EQ-####` and, optionally, a prefilled WhatsApp message to the admin.
8. The admin contacts them (flow 4.3).

**Error and edge paths:** listing no longer published when they press Request Introduction shows "This listing is no longer available" with similar listings. Rate limit shows "You have sent several requests. Please try again later or message us on WhatsApp." Invalid phone shows the format hint.

### 4.2 Lister submits a property

1. From the header or the home band, **List accommodation**.
2. **Step 1 Your details:** name, phone, role, optional email.
3. **Step 2 The property:** type, rental type, suburb, optional private address, price, bedrooms, bathrooms, furnished, available from, deposit, amenities, tenant preference, house rules, description.
4. **Step 3 Photos:** choose 1 to 8; previews appear; first is the cover; reorder or remove.
5. **Step 4 Review:** all answers, consent ticks ("I own this property or have the owner's permission to list it", "I agree to the Terms and Privacy Policy and that this listing may be shown publicly"), Submit.
6. Confirmation shows `ZS-####` and the private manage link (shown once, with Copy). The admin is emailed.
7. The admin approves, requests changes, or rejects (flow 4.3). The lister is told by the admin using a prefilled WhatsApp message.
8. When live, the lister uses the manage link to reconfirm or mark rented.

**Edge paths:** validation errors keep the lister on the step with the problem and keep typed answers. If photos fail validation the lister is told which photo and why, and photos from a failed submission may need to be chosen again. Rate limit shows a plain message. A honeypot hit shows the normal confirmation but saves nothing.

### 4.3 Admin processes work

**Daily routine:** open Dashboard, then Pending Listings, then Enquiries.

*Reviewing a listing:* open Review, read the details and private contact, check photos, price sense and duplicates, then choose:
- **Approve:** status becomes Published, `last_confirmed_at` is set to now, audit entry written. The admin gets a prefilled WhatsApp message to send the lister: "Hi {name}, your listing {ref} is now live on ZimKhaya: {url}. Use your private link to mark it rented or reconfirm it: {manage-link-instruction}".
- **Request changes:** a message is required; status becomes Changes requested; the lister sees the message on the manage page; a prefilled WhatsApp message is offered.
- **Reject:** a reason is required; status becomes Rejected; a prefilled WhatsApp message is offered.

*Handling an enquiry:* open the enquiry, press **WhatsApp the lister** to check the property is still available, then **WhatsApp the seeker** to introduce them, setting the status as work progresses: New, Contacted, Introduced, Viewing arranged, Closed or Unable to reach. Add notes at each step.

*Keeping data fresh (module 5):* open Needs reconfirmation, tap the reminder button on each row (prefilled WhatsApp to the lister), and mark rented or pause when told.

### 4.4 Lister keeps a listing current

1. Opens the manage link on their phone.
2. Sees the status and the admin's message if any.
3. Taps **It is still available** (updates the confirmed date) or **Mark as rented** (confirm dialog, then status Rented and the listing disappears from search).
4. For price or detail changes, taps **Request a change** which opens a prefilled WhatsApp message to the admin.

## 5. Listing status model

| Status | Visible publicly | Set by | Meaning |
|---|---|---|---|
| Pending review | No | Submission | Waiting for admin |
| Changes requested | No | Admin | Lister must edit and resubmit |
| Published | **Yes** | Admin approve, lister or admin reconfirm, resume | Live |
| Paused | No | Admin, or automatic at 60 days | Hidden, reversible |
| Rented | No | Lister or admin | Taken |
| Rejected | No | Admin | Not accepted |
| Archived | No | Admin | Removed from view, kept for records |

Allowed moves are defined in document 04, section 4.

## 6. Enquiry status model

New, Contacted, Introduced, Viewing arranged, Closed, Unable to reach. New is the only unread status and drives the dashboard and sidebar count.

## 7. Message templates

All WhatsApp links use `https://wa.me/<number>?text=<url-encoded message>`. Numbers are stored in international format without a plus sign for the link. Templates live in `templates/messages/` so they can be edited without code.

**Seeker to admin (confirmation page, optional):**
> Hi ZimKhaya, I just sent an introduction request for listing {ref} ({title}, US${price}/month, {suburb}). My enquiry reference is {enquiry_ref}.

**Admin to lister (check availability):**
> Hi {lister_name}, this is ZimKhaya. Someone is interested in your listing {ref} ({title}). Is it still available?

**Admin to seeker (introduction):**
> Hi {seeker_name}, this is ZimKhaya about your request {enquiry_ref} for {title} in {suburb}. The property is available. May I arrange a viewing for you?

**Admin to lister (approved):**
> Hi {lister_name}, your listing {ref} is now live on ZimKhaya: {listing_url}. Keep your private manage link safe. You can use it to mark the place rented or reconfirm that it is still available.

**Admin to lister (reconfirm reminder):**
> Hi {lister_name}, this is ZimKhaya. Is your listing {ref} ({title}) still available? Please open your private manage link and tap "It is still available", or tell us it has been rented.

**Lister to admin (request a change, from manage page):**
> Hi ZimKhaya, I would like to change listing {ref}: 

## 8. Email notifications (to the admin)

| Trigger | Subject | Body contents |
|---|---|---|
| New submission | `New listing to review: {ref} {title}` | Title, suburb, price, lister name and phone, link to Review |
| New enquiry | `New introduction request {enquiry_ref}: {title}` | Listing, seeker name and phone, message, link to enquiry |
| New report (module 5) | `Listing reported: {ref}` | Reason, details, link |
| Daily summary (module 5) | `ZimKhaya daily summary` | Counts: pending, new enquiries, needing reconfirmation |

Email is plain text with one link. Failure to send email never blocks the user action; the failure is logged and the item still appears in the admin inbox.

## 9. Content rules

- Currency always written `US$450 / month`.
- Dates written `10 Nov 2026`. Relative text ("2 days ago") always has the exact date available on hover or tap.
- Phone numbers shown to the admin in national format `077 123 4567` with a tap-to-call link.
- Suburb and city shown together on cards: `Borrowdale, Harare`.
- Listing titles are generated if the lister does not write one: `{bedrooms} bedroom {type} in {suburb}`.
- Tone: plain, friendly, direct. No hype words. No claims about verification.

## 10. States every list and form must handle

Loading (button text change, not spinners over content), empty (message plus next action), error (what went wrong and what to do), no results (clear filters), rate limited, listing no longer available, link no longer valid (manage link reissued), and JavaScript off (forms and filters still work).

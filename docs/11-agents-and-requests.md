# 11. Agents, accounts and the request lifecycle

This release adds owner and agent accounts and a request flow in which the owner answers before any contact is released.
Listings without an owner account keep the existing admin-introduction flow, so nothing already live changes.

## Who can do what

| Person | Account | Can |
|---|---|---|
| Seeker | none | Browse, save, send a request (name, mobile, short message). Gets a private link to follow it. |
| Owner | email + password | Submit listings, reconfirm or mark unavailable, accept or decline requests. |
| Agent | email + password, **approved by staff** | Same as owner, for several owners. Listings cannot go live until approved. Suspending hides their live listings. |
| Staff | staff console | Review listings, approve agents, **confirm EcoCash payments by hand**. |

## Request lifecycle

1. Listing published: shows location, price, photos, "owner confirmed available" date, and "Listed by the owner / an agent".
2. Seeker submits a request. Only name, mobile and a short message. The contact fee is shown before they send.
3. Owner accepts or declines. Accepting confirms the place is available and agrees to share contact. Unanswered requests expire (default 3 days).
4. Fee recorded on acceptance (default US$2.00, a pilot placeholder: set it in the back office under Core, Site settings). Unpaid after the payment window (default 3 days) the request expires and the fee is voided.
5. Seeker pays by EcoCash and enters the transaction reference. Staff check it against the merchant statement and press Confirm.
6. Contact unlocked: both sides see each other's number. They arrange the rest themselves.

## Rules enforced in `apps/contactrequests/services.py`

- Only the owner of the listing can accept or decline its requests (others get a 404 in the web UI, `PermissionDenied` in code).
- A declined, expired or cancelled request cannot unlock contact.
- Contact unlocks only after acceptance **and** a payment confirmed by staff.
- Repeated confirmations or payment notifications are idempotent: row locks, a state check, a one-to-one `ContactUnlock`, and a unique constraint on the EcoCash reference mean no second unlock or charge. `apply_payment_notification()` is the entry point for a future automatic callback and obeys the same rules.

## Freshness policy (pilot)

Owners reconfirm every 7 days; listings are hidden after 14 days without confirmation; owners can mark a listing unavailable immediately.
Migration `core/0003` moves an existing settings row from 30/60 to 7/14 only if it was still on the old defaults. New installs get 7/14 from `seed_locations`.
`send_reconfirm_reminders` emails owners; both it and `expire_requests` run inside `run_daily`.

## What the platform does and does not do

Shown on the Help page, the request form, the request status page and the For agents page (`partials/_platform_promise.html`).
ZimKhaya does not guarantee availability or placement, does not take rent or deposits, and does not refund the contact fee because a place disappointed.

## Before launch

- Set the real contact fee and the EcoCash merchant number in Core, Site settings.
- Have a lawyer check the fee wording in Terms and Privacy; the Terms page still describes the free introduction flow only.
- Decide the refund rule for a fee paid for a place that turns out not to exist.

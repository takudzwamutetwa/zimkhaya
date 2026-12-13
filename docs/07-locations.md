# Locations (nationwide)

ZimKhaya covers the whole country. People search and list by **City or town, then Suburb or area**.

## Model
- `City`: name, slug, `province` (one of the ten provinces), `is_approved`, `source` (`seed`, `admin`, `import`, `lister`), `merged_into`.
- `Suburb`: belongs to a city, same extra fields. The slug is unique per city, so two towns can both have a "Hillside". Search URLs use `?city=<slug>&suburb=<slug>`.
- Public pages only ever see rows that are active and approved and not merged away (`City.objects.approved()`, `locations.public_suburbs()`).

## When a lister's place is not in the list
1. On the listing form they tick "My suburb or area is not in the list" (or the town option) and type the name.
2. As they type, `/locations/similar/` shows "Did you mean" matches. A typed name that matches an existing place after normalising (case, punctuation, word order, "Extension") simply reuses it, with or without JavaScript.
3. Otherwise a **pending** row is created (`is_approved=False`, `source="lister"`). A new town also needs a province.
4. The listing is accepted as normal. It cannot go live until staff deal with the place.

## Staff
- **Manage > Locations** lists suggestions that active listings use (rejected-only suggestions are hidden). For each: add it as new, or merge it into an existing place (listings move over and titles regenerate). The sidebar badge counts them.
- The listing review page shows a "New place to check" box with the same choices. Approving a listing on an unapproved place is refused with a message.
- A town page lets staff rename, set the province, hide, bulk-add suburbs (one per line), and merge suburbs.
- All changes are written to the activity log.

## Seeding
- `python manage.py seed_locations` creates all provinces' towns plus starter suburbs (Harare, Bulawayo and a number of larger towns). Towns without a known list get one "Town centre" area so listings can start immediately. Safe to repeat.
- `python manage.py import_locations file.csv [--dry-run]` imports verified lists. Columns: `city,province,suburb`. The province can be the slug or the name. Missing towns are created; repeat runs add nothing new.
- `python manage.py purge_pending_locations` removes suggestions nothing uses any more.
- The suburb lists in `apps/listings/location_data.py` are starter data. Check them locally and extend by CSV.

## Rural areas
Villages and growth points are entered as a suburb under the nearest town.

## Not built (on purpose)
SEO landing pages per town or suburb, and map or coordinate lookups.

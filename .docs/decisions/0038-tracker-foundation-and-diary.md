# 0038: Tracker phase 1: persons, diary with client-made IDs, products and search

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0037](0037-nutrition-tracker-add-on.md), phase 1 of [nutrition-tracking.md](../nutrition-tracking.md)

## Context

- The Ernährungstagebuch starts as its own add-on (0037). Phase 1 covers the add-on skeleton, persons, profile and goals, products, the diary, the add dialog, favourites and recent items, and editing several entries at once.
- Later phases add offline entry (phase 4) and the link to the Essensplaner (phase 5). Phase 1 should not need data changes for them.

## Decision

- **Add-on:** folder `nutrition_tracker/`, slug `nutrition_tracker`, ingress port 8100, panel "Ernährung". Same stack and conventions as the Essensplaner; the API key option is optional (scanning, Open Food Facts and the diary work without it). Its own tests and CI jobs.
- **Persons** are HA users, taken from the headers the Supervisor's ingress adds (`X-Remote-User-Id`, `-Name`, `-Display-Name`). The Supervisor sets them itself and drops ones sent by the browser. The add-on has no `ports:`, so requests come only through ingress. Without headers (local development) everything belongs to one local person "Ich"; the profile says so. A person row is written on the first request and when the display name changes.
- **Private per person:** diary, profile and goals, favourites, "Zuletzt gesucht". **Shared:** products. Every query on private tables filters by the person; another person's entry is invisible, and its id can't be taken over (409).
- **Diary entries** (`entries`):
  - **The id is made by the app** (UUID v4 from `crypto.getRandomValues`, since `randomUUID` needs a secure context and HA often runs on plain http). `PUT api/entries/{id}` creates or changes; sending it twice changes nothing. Bulk copy takes the new ids from the app too.
  - **Values are copied:** a product entry stores a snapshot of the product (`basis`: values per 100 g, portions, piece and package weight) and its totals. Changing the amount later scales the snapshot; editing or deleting the product doesn't change the diary.
  - **Deleting marks the entry** (`deleted=1`) instead of removing it: undo is "restore", and phase 4 can sync deletions.
  - **Units:** g, ml (counted like g), a named portion of the product, a piece, the package.
  - **Quick entry:** a name with kcal and optional macros, no product.
  - **Slot** is stored. Without one, it follows from the time and the person's slot times (Morgens from 0:00, Mittags from 11:00, Abends from 15:00 by default). Changing the time in the form picks the slot of that time; moving entries keeps their time.
- **Bulk** (`POST api/entries/bulk`): move to a day and/or slot, copy to a day (and slot), delete, restore. Undo in the app: move each entry back to its own day and slot, delete the copies, restore the deleted. "Von einem anderen Tag kopieren" copies a whole day or one slot into the same slot of the shown day.
- **Search in the add dialog:**
  - Own products as you type, those the person entered most often first (matching in Python: SQLite's `lower()` doesn't fold umlauts).
  - Open Food Facts by name only on a button: Open Food Facts allows about ten searches a minute. Results without a valid EAN, a name or kcal are left out; picking one saves it as a product (or takes the own product with that EAN).
  - Generic foods ("Kartoffeln") are products with `source = estimate`: the model suggests values per 100 g, a piece weight and up to three portions, the person checks them in the product form. Search results mark them "geschätzt".
  - Under the empty field: "Kürzlich eingetragen" for the slot (latest first, with the last amount and "+" to enter it again now) and "Zuletzt gesucht" (the last ten products picked from a search).
- **Favourites** are per person, toggled with the star in the amount form.

## Consequences

- Phase 4 (offline) can queue `PUT`s and bulk calls as they are; the server already treats repeats as no-ops.
- The ingress headers still need a check in the Companion app and through Nabu Casa on the household's phones (open point in nutrition-tracking.md). If they are missing there, everything lands under "Ich" and the profile shows the notice.
- No backup file yet: HA's backup of the add-on contains the database.
- Products are copied from the Essensplaner's 0.24.0 code; until phase 5 both add-ons have their own products.

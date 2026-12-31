# BUG-107 — A product save can report the Ernährungstagebuch as unreachable although it saves the product

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-078, reproduced with a slow stub server and a locked database)
- **Test cases:** none yet

## What happens
Only with the products in the Ernährungstagebuch, and rare. When a picture uses up the 25 s for Open Food Facts and the tracker's database is then locked for more than about 10 s (e.g. by a restore), the Essensplaner stops waiting after 35 s with „Das Ernährungstagebuch ist gerade nicht erreichbar.“ The tracker saves the product anyway. A second „Speichern“ should then be refused because the EAN is known (from the code, not tried).

## Steps to reproduce
Link both add-ons, let a stubbed picture trickle in, send `POST api/products` with an `image_url` to the Essensplaner, and hold `BEGIN IMMEDIATE` on `nutrition_tracker.db` from second 22 to 38. Answer: 424 after 35 s; the product is in the tracker afterwards.

## Expected
The save finishes, or the message doesn't suggest that nothing was saved.

## Cause
`TRACKER_OFF_S = OFF_DEADLINE_S + 10` (`meal_planner/app/routes/products.py`) is less than the deadline of 25 s plus the 15 s SQLite waits for a lock (`shared/app/db.py`). `test_the_app_waits_longer_than_the_servers_deadline` leaves room for those 15 s only in the app's wait.

## Fix idea
`OFF_DEADLINE_S + 17` and a `LOOKUP_MS` of about 55 s, or a deadline of 20 s with 37 s and 47 s; raise the margins in `meal_planner/tests/test_tracker.py` to match, and keep the wait for parked barcodes (`nutrition_tracker/app/static/js/store.js`) the same as `LOOKUP_MS`. Release: Essensplaner patch, both if a shared value changes.

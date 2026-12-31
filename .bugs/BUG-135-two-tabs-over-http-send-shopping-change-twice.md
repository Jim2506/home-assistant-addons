# BUG-135 — Over plain HTTP, two open tabs send the same waiting shopping list change twice

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (seen in Node runs with the real `shopping-store.js`; confirmed in code, not tried in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-130; the same before that fix)
- **Test cases:** none yet

## What happens
An item added offline is saved twice on the server. The app shows one row, but the item counts twice for the „Häufig“ suggestions, and an HA to-do list may show it twice (not checked). Rarely, a late repeated tick overwrites a newer one. It is the counterpart of [BUG-133](BUG-133-two-tabs-over-http-older-value-back.md) in the Ernährungstagebuch, which the user parked.

The same happens with a single tab, also over HTTPS: an item added within milliseconds of leaving the add-on. The server takes the request, but the page never sees the answer, so the change is sent again at the next opening (seen in about 1 of 3 runs, also before BUG-130).

## Steps to reproduce
1. Open the Einkaufsliste in two tabs over HTTP (not localhost) and go offline.
2. Add „Brot“.
3. Go back online with both tabs.

## Expected
Each change takes effect once, and the last one wins.

## Cause
Without HTTPS the browser has no Web Locks, so both tabs send the queue at once (`meal_planner/app/static/js/shopping-store.js`, `flush()`; since BUG-130 `exclusive()`). `add_manual` (`meal_planner/app/shopping.py`) inserts a new row for every `POST api/shopping`, and a change stays in the queue until its answer has arrived.

## Fix idea
Send the change's `id` along and let the server ignore ids it has already applied, together with BUG-133. Release: Essensplaner patch.

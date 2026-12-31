# BUG-172 — The Kochmodus opens by itself after the recipe was closed while it was loading

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-095)
- **Test cases:** none yet

## What happens
On a slow connection, someone taps „Kochmodus“ and closes the recipe before the answer is there. The Kochmodus then opens full screen and keeps the screen on.

## Steps to reproduce
1. Open a recipe and hold `GET api/recipes/1` (or `GET api/tracker`).
2. Tap „Kochmodus“, press Escape.
3. Let the request through.

## Expected
It stays closed.

## Cause
`on('cook', …)` in `meal_planner/app/static/js/views/cook.js` calls `show()` after two awaits without checking that the recipe's sheet is still open.

## Fix idea
Stop if the sheet was closed, or another one opened, meanwhile. The same kind of bug as [BUG-170](BUG-170-closed-recipe-reopens-after-short-load.md): fix both together. UI test. Release: Essensplaner patch.

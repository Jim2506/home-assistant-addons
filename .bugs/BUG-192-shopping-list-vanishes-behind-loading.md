# BUG-192 — On a slow connection the Einkaufsliste appears, vanishes behind „Lädt …“ and comes back

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and measured: 2 of 25 openings)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-108)
- **Test cases:** none yet

## What happens
Right after the app was opened, the list shows, then „Lädt …“ for 1.5 to 2.5 s, then the list again. A tap at that moment misses.

## Steps to reproduce
Open the app with a round trip of about 2 s and tap „Einkaufsliste“ at once. It happened in 2 of 25 openings.

## Expected
Once shown, the list stays.

## Cause
`household().finally(render)` in `meal_planner/app/static/js/app.js` draws the page again. The first drawing hasn't finished by then, so it still counts as a new page and shows the spinner after 300 ms (`createRenderer()` in the shared `ui.js`).

## Fix idea
Don't draw again there if another tab was opened meanwhile, or don't replace a list already on screen with the spinner. UI test. Release: Essensplaner patch.

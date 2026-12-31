# BUG-173 — ✕ can't leave the Kochmodus without a connection or when the recipe was deleted

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-115)
- **Test cases:** none yet

## What happens
Only a toast shows („Keine Verbindung …“ or „Rezept nicht gefunden“) and the full-screen mode stays. Escape and the back gesture work.

## Steps to reproduce
1. Open the Kochmodus.
2. Cut the connection, or delete the recipe on another device.
3. Tap ✕.

## Expected
✕ always leaves the Kochmodus.

## Cause
✕ and „Fertig“ both run `stopCooking` in `meal_planner/app/static/js/views/cook.js`, which has to load the recipe again (`showRecipe()`) before it leaves.

## Fix idea
When loading fails, ✕ closes the dialog. „Fertig“ stays as [BUG-115](BUG-115-cooking-mode-broken-after-failed-finish.md) wants it: the mode stays usable after a failed try. UI tests for both cases. Release: Essensplaner patch.

# BUG-199 — When „Anderes Rezept“ fails, the message covers the button for 8 seconds

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (measured in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-141)
- **Test cases:** none yet

## What happens
Since [BUG-141](BUG-141-error-toast-covers-sheet-buttons.md) a message sits above the buttons at the bottom of a sheet. In the ⋮ sheet of a meal „Anderes Rezept“ is right there, so it can't be tapped again until the message goes. Before, the message covered „Entfernen“ and „Abbrechen“ instead.

## Steps to reproduce
⋮ of a planned meal → „Anderes Rezept“ while the server answers with an error (seen at 390 x 820, 320 x 640 and 1280 x 720).

## Expected
The action can be tried again at once.

## Cause
`keepClear()` in `shared/app/static/js/ui.js` keeps only the `.actions` rows free.

## Fix idea
Show errors of a sheet's action in its error line (BUG-126) instead of a message on top, or let a tap close a message without a button. Release: Essensplaner or both, patch.

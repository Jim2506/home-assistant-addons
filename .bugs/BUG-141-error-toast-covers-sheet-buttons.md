# BUG-141 — An error toast covers the buttons of a sheet for 8 seconds

- **Add-on:** both (shared; seen in the Essensplaner)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-097)
- **Test cases:** none yet

## What happens
When an action in a sheet fails, the message lies over the sheet's buttons, so it can't be tried again at once.

## Steps to reproduce
1. Planer → ⋮ of a meal → „Entfernen“ while the server answers 500.
2. Try „Entfernen“ again: the toast is over „Entfernen“ and „Abbrechen“ for 8 s.

## Expected
The message leaves the buttons free, or a tap on it closes it.

## Cause
`report()` in `shared/app/static/js/ui.js` shows the toast for 8000 ms, and its fixed place at the bottom of the screen is over the sheet's button bar.

## Fix idea
Inside a sheet, place the toast above `.actions`. Look at it together with [BUG-100](BUG-100-page-toast-covered-by-new-sheet.md), which moves a page's toast into a new sheet. Release: patch of both.

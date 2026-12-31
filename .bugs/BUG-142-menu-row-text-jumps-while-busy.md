# BUG-142 — The text of a menu row jumps to the left while it is busy

- **Add-on:** both (shared; seen in the Essensplaner)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-136)
- **Test cases:** none yet

## What happens
While the action of a row with an icon in front runs, the icon disappears and the spinner appears at the end, so the text moves about 40 px to the left and back.

## Steps to reproduce
Household 4, a meal with 2 portions, slow network: „2 Portionen fehlen“ → „2 mehr kochen“.

## Expected
The text stays where it is.

## Cause
`showBusy()` in `shared/app/static/js/ui.js` appends the spinner to a `.row`, while `[aria-busy="true"] > .i { display: none; }` in `shared/app/static/css/base.css` hides the row's icon.

## Fix idea
Keep a row's icon visible while it is busy; the spinner stays at the end. Release: patch of both.

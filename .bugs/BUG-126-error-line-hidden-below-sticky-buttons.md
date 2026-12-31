# BUG-126 — In long sheets an error message stands below the visible part, so „Speichern“ seems to do nothing

- **Add-on:** both (Essensplaner reproduced; the shared product form read in the code)
- **Severity:** medium
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, by the verification of feature 0008 at commit `ba76c45` (the recipe editor is the same on `main`, `4616df0`)
- **Test cases:** none yet

## What happens
In sheets whose buttons stay in view, the error line is the last element above the button bar, at the end of the content. Setting its text neither scrolls to it nor moves the focus. In the recipe editor at 390 × 844 the message was at y = 3515 px, the button bar at 715 px. There is no toast either. Server errors shown in the same line are affected too.

## Steps to reproduce
1. Open a recipe → „Bearbeiten“, empty the title.
2. Tap „Speichern“ without scrolling: nothing visible happens. „Bitte einen Titel eingeben.“ stands at the very end of the sheet.

## Expected
The message is visible when „Speichern“ is tapped.

## Cause
`$('#em').textContent = …` in `meal_planner/app/static/js/views/recipe-editor.js:220, 221, 234, 346, 362`; the line itself is at `:117`, above `.actions.sticky` at `:118`. The same pattern:
- `shared/app/static/js/product-form.js:354, 360` (line at `:294`)
- `meal_planner/app/static/js/views/shopping.js`, `saveItem` (`#iem`)
- since feature 0008 the ⋮ dialog of an entry without recipe (`#mme` in `views/planner.js`): hidden only in a very low window (390 × 450, or 740 × 360 in landscape), visible at 390 × 667

## Decision by the user (2026-12-31)
The error line goes into the sticky button bar, directly above the buttons, in all of these sheets (the recommended fix). No scrolling to the message.

## Fix idea
- Recommended: the error line inside the sticky bar, above the buttons, in all of these sheets.
- Or one shared helper in `ui.js` that sets the text and scrolls it into view above the bar.
- Tests: `tests/test_ui.py` of both add-ons: the message of the recipe editor and of the product form is in the viewport after „Speichern“ at the top of the sheet.
- Release: both (shared product form).

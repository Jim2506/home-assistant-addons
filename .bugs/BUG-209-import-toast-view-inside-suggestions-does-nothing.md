# BUG-209 — „Ansehen“ in the import message can do nothing while „Was kochen wir?“ is open

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code, not tried)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-170)
- **Test cases:** none yet

## What happens
The message of a finished import offers „Ansehen“. Tapped while „Was kochen wir?“ is open, the recipe doesn't open if the suggestions are drawn again before it has loaded.

## Steps to reproduce
1. Start an import and open „Was kochen wir?“.
2. When the message appears, tap „Ansehen“ and right after it a filter of the suggestions, on a slow connection.

## Expected
The recipe opens.

## Cause
`sheetWatch()` (`meal_planner/app/static/js/sheet.js`) takes a sheet that was drawn again for another one unless its first element has a `data-sheet`. The headings of `haveDialog()` and `suggestDialog()` in `views/planner.js` have none.

## Fix idea
`data-sheet="suggest"` on both headings, with a UI test that holds the recipe's request.

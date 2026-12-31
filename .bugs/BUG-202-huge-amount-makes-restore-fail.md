# BUG-202 — A backup can't be restored when the list needs more than 1,000,000 g or ml of an item

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code and reproduced through the API)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-194)
- **Test cases:** none yet

## What happens
Practically only after a typing mistake in an amount, but then the whole backup is refused with 422 „Ungültige Eingabe: Einkaufsliste Artikel 1. Menge“. From the code, „Liste leeren“ can't be undone either.

## Steps to reproduce
1. Put a recipe for 1 Portion with 20 kg of flour on the list with 100 Portionen.
2. Restore the file from `GET api/backup`.

## Expected
What the app wrote can be restored, as for [BUG-194](BUG-194-long-joined-notes-make-restore-fail.md).

## Cause
`RestoreItemIn.amount` in `meal_planner/app/models.py` stops at 1,000,000, while `IngredientIn.amount` and the sum in `aggregate()` have no limit.

## Fix idea
Drop the upper limit there (but keep out infinity). API test. Release: Essensplaner patch.

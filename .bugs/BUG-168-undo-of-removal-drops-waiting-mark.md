# BUG-168 — After „Rückgängig“, a removed item that was still waiting for its category is never sorted in

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-108)
- **Test cases:** none yet

## What happens
An item under „Noch nicht einsortiert“ comes back without its waiting mark and stays in „Sonstiges“ for good. The same kind as BUG-002, which was about editing.

## Steps to reproduce
With an API key, add „Grillanzünder“. Before it is sorted in, tap „Liste leeren“, then „Rückgängig“. The same with „Erledigte entfernen“.

## Expected
It is still sorted into its category.

## Cause
`ITEM_COLUMNS` and the INSERT in `restore_state` (`meal_planner/app/shopping.py`) leave out `category_pending`, and `RestoreItemIn` (`models.py`) has no such field.

## Fix idea
Carry `category_pending` through all three. API tests for both removals. Release: Essensplaner patch.

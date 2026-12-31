# BUG-147 — Saving an entry can ask the Essensplaner while it holds the write lock

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-145)
- **Test cases:** none yet

## What happens
Everyone else's changes wait for that call, up to its timeout of 10 s. Rare: it needs two devices changing the same entry at the same moment.

## Steps to reproduce
An entry holds a recipe of the Essensplaner. One device changes its amount; another turns the entry into a product between the first read and the transaction. `planner_recipe` is then called inside the open transaction.

## Expected
No outside call while the write lock is held (decision [0085](../.docs/decisions/0085-review-backend-hardening.md)).

## Cause
`put_entry` in `nutrition_tracker/app/routes/diary.py` decides with its first read that no call is needed. The entry read again inside differs, so `entry_values` (`nutrition_tracker/app/diary.py`, `planner or planner_recipe(…)`) makes the call itself.

## Fix idea
Never call from `entry_values`. If the recipe is needed after all, leave the transaction, fetch it and try once more. Checking `base` before `entry_values` gives the 409 in most cases without a call. API test. Release: Ernährungstagebuch patch.

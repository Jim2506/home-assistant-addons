# BUG-219 — After the Ernährungstagebuch is uninstalled for good, a backup with products can never be restored

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-152)
- **Test cases:** none

## What happens
Once the products have moved to the Ernährungstagebuch, „Aus Datei wiederherstellen“ refuses every file with products while the Ernährungstagebuch isn't running. That also holds when it is no longer installed: the message says to start it, but there is nothing to start. Even a file saved in that same state can't be restored.

## Steps to reproduce
1. Run both add-ons and let the products move.
2. Uninstall the Ernährungstagebuch and wait 60 s.
3. Tap „Datei sichern“ in the Essensplaner (works, with its own products).
4. Tap „Aus Datei wiederherstellen“ and pick that file.

## Expected
Without the Ernährungstagebuch installed, the products go into the Essensplaner's own table, which is the one in use then.

## Cause
`import_backup()` in `meal_planner/app/routes/backup.py` checks only `setting("products_moved")`, not whether the add-on is installed (BUG-030, decision [0091](../.docs/decisions/0091-restore-needs-the-tracker-after-the-move.md)).

## Fix idea
Refuse only while it is installed: `state.tracker.absent()` (from BUG-152, decision 0104) tells the two apart. It changes decision 0091. Fix it together with [BUG-220](BUG-220-products-added-while-tracker-stopped-vanish.md), which decides what happens to the own products if the Ernährungstagebuch comes back. API test in `tests/test_tracker.py`. Release: Essensplaner patch.

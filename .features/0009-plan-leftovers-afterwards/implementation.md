# Implementation: Plan a meal's leftovers for another day afterwards

## Commits

- `069e7c4` Feature 0009: plan a meal's leftovers for one more day afterwards (0100)

## Deviations from the analysis

None. The form is a function of its own (`leftoverForm` in `plan-form.js`) instead of a mode of `planForm`: it has no recipe choice, no „Ohne Rezept“ and no Meal Prep, and it shares the day tiles (`dayTiles`), the slot select and the household hint.

## Tests changed after QA

None.

## Notes for the verifier

- `dayTiles()` also draws the tiles of „Einplanen“ now (checkboxes, as before).
- `missingPortions` in `views/planner.js`: only a cook day that is today is counted differently.
- `tests/test_ui.py::test_failed_import_offers_the_dialog_again` can time out when several test processes run at once (BUG-082, not related); it passes alone.

# Implementation: Moving a planned meal: tap the day instead of a long dropdown

## Commits

- `603d834` Merge feature/0009-plan-leftovers-afterwards: 0008 builds on its day tiles (user decision)
- `355d5b1` Feature 0008: move a meal by tapping the day (0102)

## Deviations from the analysis

None.

## Tests changed after QA

None of the QA tests. Added: `test_a_date_can_be_typed` (`tests/test_ui.py`), a date typed by keyboard: a half typed year changes nothing, and the field keeps the focus when the tiles are drawn again.

## Notes for the verifier

- The branch contains feature 0009 since `603d834`. What belongs to 0008 is `git diff 603d834..355d5b1` plus the QA commit.
- `dayTiles()` in `plan-form.js` has the new option `calendar`; „Einplanen“ and „Reste einplanen“ use it without.
- The freezer chips are stacked in the dialog since before this feature (BUG-098).

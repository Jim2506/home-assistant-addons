# Implementation: Mark completed days in color, e.g. green when the kcal goal was kept

## Commits

- `8100fc0` Feature 0010: a past day that kept the kcal goal is green (0101)

## Deviations from the analysis

- The open point of the test plan (370,5 kcal with a goal of 370) was decided by the user at Gate B on 2026-12-30: whole kcal count as shown, so it is 1 kcal too much. The texts and the table use the same difference (`kcalLeft`).

## Tests changed after QA

None of the QA tests. Added:

- `test_texts_and_table_say_what_the_marks_show_near_the_goal` (`tests/test_ui.py`): texts and table at 370,3 and 370,5 kcal.
- `test_js_a_day_not_on_the_phone_is_never_kept` (`tests/test_ui.py`): added after the verification, which found that no test covered this check in `goalMark()`.
- `tests/test_screenshots.py`: two of three past days of the sample data keep the goal, so the README pictures show the green. Only `tracker-overview.png` and `tracker-diary.png` were regenerated.

## Notes for the verifier

- BUG-093 is fixed here and moved to "Fixed" in `.bugs/README.md`. BUG-103 stays open: the macro lines still say „noch -0 g“.

# BUG-111 — The UI test of filling a week with a leftover day failed once under load

- **Add-on:** Essensplaner (tests)
- **Severity:** low
- **Status:** open (seen once; cause likely, not proven)
- **Found:** 2026-12-30, while writing the tests of feature 0008; failed once in a full `-m ui` run while other suites were running, passed when rerun alone and on the base commit
- **Test cases:** none yet

## What happens
`meal_planner/tests/test_ui.py::test_fill_the_week_with_a_leftover_day_and_undo` failed because „Rückgängig“ was no longer visible when it was tapped.

## Steps to reproduce
Run the whole UI suite while other suites are running on the machine.

## Expected
The test passes whatever the machine's speed.

## Cause
Likely: six checks run between the toast's appearance and the tap on it (`tests/test_ui.py:1652-1661`), and the toast is only shown for a few seconds.

## Fix idea
- Tap „Rückgängig“ from a second run of the fill, or stop the browser's clock while checking.
- Tests only, no release.

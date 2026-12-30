# BUG-112 — The test of the sensor publisher waking on a change fails under load

- **Add-on:** both (shared test)
- **Severity:** low
- **Status:** open (failure seen; cause from reading the test)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-075, 3 of 5 runs beside a UI suite)
- **Test cases:** none yet

## What happens
`shared/tests/test_ha_states.py::test_publisher_wakes_on_a_change_from_any_thread_and_retries_failures` fails with `assert 0 == 1` (first check of `p.rounds`) or `2 == 3` (last line) when the machine is busy.

## Steps to reproduce
Run the test repeatedly in `nutrition_tracker/` or `meal_planner/` while a `-m ui` suite runs.

## Expected
The test passes every time.

## Cause
The test gives the publisher fixed times of 0.05 to 0.12 s for each round (`asyncio.sleep` between the asserts). Under load a round takes longer.

## Fix idea
Wait until `p.rounds` reaches the expected value, with a generous deadline. Keep a short sleep only for "nothing due". Edit in `shared/tests/`, then `python tools/sync_shared.py`. No release (test only). `test_publisher_turns_a_burst_of_changes_into_one_more_publish` below it also uses fixed sleeps.

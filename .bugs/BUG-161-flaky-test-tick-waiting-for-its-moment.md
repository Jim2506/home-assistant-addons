# BUG-161 — The UI test of a tick waiting for its moment sometimes finds it already done

- **Add-on:** Essensplaner (tests)
- **Severity:** low
- **Status:** open (3 of 96 runs under load; cause not proven)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-108)
- **Test cases:** none

## What happens
`meal_planner/tests/test_ui.py::test_a_tick_waiting_for_its_moment_survives_another_tick_being_sent` finds „Milch“ already `done` where it expects `checking`: 3 of 96 runs in 8 parallel processes, with and without the fix of BUG-108.

## Steps to reproduce
Run the test repeatedly in 8 parallel processes.

## Expected
It passes however busy the machine is.

## Cause
Probably `context.clock.install()` without pausing the clock: real time goes on between the `run_for` calls, and the 600 ms pass.

## Fix idea
Pause the clock (`clock.pause_at`) before the first tick, so only `run_for` moves it.

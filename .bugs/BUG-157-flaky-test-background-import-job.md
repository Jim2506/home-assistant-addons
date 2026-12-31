# BUG-157 — The test of a background import sometimes finds it already finished

- **Add-on:** Essensplaner (tests)
- **Severity:** low
- **Status:** open (confirmed in code; seen once in a full run)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-150, in a full run beside the browser tests)
- **Test cases:** none

## What happens
`meal_planner/tests/test_api.py::test_background_import_job` expects `status == "running"` in the answer to `POST api/imports`, but a fast import can already be `done`. In the app this does no harm.

## Steps to reproduce
Delay `ImportJobs.get` by 0.5 s: the answer is then `done`. Alone the test passed 8 of 8 runs.

## Expected
The test passes however fast the import is.

## Cause
`ImportJobs.start` in `meal_planner/app/jobs.py` starts the thread and reads the job afterwards.

## Fix idea
Hold the stubbed import in the test until the answer is there (a `threading.Event`). No shipped change needed.

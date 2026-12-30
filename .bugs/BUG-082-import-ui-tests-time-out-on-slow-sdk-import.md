# BUG-082 — UI tests of failed imports time out where importing the Anthropic SDK is slow

- **Add-on:** Essensplaner (tests)
- **Severity:** low
- **Status:** open (reproduced; cause likely, not proven)
- **Found:** 2026-12-30, while checking the Dependabot branches; happens with the old and the new versions
- **Test cases:** none yet

## What happens
On Windows with several test processes at once, these fail waiting for the toast „Import fehlgeschlagen: …“, while the page still shows „Ein Rezept wird importiert …“:
- `meal_planner/tests/test_ui.py::test_failed_import_offers_the_dialog_again` (`tests/test_ui.py:212`, 10 s): 2 of 4 repeats failed with anthropic 2.22.0 and 2 of 4 with 2.24.0
- `meal_planner/tests/test_ui.py::test_an_import_that_ends_while_the_app_is_closed_is_announced_on_return` (`tests/test_ui.py:1542`): failed once in a run split over several processes, passed in all finished repeats

## Steps to reproduce
From `meal_planner/`, in several terminals at once: `python -m pytest -q -m ui tests/test_ui.py::test_failed_import_offers_the_dialog_again`

## Expected
The tests pass whatever the machine's speed.

## Cause
Likely: `claude.error_text()` imports the SDK on first use (`app/claude.py:90`, `import anthropic`), so the first failed import of a process waits for it. `import anthropic` took 7.5 to 9.8 s in a fresh process on that machine, with 2.22.0 and 2.24.0 alike, which uses up nearly all of the toast's 10 s.

## Fix idea
Import `anthropic` once before the browser tests start (e.g. in the UI tests' server fixture), so no test's timeout includes it. Tests only, no release.

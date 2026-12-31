# BUG-155 — The UI test of a change only one tab has sometimes fails

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (seen once; cause not proven, could be a fault in the app)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-096, in a full `-m ui` run and once alone)
- **Test cases:** none

## What happens
`nutrition_tracker/tests/test_ui.py::test_a_change_only_one_tab_has_goes_out_after_the_shared_queue` fails with `At index 0 diff: 88 != 87`: the first tab sent its own 88 without the 87 that waits before it.

## Steps to reproduce
Repeat the test while other suites run. Seen in 1 of 1 full run and 1 of 30 single runs; one more failure in 58 runs without the fixer's change, its reason not captured.

## Expected
It passes every time.

## Cause
Not proven. Either the second tab sends its own 87 before `connection_back(two)`, which the test then counts as wrong, or the first tab really skips the 87, which would be a fault in `store.js` (`flush`).

## Fix idea
First let the failure show `sent_two` as well, to tell the two apart. Then correct the test or `store.js`.

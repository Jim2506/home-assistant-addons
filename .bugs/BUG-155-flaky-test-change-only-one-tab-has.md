# BUG-155 — The UI test of a change only one tab has sometimes fails

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (cause proven: a race in the test, the app is right)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-096, in a full `-m ui` run and once alone)
- **Test cases:** none

## What happens
`nutrition_tracker/tests/test_ui.py::test_a_change_only_one_tab_has_goes_out_after_the_shared_queue` sometimes fails with `At index 0 diff: 88 != 87`, although the first tab sent 87 and then 88.

## Steps to reproduce
Repeat the test while other suites run, or hold the first tab's first PUT until `unroute`: then it fails every time (3 of 3).

## Expected
It passes whenever the first tab sends 87 and then 88.

## Cause
Saving 88 starts the first tab's first try of 87. The test then adds its listener (`sent_changes`) and `connection_back` calls `unroute`. If that request is already out but its `route.abort()` hasn't run, `unroute` lets it through to the server, uncounted. The order at the server is right.

## Fix idea
Wait for the aborted try before adding the listener, e.g. `with one.expect_event("requestfailed", lambda r: r.method == "PUT"): save_weight(one, TODAY, 88)`. Look for the same gap in the other tests that use `no_connection`, then `sent_changes`, then `connection_back`.

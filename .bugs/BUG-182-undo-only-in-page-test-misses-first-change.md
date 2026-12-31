# BUG-182 — The UI test of an undo that only the page has sometimes misses the first change sent

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (seen once in a full run under load; cause not proven)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-139)
- **Test cases:** none

## What happens
`nutrition_tracker/tests/test_ui.py::test_undo_of_changes_only_the_page_has[only in the page]` failed once with `[85, 88, 86] == [87, 85, 88, 86]`. It then passed alone and in the next full run.

## Steps to reproduce
Run the test repeatedly while the machine is busy.

## Expected
It passes however busy the machine is.

## Cause
Probably a sync had already started sending the 87 before `sent_changes()` began to listen, as in [BUG-155](BUG-155-flaky-test-change-only-one-tab-has.md).

## Fix idea
Wait for the aborted try before the listener is added and the connection comes back, or listen from the start and look only at what came through. No release.

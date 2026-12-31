# BUG-204 — The UI test of an undo that another tab queued sometimes misses the first change

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (confirmed in code, reproduced by the fixer of BUG-091)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-091, 1 full UI run)
- **Test cases:** none (test only)

## What happens
`nutrition_tracker/tests/test_ui.py::test_an_undo_another_tab_queues_stays_before_a_later_edit[the later edit]` fails now and then with `assert [88] == [71, 88]`. The value on the server is right.

## Steps to reproduce
In the test, trigger an `online` event in the first tab right before `sent = sent_changes(one)` and repeat it: it failed in 2 of 10 runs, with the same `[88]`.

## Expected
The test passes whenever the changes are sent in the right order and the last value counts.

## Cause
`sent_changes()` records a request when it starts. A sync (the 15 s tick) can start sending the 71 just before it begins to listen; that request still goes through once the route is removed, but isn't recorded. The same kind as [BUG-155](BUG-155-flaky-test-change-only-one-tab-has.md) and [BUG-182](BUG-182-undo-only-in-page-test-misses-first-change.md).

## Fix idea
Record answered requests (`requestfinished`), as `test_undo_of_changes_only_the_page_has` does, in `sent_changes()` itself, so that all its users are safe; best fixed together with BUG-155 and BUG-182. No release (test only).

# BUG-114 — The UI test of undoing a moved weight sometimes reads the server before the undo has arrived

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (failure seen once; cause not proven)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-075, once in a full run)
- **Test cases:** none yet

## What happens
`nutrition_tracker/tests/test_ui.py::test_undo_of_a_move_puts_the_value_back` failed once at its last line: the server still had the moved value (85 on day B) and not the restored one (86 on day A).

## Steps to reproduce
Not reproduced on purpose. Seen once in a full `-m ui` run under load.

## Expected
The test passes every time, and the undo always reaches the server.

## Cause
Not proven. The page shows the undone value at once from the phone's copy, and `wait_for_load_state("networkidle")` returns at once when the page was already idle, so the test can read the server before the undo's request arrives.

A second cause was seen in 1 of 15 runs on the code before BUG-075's fix: a body value's PUT answers 500 with `database is locked` ([BUG-120](BUG-120-body-value-save-database-locked.md)). If that hits the undo's own PUT, the server keeps the moved value until the next sync. Likely, but not shown for the failure above.

## Fix idea
Fix BUG-120 first. Then:
Wait for the undo's response around the tap on „Rückgängig“ (`page.expect_response`). First check that the undo isn't really lost: compare with [BUG-074](BUG-074-waiting-body-undo-overwrites-later-edit.md), which is about the same queue. No release if only the test races.

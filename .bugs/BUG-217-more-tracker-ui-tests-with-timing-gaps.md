# BUG-217 — Four more UI tests can fail because of their timing

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (one seen failing once; the others shown by forcing the timing)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-155)
- **Test cases:** none (test only)

## What happens
In `nutrition_tracker/tests/test_ui.py`:

| Test | Gap |
|---|---|
| `test_tap_keys_and_selection_stay_and_no_swipe_in_selection_mode_or_under_a_sheet` | no sheet after Enter or Space, seen once in a full run: a redraw between `focus()` and the key leaves the focus on `BODY` |
| `test_an_entry_waiting_on_this_phone_is_sent_before_the_slot_times_are_saved` | own `request` listener that misses a request already under way: `['profile'] == ['entries', 'profile']` |
| `test_undo_of_a_move_onto_a_day_with_a_value_puts_both_back` | reads the server after `networkidle`, before the undo's request is answered |
| `test_a_failing_change_is_given_up_with_a_full_storage` | counts one try too many if the 15 s tick falls into its loop: `4 == 3` |

Two more remarks from the check of BUG-155:

- `test_changes_without_an_id_keep_their_order_with_a_full_storage` no longer notices a change sent again at once after a server error; other tests do. It could also assert the number of aborted tries.
- `sent_changes()` can still miss a request that starts within milliseconds of `unroute()` (1 of 152 runs with the timing forced): Playwright reports no events for it. Recording on the server's side would close that.

## Steps to reproduce
Run them repeatedly while the machine is busy, or force the timing.

## Expected
They pass however busy the machine is.

## Cause
See the table; the same kinds as [BUG-155](BUG-155-flaky-test-change-only-one-tab-has.md) and [BUG-114](BUG-114-undo-of-a-move-test-flaky.md).

## Fix idea
In this order: `locator.press()` (and look whether a redraw should keep the focus for people using a keyboard), `sent_changes()`, `expect_response`, a paused page clock. No release.

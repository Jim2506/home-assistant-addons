# BUG-215 — A change can be missing from the HA sensors for up to 10 minutes

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-112)
- **Test cases:** none yet

## What happens
If something changes at the very moment the publisher's 60 s check runs out, the sensors keep their old values until the next change or for up to 10 minutes.

## Steps to reproduce
A `Publisher` with `check_s=0.1`; call `changed()` from a thread while the event loop is busy past the end of the check: lost 10 of 10 times, without the busy loop 0 of 10.

## Expected
Every change is published soon.

## Cause
`shared/app/ha_states.py`, `Publisher.run()`: `asyncio.wait_for` can raise `TimeoutError` although `wake` is already set. `woken` becomes `False`, and the next round clears `wake` without publishing.

## Fix idea
`woken = self.wake.is_set()` in the `except`. The rewritten tests of [BUG-112](BUG-112-publisher-wake-test-flaky.md) fail now and then until this is fixed; both belong together.

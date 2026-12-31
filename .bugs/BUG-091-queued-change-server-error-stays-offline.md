# BUG-091 — After an offline spell, a waiting change answered with a server error leaves the app on „Offline“

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-067; not reproduced, checked in the code by the session)
- **Test cases:** none yet

## What happens
Home Assistant is back, but the first waiting change is answered with a 500. The status line keeps saying „Offline“ until another request is answered or the change is given up (5 tries, one per 15 s tick).

## Steps to reproduce
1. Go offline and add an entry.
2. Come back with `PUT api/entries/*` answering 500, and stay on the page.

## Expected
The offline line goes away; the entry stays marked as waiting.

## Cause
`nutrition_tracker/app/static/js/store.js`: the `catch` in `flush()` calls `reachable()` only for `e.unavailable`, not for other server errors or refusals. `sync()` asks for the profile only when the queue is empty.

## Fix idea
Call `reachable()` in that `catch` for every error with `e.status` (one without it is a connection lost while the answer was read, see [BUG-099](BUG-099-connection-lost-while-reading-answer.md)). A UI test with the steps above. Release: Ernährungstagebuch patch.

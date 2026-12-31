# BUG-118 — „Gegessen“ in the cooking mode stays hidden until a reload if the Ernährungstagebuch wasn't running at the first check

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-081, reproduced in a browser test with the fake tracker)
- **Test cases:** none yet

## What happens
While the Ernährungstagebuch is stopped, restarting or updating, `api/tracker` answers `{"linked": false}`. The page keeps that answer until it is reloaded, so „Gegessen“ doesn't come back after the Ernährungstagebuch has. „Produkte und Nährwerte“ uses the same kept answer.

## Steps to reproduce
1. Stop the Ernährungstagebuch.
2. Open the Essensplaner, a recipe and „Kochmodus“.
3. Start the Ernährungstagebuch and wait 30 s.
4. Tap „Fertig“, then „Kochmodus“ again, and go to the last step: no „Gegessen“.

## Expected
„Gegessen“ shows the next time the cooking mode opens.

## Cause
`trackerLinked()` in `meal_planner/app/static/js/eaten.js` forgets the answer only when the request fails, not when the answer is `linked: false`.

## Fix idea
Keep only a positive answer. The server caches the check, so asking again is cheap. UI test beside `test_a_failed_tracker_check_is_asked_again`. Release: Essensplaner patch.

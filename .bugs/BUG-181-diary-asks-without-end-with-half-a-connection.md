# BUG-181 — The page redraws and asks again without end while one request loses its connection and another is answered

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and measured in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-099)
- **Test cases:** none yet

## What happens
With a very shaky connection the page redraws and sends requests in a loop: 27 redraws and 27 requests in 5 s.

## Steps to reproduce
1. In the browser, abort only `GET api/entries?*`; `api/profile` still answers.
2. Pick a day that isn't on the phone yet.

## Expected
One try, then a wait for the next sync.

## Cause
`reachable()` and `offline()` in `nutrition_tracker/app/static/js/store.js` turn `online` on and off in turn. Each change calls `updated()`, which draws the page and loads the day again.

## Fix idea
Don't load again on a redraw that only a change of `online` caused. UI test that counts the requests. Release: Ernährungstagebuch patch.

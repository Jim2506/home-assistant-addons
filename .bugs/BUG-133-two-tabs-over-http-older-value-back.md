# BUG-133 — Two tabs over plain HTTP can bring back an older value

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open, parked by the user (2026-12-31) (seen in Node runs with the real `store.js`; confirmed in code)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-105; the same before that fix)
- **Test cases:** none yet

## What happens
Over plain HTTP the browser has no Web Locks, so two open tabs send the same waiting change at once. If one of the two requests arrives late, it overwrites a later change that was already sent: a deleted entry comes back, or an undone weight returns.

## Steps to reproduce
1. Open two tabs over HTTP (not localhost) and go offline.
2. Add an entry and delete it again.
3. Both tabs come back online, and one tab's PUT is slow.

## Expected
The last change wins.

## Cause
`exclusive()` in `nutrition_tracker/app/static/js/store.js` runs without a lock when `navigator.locks` is missing, and the server takes a repeated PUT without `base` as a new one. Decision [0086](../.docs/decisions/0086-review-frontend-fixes.md) names the missing lock, not this effect.

## Decision by the user (2026-12-31)
Parked: it needs two open tabs over plain HTTP and stays a known limit. Don't fix it, the code for offline changes stays simpler.

## Fix idea
The server remembers the ids of the changes it has applied (as for body values, BUG-045), or a short lease in `localStorage` stands in for the lock. Release: Ernährungstagebuch patch.

# BUG-132 — On a shared phone, a change made before the person is known can land in another person's diary

- **Add-on:** Ernährungstagebuch
- **Severity:** medium (wrong person's data, but rare)
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-105; the same before that fix; checked in the code by the session)
- **Test cases:** none yet

## What happens
A change made before Home Assistant has named the person is sent as the person who used the app last on this phone, if the app is closed before that. On a phone where no person was known yet, the change stays under `nutrition_tracker.local.queue` and is never sent, although the app said „gespeichert“ (seen in Node runs with the real `store.js`).

## Steps to reproduce
1. Ben used the app last on this phone.
2. Anna opens it while `api/` can't be reached, saves a weight and closes the app.
3. Ben opens the app with a connection: the weight is in his Bericht, Anna has none.

## Expected
The change goes to Anna or to nobody, and isn't lost silently (decision [0086](../.docs/decisions/0086-review-frontend-fixes.md), SEC-4: such changes "go to the person the profile names").

## Cause
`nutrition_tracker/app/static/js/store.js`: `become()` moves only the items with the tag of the page that is open now. An item with the tag of a page closed since stays in the last person's queue without an `owner`, and `ownedHere()` counts items without an owner as that person's.

## Decision by the user (2026-12-31)
Every person has their own device, so the shared-phone case is parked as a known limit: no question whose a change is, and nothing changes for it. Fix only the part that matters on an own device: a change made before the app has ever known a person on this phone (under `nutrition_tracker.local.*`) goes to the first person the app gets to know there, instead of staying on the phone without being sent.

## Fix idea
Don't send items with another page's tag by themselves; the next person who opens the app is asked whether they are theirs (what to do with them is a product decision). Also look under `local`. UI test with two persons in one browser context. Release: Ernährungstagebuch patch.

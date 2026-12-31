# BUG-099 — A connection lost while an answer is being read shows English browser text instead of „offline“

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-067, seen in the Ernährungstagebuch in Edge; checked in the code by the session)
- **Test cases:** none yet

## What happens
If the connection breaks, or the 8 s timeout ends, after an answer's headers but before its body is complete, the app doesn't treat it as offline. The Ernährungstagebuch says „Dieser Tag konnte nicht geladen werden: Failed to fetch“ or „… signal timed out“. An answer that isn't JSON (e.g. the page of a captive portal) takes the same path. The Essensplaner uses the same code; not tried there.

## Steps to reproduce
1. Open the Ernährungstagebuch normally.
2. Let `GET api/entries` send its headers and part of the body, then close the connection or stall for more than 8 s.
3. Pick a day that isn't loaded.

## Expected
The offline wording and status, as when the connection fails before the headers. No English browser text.

## Cause
`shared/app/static/js/api.js`, the last line of `api()`: `return r.json();` is outside the `try`/`catch` around `fetch` that makes the offline error.

## Fix idea
Catch a failed body read there: throw `offlineError()` for a network error or a timeout, and an error with a German message for a body that isn't JSON. Check the effect on the offline queues: such an error uses up one of the 5 tries (`RETRIES`) in `flush()` today, an offline error doesn't; the comment above `REFUSED` describes the first. Tests in both add-ons' `tests/test_ui.py`. Release: patch of both add-ons.

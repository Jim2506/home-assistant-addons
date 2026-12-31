# BUG-106 — Restoring a backup accepts „Abend ab“ before „Mittag ab“

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-077, reproduced through the API; checked in the code by the session)
- **Test cases:** none yet

## What happens
The profile refuses „Abend ab“ before „Mittag ab“ with „Abend muss später beginnen als Mittag.“, but a restored file with such times is stored. No time of day counts as Mittag any more. The app never writes such a file, so it takes one changed by hand.

## Steps to reproduce
As a person without a saved profile: take `GET api/backup`, set `profile` to `{"noon_from": "18:00", "evening_from": "12:00"}` and send it to `POST api/backup`. It answers 200, and `GET api/profile` has the times.

## Expected
The restore refuses the file with the same German message, or uses the default times.

## Cause
The check is only in the route (`nutrition_tracker/app/routes/profile.py`). `restore()` in `nutrition_tracker/app/backup.py` inserts the profile without it, and `ProfileIn` in `app/models.py` doesn't check the order.

## Decision by the user (2026-12-31)
The restore doesn't refuse the file: everything in it is restored, and only the two impossible times are replaced by the default ones.

## Fix idea
Move the check into a validator of `ProfileIn`, so both paths use it; check that the message still reaches the UI as it is (`validation.py`). Refusing the whole file for this is harsh: consider the default times for the restore. A test in `tests/test_backup.py`. Release: Ernährungstagebuch patch.

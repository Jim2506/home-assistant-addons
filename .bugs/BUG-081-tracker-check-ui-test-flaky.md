# BUG-081 — The UI test of asking the tracker again after a failed check fails often under load

- **Add-on:** Essensplaner (tests)
- **Severity:** low
- **Status:** open (reproduced; cause not analysed)
- **Found:** 2026-12-30, while checking the Dependabot branches (anthropic 2.24.0, fastapi 0.168.4, playwright 1.66.1); not caused by them
- **Test cases:** none yet

## What happens
`meal_planner/tests/test_ui.py::test_a_failed_tracker_check_is_asked_again` fails at its last line (`tests/test_ui.py:2855`): `expect(pg.locator("#dlg [data-act=cookEaten]")).to_have_count(1)` finds 0 after 5 s. In every one of 21 captured failures it was this line.

With six processes repeating it at once (Windows, Edge), failures out of 16 runs each: 6 with the old versions on `main`, 7 with the new versions, 8 with the old ones and only Playwright 1.66.1.

## Steps to reproduce
From `meal_planner/`, in about six terminals at once: `for i in $(seq 8); do python -m pytest -q -m ui --tb=long tests/test_ui.py::test_a_failed_tracker_check_is_asked_again; done`

## Expected
The test passes every time.

## Cause
Not analysed. The test fails the first `api/tracker` request, removes the route, taps „Fertig“ and „Kochmodus“ again, and expects „Gegessen“. The code involved: `trackerLinked()` in `app/static/js/eaten.js:11-17` (forgets a failed check) and `on('cook')` in `app/static/js/views/cook.js:303-311` (`linked: await trackerLinked()`). Not checked: whether the second „Kochmodus“ tap opens the cooking mode anew, and whether a second `api/tracker` request is sent and what it answers.

## Fix idea
Log the `api/tracker` requests and the dialog's state in a failing run first. If only the test races, wait for the state it needs after „Fertig“; no release. If „Gegessen“ can really stay hidden, it is an app bug: fix it with a test and a patch bump of the Essensplaner.

# BUG-044 — The ranges of body measurements are written twice, on the phone and on the server, with no test that they match

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed (tests) (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-015, which added the check on the phone)
- **Test cases:** none yet (closest: NT-BODY-006 in .tests/ernaehrungstagebuch/08-body-and-report.md, which covers the server's refusal)

## What happens
Nothing goes wrong today: both sides allow Gewicht 20–400 kg, Hüfte and Taille 30–300 cm. But the ranges are written in two places, and no test compares them. If one side is changed later (e.g. the server allows 15 kg), the phone keeps refusing values the server would take, or (the other way round) queues values the server then refuses, which is the situation BUG-015 was about: offline, a value accepted by the form only fails later with „Nicht gespeichert: …“.

## Steps to reproduce
n/a, a missing test (maintenance risk; no user-visible bug at the moment).

## Expected
One source for the ranges, or a test that fails as soon as the phone's and the server's ranges differ.

## Cause
The server: `nutrition_tracker/app/routes/body.py:15`
```python
MEASURE_RANGE = {"weight": (20, 400), "hip": (30, 300), "waist": (30, 300)}  # kg, cm, cm
```
The phone: `nutrition_tracker/app/static/js/views/report.js:9-10`
```js
// key, name, unit, step of − / +, the range the server takes (MEASURE_RANGE in routes/body.py)
const KINDS = [['weight', 'Gewicht', 'kg', 0.1, 20, 400], ['hip', 'Hüfte', 'cm', 0.5, 30, 300], ['waist', 'Taille', 'cm', 0.5, 30, 300]];
```
used by `outOfRange()` (`report.js:168`). Only the comment links them; `grep` finds no test in `nutrition_tracker/tests/` that reads either. The message text („… muss zwischen … und … liegen.“) is also written on both sides (`body.py:34`, `report.js:170`).

## Fix idea
- Simplest: a test in `nutrition_tracker/tests/test_ui.py` (the `js` fixture imports `views/report.js`; export `KINDS` or a small `RANGES`) that compares each kind's low/high with `routes.body.MEASURE_RANGE`. Alternatively a static test that parses the `KINDS` line of `report.js`.
- Or serve the ranges from the server (e.g. in `GET api/report` or the profile) and drop them from `report.js`; offline the phone then needs the last copy, so the test is the lighter fix.
- Release: none if only the test is added; a patch bump of the Ernährungstagebuch with a CHANGELOG entry if the ranges are served by the server.

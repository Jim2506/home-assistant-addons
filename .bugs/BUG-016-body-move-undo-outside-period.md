# BUG-016 — Undo of a body-value move deletes the target day's value when it lies outside the shown period

- **Add-on:** Ernährungstagebuch
- **Severity:** high
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-BODY-011 (in .tests/ernaehrungstagebuch/08-body-and-report.md)

## What happens
A body value moved (or entered) onto a day that already has a value overwrites it. „Rückgängig“ should put the old value back, but if that day is older than the period the Bericht shows (e.g. 60 days ago while „1 Monat“ is selected), undo deletes the day's value instead. The overwritten value is lost.

## Steps to reproduce
1. Weight 86 on day A (5 days ago) and 85 on day B (60 days ago). Bericht → Gewicht, period „1 Monat“.
2. Tap day A, set „Tag“ to day B → **Speichern** (B now has 86, A is deleted).
3. Tap **Rückgängig**.
4. Switch to a longer period.

## Expected
Day A = 86 and day B = 85 again.

## Cause
`nutrition_tracker/app/static/js/views/report.js:156` — the value before the change is looked up only in the loaded report:
```js
const valueOn = (day) => (current.latest?.day === day ? current.latest.value : current.values.find((v) => v.day === day)?.value ?? null);
```
`current` (`report.js:22`) is `GET api/report?days=…`, whose `values` hold only days since `since` (`routes/body.py:51-58`), plus `latest`. For a day outside the period `valueOn` returns `null`, so `saveMeasure` (`report.js:144`, `const before = valueOn(day);`) stores `null`, and undo calls `restore(kind, day, null)` (`report.js:137`), which sends `DELETE`. The date field (`report.js:169`) allows any past day.

## Decision by the user (2026-12-23)
`PUT api/measurements/{kind}/{day}` answers the value it replaced (`was`); the undo restores that value. No warning before overwriting. This overrides the options in "Fix idea".

## Fix idea
- Know the previous value of any day: either have `PUT api/measurements/{kind}/{day}` return the value it replaced (`{"…", "was": 85}`) and build the undo from the answer, or let the client fetch `GET api/measurements/{kind}/{day}` (new) before saving when the day is outside the period. With the offline queue, the server answer is the reliable source; an "undo" endpoint that restores `was` keeps it working offline-first.
- Alternatively warn before overwriting an existing value (NT-BODY-011 notes there is no warning).
- Tests: `nutrition_tracker/tests/test_body.py` for the returned previous value; `nutrition_tracker/tests/test_ui.py` for move-then-undo onto a day outside the shown period.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.

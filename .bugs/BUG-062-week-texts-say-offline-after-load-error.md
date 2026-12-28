# BUG-062 — After a load error, the week texts still say the days aren't on the phone

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.16.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-23, during `/bugfix` (the verifier of BUG-056)
- **Test cases:** none yet (closest: `test_a_day_that_fails_to_load_says_so_not_offline` in nutrition_tracker/tests/test_ui.py)

## What happens
Since BUG-056 the day notice says „Dieser Tag konnte nicht geladen werden: …“ when a week fails to load with a server error. Two week-level texts still treat those days as offline, although Home Assistant is reachable:
- the Übersicht's week table: „Nicht alle Tage dieser Woche sind auf dem Handy gespeichert. Die Summen der Woche erscheinen, sobald Home Assistant erreichbar ist.“
- the week strip's `aria-label` / `title`: „…: nicht auf dem Handy gespeichert“ (and BUG-046's dashed ring).

## Steps to reproduce
1. Pick a week the phone has only partly (e.g. 14 to 20 days ago; the prefetch keeps the last 14 days).
2. Make `GET api/entries?from=…` answer 500.
3. In the Übersicht, pick an unloaded day of that week.
4. The day notice names the load error, but the week note under „Deine Woche“ speaks of the phone and of Home Assistant being reachable; a ring's tooltip says „nicht auf dem Handy gespeichert“.

(In a week without any loaded past day the week section is hidden, so the BUG-056 test doesn't meet it.)

## Expected
Online, a neutral wording, e.g. „Nicht alle Tage dieser Woche konnten geladen werden.“ and „…: konnte nicht geladen werden“; offline, today's wording.

## Cause
`nutrition_tracker/app/static/js/views/overview.js:108` (the `missing` note of `weekTable`) and `nutrition_tracker/app/static/js/week.js:52` (`weekStrip`'s label) decide only by `unknownDay(d)` (`!d.known`); they don't know whether the week failed to load or the app is offline.

## Fix idea
Pass the `loadWeek()` result (true / false / the Error, since BUG-056) or `isOnline()` into `weekTable` and `weekStrip` and choose the text by it. A UI test with a partly loaded week and a routed 500.

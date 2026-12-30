# BUG-103 — „noch -0 kcal“ or „noch -0 g“ when a value is up to half a unit over its goal

- **Add-on:** both (shared `js/format.js`; seen in the Ernährungstagebuch)
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-30, while writing the tests of feature 0010 (seen at 370,5 kcal; the arithmetic checked in Node for 370,3 too)
- **Test cases:** none yet

## What happens
Übersicht (under the gauge) and Tagebuch (summary card) say „noch -0 kcal“, and the macro lines of the Tagebuch „noch -0 g“, when the day is over the goal by at most half a kcal or gram.

## Steps to reproduce
1. Profil: kcal goal 370.
2. Enter a Schnelleintrag with 370,3 kcal.
3. Open Übersicht or Tagebuch.

## Expected
„noch 0 kcal“ and „noch 0 g“.

## Cause
`Math.round(goal - kcal)` gives `-0` for a difference from -0,5 to below 0 (`nutrition_tracker/app/static/js/views/overview.js:38`, `views/diary.js:21` and `:32`), and `int()` prints it with its sign: `Math.round(v).toLocaleString('de-DE')` → „-0“ (`shared/app/static/js/format.js:97`).

## Fix idea
- In `int()`: `(Math.round(v) || 0).toLocaleString('de-DE')`, edited in `shared/` and synced.
- Feature [0010](../.features/0010-mark-completed-days/) changes how the kcal difference is rounded, so the kcal texts may be right after it; the macro lines stay until this is fixed.
- Tests: a row in the table test of `format.js` (`js` fixture) for `int(-0.3)`; `tests/test_ui.py` of the tracker for the macro line.
- Release: both (shared file).

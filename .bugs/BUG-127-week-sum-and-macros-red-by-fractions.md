# BUG-127 — The week's sum and the macro bars are red when over by less than half a unit

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, by the verification of feature 0010 at commit `f3242f4` (reproduced in the browser)
- **Test cases:** none yet

## What happens
„Deine Woche“ shows „Zu viel 0 kcal“ in red. The Fett bar in „Dein Tag“ is red at „70 / 70 g 100 %“, while the Tagebuch says „noch -0 g“ in the normal color ([BUG-103](BUG-103-minus-zero-left.md)). [BUG-093](BUG-093-day-just-over-goal-red-only-in-week.md) was the same for the kcal of a day.

## Steps to reproduce
1. Profil: goals 2.000 kcal and 70 g Fett.
2. On all seven days of last week, enter 2.000 kcal (2.000,3 on one of them) and 70,3 g Fett.
3. Open that week in Übersicht.

## Expected
„Übrig 0 kcal“, and a bar that isn't red.

## Cause
`nutrition_tracker/app/static/js/views/overview.js:112` (`goal * 7 - week.totals.kcal < 0`) and `:53` (`v > goal`) compare unrounded values.

## Fix idea
- `kcalLeft()` from `week.js` for the week's sum, and the same rounding for the macros; together with BUG-103.
- Tests: `tests/test_ui.py`, the steps above.
- Release: Ernährungstagebuch.

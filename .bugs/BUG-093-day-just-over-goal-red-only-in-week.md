# BUG-093 — A day less than half a kcal over the goal is red in the week but not in „Dein Tag“

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during the analysis of feature 0010 at commit `4616df0` (read in the code, not reproduced in the app)
- **Test cases:** none yet

## What happens
The ring in the week strip and the bar in „Deine Woche“ are red, while the gauge above keeps the normal color with „noch -0 kcal“ (the sign is [BUG-103](BUG-103-minus-zero-left.md)) and the table shows an uncolored „0“.

At exactly half a kcal over (370,5 of 370) the table disagrees with the gauge too: „Differenz“ shows a red „+1“, the gauge „noch -0 kcal“.

## Steps to reproduce
1. Profil: kcal goal 370.
2. Enter a Schnelleintrag with 370,3 kcal.
3. Open Übersicht.

## Expected
All marks agree on whether the day is over the goal.

## Cause
`nutrition_tracker/app/static/js/week.js:45` (`kcal > goal`) and `js/views/overview.js:80` (`d.kcal > goal`) compare unrounded values; `overview.js:38`, `overview.js:97` and `js/views/diary.js:32` round the difference first. They round in opposite directions: `overview.js:97` rounds `d.kcal - goal`, the other two `goal - kcal`.

## Fix idea
- One shared function that uses the rounded difference. Feature [0010](../.features/0010-mark-completed-days/) builds it (AC-7): leave it out of `/bugfix` unless that feature is dropped.
- Tests: `tests/test_ui.py`, goal 370 with 370,3 kcal gives the same state in all marks.
- Release: Ernährungstagebuch.

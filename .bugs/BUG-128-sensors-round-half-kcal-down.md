# BUG-128 — At exactly half a kcal the HA sensors differ from the app by 1 kcal

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, by the verification of feature 0010 at commit `f3242f4` (read in the code, the rounding checked in Python)
- **Test cases:** none yet

## What happens
With a goal of 370 and 370,5 kcal today, the app shows 371 and „1 kcal zu viel“. The sensors `kcal_heute` and `kcal_uebrig` give 370 and 0. The eaten value differed before; the rest differs since feature 0010, which rounds goal and kcal as they are shown.

## Steps to reproduce
1. Turn the person's sensors on, set the kcal goal to 370.
2. Enter a Schnelleintrag with 370,5 kcal today and compare app and sensors.

## Expected
The same numbers.

## Cause
`nutrition_tracker/app/ha_sensors.py:64` and `:67` use Python's `round()`, which rounds halves to the even number; JavaScript's `Math.round` rounds them up.

## Fix idea
- Round half up in `ha_sensors.py`, and compute the rest from the two rounded values as `kcalLeft()` in `week.js` does.
- Tests: `tests/test_ha_sensors.py` with 370,5 of 370.
- Release: Ernährungstagebuch.

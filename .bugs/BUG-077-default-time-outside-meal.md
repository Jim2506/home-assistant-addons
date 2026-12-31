# BUG-077 — An entry for another day gets a fixed time that can fall outside its meal

- **Add-on:** Ernährungstagebuch
- **Severity:** Low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-28, by the analysis of feature [0005](../.features/0005-reslot-entries-on-slot-times/)
- **Test cases:** none yet

## What happens

An entry for a day other than today gets a fixed time per meal (08:00, 12:30, 19:00), whatever „Mittag ab“ / „Abend ab“ say. With „Mittag ab“ 13:00, entering yesterday's Mittag stores 12:30, which by the person's own times is Frühstück. The time is made up, but it still decides the meal when the time is changed later (and, with feature 0005, when the slot times change).

## Steps to reproduce

1. Profil → „Mittag ab“ 13:00 → „Speichern“.
2. Tagebuch → go to yesterday → „+“ under Mittag → pick a product → „Eintragen“.
3. The entry shows 12:30 under Mittag. Open it and touch the time: the meal switches to Frühstück.

## Expected

The default time lies inside the chosen meal under the person's times.

## Cause

- `nutrition_tracker/app/static/js/views/entry-form.js:41`: `export const defaultTime = (slot) => ({ morning: '08:00', noon: '12:30', evening: '19:00' })[slot];`, used in `add.js:283`, `add.js:305` and `entry-form.js:85`, `161`, `277`.
- `nutrition_tracker/app/planner.py:13`: `SLOT_TIME = {"morning": "08:00", "noon": "12:30", "evening": "19:00"}  # for days other than today`, used for „Gegessen?“ on other days (`routes/link.py:54-55`).

Neither looks at `noon_from` / `evening_from`.

## Fix idea

Take the default from the person's times in both places: the fixed default if it falls inside the meal, else the meal's start plus 30 minutes. Tests: a table-driven test of `defaultTime` with times in `tests/test_ui.py`, and an API test of „Gegessen?“ for another day with „Mittag ab“ 13:00 in `tests/test_link.py` or `test_api.py`. Release: Ernährungstagebuch patch bump.

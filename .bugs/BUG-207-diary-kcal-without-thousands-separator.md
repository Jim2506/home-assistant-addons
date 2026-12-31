# BUG-207 — The Tagebuch shows 1000 kcal and more without the thousands separator

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-154)
- **Test cases:** none yet

## What happens
An entry's row says „1300 kcal“, and so does the sum of its meal. The Übersicht and the recipe sheet write „1.300“.

## Steps to reproduce
Enter something with 1300 kcal and look at its row in the Tagebuch and at the line of its meal.

## Expected
„1.300 kcal“, as everywhere else.

## Cause
`nutrition_tracker/app/static/js/views/diary.js`, `entryRow` and the meal's heading: `num(round(…kcal))`, and `num()` (`js/format.js`) only replaces the decimal point. `int()` adds the separator.

## Fix idea
Use `int()` there; check the previews in `views/entry-form.js` (`showValues`, `showItems`) for the same. `test_a_planned_meal_changed_offline_is_still_from_the_essensplaner` expects „1300 kcal“ and needs the new text.

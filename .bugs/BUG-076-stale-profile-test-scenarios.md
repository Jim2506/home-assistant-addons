# BUG-076 — Two manual profile scenarios still describe behaviour that later fixes changed

- **Add-on:** Ernährungstagebuch (manual test cases)
- **Severity:** Low
- **Status:** fixed (docs) (/bugfix, 2026-12-30)
- **Found:** 2026-12-28, by the QA step of feature [0005](../.features/0005-reslot-entries-on-slot-times/)
- **Test cases:** `.tests/ernaehrungstagebuch/02-profile-and-goals.md` NT-GOAL-005, NT-GOAL-018

## What happens

- NT-GOAL-005 („kcal goal 0 is refused“) says „0“ is refused with „Ungültige Eingabe: Ziele kcal“. Since BUG-022/BUG-033 (0.15.5) a goal of 0 saves as no goal.
- NT-GOAL-018 („Profile without API key“) says there is no „KI-Nutzung und Kosten“ row without an API key. The row is always shown.

## Steps to reproduce

Follow NT-GOAL-005 or NT-GOAL-018 against Ernährungstagebuch 0.15.8.

## Expected

The scenarios match the app.

## Cause

The scenarios weren't updated with those fixes. `nutrition_tracker/app/models.py:50-52`: `@field_validator("kcal", "protein", "carbs", "fat", mode="before") … def zero_is_no_goal`; `nutrition_tracker/app/static/js/views/profile.js:21`: the `menuRow` „KI-Nutzung und Kosten“ has no condition.

## Fix idea

Rewrite NT-GOAL-005 to "0 saves as no goal", automated by `test_ui.py::test_a_kcal_goal_of_0_saves_as_no_goal`, and NT-GOAL-018 to "the row is always there". No release (test documentation only).

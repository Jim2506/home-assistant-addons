# BUG-022 — kcal goal 0 is refused with an unclear message, macro goal 0 is accepted as "no goal"

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-GOAL-005, NT-GOAL-006 (in .tests/ernaehrungstagebuch/02-profile-and-goals.md)

## What happens
In Profil → „Ziele pro Tag“, entering „0“ as kcal goal and saving shows „Ungültige Eingabe: Ziele kcal“ under the form; nothing is saved and the user doesn't learn why or what to do (leave the field empty for no goal). Entering „0“ for Fett, Kohlenhydrate or Eiweiß is accepted and treated as no goal. The two behave differently for the same input.

## Steps to reproduce
1. Profil → kcal „0“ → **Speichern** → error.
2. Fett „0“ → **Speichern** → saved; Übersicht shows Fett without a goal.

## Expected
The same rule for all goals: either 0 means "no goal" everywhere (stored as null), or the form says „Leer lassen für kein Ziel“ / a clear German message like „Das kcal-Ziel muss größer als 0 sein. Leer lassen für kein Ziel.“

## Cause
- `nutrition_tracker/app/models.py:43-48`:
```python
kcal: float | None = Field(None, gt=0, le=20000)
protein: float | None = Field(None, ge=0, le=2000)
```
- `nutrition_tracker/app/static/js/views/profile.js:112-125` sends the numbers as typed (only NaN is checked) and shows the server's message (`e.message`) in `#pm`. The generic validation text comes from `validation.py` with the label „Ziele“ + field.
- The UI treats a falsy goal as "no goal" (`overview.js:36,52-53`), so a macro 0 is effectively null.

## Decision by the user (2026-12-23)
0 means "no goal" for every goal (kcal and macros), on the phone and on the server, so sensors and the report agree. This overrides the options in "Fix idea".

## Fix idea
- In `saveProfile`, map 0 to `null` for all goals (`value(...) || null`), so 0 = no goal everywhere; or keep `gt=0` and show a hint/placeholder „leer = kein Ziel“. Consider storing macro 0 as null on the server too (`GoalsIn` validator), so sensors and the report see the same.
- Tests: `nutrition_tracker/tests/test_api.py` (goal 0 handling as decided); `nutrition_tracker/tests/test_ui.py` (kcal 0 saves as no goal, or shows the hint).
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.

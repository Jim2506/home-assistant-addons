# BUG-159 — The error in „Zutat umbenennen“ and „Zutaten zusammenführen“ isn't announced to screen readers

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code, not tried with a screen reader)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-126)
- **Test cases:** none yet

## What happens
„Bitte einen Namen eingeben.“ appears on the screen but isn't read out, unlike the errors of the other forms.

## Steps to reproduce
Zutaten und Vorrat → select an ingredient → rename it, empty the name and confirm with a screen reader on.

## Expected
The message is read out.

## Cause
`<p id="me" class="err">` in `meal_planner/app/static/js/views/ingredients.js` has no `role="status"`. It is the only error line without it.

## Fix idea
Add `role="status"`, and a static check in `tests/test_frontend.py` that every `class="err"` line has it. Release: Essensplaner patch.

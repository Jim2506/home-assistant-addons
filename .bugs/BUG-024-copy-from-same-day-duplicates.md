# BUG-024 — „Von einem anderen Tag kopieren“ accepts the same day and duplicates it

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code; whether copying within the day is wanted is a product decision)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-DIA-019 (in .tests/ernaehrungstagebuch/03-diary.md)

## What happens
The dialog „Von einem anderen Tag kopieren“ lets the user set „Von“ to the day being shown. „Ganzer Tag“ → „Kopieren“ then adds a second copy of every entry of that day (3 entries become 6), and the kcal double. „Rückgängig“ removes the copies, but if the toast is missed the day is wrong.

## Steps to reproduce
1. Today has 3 entries. Tagebuch → „Von einem anderen Tag kopieren“.
2. Set „Von“ to today → „Ganzer Tag“ → **Kopieren**.

## Expected
The source day can't be the target day (the dialog is titled „von einem anderen Tag“): e.g. the choices show „Das ist der Tag, in den kopiert wird.“ and „Kopieren“ stays disabled. (Repeating a single item on the same day is already possible through „Kopieren“ in the edit mode.)

## Cause
`nutrition_tracker/app/static/js/views/diary.js:220` — `<input id="cd" type="date" value="${shiftDay(state.day, -1)}" …>` with no restriction; `loadSource` (`diary.js:229-248`) enables `#cgo` for any day with entries, and `copyRun` (`diary.js:251-253`) copies `source.entries` to `state.day`. The server copies whatever it gets (`diary.py` bulk `copy`).

## Decision by the user (2026-12-23)
Refuse the same day: choosing the shown day as the source shows a short note and keeps „Kopieren“ disabled. This overrides the options in "Fix idea".

## Fix idea
- In `loadSource`, if `day === state.day`, show a short note in `#cs` and keep `#cgo` disabled.
- Tests: `nutrition_tracker/tests/test_ui.py` — choosing the shown day disables „Kopieren“.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.

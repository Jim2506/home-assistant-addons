# BUG-065 — The diary's selection bar says „0 ausgewählt“ and wraps it onto two lines

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.16.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-28, feedback from use on a phone (screenshot: the bar shows „0“ and „ausgewählt“ on two lines next to the move, copy and delete buttons and „Fertig“)
- **Test cases:** none yet

## What happens
After tapping „Auswählen“ in the Tagebuch, the bar at the bottom reads „0 ausgewählt“ before anything is picked: a bare count with no noun, which reads like an error, and on a 390 px phone it breaks into „0“ / „ausgewählt“.

## Steps to reproduce
1. Tagebuch, a day with entries, tap „Auswählen“.
2. The bar shows „0 ausgewählt“ over two lines.

## Expected
With nothing picked, a hint what to do, e.g. „Einträge antippen“; then „1 Eintrag“ / „3 Einträge“ (the bar already makes clear that they are selected), on one line.

## Cause
`nutrition_tracker/app/static/js/views/diary.js:117`: `` <span>${state.selected.size} ausgewählt</span> ``, with no text for zero and no noun; the span can wrap.

## Fix idea
Choose the text by the count (zero: hint; else „N Eintrag/Einträge“) and keep the span on one line (`white-space: nowrap`, or let it shrink with ellipsis). A table-driven or UI test in `nutrition_tracker/tests/test_ui.py` for 0, 1 and 3 selected. Release: Ernährungstagebuch patch.

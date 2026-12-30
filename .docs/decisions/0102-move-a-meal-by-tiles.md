# 0102: A meal is moved by tapping the day, not in a long dropdown

- **Status:** accepted
- **Date:** 2026-12-30
- **Amends:** the move dialog of [0028](0028-multi-day-planning.md) ("four weeks around the shown week"); context: [0100](0100-plan-leftovers-afterwards.md)
- **Feature folder:** [.features/0008-move-meal-day-tiles](../../.features/0008-move-meal-day-tiles/)

## Context

User feedback: the day in a meal's ⋮ dialog was a dropdown of 28 written-out days, half a row wide, for what is mostly a move by a day or two. „Einplanen“ already showed the days as tiles, so the same choice looked different in two places.

## Decision

- **14 tiles, one chosen:** the shown week and the next, from Monday on, drawn by `dayTiles()` (0100). A meal can move back, so the tiles start on Monday, unlike those of „Reste einplanen“, which start on the meal's own day.
- **Other days through the calendar** (user decision): the chosen day stands beside the question („Mi., 30.12.“) and opens the date picker. A day without a tile shows the two weeks from its Monday. Only the tiles are drawn again, so the field keeps the focus while a date is typed. A cleared date changes nothing.
- **„Speichern“ still saves everything together.** A tap on a tile only chooses, because the dialog also holds portions, slot and freezer marks. It runs through `once()` (0098).
- **Days the server refuses are not greyed out.** The page knows only the entries up to the end of the shown week, so it would miss leftovers further ahead. The server's message shows, and the dialog stays open with what was entered.
- **The buttons stay in view** (`.actions.sticky`), because the dialog is higher now. „Portionen“ and „Mahlzeit“ share a row.

## Consequences

- Any day can be reached, not only four weeks.
- No change to the schema, the API or the shared files. The Ernährungstagebuch keeps its date field for moving entries: they go to any past day, not within a plan of two weeks.

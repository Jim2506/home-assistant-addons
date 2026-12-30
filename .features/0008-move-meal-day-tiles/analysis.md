# Analysis: Moving a planned meal: tap the day instead of a long dropdown

## Need

Anyone in the household who shifts a planned meal, mostly by a day or two. This is one of the most frequent changes to a plan. Today it means opening a list of 28 long entries ("Mittwoch, 30. Dezember") and scrolling. The field is also half a row wide, so the chosen day itself is cut off at 390 px ("Mittwoch, 30. Dez").

The move itself exists (`PUT api/plan/{id}`), and so do the day tiles ("Einplanen", [0028](../../.docs/decisions/0028-multi-day-planning.md)). Only the choice of the day in the ⋮ dialog is different. No decision and no entry under "Considered and dropped" speaks against changing it. 0028 fixes the dialog's range ("four weeks around the shown week"), so a new decision has to amend that point.

## Where it fits

Only the Essensplaner, in the ⋮ dialog of a meal (`mealMenu`, `meal_planner/app/static/js/views/planner.js:220-241`), for all three kinds: recipe, leftover day, entry without recipe. No new button or screen.

The dialog takes the order of "Einplanen": fields first, then the days.

```
Chili
Portionen [3]        Mahlzeit [Abend v]

An welchem Tag?              [Kalender] Mi., 30.12.
[Mo 28.] [Di 29.] [Heute 30.*] [Do 31.] [Fr 1.] [Sa 2.] [So 3.]
[Mo 4.]  [Di 5.]  [Mi 6.]      [Do 7.]  [Fr 8.] [Sa 9.] [So 10.]

Liegt im Tiefkühler ...
[Reste einplanen]        (feature 0009)
[Anderes Rezept]
------------------------------------------------ stays in view
[Entfernen]  [Abbrechen]  [Speichern]
```

- **Tiles:** the look of "Einplanen" (`.daypick`), but one choice. They cover the shown week and the next, Monday to Sunday. The meal is always in the first row, earlier days of its week can be reached, and each column is one weekday.
- **Other days:** beside the question stands the chosen day with the calendar icon. Tapping it opens the phone's date picker, the pattern of the week above the planner (`periodNav`, `shared/app/static/js/ui.js:358-367`). A day outside the tiles redraws them from the Monday of its week, with that day chosen. The date also says which month a tile such as "5." belongs to.
- **Speichern stays.** A tap on a tile only chooses, because the dialog also holds portions, slot and freezer marks.
- **Entry without recipe:** "Was gibt es?" over the full width, then "Mahlzeit", then the tiles, as in "Einplanen".

**The Ernährungstagebuch** moves diary entries with a date field (`nutrition_tracker/app/static/js/views/diary.js:148`). It stays: entries there are moved and copied to any past day, not within a two-week plan, and the field is already short.

## Architecture

Frontend of the Essensplaner only. No route, service, schema, shared file, sensor, link or Claude call is involved.

- **`plan-form.js:38-41`**: the tiles move into one exported function, for example `dayTiles({ id, legend, start, selected, multiple })`, used by "Einplanen" (checkboxes), this dialog and 0009 (radio inputs). Radio inputs give the single choice and the arrow keys without code.
- **`views/planner.js:223-232`** (`mealMenu`): the `<select>` goes; "Portionen" and "Mahlzeit" share a row. Keeping `md` as the id of the tile group keeps `tests/test_ui.py:2197` and `:2202` valid.
- **`views/planner.js:302-313`** (`saveMeal`): reads the chosen tile and runs through `once()` ([0098](../../.docs/decisions/0098-busy-state-on-slow-actions.md)), which it doesn't today.
- **`views/planner.js:236`**: `.actions.sticky`, as [0020](../../.docs/decisions/0020-screen-redesign.md) wants for long dialogs.
- **`app/static/css/app.css:121-132`**: a rule for the row with the question and the date.
- **Existing test to change:** `tests/test_ui.py:1093` picks the day with `select_option("#md", …)`; it has to tap a tile.

### Leftover days

`change_entry` (`meal_planner/app/plan.py:124-128`) refuses a leftover day before its cook day and a cook day after its leftovers, with a clear German 409 that is shown as a toast. This stays the only check, and the dialog stays open with the choice. Tiles are not greyed out: the page only knows entries up to the end of the shown week (`planner.js:109-113`), so it would miss leftovers in the next week and grey out only some of the forbidden days.

### Height on a phone

Measured in Edge at 390 px width, with the dialog's markup changed in the running app, for a recipe with 10 ingredients. The calendar row and the sticky bar were not part of the mock-up.

| Dialog | Content height | Fits 820 px (max. 771) | Fits 667 px (max. 627) |
|---|---|---|---|
| Today | 704 | yes | no |
| 14 tiles | 769 | yes, just | no |
| 14 tiles and 0009's button | 821 | no, by 50 | no |
| 28 tiles | 884 | no | no |
| 28 tiles and 0009's button | 936 | no | no |

A tile is 45 × 52 px, above the 44 px touch size. "Mahlzeit" beside "Portionen" pays for about half of the tiles. With both features the dialog scrolls, so the buttons have to stay in view: ⋮, tile, "Speichern" then works without scrolling. The bar takes two lines at 390 px, as the buttons do today.

### Together with feature 0009

[0009](../0009-plan-leftovers-afterwards/) adds "Reste einplanen" to the same dialog and a single-choice sheet with 14 tiles.

- **One tile function.** Whichever is built first extracts `dayTiles`; the other uses it. Both ask "An welchem Tag?".
- **Different start on purpose.** 0009's tiles start on the meal's own day, since leftovers can't come before it. Moving starts on Monday, since a meal can move back.
- **Order:** 0009 first (already approved, tests under way), then 0008 on top of it. The criteria don't depend on each other, so 0008's tests can be written before that. The reverse order works too.
- **Likely conflicts:** `mealMenu` (neighbouring lines), the tile block in `plan-form.js`, the ⋮ bullet in `DOCS.md:137`, `.tests/essensplaner/06-planner.md`, the table in `.features/README.md`, and the decision number (both would take the next free one). All are small text conflicts.
- **No clash at runtime:** 0009's sheet replaces the ⋮ dialog, so only one tile group exists at a time.

### Data and upgrade

None. Existing installs see the new dialog after the update.

## Options considered

1. **14 tiles from the shown Monday, plus the calendar for other days** (chosen): covers the usual shift with one tap, keeps every day reachable and just fits a phone.
2. **28 tiles, the range of today's list:** the simplest code, but about 115 px taller, for days that are rarely chosen.
3. **14 tiles from the meal's own day, as in "Einplanen":** a meal could no longer move to an earlier day.
4. **14 tiles without the calendar:** a little less code, but the week before and the third week could no longer be reached.
5. **Only a date field, as in the diary:** short, but not the directly tappable days the user asked for.
6. **Moving at once on a tap:** one tap less, but it would drop or silently save what else was changed in the dialog.

Left out on purpose: drag and drop between days, undo for a move, marking tiles that already have a meal, greyed-out tiles for leftover rules, the tracker's "Verschieben".

## Acceptance criteria

- **AC-1** The ⋮ dialog of a recipe entry, a leftover entry and an entry without recipe has no day dropdown. It shows "An welchem Tag?" with 14 day tiles, from the Monday of the shown week to the Sunday of the next, in rows of seven. The meal's day is chosen and today's tile, if among them, says "Heute".
- **AC-2** Exactly one tile is chosen at any time: tapping another day moves the choice, tapping the chosen one keeps it. With the keyboard, the arrow keys move it.
- **AC-3** Choosing a tile, earlier or later than the meal's day, and "Speichern" moves the meal there and shows "„<Titel>“ verschoben auf <Wochentag, Tag. Monat>". Without "Speichern" nothing changes. Portions, slot and freezer marks changed in the same dialog are saved with it.
- **AC-4** Beside the question stands the chosen day ("Mi., 30.12."), and it follows the choice. It opens a date picker. A date outside the tiles redraws them as the two weeks from that date's Monday with the date chosen, and "Speichern" moves the meal there. Clearing the date changes nothing.
- **AC-5** Picking a day the server refuses (a leftover day before its cook day, a cook day after its leftovers) and saving shows the server's message; the dialog stays open and the plan is unchanged.
- **AC-6** At 390 × 667 px, with a recipe of 10 ingredients, all tiles are inside the dialog's width, and "Entfernen", "Abbrechen" and "Speichern" are visible without scrolling and stay so while the dialog scrolls.
- **AC-7** "Einplanen" works as before: 14 tiles from the tapped day (or today), several can be ticked, "Meal Prep" appears from two days on.

## Release

- Essensplaner: polish of an existing dialog, so `Changelog-Fix(meal_planner)`; shared files changed: no.
- Docs: decision record yes (amends the move dialog of [0028](../../.docs/decisions/0028-multi-day-planning.md)), `architecture.md` no, `DOCS.md` yes (section "Planer", the ⋮ bullet), backlog item none. Manual scenarios MP-PLAN-005, -007 and -011 in `.tests/essensplaner/06-planner.md` describe the dropdown and need updating.

## Risks

- **Date picker on a computer:** a transparent date field opens reliably by touch, but in a desktop browser perhaps only on its small icon. Call `showPicker()` on a click, and check it by hand in the Companion app.
- **"Einplanen" shares the tile function:** AC-7 and the existing tests guard it.
- **Merge with 0009:** see above.
- Security, data loss, Claude cost: no change.

## Open questions

Answered by the user on 2026-12-30: the proposed default for both.

1. Should days outside the two shown weeks stay reachable, through a calendar beside the tiles? Proposed default: yes. Without it, the week before and the third week, which the dropdown offers today, are lost.
2. Should 0009 be finished first and 0008 be built on top of it? Proposed default: yes.

## Recommendation

**go**: a small change in the frontend of one add-on, without data or server work. It replaces the one place where days are chosen from a long list with the tiles the app already uses. Build it after 0009, with one shared tile function.

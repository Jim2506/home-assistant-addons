# Analysis: Plan a meal's leftovers for another day afterwards

## Need

A dish turns out to last for another day. The household wants to put it in the plan again as leftovers. This is a household matter (the plan is shared) and happens whenever a dish goes further than planned.

What covers it today, partly:

- **Meal Prep** makes leftover days, but only while planning, for two or more days at once (`meal_planner/app/static/js/plan-form.js:42`, `:110`).
- **"Woche füllen"** makes them from its own cook days only ([0093](../../.docs/decisions/0093-fill-week-leftover-days.md)).
- **"+" on the next day** makes an ordinary meal with a cart chip. "Woche auf die Einkaufsliste" buys it again (`meal_planner/app/shopping.py:223-234`).

The server can already do it: `POST api/plan` with `leftover_of` inserts one leftover entry (`meal_planner/app/plan.py:88-92`). The frontend uses it only to undo a removal (`meal_planner/app/static/js/views/planner.js:329`). No decision and no entry under "Considered and dropped" rules the feature out.

## Where it fits

Only the Essensplaner, in the Planer tab. The Ernährungstagebuch has nothing similar.

**Entry point:** the meal's ⋮ dialog (`mealMenu`, `planner.js:220-241`) gets a button „Reste einplanen“, in the style of „Anderes Rezept“ and above it, with the `leftovers` icon that the „Reste vom …“ chip already uses. It is there for a recipe entry and for a leftover entry, not for an entry without recipe.

**Sheet:** the existing „Einplanen“ sheet (`planForm`), reduced to what applies. It replaces the ⋮ dialog, as other sheets do, so one back gesture closes it.

```
Reste einplanen
Chili, Kochtag Mi., 30.12. Reste kommen nicht auf die Einkaufsliste.

Portionen [3]        Mahlzeit [Abend v]
Reicht für 3.

An welchem Tag?
[Heute 30.] [Do 31.*] [Fr 1.] [Sa 2.] [So 3.] [Mo 4.] [Di 5.]
[Mi 6.]     [Do 7.]   ...                       (14 tiles, one choice)

            [Abbrechen]  [Einplanen]
```

- **Portionen:** the household size; without one, what the meal's own day eats (`eats`, at least 1). The hint line below is the existing one (`planHintText`, `plan-form.js:63-78`).
- **Mahlzeit:** the slot of the meal the sheet was opened from.
- **Tag:** the 14 tiles of „Einplanen“ (`.daypick`), but a single choice. They start on the opened entry's own day, because lunch can be eaten again in the evening. Preselected is the day after it, or today if that is later and among the tiles (Monday's meal opened on Wednesday offers Wednesday).
- **After saving:** the planner redraws, and a toast „Reste von „Chili“ eingeplant für Donnerstag, 31. Dezember“ offers „Rückgängig“. The toast matters because Sunday's leftovers land in the next week, which isn't on screen.

The new card looks like every leftover card: „Reste vom Mi., 30.12.“, no cart chip. The cook day shows „Meal Prep“ as it does after a fill.

## Architecture

No new route, table or shared file. The work is in two frontend modules of the Essensplaner:

- **`views/planner.js:220-241` (`mealMenu`)**: the button and its handler. The link goes to `p.leftover_of ?? p.id`, since `check_cook_day` (`plan.py:74-80`) accepts only a real cook day.
- **`plan-form.js:22-49` (`planForm`)**: a leftover mode with its own heading, no recipe choice, no Meal Prep row and radio inputs for the days. `savePlan` (`:104-126`) sends `{days: [day], recipe_id, servings, meal, leftover_of}`, keeps `once()`, and shows the toast with undo (`DELETE api/plan/{id}`). A single-choice option for the tiles is also what feature 0008 needs; it can reuse it, and neither feature depends on the other.
- **`views/planner.js:60-75` (`missingPortions`)**: the rule below.
- **Comments and docs** that call `leftover_of` on a new entry "undo of a delete": `models.py:153`, `architecture.md:129`.

### Portions of the cook day

`eats` of a cook day is its servings minus those of its leftover days (`plan.py:34`). A dish for 3, eaten by 3, with 3 portions of leftovers gives 0. Today the chip „3 Portionen fehlen“ would then appear on the very meal that turned out to be more than enough.

**Rule:** the cook day's servings are never changed. In `missingPortions`, a cook day that is **today** counts with its full servings, not with `eats`.

| Cook day | Leftovers beyond the surplus | Planner shows |
|---|---|---|
| Past | the dish lasted | nothing (past days never warn, `planner.js:65`) |
| Today | the dish lasted | nothing (new) |
| Later | not cooked yet, so really short | „3 Portionen fehlen“ on the cook day; „3 mehr kochen“ raises it and the list |

The last row is today's behaviour and stays: it makes the button useful for planning ahead too. A dish that is short by itself today (2 portions for 3) still warns.

The cost: before cooking today's meal, planning extra leftovers from it no longer warns that more must be cooked. The app doesn't know whether a meal is already cooked. The same applies when a leftover day's portions are raised by hand on the cook day itself.

### Other parts of the app

- **Shopping list:** `POST api/plan` with `leftover_of` doesn't touch it. The leftover entry is skipped by `list_range` (`shopping.py:227`) and refused by `list_plan_entry` (`shopping.py:198`). The cook day keeps its amounts.
- **HA sensors:** `plan_of_day` marks it `leftover: true` without thaw hints (`plan.py:184-197`), so the "Was gibt es heute?" blueprint says „(Reste)“.
- **"Gegessen?", kcal per day, "Anderes Rezept", moving, removing with undo:** work as for any leftover entry.
- **"Vorwoche übernehmen":** copies the link and both servings. The copied cook day is in the future, so it warns that portions are missing instead of silently planning too little.
- **Link between the add-ons, Claude calls, offline queue:** not involved. The planner needs the server, as today.

### Data and upgrade

No schema change and no migration. `plan.leftover_of` exists, and backup and restore already carry it (`backup.py:51`, `:77-90`). Existing installs see only the new button and the changed rule for today's cook day.

## Options considered

1. **„Reste einplanen“ in the ⋮ dialog, opening the known sheet** (chosen): it starts from the meal that lasted, reuses the sheet, and needs no server change.
2. **Raise the cook day's servings by the new portions.** The warning would vanish without a rule change. But the card would read „6 Portionen“ for a dish cooked for 3, the recipe would open scaled to 6 (`planner.js:82`), and a cook day not yet on the list would be bought for 6.
3. **Give the new day only the calculated surplus.** In the reported case that is 0 portions, so nothing could be planned.
4. **Offer leftovers in „+“ of the next day.** It would be found by someone starting there, but every „+“ would get a third mode and a list of recent meals. See question 2.
5. **Store "lasted longer" on the cook day.** Exact, but it needs a column, a migration and a backup field to hide one chip for one day.

Left out on purpose: leftovers of entries without recipe (0035 gives them no portions and nothing to shop for; „+“ → „Ohne Rezept“ does the same job), several days in one go (repeat the action), turning an already planned ordinary meal into leftovers, any limit on how long leftovers keep, and the day field of the ⋮ dialog itself (feature 0008).

## Acceptance criteria

- **AC-1** The ⋮ dialog of a recipe entry and of a leftover entry has a button „Reste einplanen“; that of an entry without recipe has not.
- **AC-2** The button opens a sheet „Reste einplanen“ with the dish and its cook day, „Portionen“, „Mahlzeit“ and 14 day tiles starting on the entry's own day, of which exactly one can be chosen. It has no recipe choice and no Meal Prep option. The back gesture closes it.
- **AC-3** Preselected are: the day after the entry, or today if that is later and among the tiles; the entry's slot; as portions the household size, or without one the portions eaten on the entry's day (`eats`, at least 1).
- **AC-4** „Einplanen“ creates one entry on the chosen day with the chosen portions and slot, linked to the cook day. Its card shows „Reste vom <Kochtag>“ and no cart chip. The cook day's servings are unchanged.
- **AC-5** Started from a leftover entry, the new entry is linked to the original cook day, also when that day is in an earlier week than the one shown.
- **AC-6** The shopping list is the same before and after, with the cook day on it or not, and „Woche auf die Einkaufsliste“ doesn't add the new entry.
- **AC-7** After saving, a toast names the dish and the day. „Rückgängig“ removes the new entry and leaves the cook day and the list as they were.
- **AC-8** With household 3 and a dish of 3 portions cooked today, planning 3 portions of leftovers for tomorrow shows „Portionen fehlen“ on neither day. A dish of 2 portions today still shows „1 Portion fehlt“.
- **AC-9** With the same dish on a later day, the cook day shows „3 Portionen fehlen“, and „3 mehr kochen“ raises its servings to 6.

## Release

- Essensplaner: feature; shared files changed: no.
- Docs: decision record yes (the today rule amends [0078](../../.docs/decisions/0078-recipe-servings-meal-prep-and-seasons.md), the entry point extends [0028](../../.docs/decisions/0028-multi-day-planning.md)), `architecture.md` yes, `DOCS.md` yes (section „Planer“: ⋮, Meal Prep, Portionen fehlen), backlog item none. No option, so no translations. Manual scenarios in `.tests/essensplaner/06-planner.md`.

## Risks

- **Missed shortage today:** see "Portions of the cook day". Limited to the cook day itself; the hint line and the portions field stay visible.
- **Height of the ⋮ dialog on a phone:** one more button in a long dialog that already scrolls. To check at 390 px.
- **Unsaved changes in the ⋮ dialog** are dropped when the sheet opens, as with „Anderes Rezept“.
- **Cook day removed on another phone meanwhile:** the server answers 400 „Kochtag für die Reste nicht gefunden“ and nothing is planned.
- Security, data loss, Claude cost: no change.

## Open questions

Answered by the user on 2026-12-30: the proposed default for all three (see `request.md`).

1. May today's cook day stop warning about missing portions once more leftovers are planned than were left over? Proposed default: yes; later cook days keep the warning.
2. Should „+“ on a day offer recent meals' leftovers too? Proposed default: no, only the ⋮ of the meal; add it later if it is missed.
3. Should entries without recipe („Pizza bestellen“) get it as well? Proposed default: no.

## Recommendation

**go**: a real gap with a small fix. The server, the data model, the list, the sensors and the backup already handle such entries. What is missing is a button, a reduced form of a sheet that exists, and one rule so that a dish that lasted isn't reported as too little.

# 0009: Plan a meal's leftovers for another day afterwards

- **Status:** done
- **Kind:** feature
- **Requested:** 2026-12-30
- **Branch:** feature/0009-plan-leftovers-afterwards
- **Worktree:** ../home-assistant-addon-meal-0009
- **Base commit:** 4616df0
- **QA commit:** c76241a
- **Decision record:** [0100](../../.docs/decisions/0100-plan-leftovers-afterwards.md)

## Request

From user feedback on 2026-12-30 at commit `b02b0a3` (Essensplaner 0.43.2, Ernährungstagebuch 0.18.1).

> We just had the situation that today's meal turned out to be enough for the next day too, but there was no way to enter it again, only a new entry was possible

German original: „hatten jetzt die Situation, dass das heutige essen, doch noch für den nächsten Tag reichte, aber keine Möglichkeit, dass nochmal einzutragen, nur neuer Eintrag möglich“

**What the app does today.** Leftover days („Reste vom …“, `plan.leftover_of`) come about only when planning: with „Meal Prep“ ticked in „Einplanen“ for two or more days (`meal_planner/app/static/js/plan-form.js:42-43`), or from „Woche füllen“. For a meal already planned, its ⋮ dialog (`mealMenu`, `meal_planner/app/static/js/views/planner.js:220-241`) offers day, servings, „Mahlzeit“, the freezer chips, „Anderes Rezept“, „Entfernen“ and „Speichern“, but nothing to have it again on another day. What is left is „+“ on the next day and picking the recipe again. That makes an ordinary entry: it has the recipe's full servings, a cart chip, and is bought again by „Woche auf die Einkaufsliste“, although nothing is cooked.

**What is there already.** The server can link a single day to a cook day: `POST api/plan` takes `leftover_of` (`plan_recipe`, `meal_planner/app/plan.py:83-92`) and so does `PUT api/plan/{id}` (`plan.py:129-136`). The frontend uses both only to undo a removal (`views/planner.js:329-332`).

**Points for the analysis:**
- **Portions:** leftover servings are taken off what the cook day eats (`eats`, `plan.py:30-34`). When a dish for 3 fed 3 people and still lasts another day, linking 3 portions leaves the cook day with 0, and it would show „3 Portionen fehlen“ (`missingPortions`, `views/planner.js:60-75`) as long as it is today or later. How many portions does the new day get, and does the cook day's number change?
- **Shopping list:** nothing more may be bought; a cook day already on the list keeps its amounts.
- **Starting from a leftover day:** `check_cook_day` (`plan.py:74-80`) accepts only a real cook day, so a further day has to link to the original one.
- **Entries without recipe** (e.g. „Pizza bestellen“) can't have leftover days at all today (`plan.py:77`).
- **Which days:** the next day is the case reported; a later day, or one that already has a meal, is possible too.
- Whether „+“ on the next day should offer the leftovers as well, or only the ⋮ of the meal.

**Who gains:** every household whose dish lasts longer than planned; the plan, the shopping list and the sensors then say „Reste“ instead of a second cooking day.

**Related:** decisions [0028](../../.docs/decisions/0028-multi-day-planning.md) (leftover entries), [0078](../../.docs/decisions/0078-recipe-servings-meal-prep-and-seasons.md) (meal prep's shares, „Portionen fehlen“), [0093](../../.docs/decisions/0093-fill-week-leftover-days.md) (Reste-Tage; surplus of meals planned by hand is not used by the fill), [0035](../../.docs/decisions/0035-plan-entries-without-recipe.md). Feature [0008](../0008-move-meal-day-tiles/) concerns the same ⋮ dialog.

## Decisions by the user

2026-12-30, all as the analysis proposed, criteria AC-1 to AC-9 unchanged:

1. A cook day that is today doesn't warn about missing portions because of leftovers planned from it; later cook days keep the warning.
2. Leftovers are planned only from the ⋮ of the meal; „+“ on a day stays as it is.
3. Entries without recipe don't get „Reste einplanen“.

## Log

- 2026-12-30: proposed from user feedback.
- 2026-12-30: branch created from main at 4616df0, analysis started.
- 2026-12-30: analysed (feature-analyst); recommendation: go, „Reste einplanen“ in the ⋮ dialog. Bugs filed along the way: BUG-086 to BUG-089.
- 2026-12-30: approved by the user with the proposed defaults.
- 2026-12-30: tests written (feature-qa), commit c76241a; only the new tests fail.
- 2026-12-30: test plan approved by the user, implementation started.
- 2026-12-30: implemented, commit 069e7c4; verification started.
- 2026-12-30: verified (feature-verifier), all criteria met. Bugs filed from the verification: BUG-123, BUG-124.

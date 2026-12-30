# 0100: A meal's leftovers can be planned for one more day afterwards

- **Status:** accepted
- **Date:** 2026-12-30
- **Amends:** the "Portionen fehlen" warning of [0078](0078-recipe-servings-meal-prep-and-seasons.md); context: [0028](0028-multi-day-planning.md), [0093](0093-fill-week-leftover-days.md)
- **Feature folder:** [.features/0009-plan-leftovers-afterwards](../../.features/0009-plan-leftovers-afterwards/)

## Context

User feedback: today's dish lasted for the next day too, but the planner had no way to say so. Leftover days (`plan.leftover_of`) came only from Meal Prep while planning (0028) or from "Woche füllen" (0093). Planning the recipe again is a new cook day, which is shopped for once more.

`POST api/plan` already takes `leftover_of` for one day, for the undo of removing a leftover day. Only the screen was missing.

## Decision

- **„Reste einplanen“ in the ⋮ dialog of a meal** opens a short form: portions, slot, and one of 14 days from the meal's own day on. There is no choice of recipe and no Meal Prep. Preselected are the day after the meal (or today, if that is later), the household size (else the portions eaten that day) and the meal's slot. A toast offers „Rückgängig“.
- **It is an ordinary leftover entry.** It belongs to the cook day, also when it is planned from another leftover day. It isn't shopped for, and the cook day's servings stay as they are: nobody knows beforehand how much is left, so the app does not check the sum.
- **Today's cook day doesn't warn** (user decision). `eats` of a cook day is its servings minus its leftover days, so planning leftovers from today's dish would at once show „Portionen fehlen“ there. `missingPortions` counts a cook day that is today with everything it cooks. Later cook days keep the warning, because more can still be cooked for them.
- **Only through ⋮** (user decision). The „+“ of a day stays as it is.
- **Not for entries without recipe** (user decision). They have no portions and are never shopped for, so they can simply be entered again.
- **The day tiles are one function**, `dayTiles()` in `plan-form.js`: checkboxes for „Einplanen“, radio buttons where one day is chosen.

## Consequences

- No change to the schema, the API or the shared files.
- Meal Prep planned in one go is not affected: the household eats its fill on the cook day first, and the chip is on the later days. The rule matters when leftovers are planned afterwards, or when portions or the household size change.
- `eats` in `GET api/plan` is unchanged: a cook day's servings without its leftover days. Only the planner's warning reads it differently for today.

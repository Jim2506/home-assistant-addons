# 0073: Woche füllen: collections, meal slot and servings

- **Status:** accepted; the stored servings superseded by [0074](0074-household-size.md)
- **Date:** 2026-12-21
- **Context of:** [0064](0064-planning-and-cooking.md) ("Woche füllen" in one tap), [0030](0030-kitchen-batch-2.md) (meal slots), [0071](0071-several-collections.md) (several collections)

## Context

"Woche füllen" took every recipe, planned it without a meal slot and with the recipe's own servings. In use that did not work:

- The household keeps cakes, breakfasts and lunches in different collections, but wanted only its lunch collection used.
- It plans lunches. A day that already had something (a dinner) counted as taken, and the new entries had no slot.
- Three people live there. A recipe for 4 one day and one for 2 the next, each bought in full, is too much food over a week.

## Decision

- **A sheet before filling** ("Woche füllen" → sheet → "Füllen"):
  - **Collections:** toggle chips of the collections that have recipes. None ticked means all. A recipe counts when its own collection or one of `also_in` is ticked.
  - **Meal:** "Egal" or a slot. With a slot, a day is free when it has no entry for that slot and no entry without a slot (that one could be any meal). With "Egal", a day is free only without any entry, as before.
  - **Servings:** a number for every new entry, empty for the recipe's own. The shopping list already scales by the plan's servings, so it buys for the household.
- **The choices are stored on the server** (`settings.fill_week`, returned by `GET api/plan/fill`), not in `localStorage`, so every phone in the household starts from them.
  - Renaming a collection renames it there too.
  - A deleted collection drops out when read.
- **"Anderes Rezept"** takes its suggestion from the same collections, so a swapped lunch stays a lunch.
- The planner shows the chip while a day ahead has a free slot: no entry without a slot, and not all three slots planned.

## Consequences

- One more tap than before; the sheet starts from the last choices, so it is usually just "Füllen".
- The servings apply only to the filled entries. Planning by hand still starts from the recipe's servings (or those shown in the recipe).

# 0035: Plan entries without recipe

- **Status:** accepted
- **Date:** 2026-12-20

## Context

- Some days have a meal that isn't a saved recipe: eating at someone's place, ordering pizza, a quick improvised dinner. The household wants it in the planner as a reminder that the day is taken.
- Such an entry needs no servings, nothing to shop for and no nutrition values.

## Decision

- **`plan.title`** (migration 13): the own text of an entry; `recipe_id` is NULL for such entries. Recipe entries keep `title` NULL and show the recipe title.
- **API:** `POST api/plan` takes either `recipe_id` or `title` (400 if both or neither). A title entry stores no servings; meal prep and `leftover_of` don't apply. Several days and the meal slot work as for recipes. `PUT api/plan/{id}` changes `title` for these entries (and ignores `servings`). `GET api/plan` returns `title` for both kinds; `recipe_id` null marks an entry without recipe.
- **Shopping:** such an entry can't go on the list (400); "Woche auf die Einkaufsliste" skips it and is hidden in a week with only such entries.
- **Copying a week** copies them; the **HA sensors** list them by their text, without thaw hints.
- **UI:** the plan form from the planner has two chips, "Rezept" / "Ohne Rezept"; the latter asks "Was gibt es?". Without any recipes it starts there. The planner card is slim, with a note icon, "Ohne Rezept" and no cart chip; tapping it opens the menu (day, text, meal slot, remove with undo).

## Consequences

- Entries without recipe don't count in nutrition (no values); the future diary ([nutrition-tracking.md](../nutrition-tracking.md)) will need a quick entry for them if they are to be tracked.

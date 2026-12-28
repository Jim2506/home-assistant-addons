# 0093: "Woche füllen" turns the recipes' surplus into Reste-Tage

- **Status:** accepted
- **Date:** 2026-12-28
- **Supersedes:** the part of [0064](0064-planning-and-cooking.md) and [0073](0073-week-filler-choices.md) that has the fill put one recipe on every free day; context: [0074](0074-household-size.md), [0078](0078-recipe-servings-meal-prep-and-seasons.md)

Feature folder: [.features/0002-fill-week-by-portions](../../.features/0002-fill-week-by-portions/)

## Context

Since 0078 the fill plans every recipe at its own servings, one recipe per free day. It never read the household size, so a household of 3 with recipes of 4 got 28 portions for 21 meals (the user's week: 26). The surplus was bought, cooked and thrown away or eaten on top. Scaling every filled recipe to the household (as 0073/0074 did) gives exactly 21 but contradicts 0078's "a recipe is cooked as written". Meal prep already models "cook once, the next days eat what is left" (`plan.leftover_of`).

## Decision

- With a household size, `ideas.fill_week` keeps a pool of the portions its own cook days give beyond the household (servings − household size). When the pool holds a meal for the household, the next free day becomes a **Reste-Tag**: one leftover entry (`leftover_of` the cook entry, the fill's slot) per cook day used, oldest first; one Reste-Tag may combine leftovers of different dishes.
- Leftovers are planned at most 3 days after their cook day (`LEFTOVER_DAYS`); older surplus is not planned. A leftover may jump over a day that is already taken.
- Only the fill's own cook days count; the surplus of entries planned by hand is not used.
- Without a household size, or when no recipe yields more than the household (e.g. „Portionen“ = household size), the fill works as before.
- `POST api/plan/fill` answers `{added, ids, empty, leftover_days}`: `added` counts the recipes cooked, `ids` holds the leftover entries too (cook entries first), so „Rückgängig“ removes all of them.
- The sheet says what happens to the surplus (or that without a household size every day cooks a whole recipe); the toast names the Reste-Tage („6 Gerichte eingeplant · 1 Reste-Tag“).

The user chose all four points (cook as written with Reste-Tage, mixed Reste-Tage, 3 days, only the fill's cook days) at the feature's Gate A.

## Consequences

- No schema change: leftover entries are meal prep's; the planner's „Reste vom …“, the shopping list (only cook days are bought), „Anderes Rezept“, the sensors and „Gegessen?“ handle them as they are.
- With recipes of 4 for 3 the week reaches 24 portions and 6 cooking days, not exactly 21: the last days' surplus finds no day in the week. Typing the household size into „Portionen“ still plans exactly for the household.
- The surplus is not carried into the next week.

# 0078: Recipes keep their servings, meal prep the way the household eats, seasons

- **Status:** accepted
- **Date:** 2026-12-22
- **Supersedes:** the default servings of [0074](0074-household-size.md) (the setting stays, with a new meaning); the servings of meal prep in [0028](0028-multi-day-planning.md)
- **Context of:** [0033](0033-times-nutrition-cooking-fixes.md) (times and nutrition from the model), [0064](0064-planning-and-cooking.md) (suggestions, "Woche füllen", swaps), [0070](0070-batch-api-and-prebuilt-images.md) (batches)

## Context

Three things came up while cooking with the planner.

- **The household size scaled every recipe.** A recipe for 4 was planned, bought and shown for 3 (0074), but the household cooks a recipe as written.
- **Meal prep was planned per day.** "2 Portionen pro Tag" over 3 days cooked 6. How the household actually cooks is different: the recipe makes 4, three people eat on day 1, and the 1 portion left is not a meal for day 2. Nothing showed that 2 portions were missing.
- **"Woche füllen" and the suggestions ignored the time of year**, so Kürbissuppe came up in June.

## Decision

### Servings and the household

- **Planned, bought and shown with the recipe's own servings** when none are given: `household.default_servings` is the recipe's servings. `POST api/plan`, `POST api/shopping/recipes`, the fill, the recipe view, the plan form and the suggestion cards follow from it. A new recipe typed in starts from the household size, else 2.
- **The household size now means how many eat per meal.** It drives three things, and nothing more:
  - the plan form's hint line;
  - what meal prep shares out;
  - the planner's warning.
- **The plan form's field is "Portionen"**, what is cooked. A line under it says what that means for the household:
  - "3 essen mit · 1 Portion bleibt übrig";
  - "Reicht für 3.";
  - "Reicht für 2 von 3."
- **Meal prep cooks the servings once, on the first day.** Each day the household eats its fill from what is left (`household.shares`: 4 cooked for 3 people over 2 days gives 3 and 1; without a household size they are shared out evenly).
  - The cook entry holds what is cooked; the leftover entries hold what they get.
  - The hint shows the split ("Pro Tag: Mo 3 · Di 1 · es fehlen 2 Portionen") and a chip "Für alle Tage: 6 kochen" that sets the field.
  - The server refuses a day that would get nothing ("Für Dienstag bleibt nichts übrig: …").
- **The planner marks what is short.** The meals of a day are grouped by slot; entries without a slot are a group too. A group whose portions are fewer than the household gets a warning chip "2 Portionen fehlen" on its last recipe entry. Only today and later count. The portions are what is eaten that day: `eats` in `GET api/plan`, a cook day's servings without its leftover days'. An entry without a recipe covers its group: they eat something else.
- **Tapping the chip opens a sheet** with two ways out:
  - **"2 mehr kochen am Mo"** (`POST api/plan/{id}/more`): the cook day cooks more, and a leftover day gets the extra. A cook day on the shopping list buys for them.
  - **"Etwas dazu einplanen"**: the plan form for that day and slot, with the missing portions fixed.
- **The Haushalt sheet** explains this; unset reads "nicht angegeben". The fill sheet's servings field starts empty ("wie im Rezept").

### Seasons

- **`recipes.seasons`**: a JSON list of "Frühling", "Sommer", "Herbst", "Winter" in calendar order.
  - `[]` or all four: the whole year.
  - NULL: not determined yet, treated as the whole year.
  - Seasons are meteorological: December to February is winter (`ideas.season_of`).
- **The model gives them without an extra call.** `seasons` is part of the import tool and of `save_facts` (`importer.FACTS_PROPERTIES`), required in both. The description names what makes a dish seasonal in Germany: ingredients (Kürbis, Spargel, Erdbeeren) and kind (Eintopf, Gazpacho).
- **Older recipes** get them through the existing run "Zeiten und Nährwerte ermitteln", now "Zeiten, Nährwerte und Saison", directly or as a batch. A recipe without seasons counts as missing.
  - A recipe that has its times only takes the seasons from the answer.
  - Seasons are only ever written where they are NULL, so a choice in the editor is never overwritten. That covers the bulk run, the batch and "Neu ermitteln".
  - "Neu ermitteln" still replaces times and nutrition.
- **Editable in the editor** as four toggle chips under Schlagwörter: none ticked means the whole year. The editor sends `seasons` only when they changed, so an untouched recipe stays "not determined" and the next run fills it in.
- **The recipe view shows a chip** ("Herbst, Winter") only for 1–3 seasons.
- **Left out when out of season on the day:**
  - "Was kochen wir?" checks the first day of the range from today on;
  - "Woche füllen" checks each day;
  - "Anderes Rezept" checks the entry's day.

  "Was ist da?" is not filtered: what is at home has to be used.
- **In the backup** (`seasons` in the export, kept on restore).

## Consequences

- **Existing plan entries keep their servings.** Old meal prep series keep cook day = all days, so they show no warning.
- **A household set to 3 with recipes for 2 sees "1 Portion fehlt" on those days.** That is the point: the household is asked to cook more or add something.
- **Until the run has gone through, older recipes count as in season all year.** The ⋮ hint offers the run, since they count as missing.

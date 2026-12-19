# 0033: Times and nutrition per recipe; adjustable cooking timers

- **Status:** accepted
- **Date:** 2026-12-19

## Context

- Recipes had no working/cooking time and no nutrition values. Many sources state them: schema.org data of recipe sites, Instagram captions ("520 kcal, 35 g Protein"). Many don't. The backlog had dropped nutrition values as unreliable LLM estimates; the household wants them anyway, marked as estimates.
- Cooking mode: a range like "10–15 Minuten" started a 10-minute timer that could not be extended. The ingredient list closed on every step change.
- The "Aus Datei wiederherstellen" button in the backup dialog had no visible text: the style for button-labels in dialogs set the primary color as text color, on a primary background.

## Decision

- **`recipes.facts`** (migration 12), JSON or NULL (= not determined yet): `{prep_minutes, cook_minutes, times_estimated, nutrition: {kcal, protein, carbs, fat} | null, nutrition_estimated}`. Nutrition is per serving, so the servings stepper doesn't change it. Whole numbers.
- **On import** the extraction tool also asks for these fields. The model takes them from the text when it has them (`*_from_text`), otherwise it estimates them. schema.org pages pass prep/cook/total time and nutrients through to the model. `importer.facts_of()` checks ranges and types; missing or invalid values are dropped.
- **Existing recipes:**
  - `POST api/recipes/{id}/facts` asks the model with the stored recipe. For a recipe web page it also passes that page's schema.org data, which often has real values. Instagram isn't fetched again (slow, often blocked).
  - `POST api/facts` starts a background run over all recipes without facts; `GET api/facts` reports `{missing, running, done, failed, total, error}`. The run stops after three failures in a row (e.g. no API key), instead of trying every recipe.
  - UI: "Zeiten und Nährwerte ermitteln" in the recipe, a refresh button once values exist. On the collections page a hint "N Rezepte ohne Zeiten und Nährwerte · Ermitteln" asks before starting, because each recipe is one model request. Closing the hint hides it until more recipes are missing.
- **Display:** "15 Min. Arbeitszeit · 35 Min. gesamt" and "640 kcal · 24 g Eiweiß · … pro Portion", each with "geschätzt" when estimated. The total time also appears on recipe cards.
- **Editor:** six number fields. A value changed by hand loses its "geschätzt"; fields left empty mean unknown; all empty = not determined. Facts are part of the backup file.
- **Timers:**
  - A range offers both ends ("Timer 10 Min.", "Timer 15 Min.").
  - Running timers show as rows in cooking mode with −1 / +1 / +5 minutes and stop. They replace the chips in the header.
  - Clocks are updated in place every second. Buttons are only redrawn when timers start or stop, so a tap never hits a button that is being replaced.
- **Ingredients in cooking mode** stay open (or closed) when changing steps.
- **Dialog label-buttons:** filled ones use the text color for the primary background.

## Consequences

- Estimates can be off, especially nutrition. They are marked and can be corrected in the editor.
- Filling in old recipes costs one model request each. It is offered, never started automatically.
- This supersedes the "nutrition values: dropped" note in the backlog's ideas.

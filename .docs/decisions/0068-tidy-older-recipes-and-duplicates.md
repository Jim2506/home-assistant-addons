# 0068: Older recipes with today's rules, possible duplicates

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0015](0015-ingredient-names.md) (names reused on import), [0016](0016-merge-ingredients.md) (merging by hand), [0026](0026-background-import.md) (the same link is not imported twice), [0030](0030-kitchen-batch-2.md) (`prep` apart from `note`), [0033](0033-times-nutrition-cooking-fixes.md) (filling all recipes in the background); backlog ideas "Re-extract older recipes" and "Duplicate detection by title or ingredients"

## Context

- **Older recipes:** the import rules grew over time: reused names (0015), variants in `note` (0020), preparation in `prep` (0030). Recipes imported before them still say "Knoblauchzehen", "Schmelzkäse light" or "Zwiebel, gewürfelt". Migration 10 only moved known words.
- **Duplicates:** an import of a link that is already saved is stopped (0026). The same recipe from a reel and from a blog, or saved twice under slightly different titles, was not noticed.

## Decision

### Tidying the ingredients

- **Not a new import.** The source is not fetched again: Instagram blocks often, pages change, and the household may have edited the recipe since. Instead the model gets the stored ingredients, numbered, with the names already in use, and returns per number `name, note, prep, category` (tool `save_tidy`, `importer.tidy_ingredients`).
  - Amount and unit go along for context but are not part of the answer, so they cannot change. Title, steps and servings are not touched.
  - The answer is read by number. A missing, repeated or empty number keeps that ingredient as it was; an unknown category keeps the old one.
  - It is a simple task: purpose `tidy`, the cheaper model (`claude.py` `SIMPLE`, shared file, so the tracker gets a patch release).
- **One recipe, in the editor:** **Aufräumen** below the ingredients sends the rows as they are (`POST api/recipes/tidy`, one Claude action) and fills in the answer. Nothing is saved until **Speichern**, so the household can check every row; the hint says how many changed.
- **All older recipes, on the Zutaten page:** `recipes.tidied` (migration 17) marks recipes that follow today's rules. Imports and recipes typed in by hand get 1; existing recipes 0. The section **Ältere Rezepte aufräumen** offers a background run (`tidy.Tidier`, like `FactsFiller`: one action for the run, asks before, stops after 3 failures in a row) that saves directly.
  - Saving directly: a review of every recipe would be the same work as tidying by hand. The run only changes names, variants, preparation and categories, and a copy of the database (`meal_planner.db.before-tidy.bak`) is made before it starts.
- **Renamed ingredients keep what belongs to them** (`tidy.carry_over`), both in the run and when the editor saves with `tidied: true`:
  - a renamed ingredient is one at the same position with the same amount and unit and another name (`tidy.renames`);
  - its linked product (own or the tracker's) is linked to the new name too, unless that has one;
  - a pantry staple gets the new name too; the old one stays, other recipes may still use it;
  - what is left off for this recipe on the list (`excluded`) and what is thawed for its plan entries (`thaw`) is renamed.
  - Unlike a merge (0016) nothing is taken from other recipes: the old name may still be right there.
- `tidied` is in the backup file.

### Possible duplicates

- **Two recipes are probably the same** (`app/duplicates.py`) when
  - their titles are the same apart from case, punctuation and spaces, or
  - their ingredients mostly are: at least 75 % of the ingredients of both (Jaccard), with at least 4 each to compare. Ingredients are compared by stem, without portion words ("Knoblauchzehen" = "Knoblauch"), with the synonyms of the suggestions (0023); spices, oils and sauces are left out, they are in nearly every recipe.
- **On import:** a recipe that looks like a saved one is kept, with the warning "Ähnlich wie „…“, vielleicht doppelt."
- **On the collections page:** a notice "Ein Rezept ist vielleicht doppelt" opens a list of the pairs (`GET api/recipes/duplicates`). Each recipe opens on tap, to compare and delete one there. **Kein Duplikat** (`POST api/recipes/duplicates/ignore`) keeps a pair out of the list: table `not_duplicates(a, b)`, whose rows go with their recipes (`ON DELETE CASCADE`).
- All pairs are compared on each request; with a few hundred recipes that is some ten thousand set comparisons, well below a request's time.

## Consequences

- The run costs one Claude call per older recipe, on the cheaper model.
- A tidied name can differ from the one other, untidied recipes use; the merge suggestions (0023) show such pairs, and the next run of the old recipes reuses the names in use.
- Duplicates by ingredients are a guess: two different dishes with the same few main ingredients can show up. "Kein Duplikat" is remembered for good.

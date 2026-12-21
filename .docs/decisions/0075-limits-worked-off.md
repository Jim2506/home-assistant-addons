# 0075: Known limitations worked off: timers, batch results, renamed ingredients, tracker recipes

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0062](0062-timers-and-polish.md) and [0067](0067-timers-everywhere-and-undo-a-tick.md) (timers), [0070](0070-batch-api-and-prebuilt-images.md) (batches), [0068](0068-tidy-older-recipes-and-duplicates.md) (renames carried over), [0039](0039-tracker-overview-and-own-recipes.md) (own recipes), [0042](0042-tracker-essensplaner-link.md) (the link), [0065](0065-complete-backups.md) (backups); items of the backlog's "Known limitations"

## Context

The backlog listed gaps that came up in use:

- Cooking timers lived only in memory, so an add-on update stopped them.
- A batch's result was announced only by a page that had shown its waiting notice.
- A renamed ingredient lost what was left off the list for its recipe.
- In the Ernährungstagebuch:
  - own recipes had no picture and only products as items;
  - the Essensplaner's recipes were missing from "Kürzlich eingetragen";
  - a restored diary no longer showed "Gegessen?" in the Essensplaner.

## Decision

### Essensplaner (0.36.1)

- **Timers are kept in `settings.cook_timers`.**
  - Every start, stop and end saves the running timers with their end time and their event data.
  - At startup, `CookTimers.restore()` runs the ones still going with the time left, and keeps the old `instance`, so the pages keep theirs as shared.
  - A timer that ended while the add-on was down still fires its HA event, if it ended at most 15 minutes ago (`LATE_S`); older ones are dropped.
  - Shutdown cancels the threads without clearing what is kept.
- **Batch results are kept in `settings.batch_result:<kind>`, with the time they ended.** A new batch of that kind clears the result.
  - `GET api/batches` returns them.
  - The app asks at start and whenever it becomes visible again. Each phone remembers per kind the last result it showed (`localStorage.batchesSeen`), so every phone shows each result once, whichever page is open.
  - A result older than three days isn't shown, so a phone opened for the first time doesn't show old news.
  - The pages that watch a batch use the same mark, so a result never shows twice.
- **An editor save carries renamed ingredients over** (`tidy.carry_over` with `links=False`): what is left off for this recipe on the list (`shopping_recipes.excluded`) and its plan entries' freezer marks (`plan.thaw`).
  - A rename counts as before: the same position, amount and unit.
  - Product links and the pantry go along only when the editor took tidied ingredients (0068). A name typed in by hand may be another ingredient, and a link or pantry mark on it would be a guess.
- **`GET api/link/plan?start=&days=`** (at most 366 days) gives the tracker the plan entries with a recipe: `{id, day, recipe_id, title}`.

### Ernährungstagebuch (0.10.0)

- **A picture per own recipe** (`recipes.image`, migration 5).
  - It is sent as `photo` (base64 JPEG, checked like a product photo) with create or update; `drop_photo` removes it.
  - It is stored as `thumbs/r<id>.jpg` and copied with "Als eigenes Rezept kopieren".
  - Entries of the recipe copy it. When the recipe is deleted, entries lose the picture but keep their values, as with a deleted product.
  - The backup carries it as base64.
- **Items without product** (`quick: {name, kcal, protein?, carbs?, fat?}` with a count in `amount`).
  - Stored as a recipe item without product: a portion basis per piece, unit portion, grams 0.
  - Its values count as count × piece, and it adds nothing to the recipe's weight.
  - A recipe of such items only has no weight, so it is entered in portions, like an Essensplaner recipe.
- **"Kürzlich eingetragen" lists the Essensplaner's recipes.** They come from the last entry's copy (name, picture, values per portion), so the list doesn't call the Essensplaner. "+" enters one again through it, as before.
- **The backup keeps `plan_id`.** On restore, an entry of an Essensplaner recipe asks `api/link/plan` for its days:
  - first, the plan entry with the same id, day and recipe (the same installation);
  - else, on its day, one with its name (both add-ons moved and got new ids). Its `planner_recipe_id` then follows that entry.
  - Each plan entry is taken once per person.
  - If the Essensplaner can't be asked, the entries come without, as before.
  - The answer gains `linked`, and the app says how many meals were linked again.

## Consequences

- `settings` holds a little more per add-on state, and none of it is in the backup (it belongs to the installation).
- A timer may ring late after a long restart. One that ended more than 15 minutes before is dropped without a notification.

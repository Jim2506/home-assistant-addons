# 0065: Complete backup files in both add-ons

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0029](0029-backup-file.md) (the Essensplaner's backup file), [0034](0034-products-and-ingredient-nutrition.md) (estimates not backed up), [0038](0038-tracker-foundation-and-diary.md) (no tracker backup yet), [0048](0048-ux-quick-wins.md) (undo of the shopping list), [0057](0057-data-at-the-boundaries.md) (backups follow the products); backlog idea "Complete backups in both add-ons"

## Context

HA's backup of an add-on holds the whole database, but it restores only the same installation and only as a whole. The backup file is for everything else: moving to another installation, an extra copy, or bringing back data after a mistake without rolling back everything else.

The Essensplaner's file (0029) had recipes, collections, pantry staples and products. It was missing:

- the per-ingredient nutrition estimates, which cost Claude calls to get again;
- the plan, whose past also ranks the suggestions ("länger nicht dran");
- the shopping list;
- the items added by hand, which feed the "Häufig" chips;
- whether a recipe's servings were guessed.

The Ernährungstagebuch had no backup file at all.

## Decision

- **Essensplaner, file version 2.** It adds the following:
  - `plan`: every entry, with meal, leftovers and freezer marks;
  - `shopping`: the list's recipes and items, the same shape the undo of "Liste leeren" keeps (0048);
  - `estimates`;
  - `manual_history`;
  - `servings_guessed` and `id` on each recipe.
  - Plan and list refer to recipes and plan entries by their ids in the file.
  - Version 1 files still restore.
- **What stays out of the planner's file:** what belongs to one installation only, namely the to-do sync state, import jobs, the Claude log and settings (the "products moved" mark).
- **Restoring the plan:**
  - It still only adds.
  - A plan entry with the same day, meal, recipe (or title) and kind (leftover or not) is used as it is.
  - An entry whose recipe or cook day isn't in the file is left out.
  - The list is restored through the same code as its undo (`shopping.restore_state`): a recipe whose plan entry is already on the list isn't added again, a manual item already there isn't doubled, and derived items get their checked state back.
  - An estimate already here stays. Of two counts of an item added by hand, the larger one is kept.
- **Ernährungstagebuch, one file per person** (`GET/POST api/backup`, under Profil). Diaries are private (0038), so a file holds only what belongs to the person downloading it:
  - the entries, except deleted ones;
  - the profile and goals;
  - the measurements;
  - the own recipes with their items and sharing;
  - the favourites.
  - Plus all products with pictures, since the products belong to everyone.
  - Recent searches and the sensors stay out (switch them on again).
- **Restoring in the tracker adds to the person who restores**, so a file moves to another installation or HA user:
  - Products already here (same EAN, or same name and brand without EAN) are used as they are, the rule of the move (0057, `catalog.product_here`).
  - An own recipe of the same name stays.
  - An entry with the same id stays. Entry ids are made by the phones, so on the same installation another person's restore of the file adds no entries.
  - A measurement of a day already measured stays.
  - The profile only comes in if the person has none yet.
  - Sharing goes only to persons who use the tracker here.
  - Entries and recipe items keep their copy of the values. Their product's picture is taken from the product here, since the ids differ.
  - An entry's link to the Essensplaner's plan entry (`plan_id`, for "Gegessen?") isn't restored: plan ids aren't the same after the planner's own restore, or on another installation. The planner recipe it came from (`planner_recipe_id`) stays; it only names the source.
  - The restore wakes the sensors (`SENSOR_PATHS`), and the app loads the last two weeks again.

## Consequences

- One file per add-on brings an installation back to where it was. The Claude calls for estimates aren't needed again.
- A household has one Essensplaner file, but one tracker file per person. An HA administrator can still read all diaries in HA's backup (as before).
- After a tracker restore, "Gegessen?" in the planner doesn't show meals of the past as eaten. The diary has them.
- The planner's file grows with the plan's history. Without photos that's a few hundred bytes per entry.

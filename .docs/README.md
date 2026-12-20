# Documentation

- [architecture.md](architecture.md): components, data flow, data model, API, Home Assistant integration (Essensplaner; the Ernährungstagebuch in its own section)
- [backlog.md](backlog.md): known limitations and open ideas
- [nutrition-tracking.md](nutrition-tracking.md): agreed target picture for the nutrition tracker add-on "Ernährungstagebuch" and its link to the Essensplaner (built in phases)
- [decisions/](decisions/): architecture decision records (ADRs)
  - [0001: Build a custom add-on instead of using Mealie/Tandoor](decisions/0001-custom-addon.md)
  - [0002: English code, German UI](decisions/0002-language.md)
  - [0003: Shopping list scope](decisions/0003-shopping-list-scope.md) (superseded by 0007)
  - [0004: Recipe import pipeline](decisions/0004-import-pipeline.md)
  - [0005: Tech stack](decisions/0005-tech-stack.md)
  - [0006: Continue the custom add-on (Mealie re-evaluated)](decisions/0006-continue-custom-addon.md)
  - [0007: Per-recipe shopping list](decisions/0007-per-recipe-shopping-list.md)
  - [0008: Import from recipe web pages](decisions/0008-web-page-import.md)
  - [0009: Manual recipe entry and editing](decisions/0009-recipe-editor.md)
  - [0010: Shopping list that survives dead spots](decisions/0010-offline-shopping-list.md)
  - [0011: Collections as first-class objects, grid and search](decisions/0011-collections.md)
  - [0012: Frontend as ES modules without a build step](decisions/0012-frontend-modules.md)
  - [0013: Instagram login via session ID, not credentials](decisions/0013-instagram-login.md)
  - [0014: Ask for the save_recipe call instead of forcing it](decisions/0014-tool-call-not-forced.md)
  - [0015: Consistent ingredient names and grouped shopping rows](decisions/0015-ingredient-names.md)
  - [0016: Merge ingredients across recipes](decisions/0016-merge-ingredients.md)
  - [0017: Recipe rating](decisions/0017-recipe-rating.md)
  - [0018: Import links shared to Home Assistant](decisions/0018-share-import.md)
  - [0019: Visual system following the Home Assistant theme](decisions/0019-visual-system.md)
  - [0020: Screen redesign: bottom sheets, in-app confirmations, undo](decisions/0020-screen-redesign.md)
  - [0021: Keep yt-dlp current at runtime](decisions/0021-ytdlp-self-update.md)
  - [0022: Two-way sync with a Home Assistant to-do list](decisions/0022-todo-sync.md)
  - [0023: Suggest probably identical ingredient names](decisions/0023-ingredient-suggestions.md)
  - [0024: Pin direct dependencies, except yt-dlp](decisions/0024-pinned-dependencies.md)
  - [0025: Versioned schema migrations](decisions/0025-versioned-migrations.md)
  - [0026: Import in the background, with duplicate check and warnings](decisions/0026-background-import.md)
  - [0027: Check ingredients before shopping, pantry staples](decisions/0027-check-dialog-pantry.md)
  - [0028: Several days, meal prep, moving and copying plans, suggestions](decisions/0028-multi-day-planning.md)
  - [0029: Backup of all recipes as one file](decisions/0029-backup-file.md)
  - [0030: Meal slots, notes, timers, photo import and other kitchen details](decisions/0030-kitchen-batch-2.md)
  - [0031: Today's and tomorrow's meals as HA sensors](decisions/0031-plan-sensors.md)
  - [0032: Timers that survive a reload, "n.B." next to an amount, automation blueprints](decisions/0032-timers-to-taste-blueprints.md)
  - [0033: Times and nutrition per recipe; adjustable cooking timers](decisions/0033-times-nutrition-cooking-fixes.md)
  - [0034: Products from barcodes, nutrition calculated from ingredients](decisions/0034-products-and-ingredient-nutrition.md)
  - [0035: Plan entries without recipe](decisions/0035-plan-entries-without-recipe.md)
  - [0036: Ingredients in the freezer, marked per plan entry](decisions/0036-freezer-marks-per-plan-entry.md)
  - [0037: Nutrition tracking as a separate add-on that owns the products](decisions/0037-nutrition-tracker-add-on.md)
  - [0038: Tracker phase 1: persons, diary with client-made IDs, products and search](decisions/0038-tracker-foundation-and-diary.md)
  - [0039: Tracker phase 2: week strip, Übersicht, own recipes with sharing](decisions/0039-tracker-overview-and-own-recipes.md)
  - [0040: Tracker phase 3: body measurements and Bericht](decisions/0040-tracker-body-and-report.md)
  - [0041: Tracker phase 4: data on the phone, queued changes](decisions/0041-tracker-offline.md)
  - [0042: Tracker phase 5: link with the Essensplaner](decisions/0042-tracker-essensplaner-link.md)
  - [0043: Tracker phase 6: sensors in Home Assistant](decisions/0043-tracker-ha-sensors.md)
  - [0044: Security at the boundaries: ingress only, safe fetching, cleaned model output](decisions/0044-security-boundaries.md)
  - [0046: Lock all Python dependencies with hashes; weekly vulnerability audit](decisions/0046-locked-dependencies.md)

## Origin

Initial requirements (user, translated from German):

> We use the app "was kann ich essen", where we can import recipe links from Instagram. Recipes can then be planned in a weekly planner and a shopping list is generated from the plan. I'd like to write an app for Home Assistant with the same functionality. Since Home Assistant is reachable on the go, the shopping list can be checked off while shopping.
>
> Mealie unfortunately can't import from Instagram, and ingredients are in English. Instagram import and German language are what really matter. I haven't looked at Tandoor yet. [Screenshots of the current app: categories within the recipe collection, planner, shopping list.] I imagine a dedicated tab in the HA navigation.

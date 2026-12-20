# Backlog

## Roadmap

From [decision 0006](decisions/0006-continue-custom-addon.md), in order:

1. [x] **Shopping list per recipe**: done, see [0007](decisions/0007-per-recipe-shopping-list.md).
2. [x] **Web page import**: done, see [0008](decisions/0008-web-page-import.md).
3. [x] **Manual recipe entry and editing**: done, see [0009](decisions/0009-recipe-editor.md).
4. [x] **Offline-tolerant shopping list**: done, see [0010](decisions/0010-offline-shopping-list.md).
5. [x] **Collections grid** with "create collection"; recipe search: done, see [0011](decisions/0011-collections.md).
6. [x] **Frontend restructure** into ES modules, no build step: done, see [0012](decisions/0012-frontend-modules.md).

Later: sharing. (HA to-do sync: done, see [0022](decisions/0022-todo-sync.md); plan suggestions: done, see [0028](decisions/0028-multi-day-planning.md).)
Out of scope: prices/offers, product images.

## Ideas

Proposed improvements, not scheduled. ★ = recommended next. Move an item to a decision record when it is built.

Planning and cooking (suggested as one batch: 1–4, from choosing what to cook to shopping for it):

1. ★ **"Was kann ich damit kochen?"**: enter what is in the fridge ("Zucchini, Feta, Reis") and get recipes ranked by how many of those ingredients they use. Ingredient names are already unified ([0015](decisions/0015-ingredient-names.md)), so it needs no LLM call.
2. ★ **Plan a whole week in one tap**: fill the empty days from the suggestions ([0028](decisions/0028-multi-day-planning.md)), varying the main ingredient (not pasta three times), then swap single days.
3. **Day notes without a recipe** ("Essen gehen", "bei Oma"); suggestions and the week plan skip those days. Needs a small table.
4. ★ **Share the shopping list as text** ("Liste teilen" via the Web Share API → WhatsApp, messages) for someone without HA access.

Recipes:

5. **Re-extract older recipes** with the current import rules (unified names, separate `prep`, [0030](decisions/0030-kitchen-batch-2.md)), catching what migration 10's word list missed.
6. **A recipe in several collections** (tags cover part of it).
7. **Duplicate detection by title or ingredients**, beyond the same link ([0026](decisions/0026-background-import.md)): the same recipe from a reel and from a blog.

Home Assistant:

8. ★ **Sensors as real entities** via MQTT discovery: unique IDs, renamable, kept across HA restarts. Both add-ons: the plan sensors ([0031](decisions/0031-plan-sensors.md)) and the tracker's sensors ([0043](decisions/0043-tracker-ha-sensors.md)). Only for installations with an MQTT broker, so next to the REST states, not instead.
9. **Timers on every device**: stored by the add-on instead of `localStorage` ([0032](decisions/0032-timers-to-taste-blueprints.md)), so a timer started on the phone also shows and rings on the kitchen tablet.

Shopping list:

10. **Undo for checking off** an item (snackbar "Rückgängig"), against mistaps while shopping. Small; fits into any batch.

Import and engineering:

11. **Instagram login for instaloader**, the fallback after yt-dlp (see Known limitations).
12. **Lock transitive dependencies** with hashes (lock file), not only the direct ones ([0024](decisions/0024-pinned-dependencies.md)).

Ernährungstagebuch and the link (open from [nutrition-tracking.md](nutrition-tracking.md)):

13. **Planned kcal per day** in the Essensplaner's planner ("ca. 1.850 kcal geplant").
14. **The linked product on the shopping list**, under the ingredient.
15. **Backup file** (export/import) for the tracker, like the Essensplaner's.

From the review of 2026-12-20 (security batch done in 0.26.1 / 0.6.1, [0044](decisions/0044-security-boundaries.md)); suggested as batches:

16. **Data integrity:** "Gegessen?" twice on a double tap (unique index on `entries(person_id, plan_id)`); a stale offline edit overwrites a newer change or brings back a deleted entry (conflict check on `updated`); plan and recipe ids are reused after deleting the newest one (`AUTOINCREMENT`); merging ingredients loses exclusions, pantry and tracker links; switching sensors on can race; WAL mode and `BEGIN IMMEDIATE` for check-then-insert.
17. **HA fit:** remove `init: false` (child processes of yt-dlp and pip); send the sensors again after an HA restart and at midnight; watchdog with a health endpoint; add-on linter and build test in CI; `icon.png`/`logo.png`, `en.yaml`, `url:`; a test pinning the Essensplaner's slug.
18. **UX quick wins:** focus stays in the shopping-list field after adding; scroll to top and a loading state on tab changes; an error state with "Neu laden"; touch targets of 44 px; undo for the remaining removals; background re-renders must not wipe the tracker's search fields; labels and `inputmode` on remaining fields.
19. **Later:** split `main.py` and check the shared files are identical; HA base image, AppArmor and prebuilt images; a licence; per-person limits for Claude calls; Dependabot for the Docker base image; JavaScript unit tests; faster test setup (a migrated template database).

Considered and dropped: offering matching recipes when an item is added to the list by hand (too clever for its use), a full offline app (the app can't open without a connection to HA anyway), per-store aisle layouts (stores differ, [0030](decisions/0030-kitchen-batch-2.md)).

## Known limitations

Roughly by priority.

## Import reliability

- **instaloader ignores the Instagram login** (session ID / cookies); it is only the fallback after yt-dlp.
- **JavaScript-only or bot-protected pages** can't be fetched; only pasting the text helps.

## Recipes

- A recipe belongs to exactly one collection (tags add cross-cutting groups).
- Cooking timers are per device: one started on the phone doesn't show on the tablet.
- Times and nutrition are often estimates by the model (marked "geschätzt"); the nutrition of recipes from Instagram is rarely in the caption. Linked products ([0034](decisions/0034-products-and-ingredient-nutrition.md)) make the calculated values exact where they are used.
- Live barcode scanning needs `BarcodeDetector` and camera permission in the Companion app; not yet verified on the household's phones.
- The shopping list doesn't show the linked product yet; the planner has no day total yet (see [nutrition-tracking.md](nutrition-tracking.md)).

## Shopping list

- Ingredient names are merged only on exact (case-insensitive) match. New imports reuse existing names ([0015](decisions/0015-ingredient-names.md)), but recipes imported earlier or typed in by hand can still differ ("Zwiebel" / "Zwiebeln"). The "Zutaten" page merges them by hand ([0016](decisions/0016-merge-ingredients.md)); it suggests similar names and a small list of synonyms such as Möhre / Karotte ([0023](decisions/0023-ingredient-suggestions.md)).
- Preparation hints in the variant field of older recipes are moved only for known words (migration 10); others stay until fixed in the editor.
- Spoons are folded into grams only for ingredients with a known weight per spoon.
- Left-off ingredients are matched by name: renaming or merging an ingredient later doesn't carry the choice over.
- Offline: the app can't be opened without a connection to HA (ingress); an item added offline can appear twice if the response was lost; conflicting offline checks are last-write-wins.

## Home Assistant

- The plan sensors are plain states, not registered entities: no unique ID, gone after an HA restart until the add-on writes them again ([0031](decisions/0031-plan-sensors.md)).
- The thaw reminder goes by category (Tiefkühl, Fleisch & Fisch); it doesn't know what is actually frozen.

## Engineering

- Browser tests (`pytest -m ui`) cover the main flows but not every dialog. Live tests (`pytest -m live`) don't run in CI.
- Only direct dependencies are pinned ([0024](decisions/0024-pinned-dependencies.md)); transitive ones can still change on a rebuild.

## Ernährungstagebuch

All six phases are done ([nutrition-tracking.md](nutrition-tracking.md#phases)). Known gaps:

- A backup file (export/import) like the Essensplaner's; until then HA's add-on backup covers the database.
- Product search: Open Food Facts results show pictures loaded directly from Open Food Facts by the phone.
- Offline (0041): products, recipes, favourites and the profile can't be changed offline; the Bericht isn't recomputed offline (waiting values are listed); a day older than two weeks that was never opened online isn't on the phone.
- Own recipes: no picture yet, and items are products only (no "Prise Salz" with kcal as a quick item) (0039).
- With the Essensplaner (0042): its recipe entries don't appear in "Kürzlich eingetragen"; its backup file holds its own products as they were before the move, not the tracker's; a tracker reinstalled empty after the move isn't refilled; no per-recipe product override.
- The tracker's sensors (0043) are plain states like the plan sensors: no unique ID, can't be renamed in the UI, gone after an HA restart for up to ten minutes; the key of a person follows the `person.*` entity at the time they were switched on.

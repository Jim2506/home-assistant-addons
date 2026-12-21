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

Planning and cooking (suggested as one batch: 1–3, from choosing what to cook to shopping for it):

1. ★ **"Was kann ich damit kochen?"**: enter what is in the fridge ("Zucchini, Feta, Reis") and get recipes ranked by how many of those ingredients they use. Ingredient names are already unified ([0015](decisions/0015-ingredient-names.md), compared by `name_key`, [0063](decisions/0063-internals.md)), so it needs no LLM call.
2. ★ **Plan a whole week in one tap**: fill the empty days from the suggestions ([0028](decisions/0028-multi-day-planning.md)), varying the main ingredient (not pasta three times), then swap single days. Days with an entry without recipe ("Essen bei Oma", [0035](decisions/0035-plan-entries-without-recipe.md)) stay as they are.
3. ★ **Share the shopping list as text** ("Liste teilen" via the Web Share API → WhatsApp, messages) for someone without HA access.

Recipes:

4. **Re-extract older recipes** with the current import rules (unified names, separate `prep`, [0030](decisions/0030-kitchen-batch-2.md)), catching what migration 10's word list missed.
5. **A recipe in several collections** (tags cover part of it).
6. **Duplicate detection by title or ingredients**, beyond the same link ([0026](decisions/0026-background-import.md)): the same recipe from a reel and from a blog.

Home Assistant:

7. **Timers on every device**: since [0062](decisions/0062-timers-and-polish.md) the add-on knows the running timers (`api/timers`, an HA event when one ends), but only the device that started one shows it. Serving the list to every device would show a timer started on the phone on the kitchen tablet too.

Shopping list:

8. **"Rückgängig" after checking off** an item. Since [0062](decisions/0062-timers-and-polish.md) a checked item stays in place for 600 ms and a second tap takes it back; an undo toast would also catch a mistap noticed later.

Import and engineering:

9. **Instagram login for instaloader**, the fallback after yt-dlp (see Known limitations).
10. **Batch API for "fill in all recipes"**: half the price for the one call that runs over many recipes at once; results arrive within minutes to hours instead of one by one ([0051](decisions/0051-claude-call-log-and-simple-model.md)).
11. **Prebuilt multi-arch images on GHCR** (`image:` in `config.yaml`, [0056](decisions/0056-ha-base-image-and-apparmor.md)), so HA downloads the add-on instead of building it on the device.

Ernährungstagebuch and the link (open from [nutrition-tracking.md](nutrition-tracking.md)):

12. **Planned kcal per day** in the Essensplaner's planner ("ca. 1.850 kcal geplant").
13. **The linked product on the shopping list**, under the ingredient.
14. **Backup file** (export/import) for the tracker, like the Essensplaner's.

The review of 2026-12-20 is worked off completely (decisions [0044](decisions/0044-security-boundaries.md) to [0063](decisions/0063-internals.md)).

Considered and dropped: offering matching recipes when an item is added to the list by hand (too clever for its use), a full offline app (the app can't open without a connection to HA anyway), per-store aisle layouts (stores differ, [0030](decisions/0030-kitchen-batch-2.md)).

## Known limitations

Roughly by priority.

## Import reliability

- **instaloader ignores the Instagram login** (session ID / cookies); it is only the fallback after yt-dlp.
- **JavaScript-only or bot-protected pages** can't be fetched; only pasting the text helps.

## Recipes

- A recipe belongs to exactly one collection (tags add cross-cutting groups).
- Cooking timers show only on the device that started them; with the blueprint "Timer abgelaufen" the phone is notified when one ends, also with the app closed ([0062](decisions/0062-timers-and-polish.md)). They are lost when the add-on restarts.
- Times and nutrition are often estimates by the model (marked "geschätzt"); the nutrition of recipes from Instagram is rarely in the caption. Linked products ([0034](decisions/0034-products-and-ingredient-nutrition.md)) make the calculated values exact where they are used.
- Live barcode scanning needs `BarcodeDetector` and camera permission in the Companion app; not yet verified on the household's phones.
- The shopping list doesn't show the linked product yet; the planner has no day total yet (see [nutrition-tracking.md](nutrition-tracking.md)).

## Shopping list

- Ingredient names are merged only when they are the same apart from case, ß/ss and surrounding spaces (`name_key`, [0063](decisions/0063-internals.md)). New imports reuse existing names ([0015](decisions/0015-ingredient-names.md)), but recipes imported earlier or typed in by hand can still differ ("Zwiebel" / "Zwiebeln"). The "Zutaten" page merges them by hand ([0016](decisions/0016-merge-ingredients.md)); it suggests similar names and a small list of synonyms such as Möhre / Karotte ([0023](decisions/0023-ingredient-suggestions.md)).
- Preparation hints in the variant field of older recipes are moved only for known words (migration 10); others stay until fixed in the editor.
- Spoons are folded into grams only for ingredients with a known weight per spoon.
- Left-off ingredients are matched by name: renaming or merging an ingredient later doesn't carry the choice over.
- Offline: the app can't be opened without a connection to HA (ingress); an item added offline can appear twice if the response was lost; conflicting offline checks are last-write-wins.

## Home Assistant

- Without the Mosquitto add-on, the sensors of both add-ons are plain states, not registered entities: no unique ID, gone after an HA restart until the add-on writes them again, within a minute ([0031](decisions/0031-plan-sensors.md), [0046](decisions/0046-ha-fit.md), [0055](decisions/0055-sensors-as-mqtt-entities.md)).
- The thaw reminder goes by category (Tiefkühl, Fleisch & Fisch); it doesn't know what is actually frozen.

## Engineering

- Browser tests (`pytest -m ui`) cover the main flows but not every dialog. Live tests (`pytest -m live`) don't run in CI.
- The add-on linter and the image build run in CI, but nobody installs the built image there: HA builds it again on the device.
- Dependabot doesn't read `build.yaml` or the base image's dated tags: `tools/check_base_image.py` in the weekly audit reports newer releases instead, and moving the tag is done by hand ([0061](decisions/0061-repository-upkeep.md)).
- JavaScript has no unit test runner: pure functions are tested table-driven in a page of the running app, as part of `pytest -m ui` ([0063](decisions/0063-internals.md)).
- The iOS safe areas inside the ingress iframe are taken from HA's page ([0062](decisions/0062-timers-and-polish.md)); not checked on an iPhone yet.

## Ernährungstagebuch

All six phases are done ([nutrition-tracking.md](nutrition-tracking.md#phases)). Known gaps:

- A backup file (export/import) like the Essensplaner's; until then HA's add-on backup covers the database.
- Product search: Open Food Facts results show pictures loaded directly from Open Food Facts by the phone.
- Offline (0041): products, recipes, favourites and the profile can't be changed offline; the Bericht isn't recomputed offline (waiting values are listed); a day older than two weeks that was never opened online isn't on the phone.
- Own recipes: no picture yet, and items are products only (no "Prise Salz" with kcal as a quick item) (0039).
- With the Essensplaner (0042): its recipe entries don't appear in "Kürzlich eingetragen"; a tracker reinstalled empty after the move isn't refilled; no per-recipe product override.
- The tracker's sensors (0043) are, without the Mosquitto add-on, plain states like the plan sensors (see Home Assistant above); the key of a person follows the `person.*` entity at the time they were switched on.

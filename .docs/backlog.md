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

- **Year in review** across both add-ons (asked for 2026-12-21; analysed and parked 2026-12-23 in [feature 0001](../.features/0001-year-in-review/): window 15 Dec to 10 Jan, a closable card on the tracker's Übersicht). Decided (2026-12-22): **private** per person, and **only shown for a while at the end of the year** (e.g. from mid-December into early January; the exact window is still open), not all year round:
  - Essensplaner, from the plan (past days count as cooked, as "Zuletzt gekocht" does): the most cooked dishes, new recipes tried, favourite collections and tags, how much meat and fish (ingredients of "Fleisch & Fisch", in grams where the units allow), time spent cooking (`facts` working and cooking time per planned meal), meals planned vs. days without a plan.
  - Ernährungstagebuch, per person: average kcal and macros against the goals, most eaten products, weight change, how many meals came from the Essensplaner ("Gegessen?").
  - Private: each HA user sees only their own review. The Essensplaner's numbers belong to the household and show the same in everyone's review; the diary's are that person's alone and never reach anyone else.
  - In each add-on (decided 2026-12-22): the Essensplaner shows its review, the Ernährungstagebuch its own; each works without the other, and no review data goes over the link (0042).

The review of 2026-12-20 is worked off completely (decisions [0044](decisions/0044-security-boundaries.md) to [0063](decisions/0063-internals.md)).

Considered and dropped: an Instagram login for instaloader (yt-dlp with the login does the job; instaloader is only its fallback, decided 2026-12-21), offering matching recipes when an item is added to the list by hand (too clever for its use), a full offline app (the app can't open without a connection to HA anyway), per-store aisle layouts (stores differ, [0030](decisions/0030-kitchen-batch-2.md)).

## Known limitations

Roughly by priority.

## Import reliability

- **instaloader ignores the Instagram login** (session ID / cookies); it is only the fallback after yt-dlp.
- **JavaScript-only or bot-protected pages** can't be fetched; only pasting the text helps.

## Recipes

- Times and nutrition are often estimates by the model (marked "geschätzt"); the nutrition of recipes from Instagram is rarely in the caption. Linked products ([0034](decisions/0034-products-and-ingredient-nutrition.md)) make the calculated values exact where they are used.
- Live barcode scanning needs `BarcodeDetector` and camera permission; it works in the household's Companion app (checked 2026-12-21).

## Shopping list

- Ingredient names are merged only when they are the same apart from case, ß/ss and surrounding spaces (`name_key`, [0063](decisions/0063-internals.md)). New imports reuse existing names ([0015](decisions/0015-ingredient-names.md)), but recipes imported earlier or typed in by hand can still differ ("Zwiebel" / "Zwiebeln"). The "Zutaten" page merges them by hand ([0016](decisions/0016-merge-ingredients.md)); it suggests similar names and a small list of synonyms such as Möhre / Karotte ([0023](decisions/0023-ingredient-suggestions.md)).
- Recipes saved before today's import rules keep their old ingredient names and notes until they are tidied (editor or Zutaten page, [0068](decisions/0068-tidy-older-recipes-and-duplicates.md)); the bulk run saves without a review.
- Duplicates by ingredients are a guess (75 % shared, spices left out); "Kein Duplikat" is remembered for good (0068).
- Spoons are folded into grams only for ingredients with a known weight per spoon.
- Offline: the app can't be opened without a connection to HA (ingress); an item added offline can appear twice if the response was lost; conflicting offline checks are last-write-wins.

## Home Assistant

- Without the Mosquitto add-on, the sensors of both add-ons are plain states, not registered entities: no unique ID, gone after an HA restart until the add-on writes them again, within a minute ([0031](decisions/0031-plan-sensors.md), [0046](decisions/0046-ha-fit.md), [0055](decisions/0055-sensors-as-mqtt-entities.md)).
- The thaw reminder goes by category (Tiefkühl, Fleisch & Fisch); it doesn't know what is actually frozen.

## Engineering

- Browser tests (`pytest -m ui`) cover the main flows but not every dialog. Live tests (`pytest -m live`) don't run in CI.
- The published images ([0070](decisions/0070-batch-api-and-prebuilt-images.md)) are pushed a few minutes after a version bump reaches `main`; an update offered in that time fails until they are there. The GHCR packages must be public (set once by hand).
- Dependabot doesn't read `build.yaml` or the base image's dated tags: `tools/check_base_image.py` in the weekly audit reports newer releases instead, and moving the tag is done by hand ([0061](decisions/0061-repository-upkeep.md)).
- JavaScript has no unit test runner: pure functions are tested table-driven in a page of the running app, as part of `pytest -m ui` ([0063](decisions/0063-internals.md)).
- The iOS safe areas inside the ingress iframe are taken from HA's page ([0062](decisions/0062-timers-and-polish.md)); not checked on an iPhone (none at hand for testing).

## Ernährungstagebuch

All six phases are done ([nutrition-tracking.md](nutrition-tracking.md#phases)). Known gaps:

- The backup file is per person ([0065](decisions/0065-complete-backups.md)). A restore links "Gegessen?" again only while the Essensplaner can be asked ([0075](decisions/0075-limits-worked-off.md)).
- Product search: Open Food Facts results show pictures loaded directly from Open Food Facts by the phone.
- Offline (0041): products, recipes, favourites and the profile can't be changed offline; the Bericht isn't recomputed offline (waiting values are listed); a day older than two weeks that was never opened online isn't on the phone.
- With the Essensplaner (0042): a tracker reinstalled empty after the move isn't refilled; no per-recipe product override. "+" on one of its recipes in "Kürzlich eingetragen" asks it for today's values, so it needs it to answer (0075).
- An item without product in an own recipe has no weight (0075): in a recipe weighed by its items it adds kcal, not grams.
- The tracker's sensors (0043) are, without the Mosquitto add-on, plain states like the plan sensors (see Home Assistant above); the key of a person follows the `person.*` entity at the time they were switched on.

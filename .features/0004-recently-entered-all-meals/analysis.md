# Analysis: „Eintragen“ shows what was entered recently in any meal

## Need

One person (the tracker is per person) opens „<Mahlzeit> eintragen“ several times a day. With an empty search the dialog lists „Kürzlich eingetragen · <Mahlzeit>“ and „Zuletzt gesucht“ (`nutrition_tracker/app/static/js/views/add.js:162-172`). The first list holds only entries **of the dialog's slot**: `GET api/recent?slot=` filters `AND slot=?` (`nutrition_tracker/app/routes/favorites.py:72-75`). So:

- a product eaten at noon is missing when the same person adds to the evening, and has to be searched again;
- a slot with no entries yet (a new user, someone who rarely eats breakfast) shows only „Zuletzt gesucht“. That list holds only products **picked from a search** (`POST api/searched`, `favorites.py:40-49`, called by `pickSearched`/`pickOff`/`pickBls`, `add.js:129,241-270`), not those entered through „+“, the favourites or a recipe. It looks as if the recent entries were missing.

What covers it partly today: „Favoriten“ (works across slots, but needs the heart first), „Zuletzt gesucht“ (only search picks, only products, at most ten: `SEARCHED_KEPT`, `favorites.py:16`), and the search, which already ranks products the person entered most often first (decision 0038, „Search in the add dialog“).

Decisions: 0038 (`.docs/decisions/0038-tracker-foundation-and-diary.md:29`) made the recent list per slot on purpose („at breakfast the usual breakfast items“, `.docs/nutrition-tracking.md:49`). That reason still holds and is kept below; nothing ruled out *adding* other slots' items. 0039 added recipes to the list, 0075 the Essensplaner's recipes (from the last entry's copy, no call to the Essensplaner). 0041 keeps the list on the phone per slot (`store.js:507`). The backlog's „Considered and dropped“ (`.docs/backlog.md:29`) says nothing about it.

## Where it fits

Ernährungstagebuch only, the „Suche“ tab of the add dialog with an empty field (`add.js:162-172`). No new screen, button, tab or setting: a second section in the same list, built with the same `itemRow()` (`add.js:78-89`), the same `<h4>` headings and `.list`, the same „+“ (`enterAgain`, `add.js:302-312`). The Essensplaner has nothing similar, so nothing has to match there.

Sketch, „Abend eintragen“ with an empty search:

```
Kürzlich eingetragen · Abend
  [img] Skyr                     150 g          (+)
  [img] Kakao                    1 × Portion    (+)
Kürzlich eingetragen · andere Mahlzeiten
  [img] Haferflocken             3 × Esslöffel  (+)
  [img] Brot                     2 × Scheibe    (+)
Zuletzt gesucht
  [img] Apfel                    52 kcal / 100 g · allgemein
```

- The slot's own section comes first and stays as it is (up to 20, `RECENT_SHOWN`, `favorites.py:17`).
- „Kürzlich eingetragen · andere Mahlzeiten“: what the person entered in the other two slots and not already in the first section, latest first, with the amount of its latest entry, up to 10.
- „+“ on any row enters the same amount **now, in the dialog's slot** (that is what `enterAgain` already does with `ctx.slot`, `add.js:305-307`): the person is adding to the evening, so the item goes to the evening. Toast „<Name> eingetragen“ with „Rückgängig“ as today.
- A slot without own entries shows only the second section and „Zuletzt gesucht“; the empty note (`add.js:171`) only when all three are empty.
- **Pick mode** (recipe editor → „Zutat hinzufügen“, `ctx.pick`): today the recent list is hidden there (`add.js:165`). It gets one section „Kürzlich eingetragen“ with the **products** of both sections (no recipes: an ingredient is a product; no „+“: there is nothing to enter), tapping one picks it as in „Zuletzt gesucht“. A person building „Milch mit Proteinpulver“ has usually entered both just now.

## Architecture

**Route** `nutrition_tracker/app/routes/favorites.py:65-87` (`recent()`): the answer gains a third key `others`. Same shape as `entered` (products via `product_out`, own recipes via `visible_recipes`, Essensplaner recipes via `planner_recent`, each with `last_amount`/`last_unit`/`last_portion`). The query is the existing one with `slot<>?` instead of `slot=?`; keys already in `entered` are dropped (`recent_key`, `favorites.py:52-55`), then the first `OTHERS_SHOWN = 10` are kept (query with a limit of `RECENT_SHOWN + OTHERS_SHOWN` so the drop can't leave the section short). The mapping code (`found`, `favorites.py:76-81`) becomes a small helper used for both lists. The SQL sits in the route today, as before 0084's split; moving it into a service (`diary.py`) is optional and only worth it if the route grows long (0084: "routes stay short"). Still per person (`WHERE person_id=?`), deleted entries and quick entries (no product/recipe) left out as today, own recipes no longer visible left out (`visible_recipes`).

No change to `entered` or `searched`, so the existing tests (`tests/test_api.py:427`, `tests/test_recipes.py:250,259`, `tests/test_planner.py:308`) stay valid.

**Frontend** `nutrition_tracker/app/static/js/views/add.js:162-172`: render the second section from `others` (missing in an old copy → `[]`), the pick-mode section as above. `itemRow()` and `enterAgain` unchanged; `recent[key]` (`add.js:31,80`) holds rows of both sections, and a key can't be in both because the server drops doubles.

**Offline** (0041): the cache keys stay `recent?slot=morning|noon|evening` (`store.js:507`), so prefetch and `cached()` (`store.js:127-145`) need no change. A copy saved by the previous version has no `others` until the next fetch: the view must treat it as empty, not fail.

**Not touched:** shared files (`add.js` and `favorites.py` are tracker-only), the link to the Essensplaner (Essensplaner rows come from the entry's copy, 0075; „+“ on one still asks the Essensplaner as today, backlog line 73), HA sensors, Claude calls (none), ingress (the URL stays relative `recent?slot=…`).

### Data and upgrade

No schema change, no migration, nothing in `REFERENCES`, nothing in `backup.py` (the list is computed from `entries`). After the update the second section appears at the first fetch; an old phone copy shows the first section only until then. Query cost: the same grouped scan over the person's entries as today, once more per dialog open; one person has some thousand entries a year, fine on the add-on (`entries_person_day` index, `schema.py:29`).

## Options considered

1. **Slot's own first, then „andere Mahlzeiten“ (chosen).** Keeps 0038's reason (breakfast items at breakfast, unchanged order and amounts), adds what was missing, explains itself by the heading, and fills an empty slot. One extra key in an existing answer, no new endpoint or cache entry.
2. **One list over all slots, latest first** (drop `AND slot=?`). Simplest, one heading, but at breakfast last night's dinner tops the list and the per-slot ranking the user had is lost; the amount shown would be the dinner amount. Rejected.
3. **Merge on the phone** from the three cached slot lists (`recent?slot=morning|noon|evening` are all prefetched). No server change, but three requests per dialog open, no timestamp in the answer to order by, and each slot capped at 20 before merging. Rejected.
4. **A toggle chip „Alle Mahlzeiten“** above the list. An extra control for something that can simply be shown. Rejected (prefer extending over adding UI).

Left out on purpose: showing in which slot an item of the second section was last entered (the heading says enough), a setting for the number of rows, „+“ entering into the item's original slot, adding „+“ entries to „Zuletzt gesucht“, changing „Zuletzt gesucht“ itself.

## Acceptance criteria

- **AC-1** `GET api/recent?slot=evening` answers `{entered, others, searched}`. `others` lists the products, own recipes (`recipe: true`) and Essensplaner recipes (`planner: true`) the person entered (not deleted) in `morning` or `noon`, latest entry first, each with `last_amount`/`last_unit`/`last_portion` of its latest entry outside the evening; nothing that is already in `entered`; at most 10 items. `entered` and `searched` are unchanged from today.
- **AC-2** `others` is private and visible-only: entries of another person never appear, nor own recipes no longer visible to the person (as `test_recent_leaves_out_recipes_no_longer_visible`), nor quick entries.
- **AC-3** In the add dialog with an empty search, below „Kürzlich eingetragen · <Mahlzeit>“ the heading „Kürzlich eingetragen · andere Mahlzeiten“ lists the `others` items with their amount and a „+“ („Noch einmal eintragen“), above „Zuletzt gesucht“. For a slot without own entries only „Kürzlich eingetragen · andere Mahlzeiten“ (and „Zuletzt gesucht“) shows; „Suche ein Lebensmittel oder scanne einen Strichcode.“ only when all lists are empty.
- **AC-4** „+“ on an item from „andere Mahlzeiten“ (e.g. Haferflocken 3 × Esslöffel from Frühstück, dialog „Abend eintragen“) enters it at once with the same amount and unit **in the dialog's slot** (Abend; today: at the current time), shows the toast „Haferflocken eingetragen“, and „Rückgängig“ removes the entry again.
- **AC-5** In pick mode („Zutat hinzufügen“ from the recipe editor) the empty search shows „Kürzlich eingetragen“ with only the products of both lists (no recipes), without „+“; tapping one returns it to the recipe editor as an ingredient.
- **AC-6** A phone copy of `recent?slot=…` without `others` (saved by the previous version) renders the dialog without error, showing the slot's section and „Zuletzt gesucht“; offline with a current copy the „andere Mahlzeiten“ section and its „+“ work from the copy.

## Release

- Ernährungstagebuch: 0.15.8 → **0.16.0** (minor), or **0.17.0** if feature 0003 (on `feature/0003-swipe-to-delete-entry`, already at 0.16.0) is merged first; whichever lands second takes the next minor. Feature 0005 is still `proposed` and may compete the same way. Shared files changed: **no**. Essensplaner: unchanged.
- `CHANGELOG.md` entry (English, German labels).
- Docs: new decision record (amends 0038's „Kürzlich eingetragen for the slot“), `.docs/architecture.md:267` (`others` in `GET api/recent`), `.docs/nutrition-tracking.md:49`, `nutrition_tracker/DOCS.md:48` („… zuletzt in dieser Mahlzeit gegessen hast …; darunter, was du zuletzt in den anderen Mahlzeiten eingetragen hast …“), `.tests/ernaehrungstagebuch/04-adding-food.md` NT-ADD-009 (its expectation „Skyr not listed (other meal)“ changes) and `09-offline.md` NT-OFF-008. No translations (no options). The screenshot `screenshots/tracker-add.png` may change (`tests/test_screenshots.py:139`); rerun `pytest -m screenshots`. No backlog item to move.

## Risks

- **Privacy:** the new query must keep `person_id=?`; AC-2 tests it with the `ben` fixture.
- **Phone:** up to 20 + 10 + 10 rows with thumbnails in the dialog; the slot's section is first, so the common case is not slower to reach. Thumbnails come from `thumbs/` as today.
- **Old copies offline:** handled by AC-6.
- **„+“ into a different slot** could surprise if someone expects the original slot; mitigated by the dialog's own title („Abend eintragen“) and the toast with „Rückgängig“.
- No data change, no cost (no Claude call), no security surface beyond the existing route.

## Open questions

1. **Layout:** two sections (the slot's first, then „andere Mahlzeiten“) or one mixed list? Proposed default: two sections.
2. **How many rows** in „andere Mahlzeiten“? Proposed default: 10 (the slot's own section stays at 20).
3. **Pick mode:** show recently entered products when picking an ingredient? Proposed default: yes, products only, without „+“ (AC-5); drop AC-5 if not wanted.
4. **„+“ on an item from another slot:** into the dialog's slot, now? Proposed default: yes, the dialog's slot (as „+“ works today), not the slot it was last eaten in.

## Recommendation

**go**: a small, self-contained change to one route and one view of the Ernährungstagebuch, no schema, no shared files, no new UI element beyond a second heading in an existing list. It answers the feedback directly (items from other meals and an empty slot) while keeping the per-slot ranking decision 0038 chose on purpose, and it works offline through the existing cache keys.

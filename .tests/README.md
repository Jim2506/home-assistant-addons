# Test cases

Manual and exploratory test cases for both add-ons. Written for Essensplaner 0.42.3 and Ernährungstagebuch 0.15.3 (2026-12-22). They complement the automated suites (`pytest`, `pytest -m ui`) in each add-on's `tests/` folder. Each case names the automated tests that already cover it, so the cases marked `none (manual only)` show where coverage is missing.

## Layout

| Folder | Covers | Files | Cases | P1 | Not automated |
|---|---|---|---|---|---|
| [essensplaner/](essensplaner/) | Essensplaner (`meal_planner/`) | 10 | 239 | 67 | 32 |
| [ernaehrungstagebuch/](ernaehrungstagebuch/) | Ernährungstagebuch (`nutrition_tracker/`) | 11 | 259 | 77 | 78 |
| [cross-cutting/](cross-cutting/) | Both add-ons and the platform: installation, upgrade, security, the link between the add-ons, backup, KI-Nutzung, shared UI | 7 | 137 | 52 | 18 |
| **Total** | | **28** | **635** | **196** | **128** |

Many more cases are only partly automated (`partial:`), for example because an API test exists but the UI flow does not, or because a check is static.

### Essensplaner

| File | IDs | Cases |
|---|---|---|
| [01-import.md](essensplaner/01-import.md) | MP-IMP | 35 |
| [02-recipes.md](essensplaner/02-recipes.md) | MP-REC | 28 |
| [03-collections.md](essensplaner/03-collections.md) | MP-COL | 18 |
| [04-cook-and-timers.md](essensplaner/04-cook-and-timers.md) | MP-COOK | 21 |
| [05-ingredients-and-cleanup.md](essensplaner/05-ingredients-and-cleanup.md) | MP-ING | 23 |
| [06-planner.md](essensplaner/06-planner.md) | MP-PLAN | 30 |
| [07-shopping-list.md](essensplaner/07-shopping-list.md) | MP-SHOP | 30 |
| [08-todo-sync.md](essensplaner/08-todo-sync.md) | MP-TODO | 16 |
| [09-products-and-nutrition.md](essensplaner/09-products-and-nutrition.md) | MP-PROD | 22 |
| [10-ha-sensors-and-blueprints.md](essensplaner/10-ha-sensors-and-blueprints.md) | MP-HA | 16 |

### Ernährungstagebuch

| File | IDs | Cases |
|---|---|---|
| [01-persons-and-privacy.md](ernaehrungstagebuch/01-persons-and-privacy.md) | NT-PER | 16 |
| [02-profile-and-goals.md](ernaehrungstagebuch/02-profile-and-goals.md) | NT-GOAL | 18 |
| [03-diary.md](ernaehrungstagebuch/03-diary.md) | NT-DIA | 26 |
| [04-adding-food.md](ernaehrungstagebuch/04-adding-food.md) | NT-ADD | 30 |
| [05-products-and-bls.md](ernaehrungstagebuch/05-products-and-bls.md) | NT-PROD | 22 |
| [06-recipes.md](ernaehrungstagebuch/06-recipes.md) | NT-REC | 23 |
| [07-overview.md](ernaehrungstagebuch/07-overview.md) | NT-OVW | 25 |
| [08-body-and-report.md](ernaehrungstagebuch/08-body-and-report.md) | NT-BODY, NT-REP | 29 |
| [09-offline.md](ernaehrungstagebuch/09-offline.md) | NT-OFF | 29 |
| [10-planner.md](ernaehrungstagebuch/10-planner.md) | NT-PLAN | 13 |
| [11-ha-sensors-and-blueprints.md](ernaehrungstagebuch/11-ha-sensors-and-blueprints.md) | NT-HA | 28 |

`10-planner.md` covers the Essensplaner link as seen in the tracker's screens. [cross-cutting/04-add-on-link.md](cross-cutting/04-add-on-link.md) covers the link between the add-ons themselves: discovery, a stopped or updating partner, and answers it cannot use. Run both when the link changes.

### Cross-cutting

| File | IDs | Cases |
|---|---|---|
| [01-installation-and-config.md](cross-cutting/01-installation-and-config.md) | X-INST | 24 |
| [02-upgrade-and-migrations.md](cross-cutting/02-upgrade-and-migrations.md) | X-MIG | 16 |
| [03-security.md](cross-cutting/03-security.md) | X-SEC | 20 |
| [04-add-on-link.md](cross-cutting/04-add-on-link.md) | X-LINK | 20 |
| [05-backup-and-restore.md](cross-cutting/05-backup-and-restore.md) | X-BAK | 18 |
| [06-ai-usage.md](cross-cutting/06-ai-usage.md) | X-AI | 17 |
| [07-shared-ui-and-accessibility.md](cross-cutting/07-shared-ui-and-accessibility.md) | X-UI | 22 |

## Case format

```
### MP-SHOP-001 — <title>
**Priority:** P1 | P2 | P3   **Type:** Functional | Negative | Edge case | UX | Security | Integration | Regression
**Applies to:** (cross-cutting only) Essensplaner | Ernährungstagebuch | both
**Preconditions:** ...
**Steps:** numbered
**Expected:** concrete, checkable results
**Automated:** existing tests (file::test) | partial: … | none (manual only)
**Note:** (optional) where DOCS.md and the code disagree; the case follows the code
```

- **IDs** are `<app>-<area>-<nnn>`: `MP` Essensplaner, `NT` Ernährungstagebuch, `X` both. IDs are never reused: retire a case by marking it obsolete, and add new cases at the end of their file.
- **Priority:** P1 is a core flow, data loss, privacy or security; P2 is an important feature; P3 is polish or a rare edge case.
- **Language:** the cases are in English (repository convention). UI labels and messages are quoted in German exactly as the app shows them, so they can be searched for in the app and in the code.
- Each file starts with its scope and shared test data (recipes, products, persons), which its cases refer to.

## Environments

| Environment | Needed for |
|---|---|
| Local: `uvicorn app.main:app` in each add-on folder (ports 8099 and 8100), browser at a 390 px phone viewport | Most functional and UX cases. Without ingress headers the tracker's person is „Ich“; for persons and privacy cases send the headers of two persons (Anna, Ben) as in `tests/conftest.py`. |
| Home Assistant with both add-ons installed (ingress, Supervisor) | Installation, upgrade, security (ingress-only, 403), add-on link, HA sensors, to-do sync, backup through HA, Companion app sharing. Each case says so in its preconditions. |
| Mosquitto add-on | MQTT sensors (MP-HA, NT-HA); without it the add-ons fall back to REST states. |
| Real `anthropic_api_key` (costs money), Instagram login | Live import and photo reading cases. Otherwise test the error paths without a key. |
| Phone with the HA Companion app; browser dev tools (offline, throttling) | Sharing links, check-off while shopping, offline cases (MP-SHOP, NT-OFF). |

## Suggested runs

- **Smoke (before a release):** all P1 cases of the changed add-on and the P1 cases of [cross-cutting/](cross-cutting/).
- **Regression (after larger changes):** P1 and P2 of the touched areas. Always include [cross-cutting/07-shared-ui-and-accessibility.md](cross-cutting/07-shared-ui-and-accessibility.md) after a change to a file in `shared/`, because it then ships in both add-ons.
- **Full:** everything, once per minor release.
- Cases marked `none (manual only)` are candidates for new automated tests.

## Findings from writing the cases

These are now tracked one file per bug, checked against the code, in [.bugs/](../.bugs/README.md); the numbers below are not the bug ids. The list stays as the record of what writing the cases found. All of them were fixed in Essensplaner 0.42.5 / Ernährungstagebuch 0.15.5, apart from #19 (umlauts in the recipe search), the „10 Suchen pro Minute“ text and the 5-second undo after ticking, which [.bugs/](../.bugs/README.md) lists as „not a bug?“.

While reading the code for these cases, the authors noted the following. Items marked *verified* were checked by hand in the code; the others are still unconfirmed. Each points to the case that shows it.

### Likely bugs

| # | Add-on | Finding | Where | Case |
|---|---|---|---|---|
| 1 | both | **Fixed in Essensplaner 0.42.4 / Ernährungstagebuch 0.15.4.** *Verified.* Every HTTP 502 counts as "offline" (`OFFLINE_STATUS = [401, 502, 503, 504]`). Routes that answer 502 with a German message (Open Food Facts, Claude, the other add-on not reachable) show „Keine Verbindung zu Home Assistant“ instead, and the tracker's offline queue stalls. | `shared/app/static/js/api.js:7`; e.g. `meal_planner/app/routes/products.py`, `routes/imports.py:53`, `nutrition_tracker/app/routes/products.py`, `app/planner.py:43` | X-AI-012, X-LINK-014, X-LINK-019, NT-OFF-013, NT-OFF-028 |
| 2 | Ernährungstagebuch | Moving a body value to another day with an out-of-range value deletes the original (DELETE, then a refused PUT). The „Nicht gespeichert“ toast replaces the undo toast. | `static/js/views/report.js` `saveMeasure` | NT-BODY-012 |
| 3 | Ernährungstagebuch | Undo of a move onto a day outside the loaded period deletes that day's value instead of restoring it (`valueOn` only knows the loaded period). | `static/js/views/report.js` | NT-BODY-011 |
| 4 | Ernährungstagebuch | Offline: an entry whose product was deleted on another device is refused with 404 and dropped. | `static/js/store.js` | NT-OFF-020 |
| 5 | Ernährungstagebuch | A parked barcode is marked „Nicht gefunden“ on any error, including 429 (rate limit). | `static/js/store.js` `resolveParked` | NT-OFF |
| 6 | Ernährungstagebuch | Übersicht ignores whether `loadWeek()` found the day. Offline, a day that isn't on the phone shows 0 kcal with no notice. | `static/js/views/overview.js:14` | NT-OVW |
| 7 | Essensplaner | *Verified.* The daily Claude limit is counted before `check_import()`, so an empty request or a duplicate the user cancels („Abbrechen“) still uses up a request; the same goes for facts on an unknown recipe. Without an API key, attempts are counted too. | `meal_planner/app/routes/imports.py:46,72-74` | MP-IMP-032, X-INST-008 |
| 8 | Essensplaner | Editing the quantity of a hand-added item that is still waiting for its category drops `category_pending`, so it stays in „Sonstiges“. | `meal_planner/app/shopping.py:285` | MP-SHOP-016 |
| 9 | Essensplaner | Switching `plan_sensors` off never removes the retained MQTT entities; they keep their last state. | `meal_planner/app/main.py:45` | MP-HA-009 |
| 10 | Essensplaner | After undoing the removal of a meal-prep cook day, the leftover days are not linked to it again, and „Woche auf die Einkaufsliste“ buys for them too. | `static/js/views/planner.js:326-327` | MP-PLAN-012 |
| 11 | Essensplaner | Sensors are only woken by changes under `api/plan` and `api/recipes`. Ingredient merges, category edits and restores show up after up to 10 minutes. | `meal_planner/app/main.py:118` | MP-HA |
| 12 | Essensplaner | When the bulk tidy run is refused with 429 (limit reached), the user sees nothing (`refreshTidy()` swallows the error). | `static/js/views/ingredients.js:79` | MP-ING-022 |
| 13 | Essensplaner | Pasted text (`ImportIn.caption`) has no length limit and goes to Claude uncut; page text is cut at 20 000 characters. | `meal_planner/app/models.py:42` | MP-IMP |
| 14 | Ernährungstagebuch | „Eintragen“ is possible for a product without kcal; the server refuses it, so the entry vanishes with „Nicht gespeichert: …“. | `static/js/views/entry-form.js` `saveEntry`, `app/diary.py:343` | NT-ADD |
| 15 | Ernährungstagebuch | A recipe made only of items without a product shows „pro Portion ( g)“ and „zusammen 0 g“. | `static/js/views/recipes.js:76-77` | NT-REC |
| 16 | Ernährungstagebuch | A kcal goal of 0 is refused with „Ungültige Eingabe: Ziele kcal“ and the form gives no hint; a macro goal of 0 is accepted and means "no goal". | `app/models.py` `GoalsIn.kcal` | NT-GOAL |
| 17 | Ernährungstagebuch | In „Verschieben“, clearing the date makes the button silently do nothing. „Von einem anderen Tag kopieren“ accepts today as the source and duplicates the day. | `static/js/views/diary.js` `bulkRun` | NT-DIA |
| 18 | Ernährungstagebuch | `GET api/products/off`, `GET api/products/bls`, `PUT`/`DELETE api/products/{pid}` don't use the `Person` check; only the ingress guard protects them. | `app/routes/products.py` | NT-PER |
| 19 | Ernährungstagebuch | Recipe search folds case but not umlauts: „kase“ doesn't find „Käsespätzle“. | `app/routes/recipes.py` `list_recipes` | NT-REC |
| 20 | Essensplaner | A shared import that finishes after the Companion app was closed is never announced (job ids are kept in `sessionStorage`). | `static/js/imports.js` | MP-IMP-019 |

Minor text and UI issues:
- „Die Zutaten von 5 Rezepte aufräumen?“ should be „Rezepten“ (`meal_planner/app/static/js/views/ingredients.js:93`).
- „Was brauchst du?“ shows „1 Portionen“ (`meal_planner/app/static/js/views/check.js:24`).
- The EAN hint says „8 oder 13 Stellen“, but 12- and 14-digit codes are accepted (`shared/app/static/js/product-form.js:180`).
- When the automatic searches run out, the message says „10 Suchen pro Minute“, but automatic searches are capped at 6 (`off.py:60`).
- A link pasted without `https://` is refused with „Ungültige Eingabe: Link“ (MP-IMP-011).
- `ListRecipeIn.servings` has no upper bound; the other servings fields stop at 100 (`meal_planner/app/models.py:196`).
- The undo toast after ticking an item on the shopping list lasts 5 s, and a second tick replaces the first one's undo.

### Where DOCS.md and the code disagree

| Add-on | DOCS.md / decision says | The code does | Case |
|---|---|---|---|
| Essensplaner | `claude_daily_limit` counts import, times and nutrition, and reading packages and barcodes | It also counts tidying and the categories requested when the editor saves | MP-ING-022 |
| Essensplaner | „Einkaufen ohne Empfang“: only reopening the app, removing recipes and emptying the list need a connection | Changing list servings, „Zutaten auswählen“ and editing an item also need the server | MP-SHOP-024 |
| Essensplaner | „Mit dem Ernährungstagebuch“: restoring a backup while the tracker is stopped restores no products („sonst wird nichts eingespielt“) | The products go into the Essensplaner's own table (`routes/backup.py:29`) | X-BAK-012 |
| Ernährungstagebuch | „Bericht“ shows offline values „sobald sie übertragen sind“ | They show at once, marked as waiting | NT-OFF |
| Ernährungstagebuch | Decision 0043: `state_class: measurement`, sensors back within 10 minutes after an HA restart | `total` with `last_reset` for daily sums, checked every 60 s (DOCS.md matches the code; the decision is outdated) | NT-HA |
| Ernährungstagebuch | Nothing about when the „KI-Nutzung“ row appears | The Profil row only shows with an API key (`static/js/views/profile.js:21`) | X-INST-009 |
| Ernährungstagebuch | A backup can move to „einen anderen HA-Benutzer“ | On the same installation, restoring Anna's backup as Ben adds no entries (ids already exist; asserted by the tests, so intended) | X-BAK-010 |

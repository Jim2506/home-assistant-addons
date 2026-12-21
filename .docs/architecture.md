# Architecture

## Overview

```
HA sidebar tab (ingress iframe)
  └─ index.html (vanilla JS) ──relative fetch──▶ FastAPI (uvicorn :8099)
                                                  ├─ SQLite  /data/meal_planner.db
                                                  ├─ images  /data/thumbs/<recipe_id>.jpg
                                                  └─ importer.py
                                                       ├─ yt-dlp / instaloader / HTML og-tags ─▶ Instagram
                                                       ├─ recipe-scrapers / page text ─▶ recipe web pages
                                                       └─ Anthropic Messages API (tool use) ─▶ structured recipe
```

One container, one process. The add-on is reachable only through HA ingress (no `ports:` in `config.yaml`), so HA handles authentication.

Backend layers ([0049](decisions/0049-module-split-and-shared-files.md); the tracker is built the same way): `main.py` puts the app together (lifespan: thumbnail folder, `init_db()`, background tasks; middlewares; routers; static files). `routes/` has one `APIRouter` per area and calls the services (`recipes.py`, `plan.py`, `shopping.py`, `nutrition.py`, `jobs.py`, `product_store.py`, `tracker_bridge.py`), which use `db.py` (connections, migration runner), `schema.py` (tables, migrations), `models.py` (request bodies, `FIELD_LABELS`), `config.py` (options, paths) and `state.py` (singletons, read as `state.X` at call time). Nothing touches the database or the file system at import time. `db.tx()` inside another `tx()` (also `q()` there) joins the outer connection in a savepoint; the file runs in WAL mode; connections switch foreign keys on for tables that declare them. References between existing tables are listed in `schema.REFERENCES` and kept by the delete handlers; `db.orphans()` finds rows pointing nowhere and `init_db()` logs them. Migration backups: the newest two are kept ([0063](decisions/0063-internals.md)). Ingredient and item names are compared through `names.name_key()` (strip, casefold), in Python, not with SQLite's ASCII-only `lower()`/`NOCASE`. `claude.py`, `claude_calls.py`, `db.py`, `ha_states.py`, `link.py`, `off.py`, `routes/usage.py` and the frontend's `api.js`, `photos.js`, `theme.js`, `ui.js` are the same file in both add-ons; `tests/test_shared.py` checks that. Input from outside (Open Food Facts, Claude's answers, the other add-on) is checked where it enters: `off.off_draft`, `off.photo_draft`, `tracker_bridge.checked_product`, the tracker's `llm.food_draft` and `planner.planner_out` cut texts, drop out-of-range numbers and broken items, and refuse the unusable with a German message; pictures go to Claude with the type of their first bytes (`claude.image_block`), the SDK's errors become German (`claude.german_error`) ([0057](decisions/0057-data-at-the-boundaries.md)). `off.lookup_off`/`search_off` keep answers for 15 minutes and stay within Open Food Facts' 100 reads and 10 searches a minute (`off.Busy`, 429) ([0060](decisions/0060-outside-services-and-dependencies.md)).

## Home Assistant integration

| Aspect | Where | Notes |
|---|---|---|
| Sidebar tab | `config.yaml` `ingress`, `panel_title`, `panel_icon` | Frontend must use relative URLs (ingress path prefix). |
| Options | `config.yaml` `options`/`schema`, read from `/data/options.json` in `config.py` | API key and models are exported as `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL`/`ANTHROPIC_MODEL_SIMPLE` (`model_simple`, the simple calls, default Haiku; [0051](decisions/0051-claude-call-log-and-simple-model.md)), read by `claude.py` at call time (empty `model` or a past default: `claude.DEFAULT_MODEL`; a model the API doesn't know is replaced by the default until restart and shown on KI-Nutzung, [0060](decisions/0060-outside-services-and-dependencies.md)); `claude_daily_limit` sets `claude.DAILY_LIMIT`; `log_level` sets the root logger, uvicorn's access log only at `debug` (`config.setup_logging`, [0054](decisions/0054-log-level-addon-config-statistics.md)). |
| Claude limits | `app/claude.py` (shared), `claude_usage` table | One client, at most 4 calls at once; per person 10 actions a minute and `claude_daily_limit` a day (default 50, 0 = none), else 429. Person: ingress header `X-Remote-User-Id` ("local" without), "share" for shared links; in the tracker the `Person` ([0050](decisions/0050-claude-limits.md)). |
| Claude calls | `app/claude.py`, `app/claude_calls.py`, `routes/usage.py` (all shared), `claude_calls` table | The tool's name gives the purpose (`claude.PURPOSES`); `SIMPLE` purposes go to `model_simple`. Sonnet 5.5 and Haiku 5.5 get no thinking before the answer, effort per purpose and `max_tokens` ≤ 8,000 ([0052](decisions/0052-effort-no-thinking.md)). Every answered call is logged with its tokens ([0051](decisions/0051-claude-call-log-and-simple-model.md)). |
| Image | `Dockerfile`, `build.yaml`, `apparmor.txt` | HA's `{arch}-base-python:3.14-alpine3.24-2026.11.1`, a dated release watched by the weekly audit ([0061](decisions/0061-repository-upkeep.md)) (s6-overlay as init, so `init: false`), `io.hass.*` labels, an AppArmor profile per add-on; built on the device ([0056](decisions/0056-ha-base-image-and-apparmor.md)). uvicorn runs through `with-contenv`, which gives it the container's environment (`SUPERVISOR_TOKEN`, `TZ`, `ADDON_VERSION`; [0058](decisions/0058-back-gesture-and-accessibility.md)). Same in the tracker. |
| Persistence | `/data` | Included in HA backups; `backup: cold` stops the add-on while HA copies it, so the SQLite file is saved whole ([0046](decisions/0046-ha-fit.md)). Falls back to `.` when `/data` is missing (local dev). |
| Watchdog | Dockerfile `HEALTHCHECK`, `GET /api/health` | Docker checks `api/health` (`SELECT 1`, `{"ok": true}`) every 30 s; with the watchdog switched on, the Supervisor restarts an unhealthy add-on. The one path admitted from any address inside HA (0046; `HEALTHCHECK` instead of `config.yaml`'s `watchdog` since [0059](decisions/0059-docker-healthcheck-instead-of-watchdog.md)). The Essensplaner uses HA's default `ingress_port` 8099 (not set in `config.yaml`). Same in the tracker. |
| Instagram login | `instagram_sessionid` option, `map: [addon_config:ro, share:ro]` | Optional session ID, written to `/data/instagram_session.txt` per import; alternatively an `instagram_cookies` path (older setups under `/share`), or without it `/config/instagram_cookies.txt` in the add-on's config folder ([0013](decisions/0013-instagram-login.md), [0054](decisions/0054-log-level-addon-config-statistics.md)). |
| Share import | `homeassistant_api: true`, `app/share.py` | Subscribes to `mobile_app.share` via `ws://supervisor/core/websocket` (only when `SUPERVISOR_TOKEN` is set), imports shared links (a link saved already is not imported again), reports via `persistent_notification` on the current connection, or after the next login ([0018](decisions/0018-share-import.md), [0053](decisions/0053-no-waiting-behind-the-partner.md)). |
| yt-dlp updates | `update_ytdlp` option, `app/updater.py` | Inside HA: `pip install --upgrade yt-dlp` 30 s after start and daily, logged to the add-on log ([0021](decisions/0021-ytdlp-self-update.md)). |
| To-do sync | `todo_entity` option, `app/todo_sync.py` | Inside HA: two-way sync of the shopping list with an HA to-do list via `todo.*` services over REST, every 15 s and after each change ([0022](decisions/0022-todo-sync.md)). |
| Plan sensors | `plan_sensors` option, `app/ha_sensors.py` | Inside HA: `sensor.essensplaner_heute` / `_morgen` with today's and tomorrow's meals, as MQTT entities of the device "Essensplaner" when the Mosquitto add-on is there (`services: mqtt:want`, shared `app/ha_states.py`, [0055](decisions/0055-sensors-as-mqtt-entities.md)), else via `POST /api/states/…`, after each plan/recipe change, at midnight, every 10 min, and within a minute after an HA restart (a check every `CHECK_S` asks HA whether the state is still there; [0046](decisions/0046-ha-fit.md)); attributes `meals`, `frozen`, `meat_fish`, `thaw` ([0031](decisions/0031-plan-sensors.md)). Blueprints using them: `blueprints/automation/essensplaner/` ([0032](decisions/0032-timers-to-taste-blueprints.md)). |
| Timer event | `app/timers.py`, `routes/timers.py` | The cooking mode reports each timer it starts, changes or stops (`api/timers/{key}`); `state.cook_timers` keeps one thread timer per key (at most 20). Inside HA (`SUPERVISOR_TOKEN`) it fires the event `essensplaner_timer_finished` (`label`, `recipe`, `user_id`, `user_name` from the ingress headers) via `POST /core/api/events/…` when one ends. Blueprint `timer.yaml` turns it into a phone notification ([0062](decisions/0062-timers-and-polish.md)). Every page takes the running timers (`GET api/timers`) and shows them too; `instance` changes on a restart, when the pages send their timers again ([0067](decisions/0067-timers-everywhere-and-undo-a-tick.md)). |
| Ernährungstagebuch | `hassio_api: true`, `app/link.py` | Finds the tracker through `/addons/self/info` and `/addons/<prefix>nutrition_tracker/info` and calls it at its `ip_address`; `api/link/...` only from its IP ([0042](decisions/0042-tracker-essensplaner-link.md)). One caller asks the Supervisor at a time, outside the lock; the others get the last answer meanwhile ([0053](decisions/0053-no-waiting-behind-the-partner.md)). |
| Ingress only | middleware `only_ingress`, `link.Partner.admits` | Inside HA (with `SUPERVISOR_TOKEN`) every request must come from the Supervisor (`172.30.32.2`); the tracker may also call `api/link/...` and `thumbs/...`; else 403 ([0044](decisions/0044-security-boundaries.md)). Same in the tracker. |
| Option labels | `translations/de.yaml`, `translations/en.yaml` | German and English, same keys (0046). |
| Store | `icon.png`, `logo.png`, `url` | Icon and logo from the panel's MDI glyph (0046). |

## Data model (SQLite)

| Table | Columns | Notes |
|---|---|---|
| `recipes` | `id, title, servings, collection, source_url, thumbnail, ingredients, steps, rating, servings_guessed, tags, notes, facts` | `ingredients`/`steps` are JSON text. `servings_guessed=1`: the import found no servings and assumed 2; cleared by saving in the editor. `collection` is the canonical collection name. `thumbnail` is a relative path `thumbs/<id>.jpg` or NULL. Unknown servings default to 2. `rating` 1–5 or NULL ([0017](decisions/0017-recipe-rating.md)). `tags`: JSON list of names or NULL (= none). `notes`: own remarks or NULL ([0030](decisions/0030-kitchen-batch-2.md)). `facts`: JSON `{prep_minutes, cook_minutes, times_estimated, nutrition: {kcal, protein, carbs, fat}, nutrition_estimated}` (per serving) or NULL = not determined ([0033](decisions/0033-times-nutrition-cooking-fixes.md)). |
| `collections` | `id, name` | Registry of collection names, `UNIQUE COLLATE NOCASE`; "Unsortiert" always exists ([0011](decisions/0011-collections.md)). |
| `plan` | `id, day, recipe_id, servings, leftover_of, meal, title, thaw` | `day` is ISO `YYYY-MM-DD`. Deleted with its recipe. `title`: own text of an entry without recipe (`recipe_id` and `servings` NULL, never shopped for, [0035](decisions/0035-plan-entries-without-recipe.md)). `thaw`: JSON list of ingredient names in the freezer for this entry, left off its list recipe ([0036](decisions/0036-freezer-marks-per-plan-entry.md)). `leftover_of`: id of the cook day whose leftovers this entry eats (meal prep, [0028](decisions/0028-multi-day-planning.md)); such entries aren't shopped for. `meal`: "Frühstück", "Mittag", "Abend" or NULL ([0030](decisions/0030-kitchen-batch-2.md)). |
| `shopping_recipes` | `id, plan_id, recipe_id, servings, excluded` | Recipes on the shopping list. `plan_id` UNIQUE, NULL when added from the collections. Deleted with its plan entry or recipe. `excluded`: JSON list of casefolded ingredient names left off for this entry ([0027](decisions/0027-check-dialog-pantry.md)). |
| `shopping` | `id, name, amount, unit, category, note, to_taste, checked, manual, cleared` | `manual=1`: added by hand, never touched by rebuilds. `manual=0`: derived from `shopping_recipes`. `cleared=1`: derived item hidden via "clear checked". `note`: the recipes' ingredient notes, distinct, comma-separated (shows variants like "light"). `to_taste=1`: besides the amount, a recipe wants it "n.B." in the same unit ("1 Bund + n.B.", [0032](decisions/0032-timers-to-taste-blueprints.md)). |
| `pantry` | `key, name` | Pantry staples ("habe ich immer da"), `key` = casefolded name; left off by default when a recipe goes on the list ([0027](decisions/0027-check-dialog-pantry.md)). |
| `import_jobs` | `id, url, source, status, recipe_id, title, error, warnings` | Background imports (`source` app / share); running jobs become failed at start; the last 20 finished ones are kept ([0030](decisions/0030-kitchen-batch-2.md)). |
| `manual_history` | `key, name, count` | How often an item was added by hand (`key` = casefolded name), for the "frequent" chips. |
| `products` | `id, ean, name, brand, quantity, package_grams, piece_grams, image, kcal, protein, carbs, fat, saturated_fat, sugar, fiber, salt, portions, source, created` | The household's products, values per 100 g ([0034](decisions/0034-products-and-ingredient-nutrition.md)). `ean` UNIQUE or NULL; `image` = `thumbs/p<id>.jpg?v=…`; `portions` JSON `[{name, grams}]`; `source` openfoodfacts / photo / manual. |
| `ingredient_products` | `key, name, product_id` | Product used for an ingredient name (`key` casefolded), in every recipe. |
| `ingredient_estimates` | `key, name, kcal, protein, carbs, fat, unit_grams` | Generic values per 100 g for ingredient names, from the model; `unit_grams` JSON `{unit: grams or null}` (null = asked, unknown). |
| `tracker_products` | `key, name, product_id` | With the Ernährungstagebuch: the product there used for an ingredient name, after the move ([0042](decisions/0042-tracker-essensplaner-link.md)). `ingredient_products` keeps the links to the own products. |
| `settings` | `key, value` | Small state; `products_moved`: the day the own products moved to the Ernährungstagebuch (the move runs 30 s after startup and from the product endpoints, never from read paths: [0053](decisions/0053-no-waiting-behind-the-partner.md)). |
| `claude_usage` | `person, day, actions` | Claude actions per person today (0.26.7, [0050](decisions/0050-claude-limits.md)); earlier days are deleted. The tracker has the same table (0.6.7). |
| `claude_calls` | `id, at, purpose, model, input_tokens, output_tokens, ok` | Every answered Claude call ([0051](decisions/0051-claude-call-log-and-simple-model.md)); `ok=0`: paid for but unusable. Kept 400 days. The tracker has the same table. |
| `todo_sync` | `name, checked` | HA to-do sync: state per lowercased item name as of the last sync, for the three-way merge ([0022](decisions/0022-todo-sync.md)). |

Ingredient JSON (from the LLM tool schema): `{name, amount|null, unit|null, note|null, prep|null, category}`. `note` is a variant that matters when buying ("light", "Bio") and goes on the shopping list; `prep` a preparation hint ("gewürfelt", "zimmerwarm") shown only in the recipe. Units are limited to `g kg ml l EL TL Stk. Prise Bund Dose Packung`; categories to `importer.CATEGORIES`.

Every request opens its own connection; multi-statement operations run in one transaction via `tx()`, which takes the write lock at the start (`tx(immediate=True)`) where a check decides what is written ([0045](decisions/0045-data-integrity.md)). `plan` and `recipes` have `AUTOINCREMENT` ids since migration 15, so a deleted id is never given again (0045). Schema changes are versioned migrations (`MIGRATIONS`, `PRAGMA user_version`) applied at startup, with a backup `meal_planner.db.before-vN.bak` first ([0025](decisions/0025-versioned-migrations.md)).

## API

All under the ingress root; JSON in/out; error `detail` strings are German (shown in the UI). Request validation errors are rewritten to German by a global handler in `main.py` (`FIELD_LABELS` in `models.py`).

| Method | Path | Purpose |
|---|---|---|
| GET | `api/recipes` | All recipes incl. ingredients/steps, newest first; each with `last_cooked` (latest planned day up to today, or null) |
| GET | `api/claude/usage` | `{calls, months, models}`: the latest 100 Claude calls with tokens and list-price `cost` (USD, null without a known price), totals per month (`priced=false`: some calls without price), `models` `{main, simple, replaced}` (0051; `replaced`: `{option: model used}` for models the API didn't know, 0060). Same in the tracker. |
| GET | `api/meta` | `{units, categories}` for the recipe editor |
| GET | `api/recipes/{id}` | One recipe; each ingredient has `product` (linked product `{id, name, brand, image}` or null), and `nutrition` is the per-serving value to show with its `basis` (ingredients / source / estimate) and, when calculated, `products, estimated, missing, without_amount` ([0034](decisions/0034-products-and-ingredient-nutrition.md)) |
| POST | `api/recipes` | Create a recipe manually (`title, servings, collection, source_url, ingredients, steps, tags?, facts?`) |
| PUT | `api/recipes/{id}` | Replace a recipe's fields (thumbnail kept; `tags`/`facts` omitted = kept, `facts` null or empty = removed); rebuilds the shopping list |
| POST | `api/recipes/import` | `{url?, caption?, collection, force?}`: run importer synchronously, store recipe, download thumbnail → `{id, title, warnings}`; 409 if the link is already saved (unless `force`). For scripts and the tests; the app uses `api/imports` ([0063](decisions/0063-internals.md)) |
| POST | `api/imports` | Same input plus `images?` (≤ 4 base64 JPEGs, read by the model), but starts a background job and returns it at once: `{id, url, status, recipe_id, title, error, warnings}` ([0026](decisions/0026-background-import.md)) |
| GET | `api/imports` | Jobs from all devices and shared links, newest first (`status` running / done / failed, `source`) |
| DELETE | `api/imports/{id}` | Dismiss a finished job |
| DELETE | `api/recipes/{id}` | Delete recipe, its plan entries and thumbnail |
| PUT | `api/recipes/{id}/rating` | `{rating: 1..5 \| null}`: set or remove the rating; the editor's PUT leaves it alone |
| PUT | `api/recipes/{id}/photo` | Raw JPEG body (≤ 5 MB; the frontend scales to 1600 px and converts): own photo, stored as `thumbs/{id}.jpg`, `thumbnail` gets `?v=<ms>` so caches load the new file → `{thumbnail}` |
| PUT | `api/recipes/{id}/notes` | `{notes}` (≤ 2000 characters; empty = none) |
| POST | `api/recipes/{id}/facts` | Determine times and nutrition with the model (plus the source page's schema.org data for web recipes) → `{id, facts}`; 502 with a German message on failure |
| GET | `api/facts` | `{missing, running, done, failed, total, error}`: recipes without facts or with ingredients lacking values, and the background fill run (during a run `missing` is `total − done`, without a scan) |
| POST | `api/facts` | Start filling in these recipes in the background (facts and/or ingredient values; stops after 3 failures in a row) |
| GET | `api/products` | Own products by name, each with `ingredients` (linked names) ([0034](decisions/0034-products-and-ingredient-nutrition.md)) |
| GET | `api/products/lookup?ean=` | `{product}` (own) or `{draft}` (Open Food Facts); 404 unknown, 400 invalid EAN, 502 Open Food Facts unreachable, 429 too many requests a minute |
| POST | `api/products/read` | `{images: [1–2 base64 JPEGs]}`: front and nutrition table read by the model → `{draft}`; 422 if no product is visible |
| POST | `api/products/barcode` | `{image}`: digits of a barcode on a photo (for browsers without `BarcodeDetector`) → `{ean}`; 422 if none |
| POST | `api/products` | Product fields plus `photo` (base64 JPEG) or `image_url` (downloaded from openfoodfacts.org only); 409 for a known EAN |
| GET / PUT / DELETE | `api/products/{id}` | Read, replace (picture kept unless `photo`/`image_url`), delete (links go too) |
| PUT | `api/ingredients/product` | `{name, product_id \| null}`: link or unlink an ingredient name |
| | | With the Ernährungstagebuch, once the own products moved there (`settings.products_moved`), the product endpoints above pass on to its `api/link/products...` and links go to `tracker_products`; pictures as `tracker/thumbs/...` ([0042](decisions/0042-tracker-essensplaner-link.md)). Its answers go through `tracker_bridge.checked_product`: lists drop unusable products, a single one is a German 502 ([0057](decisions/0057-data-at-the-boundaries.md)) |
| GET | `api/tracker` | `{linked}`: the Ernährungstagebuch is installed and running |
| GET | `api/tracker/eaten?start=&days=` | `{linked, eaten: {plan id: diary entry id}}` of the requesting HA user |
| POST | `api/tracker/eaten` | `{plan_id}` or `{recipe_id}` (cooking mode, today), `kcal?`: one portion into the diary of the requesting HA user → the entry; 409 if no kcal are known |
| DELETE | `api/tracker/entries/{id}` | take it out again |
| GET | `api/timers` | `{instance, timers: [{key, label, recipe, seconds}]}`: the running timers of all devices, seconds left, ending first first (0067) |
| PUT | `api/timers/{key}` | `{seconds, label, recipe?}`: (re)start the server copy of a cooking timer (key: 8–40 letters, digits, `-`, `_`) → `{notify, instance}` (notify false outside HA); 429 with more than 20 running |
| DELETE | `api/timers/{key}` | stop it (unknown keys are fine) |
| GET | `api/link/recipes`, `api/link/recipes/{id}` | for the Ernährungstagebuch only (its IP): recipes with known kcal, `{id, title, servings, thumbnail, collection, nutrition}` |
| DELETE | `api/recipes/{id}/photo` | Remove the photo → `{thumbnail: null}` |
| GET | `api/collections` | `[{id, name, count, thumbs}]`; "Unsortiert" first (hidden while empty), then creation order |
| POST | `api/collections` | `{name}`: create (409 if it exists, case-insensitive) |
| PUT | `api/collections/{id}` | `{name}`: rename, recipes follow |
| DELETE | `api/collections/{id}` | Delete; recipes move to "Unsortiert" → `{moved}` |
| GET | `api/ingredients` | `[{name, recipes, category}]`: ingredient names over all recipes, case ignored |
| GET | `api/ingredients/suggestions` | Groups `{names, target}` of probably identical names (`app/similar.py`, [0023](decisions/0023-ingredient-suggestions.md)) |
| POST | `api/ingredients/merge` | `{names, target}`: rename these ingredients in all recipes, list rebuilt → `{recipes}` ([0016](decisions/0016-merge-ingredients.md)) |
| GET | `api/plan?start=YYYY-MM-DD&days=7` | Plan entries in range, joined with title/thumbnail (`recipe_id` null: entry without recipe, `title` its text); `list_id` set if on the shopping list; `leftover_of`/`leftover_day` for leftover entries; `kcal` of one portion of the recipe or null ([0066](decisions/0066-day-kcal-and-list-products.md)) |
| POST | `api/plan` | `{day` or `days[], recipe_id, servings?, meal?, meal_prep?, leftover_of?}` → `{id, ids}`; servings per day; meal prep: first day cooks for all ([0028](decisions/0028-multi-day-planning.md)). Instead of `recipe_id`: `title` for an entry without recipe ([0035](decisions/0035-plan-entries-without-recipe.md)) |
| PUT | `api/plan/{id}` | `{day?, servings?, meal?, title?, thaw?}`: move or change an entry (`title` only for entries without recipe; `thaw`: ingredients in the freezer, left off the list) |
| POST | `api/plan/copy` | `{source, target, days=7}`: copy entries, meal prep links kept → `{added, ids}` |
| GET | `api/plan/suggestions?start=&days=7&limit=6&offset=0&tag=` | "Was kochen wir?": recipes not planned in range nor cooked in 14 days, by rating and time since last cooked; `offset` pages, `tag` filters (`app/ideas.py`) |
| GET | `api/plan/with?have=Zucchini,Feta` | "Was ist da?": recipes using the most of the entered foods (`ideas.same_food`: plural, synonym, word, end of a compound), then the fewest missing ingredients (without pantry staples and spices), then the ranking; up to 12, each with `uses` and `missing` ([0064](decisions/0064-planning-and-cooking.md)) |
| POST | `api/plan/fill` | `{start, days=7}`: a suggestion on every day without entries from today on, no main ingredient (`ideas.main_key`) twice in the range → `{added, ids, empty}` (ids for undo) |
| POST | `api/plan/{id}/swap` | `{skip: [recipe ids]}`: the entry (and its leftover days, its list recipe) gets the next suggestion of its week not in `skip` and without a repeated main ingredient → the recipe; 400 for leftover entries and entries without recipe, 404 if none fits |
| DELETE | `api/plan/{id}` | Remove plan entry (and take it off the list); its leftover entries become ordinary meals |
| GET | `api/shopping` | `{recipes, items, pantry, frequent}`: recipes on the list (with plan day and `excluded`); visible items sorted unchecked first, category in store order, name, each with `product` (`{id, name, brand, image}` linked to its name, or null; 0066); `pantry`: staples left off that list recipes need ("Vorrat prüfen"); `frequent`: names added by hand at least twice, not on the list |
| POST | `api/shopping/recipes` | `{plan_id}` or `{recipe_id, servings?}`, plus `excluded?` (names left off; omitted = pantry staples): put on the list (idempotent per plan entry; 400 for leftover entries) |
| POST | `api/shopping/recipes/range` | `{start, end}` (end exclusive): put all plan entries in range on the list, without leftover entries and pantry staples → `{added, ids}` (ids of the new list recipes, for undo) |
| PUT | `api/shopping/recipes/{id}` | `{servings?, excluded?}`: servings to buy (1–100) and/or left-off ingredients of a recipe on the list; the plan entry keeps its servings; rebuilds the list |
| DELETE | `api/shopping/recipes/{id}` | Take a recipe off the list → `{ok, recipes, items}`: the removed recipe and the checked/cleared derived items, for undo |
| POST | `api/shopping` | `{name}`: manual item, category "Sonstiges" |
| POST | `api/shopping/check` | `{name, unit, checked}`: check by key, survives rebuilds; used by the frontend → `{updated}` |
| DELETE | `api/shopping/checked` | Delete checked manual items, hide checked derived items (the app keeps them for undo, offline too) |
| DELETE | `api/shopping` | Empty the whole list → `{ok, recipes, items}`: everything removed, for undo |
| POST | `api/shopping/restore` | `{recipes?, items?}` as the deletes answer them: undo ([0048](decisions/0048-ux-quick-wins.md)). Recipes whose plan entry or recipe is gone, or that are on the list again, are skipped; manual items come back if not on the list; derived items get their checked/cleared state back |
| GET | `api/pantry` | Pantry staples (names) |
| PUT | `api/pantry` | `{name, have}`: add or remove a staple → the list |
| GET | `api/backup` | Download as `essensplaner-DATE.json`, version 2 ([0065](decisions/0065-complete-backups.md)): all recipes (with photos as base64, `id`, `servings_guessed`), collections, pantry, products (with pictures and linked names), the plan, the shopping list (`{recipes, items}` as its undo keeps them), `estimates`, `manual_history` ([0029](decisions/0029-backup-file.md)); after the move the products come from the Ernährungstagebuch ([0057](decisions/0057-data-at-the-boundaries.md)) |
| POST | `api/backup` | Such a file (version 1 or 2): adds recipes not yet saved (same title and link = skipped) and products not yet saved (same EAN, or name and brand) with their links, plan entries not yet there (same day, meal, recipe or title), the list through `shopping.restore_state`, missing estimates, the larger count by hand → `{added, skipped, planned}`; after the move the products go to the Ernährungstagebuch's import first (same EAN = the one there), and if it refuses nothing is restored (0057) |

## Shopping list

Driven by `shopping_recipes` ([0007](decisions/0007-per-recipe-shopping-list.md)). Every add/remove of a list recipe calls `rebuild_list()`, which recomputes all derived items with `aggregate()`.

`aggregate()` in `shopping.py`: for each list recipe, factor = list servings / recipe servings; ingredients in the entry's `excluded` are skipped. `kg`→`g` and `l`→`ml` before summing; ingredients are merged by `(lowercased name, unit)`. Amounts are rounded to one decimal. The frontend shows ≥1000 g/ml as kg/l again. Checked and cleared state carry over by the same key, unless the required amount grew (then the item is unchecked and visible again). The frontend shows items with the same name but different units as one row ("50 g + 2 EL") with one checkbox that checks all of them ([0015](decisions/0015-ingredient-names.md)); `js/units.js` folds EL/TL into ml, or into g for ingredients with a known weight per spoon, so it reads "80 g" ([0030](decisions/0030-kitchen-batch-2.md)). Categories follow a typical walk through the store: fresh produce first, chilled and frozen goods last.

## Frontend

ES modules under `app/static/`, no build step ([0012](decisions/0012-frontend-modules.md)):

```
index.html                 shell: #app, nav, <dialog>, loads css/app.css and js/app.js
css/app.css                styles on HA's theme variables, light/dark fallbacks (0019)
js/app.js                  entry: follows the HA theme, imports the views, installs actions, starts shopping sync, renders
js/core.js                 state, render()/registerView(), openDialog()/closeDialog(), ask(), toast(), on() + action dispatcher
js/api.js                  fetch wrapper: relative URLs, 8 s timeout, e.offline for connection problems
js/format.js               esc(), html`` (auto-escaping), raw(), dates, amounts, parseAmount(), thumb()/placeholder()
js/icons.js                Material Design Icons used by the app: icon(name) → inline SVG
js/theme.js                copies HA's theme variables from the parent page, sets data-theme dark/light
js/shopping-store.js       offline cache + queue for the shopping list (no DOM)
js/imports.js              background imports: announces this device's jobs, counts all running ones, polls, emits done/failed/changed (0026)
js/units.js                combineAmounts(): one row's amounts, spoons folded into ml/g (0030)
js/views/collections.js    Sammlungen tab (start tab): grid, collection view, search, collection dialogs
js/views/planner.js        Planer tab
js/views/recipe.js         recipe detail, plan dialog (several days, meal prep), editor, import dialog
js/views/check.js          "Was brauchst du?" dialog before a recipe goes on the list; pantry toggles (0027)
js/views/cook.js           cooking mode: one step at a time, full screen, Screen Wake Lock, timers from durations in steps (kept in localStorage, strip at the top outside cooking mode, reported to `api/timers` for the HA event, those of other devices taken from it every 15 s), swipe between steps
js/views/ingredients.js    Zutaten page (from Sammlungen): pantry staples, merge/rename ingredients
js/views/shopping.js       Einkaufsliste tab, polling
```

Markup declares behaviour with `data-act` (click), `data-change`, `data-input`, `data-enter`, `data-toggle`; arguments in `data-*`; handlers registered with `on(name, (el, event) => …)`. Views return `html` templates; `render()` puts the current tab's view into `#app`; when renders overlap, only the latest one is shown. A new page (tab or collection) starts at the top and shows "Lädt …" after 300 ms; a view that fails shows its error with "Neu laden" ([0048](decisions/0048-ux-quick-wins.md); same in the tracker). Three tabs, the app starts on the first: Sammlungen (grid of collection tiles with collage, search over titles, tags and ingredients, collection view with rename/delete, sorting (newest, A–Z, rating, last cooked; kept in `localStorage`), a "4+ stars" filter and tag filter chips; backup download/restore; recipe dialog scales amounts with a servings stepper (view only; planning and the list take the servings shown), can plan the recipe on any of the next 14 days (several at once, optionally meal prep), put it on the list after the check dialog, start the cooking mode (with timers), edit its notes or open the editor; the editor can delete the recipe and set or remove its photo; import dialog offers photos/screenshots and manual entry; import and editor pick the collection from a dropdown of all collections with "+ Neue Sammlung …"), Planer (planned kcal per person in each day header, cart chip per meal puts it on the list via the check dialog or takes it off, leftover entries show "Reste vom …", ⋮ per meal to move/change/remove with undo or "Anderes Rezept", meal slot per meal, "Was kochen wir?" suggestions with "Andere Vorschläge", tag chips and "Was ist da?", "Woche füllen" with undo, "Vorwoche übernehmen" for an empty week, "Woche auf die Einkaufsliste"), Einkaufsliste (collapsible "Für N Rezepte" with servings stepper and "Zutaten auswählen" per recipe, "Vorrat prüfen" notice, notes and the linked product under item names, chips for items often added by hand, "Liste leeren", "Liste teilen" as text via the Web Share API or the clipboard; removals and ticks have undo instead of a question, 0048, 0067). Look: HA theme colors, Material Design Icons, button types `.btn`/`.btn.secondary`/`.icon-btn` ([0019](decisions/0019-visual-system.md)); dialogs are bottom sheets on phones, confirmations use `ask()`, messages and undo the `toast()` snackbar, never `confirm()`/`alert()` ([0020](decisions/0020-screen-redesign.md)). Full re-render via `innerHTML` after each action; all dynamic text goes through the escaping `html` tag. The shopping tab renders from a `localStorage` cache plus a persistent queue of pending changes (check, add, clear checked and its undo `restore`), so it works through dead spots ([0010](decisions/0010-offline-shopping-list.md)). It syncs (flush queue, then fetch) every 5 s, on returning to the app and on the `online` event, and re-renders only on change, not while typing or while a dialog is open. Requests time out after 8 s; imports run in the background and are polled ([0026](decisions/0026-background-import.md)); connection problems raise errors with `offline=true`, other errors carry the HTTP `status`.

Back gesture, keyboard and updates ([0058](decisions/0058-back-gesture-and-accessibility.md), same in the tracker): an open sheet (`openDialog`), a question (`ask`) and a subpage (a page that isn't a tab of the navigation; a collection counts as one) each hold one history entry with the same URL, kept in `ui.js`. `popstate` closes the innermost; one closed in the app takes its entry off with `history.back()`. Cards that contain buttons are `role="button"` with `tabindex` and `data-enter` (Enter and Space). `openDialog` names the dialog after its first heading and starts there. Every `api/` answer carries `X-Addon-Version` (`config.VERSION`, from HA's `BUILD_VERSION` via the Dockerfile); `api.js` offers "Neu laden" when it changes. The Dockerfile starts uvicorn through s6-overlay's `with-contenv`: `/init` would start it with an empty environment, without `SUPERVISOR_TOKEN` and `TZ`.

## Import pipeline

`importer.import_one()` routes: pasted text → directly to the LLM; Instagram URL → caption fetch ([0004](decisions/0004-import-pipeline.md)); other URL → schema.org via `recipe-scrapers`, else visible page text ([0008](decisions/0008-web-page-import.md)). The model gets the ingredient names already used in the app and reuses them for the same ingredient; variants (light, Bio, …) go into the note, preparation hints (gewürfelt, …) into `prep` ([0015](decisions/0015-ingredient-names.md)). Photos (`images`) go to the model as image blocks before the text. The tool also asks for working/cooking time and nutrition per serving, from the text or estimated (`importer.facts_of()`, [0033](decisions/0033-times-nutrition-cooking-fixes.md)); schema.org times and nutrients are passed on. Links and thumbnails are fetched with `safe_get` (public addresses only, every redirect checked, at most 5 MB) and thumbnails kept only if they are pictures (`fetch_image`); the model's answer goes through `clean_recipe` before anything else ([0044](decisions/0044-security-boundaries.md)). Fewer than 3 ingredients or a redirect to another page are kept with a warning; the final URL is stored ([0026](decisions/0026-background-import.md)). Instagram fetches use the configured login, and failed ones name an expired or missing login ([0013](decisions/0013-instagram-login.md)). All paths end in `extract_recipe()` (one `save_recipe` tool call, asked for, not forced: [0014](decisions/0014-tool-call-not-forced.md)) so every recipe has the same German, structured shape.

## Tests

`meal_planner/tests/`, run with `pytest` from `meal_planner/`. `conftest.py` gives every test a fresh SQLite file and blocks network and LLM calls; tests stub what they need. `test_tracker.py` covers the link with the Ernährungstagebuch (faked), `test_link.py` the Supervisor discovery and the ingress rule, `test_security.py` the boundaries (other callers, internal links, downloads, odd model answers), `test_integrity.py` ids after deletes, merging and requests at the same moment. The network is blocked at the transport and socket level. `test_claude.py` also sends through the real Anthropic SDK with a mock transport, `test_importer.py` runs yt-dlp's option parser and the real instaloader against a login wall; deprecation warnings fail the tests (`pytest.ini`, [0060](decisions/0060-outside-services-and-dependencies.md)). `test_frontend.py` checks the frontend statically (served types, imports, action handlers, icon names). Opt-in: `pytest -m ui` runs browser tests (Playwright, app in a background thread), `pytest -m live` runs tests against the real Anthropic API. CI (`.github/workflows/tests.yml`) runs ruff over the repository (settings in the root `pyproject.toml`, [0061](decisions/0061-repository-upkeep.md)), the offline suite, the browser tests (Playwright Chromium) and, per add-on, the add-on linter plus an image build that must answer `api/health` (0046) on every push and pull request; live tests never run in CI. `pytest -m screenshots` writes the README screenshots with sample data (0061). The weekly audit (`.github/workflows/audit.yml`) runs `pip-audit`, Trivy on both images and `tools/check_base_image.py`.

## Ernährungstagebuch (nutrition_tracker)

Second add-on, same shape: one container, FastAPI on port 8100 behind ingress, SQLite in `/data/nutrition_tracker.db`, product pictures in `/data/thumbs/p<id>.jpg`, ES-module frontend. Decisions: [0037](decisions/0037-nutrition-tracker-add-on.md), [0038](decisions/0038-tracker-foundation-and-diary.md), [0039](decisions/0039-tracker-overview-and-own-recipes.md), [0040](decisions/0040-tracker-body-and-report.md), [0041](decisions/0041-tracker-offline.md), [0042](decisions/0042-tracker-essensplaner-link.md), [0043](decisions/0043-tracker-ha-sensors.md); target picture: [nutrition-tracking.md](nutrition-tracking.md).

**Persons:** every request resolves the person from the ingress headers `X-Remote-User-Id` and `X-Remote-User-Display-Name` (else `-Name`) in the `person` dependency; without headers it is the local person `local` ("Ich"). The person row is upserted when new or renamed.

**Data model:**

| Table | Contents |
|---|---|
| `persons` | `id` (HA user id), `name`, `first_seen`, `last_seen` |
| `profiles` | per person: `height_cm`, `start_weight`, `target_weight`, day goals `kcal`/`protein`/`carbs`/`fat`, `noon_from`, `evening_from` (`HH:MM`) |
| `products` | shared; as in the Essensplaner (values per 100 g, `portions` JSON, `image`), `source` also `estimate` (generic food, model's values) |
| `entries` | per person; `id` made by the app (UUID), `day`, `time`, `slot` (`morning`/`noon`/`evening`), `product_id` (NULL for a quick entry or a deleted product), copied `name`/`brand`/`image`, `amount`, `unit` (`g`, `ml`, `portion`, `piece`, `package`), `portion`, `grams`, `basis` (JSON snapshot of the product's values and weights), totals `kcal`…`salt`, `deleted`, `updated` |
| `favorites` | (`person_id`, `product_id`) |
| `searched` | (`person_id`, `product_id`, `at`): the last ten products picked from a search |
| `recipes` | own recipes (0039): `owner_id`, `name`, `servings`, `total_grams` (weight when done, NULL = sum of items), `shared_all`, `created`, `updated` |
| `recipe_items` | (`recipe_id`, `pos`): `product_id` (NULL once the product is deleted), copied `name`/`brand`/`image`/`basis` (refreshed when the product changes, and `grams` weighed again; an item whose portion is gone becomes its grams in g, [0057](decisions/0057-data-at-the-boundaries.md)), `amount`, `unit`, `portion`, `grams` |
| `recipe_shares` | (`recipe_id`, `person_id`): shared with chosen persons |
| `recipe_favorites` | (`person_id`, `recipe_id`) |
| `measurements` | (`person_id`, `kind`, `day`): `value` (`weight` in kg, `hip`/`waist` in cm), `updated`; one value per kind and day (0040) |
| `ha_sensors` | (`person_id`, `key` unique): persons who switched on their sensors; `key` is the entity name part (0043) |
| `claude_usage` | (`person`, `day`): Claude actions of a person today, as in the Essensplaner ([0050](decisions/0050-claude-limits.md)) |
| `claude_calls` | every answered Claude call of the add-on, not per person; as in the Essensplaner (0051) |

Migrations: 1 `entries.recipe_id` (the recipe an entry was made from; NULL for products, quick entries and deleted recipes); 2 `entries.planner_recipe_id` (an Essensplaner recipe) and `entries.plan_id` (the plan entry recorded with "Gegessen?"); their basis is per portion (`per_portion`: its "100 g" are one portion, `grams` NULL) (0042); 3 a partial unique index `entries_plan` on `(person_id, plan_id)` of live entries (doubles marked deleted); 4 `products` and `recipes` rebuilt with `AUTOINCREMENT` ids (0045). Entries' `updated` is a microsecond stamp, always later than the one before (`stamp()`); `tx(immediate=True)` where a check decides (0045).

**With the Essensplaner** (0042): `app/link.py` finds it through the Supervisor (`hassio_api`); `PLANNER` in `state.py`. A middleware answers 403 to `api/link/...` unless the caller is the Essensplaner's IP, and the `api/link/...` router (`routes/link.py`) checks the same with its own dependency ([0049](decisions/0049-module-split-and-shared-files.md)); inside HA everything else only through ingress (and `thumbs/...` also from the Essensplaner; 0044).

**Sensors in Home Assistant** (0043): `app/ha_sensors.py`, `SENSORS` in `state.py`, fed by `sensor_feed.py` (only with `SUPERVISOR_TOKEN`; `homeassistant_api`). For each person in `ha_sensors`, six states `sensor.ernaehrung_<key>_kcal_heute`, `_kcal_uebrig`, `_eiweiss_heute`, `_kohlenhydrate_heute`, `_fett_heute`, `_gewicht` are posted to `/core/api/states` every 10 minutes, at midnight, within a minute after an HA restart (0046) and right after every successful non-GET `api/...` request (the middleware wakes the loop, thread-safe). `key` is the name of the HA `person.*` entity whose `user_id` is the person's, else a slug of the name, made unique with `_2`. Switching off deletes the states. With the Mosquitto add-on they are MQTT entities with a `unique_id`, one device per person, retained on the broker ([0055](decisions/0055-sensors-as-mqtt-entities.md)); without it plain states, not registered entities. The four daily sums are `state_class: total` with `last_reset` at local midnight; remaining kcal and weight are `measurement` ([0054](decisions/0054-log-level-addon-config-statistics.md)).

**API** (all private data is the requesting person's):

| Endpoint | Purpose |
|---|---|
| `GET api/claude/usage` | the add-on's Claude calls and monthly totals, as in the Essensplaner (0051) |
| `GET/PUT api/profile` | person, `llm` (API key set), body data, goals, slot times; `sensors` `{available, on, entities}` |
| `PUT api/sensors` `{on}` | switch this person's HA sensors on or off (0043); 400 outside HA or for the local person |
| `GET api/products?q=` | all products, or matches of every word (most entered by this person first); `favorite` per product |
| `GET api/products/lookup?ean=` | own product or Open Food Facts draft, 404 if unknown |
| `GET api/products/off?text=` | Open Food Facts search by name (drafts); 429 beyond 10 searches a minute |
| `POST api/products/off` `{ean}` | own product with that EAN, else saved from Open Food Facts |
| `POST api/products/read`, `POST api/products/barcode` | package photos → draft, barcode photo → EAN (Claude) |
| `POST api/products/estimate` `{name}` | generic food → draft with estimated values (Claude) |
| `POST/GET/PUT/DELETE api/products/{id}` | products; deleting keeps diary entries (without picture) |
| `GET api/diary?day=` | entries (not deleted) by time, sums per slot and day, goals, slot times |
| `GET api/entries?from=&to=` | this person's entries (not deleted) of up to 92 days, for the copy on the phone (0041) |
| `GET api/week?day=` | Monday to Sunday around `day`: sums and entry count per day, week sums, day goals |
| `PUT api/entries/{id}` | create or change an entry (idempotent); product amount, recipe amount (`recipe_id`, portions or g) or quick entry (`name`, `kcal`, macros); `base`: the `updated` the change was made from, 409 if the entry changed or was deleted since (0045) |
| `DELETE api/entries/{id}` | mark deleted |
| `POST api/entries/bulk` | `move` (day/slot), `copy` (day/slot, `new_ids`), `delete`, `restore` (not for a meal recorded again with "Gegessen?"); answers `{changed, entries}` with the entries as stored |
| `GET api/recent?slot=` | `entered` (products and recipes (`recipe: true`) of this slot, latest first, with `last_amount`/`last_unit`/`last_portion`), `searched` |
| `POST api/searched` `{product_id}` | remember a product picked from a search |
| `GET api/favorites`, `PUT/DELETE api/favorites/{id}` | favourites |
| `PUT/DELETE api/measurements/{kind}/{day}` `{value}` | set (idempotent) or remove a measurement; no future days, plausible ranges |
| `GET api/backup` | the person's file `ernaehrungstagebuch-DATE.json` ([0065](decisions/0065-complete-backups.md)): profile, entries (not deleted), measurements, own recipes with items and sharing, favourites, recipe favourites, and all products with pictures (base64); references are ids in the file |
| `POST api/backup` | such a file, added to the calling person: products by EAN or name and brand (`catalog.product_here`), own recipes by name, entries by id, measurements by day, the profile only if none; entries without `plan_id` → `{entries, recipes, products, measurements}` |
| `GET api/report?kind=&days=` | values of the period with `change` and (weight) `bmi`, `latest`, `first`; for weight `start` (profile, else first weight), `target`, `since_start`, `to_target`, `progress` (0–100), `bmi` |
| `GET api/persons` | the other persons of the installation (for sharing) |
| `GET api/recipes?q=`, `GET api/recipes/{id}` | recipes this person sees (own and shared with them) with `owner`, `mine`, `shared_all`, `shared_with` (own only), `favorite`, `totals`, `per_portion`, `portion_grams`, `basis` (per 100 g with the portion "Portion"), `items` |
| `POST api/recipes`, `PUT/DELETE api/recipes/{id}` | create; change or delete (creator only, 403 otherwise); entries keep their values |
| `PUT api/recipes/{id}/sharing` `{all, persons}` | share with everyone, with chosen persons, or private again (creator only) |
| `POST api/recipes/{id}/copy` | private copy for the requesting person |
| `PUT/DELETE api/recipes/{id}/favorite` | recipe favourites |
| `GET api/planner/recipes?q=`, `GET api/planner/recipes/{id}` | the Essensplaner's recipes with known kcal (`planner: true`, `per_portion`, `basis` per portion, `estimated`); `[]` without it. `PUT api/entries/{id}` takes `planner_recipe_id` |
| `GET planner/thumbs/{name}` | the Essensplaner's recipe pictures |
| `POST api/link/eaten` | from the Essensplaner: `{plan_id?, recipe_id?, day, meal?, name, thumbnail?, portions, kcal, protein?, carbs?, fat?}` → entry of the forwarded person; the same plan entry twice gives the same entry |
| `GET api/link/eaten?plans=` | `{plan id: entry id}` of the forwarded person |
| `DELETE api/link/entries/{id}`, `api/link/products...` | the same as without `link/`, for the Essensplaner |
| `POST api/link/products/import` | `{products: [product + ref]}` → `{ids: {ref: id}}`; same EAN (or name and brand) = the one here |

**Frontend** (`nutrition_tracker/app/static/js/`): `core.js`, `format.js` (plus `newId()`, slots, day labels), `api.js`, `theme.js`, `photos.js`, `icons.js` as in the Essensplaner; `store.js` (data on the phone, queue and sync, sums of days and weeks; 0041), `week.js` (day navigation and week strip); views `overview.js` (Übersicht: day gauge, macro bars, kcal split, week chart and table), `diary.js` (Tagebuch with delta card, edit mode, bulk dialogs, copy from another day), `add.js` (add dialog with Suche/Favoriten/Rezepte and a pick mode for recipe ingredients, amount form for products and recipes, quick entry, entry editing), `recipes.js` (Rezepte: list, recipe, editor, sharing), `report.js` (Bericht: value card, quick entry, line chart, list), `products.js` (products page, opened from Profil; scanner, photo reading, product form with portions), `profile.js` (with the Essensplaner's status); `add.js` and `recipes.js` also list the Essensplaner's recipes. Five tabs: Übersicht, Tagebuch, Rezepte, Bericht, Profil. `app.js` redraws the page when the store has fresh data, but not while a dialog is open or someone types in a field of the page (it tries again a second later; 0048).

**Tests:** `nutrition_tracker/tests/`: `test_api.py` (persons, privacy, diary, bulk, products, recent), `test_recipes.py` (recipes, sharing, recipe entries, week), `test_migrations.py`, `test_db.py` and `test_shared.py` (as in the Essensplaner), `test_body.py` (measurements, report), `test_planner.py` (the Essensplaner link, faked), `test_link.py` (Supervisor discovery), `test_security.py` (ingress only, picture downloads), `test_integrity.py` (stale changes, doubles, ids, migrations 3 and 4), `test_references.py` (declared references, no orphans after deletes), `test_sensors.py` (HA sensors, faked HA), `test_blueprints.py`, `test_products.py` (pure logic), `test_frontend.py`, `test_addon.py` (changelog, slug and port, HA fit keys, translations, icons), `test_ui.py` (opt-in browser tests). CI runs both add-ons' suites.

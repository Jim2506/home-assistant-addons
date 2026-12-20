# CLAUDE.md

Home Assistant add-on repository. One add-on: **Essensplaner** in [meal_planner/](meal_planner/). It imports recipes from Instagram links, recipe web pages or pasted text (LLM extraction into structured German recipes), plans them in a weekly planner, and builds a shopping list that is checked off on the phone while shopping.

Architecture, data model and API: [.docs/architecture.md](.docs/architecture.md). Decisions: [.docs/decisions/](.docs/decisions/). Known gaps: [.docs/backlog.md](.docs/backlog.md).

## Language convention

- **English:** code, identifiers, comments, docstrings, commit messages, developer docs (this file, `.docs/`, root `README.md`), `meal_planner/CHANGELOG.md` (UI labels in it stay German, as they appear in the app), dev-facing CLI output of `app/importer.py`.
- **German:** everything a user sees: UI text in `app/static/index.html`, error messages returned by the API (`HTTPException` details, `RuntimeError`s raised in the importer, since they reach the UI), add-on `name`/`description`/`panel_title`, `translations/de.yaml`, `meal_planner/DOCS.md`, category and unit names.
- Request validation errors are translated centrally (`german_validation_error` + `FIELD_LABELS` in `main.py`); add a label for every new request field.
- The LLM system prompt and tool schema in `importer.py` stay German on purpose (they steer German output). See [0002](.docs/decisions/0002-language.md).

## Layout

```
repository.yaml            HA add-on repository manifest
blueprints/                HA automation blueprints using the plan sensors (imported by URL from GitHub)
screenshots/               README screenshots (sample data, 390 px phone viewport at 2x)
meal_planner/
  config.yaml              add-on manifest (slug, ingress, options schema, version)
  Dockerfile, requirements.txt, requirements-dev.txt (adds pytest); direct dependencies pinned, yt-dlp not (0024)
  pytest.ini
  DOCS.md                  shown in HA's Documentation tab (German)
  CHANGELOG.md             shown in HA's changelog, one section per version (English)
  translations/de.yaml     option labels in the HA config UI (German)
  app/main.py              FastAPI app: API, SQLite, shopping-list aggregation
  app/importer.py          Instagram/web page fetch + Claude extraction; also a standalone CLI
  app/share.py             imports links shared to HA from the Companion app (mobile_app.share)
  app/updater.py           keeps yt-dlp current inside the running add-on
  app/todo_sync.py         two-way sync of the shopping list with an HA to-do list
  app/similar.py           suggestions of probably identical ingredient names
  app/products.py          products: EAN check, Open Food Facts lookup, recipe nutrition from ingredients
  app/ha_sensors.py        today's and tomorrow's meals as HA sensors
  app/static/              frontend: index.html, css/app.css, js/ (ES modules, no build step)
  tests/                   pytest suite (not shipped in the image)
```

## Home Assistant rules

- **Never change `slug`** (`meal_planner`) once installed: HA ties `/data` to it, so a new slug means losing the database.
- **Bump `version`** in `meal_planner/config.yaml` for every change that should reach HA; otherwise HA does not rebuild. Add an entry for the new version at the top of `meal_planner/CHANGELOG.md` (English, user-facing; HA shows it in the add-on's changelog).
- The UI runs behind **ingress** under a dynamic path prefix: always use **relative** URLs (`api/...`, `thumbs/...`), never leading `/`.
- Persistent data lives in `/data` (`meal_planner.db`, `thumbs/`); it is included in HA backups. Add-on options arrive in `/data/options.json`.
- Schema changes: append a step to `MIGRATIONS` in `main.py` (versioned via `PRAGMA user_version`, one transaction per step, backup before migrating; [0025](.docs/decisions/0025-versioned-migrations.md)). Never change or reorder released migrations; don't edit existing `SCHEMA` tables, only add new ones. Add a test to `tests/test_migrations.py`.

## Running locally

```sh
cd meal_planner
pip install -r requirements-dev.txt
ANTHROPIC_API_KEY=... uvicorn app.main:app --port 8099   # outside HA; data goes to ./ (gitignored) or $MEAL_PLANNER_DATA
python -m app.importer "https://www.instagram.com/reel/XXXX/"   # test the import pipeline alone (also web URLs)
```

## Tests

```sh
cd meal_planner
pytest              # offline: API, shopping rules, importer, frontend static checks (~6 s)
pytest -m ui        # opt-in browser tests (Playwright; uses installed Edge, or UI_BROWSER_CHANNEL="" + `playwright install chromium`)
pytest -m live      # opt-in, calls the real Anthropic API (needs ANTHROPIC_API_KEY, costs money)
```

- Every behaviour change comes with tests. API behaviour goes in `tests/test_api.py`, pure shopping rules in `tests/test_shopping_logic.py`, import logic in `tests/test_importer.py`, user flows in `tests/test_ui.py`. Run `pytest -m ui` after frontend changes.
- `tests/conftest.py` isolates each test (temp DB via `main.DB`/`main.init_db()`) and **blocks network and LLM calls**; stub `importer.extract_recipe`, `fetch_page`, `fetch_caption` etc. explicitly with `monkeypatch`.
- Tests are not part of the Docker image (`Dockerfile` copies only `app/`).
- CI ([.github/workflows/tests.yml](.github/workflows/tests.yml)) runs `pytest` and `pytest -m ui` (Chromium, `UI_BROWSER_CHANNEL=""`) on every push and pull request. Live tests stay local.

## Frontend conventions

See [0012](.docs/decisions/0012-frontend-modules.md).

- Build markup with the `html` tag from `js/format.js`; it escapes interpolations. Never concatenate user data into markup strings; `raw()` only for constant markup.
- No inline `on…=` handlers. Use `data-act` / `data-change` / `data-input` / `data-enter` / `data-toggle` with a handler registered via `on(name, (el, event) => …)`; pass arguments as `data-*` attributes.
- Views register with `registerView(tab, fn)` and are imported in `js/app.js`.
- Re-renders replace `#app`; don't redraw an input the user is typing in (see search in `collections.js`).
- Look ([0019](.docs/decisions/0019-visual-system.md)): colors only via HA theme variables in `css/app.css` (no hard-coded colors), icons via `icon(name)` from `js/icons.js` (add MDI paths there; no emojis), buttons `.btn` / `.btn.secondary` / `.icon-btn` with `aria-label` when icon-only. No `confirm()`/`alert()`: use `ask()` and `toast()` from `core.js`; prefer undo via `toast(…, {action: 'Rückgängig'})` over asking ([0020](.docs/decisions/0020-screen-redesign.md)).

## Docs upkeep

- Record a new architectural or product decision as `.docs/decisions/NNNN-title.md` (next free number, format as in existing ones). Don't rewrite old decisions; supersede them.
- Keep `.docs/architecture.md` in sync when the data model, API or HA integration changes.
- Move items out of `.docs/backlog.md` when done.

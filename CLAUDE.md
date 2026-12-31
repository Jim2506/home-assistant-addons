# CLAUDE.md

Home Assistant add-on repository with two add-ons:

- **Essensplaner** in [meal_planner/](meal_planner/). It imports recipes from Instagram links, recipe web pages or pasted text (LLM extraction into structured German recipes), plans them in a weekly planner, and builds a shopping list that is checked off on the phone while shopping.
- **Ernährungstagebuch** in [nutrition_tracker/](nutrition_tracker/): a food diary per HA user with goals, product scanning and Open Food Facts, built in phases ([.docs/nutrition-tracking.md](.docs/nutrition-tracking.md), [0037](.docs/decisions/0037-nutrition-tracker-add-on.md), [0038](.docs/decisions/0038-tracker-foundation-and-diary.md), [0039](.docs/decisions/0039-tracker-overview-and-own-recipes.md), [0040](.docs/decisions/0040-tracker-body-and-report.md), [0041](.docs/decisions/0041-tracker-offline.md), [0042](.docs/decisions/0042-tracker-essensplaner-link.md), [0043](.docs/decisions/0043-tracker-ha-sensors.md)). It works alone; with both installed they find each other through the Supervisor (`app/link.py`, the same file in both): "Gegessen?", the Essensplaner's recipes in the tracker, and the tracker's products used by the Essensplaner.

Both use the same stack and conventions; everything below applies to both unless it names one. Each add-on has its own version, changelog, tests and database.

Architecture, data model and API: [.docs/architecture.md](.docs/architecture.md). Decisions: [.docs/decisions/](.docs/decisions/). Known gaps: [.docs/backlog.md](.docs/backlog.md).

## Workflow for new features

Every new idea, feature request or change of behaviour goes through the `/feature` skill ([0088](.docs/decisions/0088-feature-workflow.md)), never straight into code: **analysis** (`feature-analyst` agent, acceptance criteria) → **the user approves** → **failing tests first** (`feature-qa` agent) → **the user approves** → **implementation** → **verification** (`feature-verifier` agent). Each feature has a folder `.features/NNNN-slug/` with its status in `request.md` and its own branch `feature/NNNN-slug` in its own worktree; continue one with `/feature NNNN`. The QA tests are the target: don't change them to make code pass without recording why in `implementation.md`. Bug fixes, polish, internal changes and review findings take the light track: a test with the fix, then `/feature verify`. When unsure which track, ask. The known bugs in `.bugs/` are worked through with the `/bugfix` skill: one `bug-fixer` agent per bug in its own worktree and branch `fix/BUG-NNN-slug`, bugs on different files in parallel; each fix with a failing-first test is merged into the run's branch `bugfix/<date>` (its own worktree), and the run's branch lands on `main` at the end (never pushed). **Versions and CHANGELOGs change only in the `/release` skill** ([0099](.docs/decisions/0099-one-release-for-all-changes.md)): it collects everything since the last published version into one release. **Every bug discovered, in any task and also outside it, is filed in `.bugs/`** right away ("Filing a bug" in [.bugs/README.md](.bugs/README.md)): subagents report it under `New bugs:` in their final message, and the session that started them writes the file; it is fixed later with `/bugfix`, not on the side. A batch of user feedback (bugs, ideas, features, improvements mixed) goes through the `/feedback` skill: it checks each item in the code and files it into `.bugs/` or as a `proposed` feature into `.features/`, and fixes or implements nothing.

**Parallel sessions** ([0097](.docs/decisions/0097-own-worktree-per-session.md)): several sessions and agents work on this repository at once, so none of them works in the main checkout. The main checkout stays on `main`: nobody switches its branch, and no skill commits or merges there, except the fast-forward that lands a finished `/bugfix` run or a `/release` (or a merge the user asks for). Every skill that writes files works in its own worktree beside the repository, `../home-assistant-addon-meal-<name>`, on its own branch from `main`:

| Skill | Worktree `<name>` | Branch | Lands on `main` |
|---|---|---|---|
| `/feature` | `NNNN` | `feature/NNNN-slug` | the user merges |
| `/bugfix` | `bugfix-<date>` | `bugfix/<date>`; the fixers' `fix/BUG-NNN-slug` branch from it | the run fast-forwards `main` at the end |
| `/release` | `release-<date>` | `release/<date>` | the skill fast-forwards `main` at the end |
| `/feedback` | `feedback-<date>` | `feedback/<date>` | the user merges after looking through it |
| `/addon-review` | `review-<date>` | `review/<date>` | the user merges after looking through it |

Subagents get that worktree as their repository root; agents started with `isolation: "worktree"` get their own under `.claude/worktrees/` and branch from the base named in their prompt, never from whatever the main checkout has. Take new bug, feature and decision numbers from `python tools/next_number.py bug|feature|decision`, which counts every local branch and worktree; before a branch lands on `main`, check again and renumber a clash. A session removes its worktree and branch once the branch is merged (`git worktree remove`, `git branch -d`).

## Language convention

- **English:** code, identifiers, comments, docstrings, commit messages, developer docs (this file, `.docs/`, root `README.md`), each add-on's `CHANGELOG.md` (UI labels in it stay German, as they appear in the app), dev-facing CLI output of `app/importer.py`.
- **German:** everything a user sees: UI text in `app/static/index.html`, error messages returned by the API (`HTTPException` details, `RuntimeError`s raised in the importer, since they reach the UI), add-on `name`/`description`/`panel_title`, `translations/de.yaml` (`en.yaml` mirrors it in English), each add-on's `DOCS.md`, category and unit names.
- Request validation errors are translated centrally (`validation.py`, registered in `main.py`; `FIELD_LABELS` in `models.py`); add a label for every new request field.
- The LLM system prompts and tool schemas (`importer.py`, the tracker's `llm.py`) stay German on purpose (they steer German output). See [0002](.docs/decisions/0002-language.md).

## Layout

```
repository.yaml            HA add-on repository manifest
LICENSE                    MIT
pyproject.toml             ruff settings for the whole repository (CI runs `ruff check .`; 0061)
tools/                     lock-requirements.sh: regenerates the lock files of both add-ons in Docker (0047);
                           check_base_image.py: newer HA base image releases (weekly audit); requirements-lint.txt: ruff (0061);
                           bls.py: the tracker's foods.json and bls.json.gz from the BLS Excel file (0079, 0080)
                           sync_shared.py: copies shared/ into both add-ons, --check in CI (0087)
                           next_number.py: the next free bug, feature or decision number across all branches and worktrees (0097)
shared/                    the one source of the files both add-ons share, paths as in an add-on folder (app/..., tests/...; 0087)
.features/                 one folder per feature: request, analysis, test plan, implementation, verification (0088)
.bugs/                     known bugs, one file per bug, index in README.md; fixed with /bugfix
.claude/                   agents/ (feature-analyst, feature-qa, feature-verifier, bug-fixer), skills/ (feature, bugfix, release, addon-review, feedback)
blueprints/                HA automation blueprints using the sensors (essensplaner/, ernaehrungstagebuch/; imported by URL from GitHub)
screenshots/               README screenshots (sample data, 390 px phone viewport at 2x), written by `pytest -m screenshots` (0061)
meal_planner/
  config.yaml              add-on manifest (slug, ingress, options schema, version)
  Dockerfile, build.yaml, apparmor.txt   HA's Python base image per architecture, AppArmor profile (0056)
  requirements.in (direct dependencies, pinned; yt-dlp not, 0024), requirements-dev.in (adds pytest), requirements-ui.in (adds Playwright);
  requirements.txt / -dev.txt / -ui.txt are generated from them by tools/lock-requirements.sh (all packages pinned, image ones hashed; 0047, 0061)
  pytest.ini
  DOCS.md                  shown in HA's Documentation tab (German)
  CHANGELOG.md             shown in HA's changelog, one section per version, split into Features and Fixes (English; written by /release)
  translations/de.yaml     option labels in the HA config UI (German; en.yaml the same in English)
  icon.png, logo.png       shown in the add-on store
  app/main.py              FastAPI app assembly: lifespan (folders, init_db, background tasks), middlewares, routers (0049)
  app/config.py            options (/data/options.json, env for the importer), data paths, db.DB
  app/schema.py            SCHEMA, MIGRATIONS, init_db
  app/models.py            Pydantic request models, FIELD_LABELS (ProductIn comes from the shared product_data.py)
  app/state.py             all singletons, read as state.X at call time (partner, to-do sync, sensors, jobs); state.build() makes them,
                           tests patch them there (0084)
  app/recipes.py, plan.py, shopping.py, recipe_collections.py, backup.py, nutrition.py, jobs.py, product_store.py, tracker_bridge.py
                           services the routes call: rules and SQL, given the connection (0084)
  app/routes/              one APIRouter per area: validation, HTTP errors, the transaction; routes/link.py: api/link/* for the other add-on only
  app/guard.py             request size limits, CSP and nosniff on every answer (shared; 0082)
  app/db.py, off.py        SQLite + migration runner; Open Food Facts + EAN check, drafts from outside input checked (shared files, see below; 0057)
  app/product_data.py      ProductIn, product pictures (Open Food Facts hosts only) and rows (shared; 0084)
  app/validation.py        German request validation errors (shared; 0084)
  app/claude.py            Claude calls: one client, calls at once, per-person budget (shared; 0050), model and effort per purpose (0051, 0052)
  app/claude_calls.py      log of every Claude call with tokens and list-price cost, the KI-Nutzung page (shared; 0051)
  app/importer.py          Instagram/web page fetch + Claude extraction; also a standalone CLI
  app/share.py             imports links shared to HA from the Companion app (mobile_app.share)
  app/updater.py           keeps yt-dlp current inside the running add-on
  app/todo_sync.py         two-way sync of the shopping list with an HA to-do list
  app/similar.py           suggestions of probably identical ingredient names
  app/tidy.py              older recipes' ingredients with today's rules: proposal, saving with links carried over, bulk run (0068)
  app/duplicates.py        recipes that are probably the same: title or ingredients (0068)
  app/batches.py           the bulk runs through the Message Batches API, kept in settings across restarts (0070)
  app/names.py             name_key(): the one way ingredient and item names are compared (0063)
  app/ideas.py             what to cook: suggestion ranking, recipes for what is at home, filling a week, swapping (0064)
  app/household.py         the household size (how many eat per meal), meal prep's shares, the default servings (the recipe's; 0074, 0078)
  app/products.py          recipe nutrition from ingredients (Open Food Facts is in off.py)
  app/categories.py        automatic categories: the editor on saving, items added to the list by hand sorted in later (0076, 0077)
  app/ha_sensors.py        today's and tomorrow's meals as HA sensors
  app/timers.py            cooking timers kept on the server too; an HA event when one ends (0062)
  app/ha_states.py         sensors as MQTT entities with the Mosquitto add-on, else REST states; Publisher, the sensor loop (shared; 0055, 0084)
  app/link.py              finds the other add-on through the Supervisor, calls it (same file in both add-ons; 0042)
  app/static/              frontend: index.html, css/base.css (shared) + css/app.css, js/ (ES modules, no build step), media/awake.mp4 (0076)
  tests/                   pytest suite (not shipped in the image)
nutrition_tracker/         same files as above (config.yaml, Dockerfile, build.yaml, apparmor.txt, DOCS.md, CHANGELOG.md, translations/, tests/)
  app/main.py, config.py, schema.py, models.py, state.py, routes/   as in the Essensplaner (0049)
  app/persons.py           the person from the ingress headers (the Person dependency)
  app/catalog.py, diary.py, recipes.py, nutrition.py, profiles.py, planner.py, sensor_feed.py, backup.py   services the routes call
  app/products.py          values of an amount (Open Food Facts is in off.py)
  app/foods.json           the general foods without barcode (BLS 4.0 values, CC BY 4.0; other names after "/"), added as products and kept up to date at every start (0079, 0081)
  app/bls.py, bls.json.gz  the whole Bundeslebensmittelschlüssel as a search source; a pick becomes a product (0080)
  app/llm.py               Claude: package photos, barcode photos, generic food estimates
  app/ha_sensors.py        each person's day as HA sensors, opt-in (0043)
  app/static/              frontend: store.js (offline copy and queue), views overview, diary, add (dialog and search), entry-form (amount, items, quick entry), recipes, report, products, profile
```

## Shared files

Each add-on is built from its own folder, so code both need is copied, byte-identical, into both and committed there. The one source is [shared/](shared/), whose paths mirror an add-on folder: `app/claude.py`, `app/claude_calls.py`, `app/routes/usage.py`, `app/db.py`, `app/guard.py`, `app/ha_states.py`, `app/link.py`, `app/off.py`, `app/product_data.py`, `app/validation.py`, `css/base.css`, `js/api.js`, `js/format.js`, `js/icons.js`, `js/photos.js`, `js/product-form.js`, `js/recipe-form.js`, `js/theme.js`, `js/ui.js`, `js/views/usage.js`, and `tests/test_claude.py`, `test_claude_calls.py`, `test_db.py`, `test_guard.py`, `test_ha_states.py`, `test_link.py`, `test_off.py`, `test_product_data.py`, `test_shared.py` and their helper `open_food_facts.py`. **Edit them in `shared/`, never in an add-on**, then run `python tools/sync_shared.py` from the repository root: it copies every changed file into `meal_planner/` and `nutrition_tracker/` (it refuses to overwrite a copy changed after its source: `--from <add-on>` takes that add-on's copies into `shared/` first, `--force` overwrites). A new shared file is added by putting it into `shared/`. `tests/test_shared.py` takes its list from `shared/` and fails in either add-on's suite when a copy differs; CI also runs `python tools/sync_shared.py --check` ([0049](.docs/decisions/0049-module-split-and-shared-files.md), [0087](.docs/decisions/0087-shared-source-folder.md)). A change to a shipped shared file (under `app/`) is a change of both add-ons (`both` in its `Changelog-` line). Code that differs per add-on stays out of them (e.g. `core.js` keeps the app's state, passes what differs to `ui.js`'s `createRenderer()` and re-exports `ui.js`; `app.css` holds each app's own rules on top of `base.css`; `product-form.js` takes the app's parts through `setProductHooks`). Something both apps do should look and work the same: build it from the shared parts ([0076](.docs/decisions/0076-shared-ui-and-recipe-editor.md)).

## Home Assistant rules

- **Never change `slug`** (`meal_planner`, `nutrition_tracker`) once installed: HA ties `/data` to it, so a new slug means losing the database.
- **Don't bump `version` or edit `CHANGELOG.md` with a change**: only `/release` does ([0099](.docs/decisions/0099-one-release-for-all-changes.md)), once for everything since the last published version; HA gets nothing before that. A release with new features bumps the minor number (0.27.x → 0.28.0); only fixes, polish and internals bump the patch number. Its CHANGELOG section has `### Features` and `### Fixes`; `tests/test_addon.py` checks that version and CHANGELOG match.
- **Every commit that changes what an add-on ships carries its CHANGELOG text** as one or more lines in the commit message, unwrapped: `Changelog-Feature(<add-on>): …` for something new, `Changelog-Fix(<add-on>): …` for fixes, polish and internals (text starting with "Internal:"). `<add-on>` is `meal_planner`, `nutrition_tracker` or `both`. English, for users, with German UI labels. If several commits make one change, one of them carries the line.
- The UI runs behind **ingress** under a dynamic path prefix: always use **relative** URLs (`api/...`, `thumbs/...`), never leading `/`.
- Persistent data lives in `/data` (`meal_planner.db` or `nutrition_tracker.db`, `thumbs/`); it is included in HA backups. Add-on options arrive in `/data/options.json`. Write pictures with `product_data.write_picture` (whole or not at all, removed with a rolled-back `tx()`; [0085](.docs/decisions/0085-review-backend-hardening.md)).
- Errors shown to users: the app's own German messages; anything else (library text, English, internals) through `claude.error_text(e)`, which logs it and shows a short German note (0085).
- Schema changes: append a step to `MIGRATIONS` in `schema.py` (versioned via `PRAGMA user_version`, one transaction per step, backup before migrating; [0025](.docs/decisions/0025-versioned-migrations.md)). Never change or reorder released migrations; don't edit existing `SCHEMA` tables, only add new ones. Add a test to `tests/test_migrations.py`. The tracker has the same mechanism (`app/db.py` runs both; its generic tests are `tests/test_db.py`).

## Running locally

```sh
cd meal_planner
pip install -r requirements-dev.txt
ANTHROPIC_API_KEY=... uvicorn app.main:app --port 8099   # outside HA; data goes to ./ (gitignored) or $MEAL_PLANNER_DATA
python -m app.importer "https://www.instagram.com/reel/XXXX/"   # test the import pipeline alone (also web URLs)

cd nutrition_tracker
uvicorn app.main:app --port 8100   # data in ./ or $NUTRITION_TRACKER_DATA; without ingress headers everything belongs to the person "Ich"
```

## Tests

```sh
cd meal_planner
pytest              # offline: API, shopping rules, importer, frontend static checks (about half a minute)
pytest -m ui        # opt-in browser tests (pip install -r requirements-ui.txt; uses installed Edge, or UI_BROWSER_CHANNEL="" + `playwright install chromium`)
pytest -m screenshots  # rewrites ../screenshots/ with sample data (needs what -m ui needs)
pytest -m live      # opt-in, calls the real Anthropic API (needs ANTHROPIC_API_KEY, costs money)

cd nutrition_tracker
pytest              # offline: API, products, frontend static checks
pytest -m ui        # browser tests, as above
```

- Every behaviour change comes with tests. API behaviour goes in `tests/test_api.py`, pure shopping rules in `tests/test_shopping_logic.py`, import logic in `tests/test_importer.py`, user flows in `tests/test_ui.py`. Run `pytest -m ui` after frontend changes.
- `tests/conftest.py` isolates each test (temp DB via `db.DB`: a copy of a template that `schema.init_db()` builds once per run; API tests don't run the lifespan) and **blocks network and LLM calls** (any `requests` call and any socket to a host other than localhost fail the test); stub `importer.extract_recipe`, `fetch_page`, `fetch_caption` etc. explicitly with `monkeypatch`. In the tracker, `products.requests.get` and `llm.call_tool` are blocked; the `client` fixture sends the ingress headers of a person "Anna", `ben` those of a second person. In both add-ons the clients come from the ingress address (`link.INGRESS_IP`): inside HA (`SUPERVISOR_TOKEN` set) every other caller gets 403 ([0044](.docs/decisions/0044-security-boundaries.md)).
- Tests are not part of the Docker image (`Dockerfile` copies only `app/`).
- Pure frontend functions get table-driven tests in `tests/test_ui.py` (the `js` fixture imports a module in a page of the running app; [0063](.docs/decisions/0063-internals.md)).
- New tables: declare foreign keys (they are enforced); a new `*_id` column in an existing table goes into `schema.REFERENCES` (or `OUTSIDE_REFERENCES`), which `tests/test_references.py` checks.
- Lint: `ruff check .` from the repository root (`pip install -r tools/requirements-lint.txt`); CI runs it ([0061](.docs/decisions/0061-repository-upkeep.md)).
- Deprecation warnings fail the tests (`filterwarnings` in `pytest.ini`): fix our call, or add a narrow `ignore` for a third-party package there ([0060](.docs/decisions/0060-outside-services-and-dependencies.md)).
- Dependencies: change pins in `requirements*.in`, then run `tools/lock-requirements.sh` (Docker); `tests/test_addon.py` fails if a lock file is stale. [.github/workflows/audit.yml](.github/workflows/audit.yml) runs `pip-audit` weekly and on requirement changes ([0047](.docs/decisions/0047-locked-dependencies.md)).
- CI ([.github/workflows/tests.yml](.github/workflows/tests.yml)) runs `ruff check .`, `pytest` under `coverage` (fails below 93 % / 92 %) and `pytest -m ui` (Chromium, `UI_BROWSER_CHANNEL=""`) for both add-ons on every push and pull request, plus the add-on linter and a `docker build` whose image must answer `api/health`. Live tests stay local. On `main`, [.github/workflows/publish.yml](.github/workflows/publish.yml) builds both add-ons for every architecture and pushes them to GHCR, which HA downloads (`image:` in `config.yaml`; a version is published once, [0070](.docs/decisions/0070-batch-api-and-prebuilt-images.md)).

## Frontend conventions

See [0012](.docs/decisions/0012-frontend-modules.md).

- Build markup with the `html` tag from `js/format.js`; it escapes interpolations. Never concatenate user data into markup strings; `raw()` only for constant markup.
- No inline `on…=` handlers. Use `data-act` / `data-change` / `data-input` / `data-enter` / `data-toggle` with a handler registered via `on(name, (el, event) => …)`; pass arguments as `data-*` attributes.
- Views register with `registerView(tab, fn)` and are imported in `js/app.js`.
- Re-renders replace `#app`; don't redraw an input the user is typing in (see search in `collections.js`).
- Something clickable is a `<button>`; a card that contains buttons gets `role="button"`, `tabindex="0"` and `data-enter` like its `data-act`. Sheets, questions and subpages each hold one history entry, so the back gesture closes them (`ui.js`, [0058](.docs/decisions/0058-back-gesture-and-accessibility.md)); open them with `openDialog()`/`ask()` and change pages through `render()`, never with `history` directly.
- An action that waits for the server runs through `once(el, fn)` from `ui.js`: no second tap, and after 300 ms a spinner with `aria-busy` ([0098](.docs/decisions/0098-busy-state-on-slow-actions.md)). Something in progress shows `spinner()`; the clock icon (`icon('pending')`) only marks what is queued and not sent yet.
- Look ([0019](.docs/decisions/0019-visual-system.md)): colors only via HA theme variables, defined in `css/base.css` (no hard-coded colors), icons via `icon(name)` from `js/icons.js` (add MDI paths there; no emojis), buttons `.btn` / `.btn.secondary` / `.icon-btn` with `aria-label` when icon-only. No `confirm()`/`alert()`: use `ask()` and `toast()` from `core.js`; prefer undo via `toast(…, {action: 'Rückgängig'})` over asking ([0020](.docs/decisions/0020-screen-redesign.md)).

## Docs upkeep

- Record a new architectural or product decision as `.docs/decisions/NNNN-title.md` (next free number, format as in existing ones). Don't rewrite old decisions; supersede them. A feature's decision links its `.features/` folder.
- Keep `.docs/architecture.md` in sync when the data model, API or HA integration changes.
- Move items out of `.docs/backlog.md` when done.

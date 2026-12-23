# BUG-001 — Requests that are refused still use up the daily Claude limit

- **Add-on:** both (mainly Essensplaner)
- **Severity:** medium
- **Status:** fixed in both Essensplaner 0.42.5 / Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-IMP-032 (in .tests/essensplaner/01-import.md), X-INST-008 (in .tests/cross-cutting/01-installation-and-config.md)

## What happens
Every request to a Claude route counts one action towards `claude_daily_limit` (and the 10-per-minute window) before the route checks anything. A request that is then refused without asking Claude still uses up an action: an empty import, a link that is already saved (409; the dialog asks „Trotzdem noch einmal importieren?“, so a cancelled duplicate costs one action and a confirmed one costs two), a body that fails validation (422, e.g. a link without `https://`, see BUG-009), facts for a recipe id that does not exist (404), and every attempt without an API key.

## Steps to reproduce
1. Set `claude_daily_limit: 3`, have one link already imported.
2. In „Rezept hinzufügen“ paste the saved link → **Importieren** → answer **Abbrechen**.
3. `POST api/imports` with `{}` (400 „Link, Beschreibungstext oder Foto nötig“).
4. `POST api/recipes/999/facts` (404).
5. Import a new link.

## Expected
Steps 2–4 cost nothing; step 5 imports. Decision 0050: "A refused one is not counted. A failed one is." A request refused by the add-on's own checks is a refused one, not a failed Claude call.

Actual: step 5 answers 429 „Für heute sind die 3 Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“

## Cause
`meal_planner/app/routes/imports.py:12-14` — the budget is a route dependency:
```python
def claude_action(request: Request):
    claude.spend_or_429(person_of(request))
```
FastAPI runs `dependencies=[Depends(claude_action)]` before the handler and before it raises the body's validation errors, so:
- `imports.py:72-74` (`POST api/imports`) and `imports.py:35-39` (`POST api/recipes/import`) spend first, then call `check_import()` (`imports.py:21-25`), which raises 400 (empty) or 409 (duplicate).
- `imports.py:46-49` (`POST api/recipes/{rid}/facts`) spends, then `get_recipe(rid)` raises 404.
- Without a key, `shared/app/claude.py:162` (`spend_or_429`) has counted before `shared/app/claude.py:230-231` (`call_tool`) raises „Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen“. The count stays in `claude_usage` for the day, also after the key is added.
- The same dependency guards `routes/cleanup.py:12` (`api/recipes/tidy`) and `routes/products.py:72,84` (`api/products/read`, `/barcode`); there only validation errors and the missing key are affected.

**Tracker side:** `nutrition_tracker/app/routes/products.py:19-21` has the same `claude_action` dependency on `api/products/read` (117), `/barcode` (129) and `/estimate` (141). It has no duplicate/empty check after the dependency, so only the smaller cases apply: 422 validation errors and attempts without a key. The tracker's UI hides „allgemein schätzen“ without a key (`static/js/views/add.js:193`, `me.llm`), so in practice it is mostly an Essensplaner problem.

`meal_planner/tests/test_api.py::test_claude_actions_are_capped_per_person` only checks that a used-up limit refuses; nothing asserts that refused requests are counted.

## Fix idea
- Essensplaner: drop the dependency on the import routes and spend inside the handler after the checks: `check_import(b)` first, then `claude.spend_or_429(person_of(request))`; for facts, `get_recipe(rid)` first. Validation errors then come before spending automatically (the handler only runs with a valid body).
- In `claude_action`/`spend_or_429`, or a small helper `claude.require_key()`, refuse with the missing-key message (e.g. 503 or 422 with „Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen“) before counting. As `claude.py` is shared, do it in `shared/app/claude.py` and run `python tools/sync_shared.py`.
- Tracker: the same order in `routes/products.py` (spend inside the handlers, or keep the dependency but make it a no-key check only).
- Tests in `meal_planner/tests/test_api.py`: with `DAILY_LIMIT = 1`, a 400, a 409, a 422 (`url` without scheme) and a facts 404 leave `claude.used_today(...) == 0` and the next import works; without `ANTHROPIC_API_KEY`, the import answers the key message and counts nothing. Same for the tracker in `nutrition_tracker/tests/test_api.py` (422 and no key). Shared helper test in `shared/tests/test_claude.py`.
- Release: patch bump of both add-ons (`config.yaml`) with a CHANGELOG entry each if `shared/app/claude.py` changes; otherwise the Essensplaner (and the tracker if its route changes).

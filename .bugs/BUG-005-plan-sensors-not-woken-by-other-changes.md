# BUG-005 — Plan sensors lag up to 10 minutes after changes outside api/plan and api/recipes

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-HA-004 (in .tests/essensplaner/10-ha-sensors-and-blueprints.md)

## What happens
The sensors `sensor.essensplaner_heute`/`_morgen` are republished right away only after a request under `api/plan` or `api/recipes`. Other changes that alter what they show are published at the next periodic run, up to 10 minutes later: restoring a backup (the whole plan changes), merging/renaming ingredients (names in `frozen`/`meat_fish`), changing an item's category on the shopping list (it changes the category in the recipes, and so `frozen`/`meat_fish`), and the bulk tidy or a batch result that rewrites recipe ingredients in the background.

## Steps to reproduce
1. Plan a recipe for today with an ingredient „Hähnchen“ in „Fleisch & Fisch“; the sensor attribute `meat_fish` lists it.
2. On the Einkaufsliste change „Hähnchen“ to „Sonstiges“ (or restore a backup with another plan).
3. Look at the sensor in HA → Entwicklerwerkzeuge → Zustände.

## Expected
The sensor follows within seconds, as after a change in the planner (DOCS.md: „nach jeder Änderung im Planer“).

Actual: it shows the old values for up to 10 minutes (`ha_states.PUBLISH_S = 600`).

## Cause
`meal_planner/app/main.py:118-119` (middleware `revalidate_static`) wakes the sensors only by path:
```python
if state.sensors and request.url.path.startswith(("/api/plan", "/api/recipes")):
    state.sensors.changed()
```
Missed paths include `/api/backup` (routes/backup.py:25), `/api/ingredients/merge`, `/api/shopping/item` (category → `categories.set_category`, which rewrites recipe ingredients), `/api/tidy`, `/api/household`. Background work (`state.tidier`, `state.batches.check` via `main.py:65-73`) never wakes them at all.

## Fix idea
Wake the sensors after every successful non-GET API request, like `state.todo.changed()` just above (`main.py:116-117`); a publish is two cheap SQL reads and an MQTT batch, and the publisher coalesces wakes. Also call `state.sensors.changed()` (if set) where the tidy run and the batch results save recipes. Mention in DOCS.md that the sensors follow every change.
- Test in `meal_planner/tests/test_api.py`: with a fake sensors object in `state.sensors`, `POST api/ingredients/merge`, `PUT api/shopping/item` with a category and `POST api/backup` each call `changed()`.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.

# BUG-050 — Switching the plan sensors off leaves the MQTT entities when the Supervisor's MQTT service errs at start

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.42.6 / Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-003)
- **Test cases:** MP-HA-009 in .tests/essensplaner/10-ha-sensors-and-blueprints.md

## What happens
With the option `plan_sensors` switched off, the next start removes both sensors once and remembers that in `settings` (`plan_sensors_removed`), BUG-003. To pick MQTT or REST, `States` asks the Supervisor for its MQTT service. Any error answer (4xx or 5xx, e.g. while the Supervisor or Mosquitto is still starting after a host reboot) is taken as "no broker": the code deletes the plain REST states instead, a 404 counts as success, and the "removed" flag is set. The retained MQTT discovery configs stay on the broker, so the entities `sensor.essensplaner_heute` / `_morgen` stay in HA with their last, stale plan, and no later start tries again (the flag is set).

Rare: it needs the option switched off and an error answer from `GET /services/mqtt` exactly at that start. A network error (exception) is handled correctly (logged, tried again at the next start).

Also: no test checks that the lifespan calls `ha_sensors.switched_on()` when the option is on. `tests/test_share.py::test_listener_starts_only_inside_ha` replaces `PlanSensors` and `remove_once` but not `switched_on`, and asserts nothing about it; removing the call from `main.py` would break "switch off again removes them again" without a failing test.

## Steps to reproduce
1. Mosquitto installed, `plan_sensors` on: the two MQTT entities exist.
2. Set „Plan als Sensoren“ off; restart the add-on while `GET http://supervisor/services/mqtt` answers 400 or 503 (simulate in a test with `find_broker` answering as `broker()` does for such a status, i.e. `None`).
3. Restart the add-on again with the Supervisor working.

## Expected
The entities are removed after step 3 at the latest. An error answer from the Supervisor is not taken as a successful removal.

## Cause
`shared/app/ha_states.py:71-78`, `broker()` turns every error status into "no broker":
```python
r = requests.get(f"{SUPERVISOR}/services/mqtt", ...)
if r.status_code >= 400:
    return None
```
`States.current()` (`ha_states.py:169-183`) then uses `RestStates`, whose `delete()` accepts 404 (`ha_states.py:55-58`). `meal_planner/app/ha_sensors.py:74-88` (`remove_once`) sees no exception and sets the flag:
```python
q("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", REMOVED_KEY, "1")
```
The Supervisor answers 400 when no MQTT service is provided, which is the normal "no Mosquitto" case, so `broker()` cannot tell it from a temporary error by the status class alone.

The lifespan call: `meal_planner/app/main.py:46-47`:
```python
if config.OPTS.get("plan_sensors", True):
    ha_sensors.switched_on()
```

## Fix idea
- In `remove_once`, send the empty retained MQTT configs whenever a broker is known, and only set the flag when the way used was certain: e.g. treat only a 400 from `services/mqtt` as "no broker" and raise on 5xx (so `remove_once` logs and retries at the next start), or in `remove_once` delete both ways (REST states, and the MQTT topics if `broker()` returns one) and don't set the flag when `broker()` failed with anything but 400.
- Tests: `meal_planner/tests/test_ha_sensors.py`, `find_broker` failing with a 503-like answer → the flag is not set and the next call with a broker sends the empty configs; `tests/test_share.py::test_listener_starts_only_inside_ha` (or a new lifespan test) also records `switched_on` and asserts it runs with the option on and not with it off. If `broker()` changes, `shared/tests/test_ha_states.py` too.
- Release: patch bump of the Essensplaner with a CHANGELOG entry; if `shared/app/ha_states.py` changes, both add-ons.

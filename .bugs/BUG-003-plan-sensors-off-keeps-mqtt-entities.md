# BUG-003 — Switching `plan_sensors` off leaves stale sensors in Home Assistant

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-HA-009 (in .tests/essensplaner/10-ha-sensors-and-blueprints.md)

## What happens
With the Mosquitto add-on, `sensor.essensplaner_heute` and `sensor.essensplaner_morgen` are retained MQTT entities. After the option `plan_sensors` is switched off and the add-on restarted, nothing removes them: they stay in HA with the last published meals, which become wrong from the next day on (automations and blueprints keep reading them). Without Mosquitto (REST states) they also stay with the old value until HA itself restarts.

## Steps to reproduce
1. Mosquitto installed; `plan_sensors` on; plan a meal for today; the sensor shows it.
2. Set `plan_sensors` off, restart the add-on.
3. Next day, look at `sensor.essensplaner_heute`.

## Expected
Switching the option off removes both entities (empty retained config, decision 0055 "Deleting … sends empty retained messages. HA then removes the entity"), or, with REST states, deletes the states.

Actual: they keep yesterday's state; they can only be removed by hand on the MQTT device page.

## Cause
`meal_planner/app/main.py:45-47` only starts the publisher when the option is on; there is no `else`:
```python
if config.OPTS.get("plan_sensors", True):
    state.sensors = ha_sensors.PlanSensors(token, plan_of_day)
    tasks.append(asyncio.create_task(state.sensors.run()))
```
`meal_planner/app/ha_sensors.py` (`PlanSensors`, lines 40-66) has no delete path, and nothing in the Essensplaner calls `States.delete` (`shared/app/ha_states.py:188-189`, MQTT `delete` at 132-135). The tracker does this for a person who switches off (`nutrition_tracker/app/ha_sensors.py:107`).

## Fix idea
In the lifespan, when `plan_sensors` is off and `SUPERVISOR_TOKEN` is set, run once in a thread: `states = ha_states.States(token, "essensplaner")`, then `states.delete(f"sensor.essensplaner_{key}")` for `key, _ in ha_sensors.DAYS` (a small `ha_sensors.remove(token)` function), errors only logged. Deleting what isn't there is harmless (empty retained message / REST 404); to avoid doing it on every start, remember in `settings` that they were removed.
- Tests in `meal_planner/tests/test_ha_sensors.py` (or the existing sensor tests in `test_api.py`): with a fake `States`, the removal deletes both entity ids; the lifespan with `plan_sensors: false` calls it and starts no publisher.
- Docs: DOCS.md „Plan in Home Assistant“: switching off removes the sensors.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.

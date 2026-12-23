# BUG-049 — The plan sensors publish once per change, back to back during a bulk run

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.42.6 / Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-005)
- **Test cases:** none yet (closest: MP-HA-004 in .tests/essensplaner/10-ha-sensors-and-blueprints.md)

## What happens
Since the fix of BUG-005 (0.42.5) every successful non-GET API request wakes the plan sensors (`sensor.essensplaner_heute` / `_morgen`), and so does every recipe saved by the bulk tidy run or a tidy batch's results. There is no debounce and no minimum time between two publishes: the loop publishes as soon as it is woken. Wakes that arrive *during* a publish coalesce into one more publish, so the rate is limited only by how long one publish takes (two SQL reads plus one MQTT connection with `publish.multiple`, or two REST POSTs; tens to a few hundred ms), not by a tick. The 60 s `CHECK_S` tick applies only when nothing wakes the loop.

In practice:
- Ticking off ten items on the shopping list, or any other burst of taps, publishes the unchanged plan ten times (one MQTT connection or two REST calls each).
- A tidy batch's results are saved in one loop (`batches.tidy_apply`), one `tidy.save()` per recipe: the sensors publish back to back for the whole time the loop runs, i.e. up to one publish per saved recipe.
- The bulk tidy run "now" saves one recipe every few seconds (one Claude call each): one publish per recipe.

Nothing visible goes wrong: HA records no state change when state and attributes are equal. The cost is broker/API traffic and, in REST mode, HA API calls; no user-facing effect, hence low (it may be closed as `not a bug?` if that traffic is acceptable).

## Steps to reproduce
1. Mosquitto installed; `plan_sensors` on. Watch the broker (e.g. `mosquitto_sub -v -t 'essensplaner/#'`) or the add-on's MQTT connections.
2. Tick off ten items on the shopping list quickly, or let a tidy batch for many recipes finish.
3. Count the publishes of `essensplaner/essensplaner_heute/state`.

## Expected
At most one publish per short window (e.g. 2–5 s) after a burst of changes; the plan in HA still follows within seconds.

## Cause
`meal_planner/app/main.py:111-124` (`revalidate_static`) wakes the sensors after every non-GET answer below 400:
```python
if state.sensors:
    state.sensors.changed()  # so may the plan sensors (backup, merged names, categories); wakes coalesce
```
`meal_planner/app/tidy.py:82-83` does the same after each saved recipe (called per recipe from `Tidier.run`, `tidy.py` and `batches.tidy_apply`, `batches.py:77-87`). The loop in the shared `shared/app/ha_states.py:231-247` (`Publisher.run`) publishes on every wake without waiting:
```python
self.wake.clear()  # before publishing: a change meanwhile wakes the next round
...
if woken or await asyncio.to_thread(self.due, published):
    await asyncio.to_thread(self.publish)
```
"Wakes coalesce" only holds for wakes during one publish.

## Fix idea
- In `Publisher.run`, after being woken, wait a short settle time (e.g. `SETTLE_S = 2`) and clear the event again before publishing, so a burst becomes one publish; or skip a woken publish when the last one is less than `SETTLE_S` ago and wait the rest. Optionally skip the publish when the computed states equal the last published ones (the tracker's sensors would profit too, as `Publisher` is shared).
- Tests: `shared/tests/test_ha_states.py` (or `meal_planner/tests/test_ha_sensors.py`), ten `changed()` calls in quick succession lead to one or two publishes; a single change still publishes within the settle time.
- Release: shared file `app/ha_states.py` changes → patch bump of both add-ons with CHANGELOG entries.

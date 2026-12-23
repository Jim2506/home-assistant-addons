"""Today's and tomorrow's meals as Home Assistant sensors (decision 0031).

sensor.essensplaner_heute / sensor.essensplaner_morgen: state = the planned titles ("Nichts
geplant" if none), attribute "meals" = [{title, meal, servings, leftover, frozen, meat_fish, thaw}].
"frozen" / "meat_fish" (also per day, without duplicates): ingredients of the categories
"Tiefkühl" and "Fleisch & Fisch" of the meals cooked that day, for a reminder to thaw them
(blueprints/, decision 0032). "thaw": ingredients marked in the planner as being in the freezer
for that meal (decision 0036). For dashboard cards, morning announcements and automations.

With the Mosquitto add-on they are MQTT entities on the device "Essensplaner" (app/ha_states.py,
decision 0055): renamable, kept across HA's restarts. Without it they are set through HA's REST API
(POST /api/states/...); such states are not stored by HA across its own restarts, so every CHECK_S the
loop asks HA whether they are still there and publishes them again if not (decision 0046). Published
also after every change in the planner, when the day changes and every PUBLISH_S.

With the option plan_sensors off, remove_once() deletes both (an empty retained config removes the MQTT
entity) once, so automations don't read a stale plan; remembered in settings until the option is on again.
"""
import contextlib
import logging
from datetime import date, timedelta

from app import ha_states
from app.db import q

PUBLISH_S, CHECK_S = ha_states.PUBLISH_S, ha_states.CHECK_S
STATE_MAX = 255  # HA limit for a state
DAYS = (("heute", 0), ("morgen", 1))
DEVICE = {"identifiers": ["essensplaner"], "name": "Essensplaner", "model": "Home Assistant add-on"}
log = logging.getLogger("meal_planner.sensors")
REMOVED_KEY = "plan_sensors_removed"  # settings: the sensors were removed after switching them off


def sensor_state(meals):
    """meals: [{title, meal, servings, leftover, frozen?, meat_fish?, thaw?}] of one day -> (state, attributes)."""
    titles = [m["title"] for m in meals]
    state = ", ".join(titles) if titles else "Nichts geplant"
    if len(state) > STATE_MAX:
        state = state[: STATE_MAX - 1] + "…"
    merged = lambda key: list(dict.fromkeys(n for m in meals for n in m.get(key, ())))
    return state, {"meals": meals, "count": len(meals), "frozen": merged("frozen"), "meat_fish": merged("meat_fish"),
                   "thaw": merged("thaw")}


class PlanSensors(ha_states.Publisher):
    """read_day(date) -> meals of that day. states: ha_states.States (MQTT or REST); post(entity_id, body) and
    exists(entity_id) replace its methods (tests)."""

    what = "plan sensors"

    def __init__(self, token, read_day, post=None, today=date.today, interval_s=PUBLISH_S, exists=None, check_s=CHECK_S,
                 states=None):
        super().__init__(interval_s, check_s, today, log)
        self.read_day = read_day
        self.states = states or ha_states.States(token, "essensplaner")
        self.post = post or self.states.post
        self.exists = exists or self.states.exists
        self.batch = contextlib.nullcontext if post else self.states.batch

    def due(self, published):
        """Also True if HA lost the states (restarted)."""
        return super().due(published) or not self.exists("sensor.essensplaner_heute")

    def publish(self):
        with self.batch():
            for key, offset in DAYS:
                day = self.today() + timedelta(days=offset)
                state, attributes = sensor_state(self.read_day(day))
                self.post(f"sensor.essensplaner_{key}", {"state": state, "attributes": {
                    **attributes, "date": day.isoformat(), "friendly_name": f"Essensplaner {key}",
                    "icon": "mdi:silverware-fork-knife"}, "name": key.capitalize(), "device": DEVICE})


def remove_once(token, states=None):
    """plan_sensors off: removes both sensors from HA, unless already done since they were last on. A failure
    (HA not reachable, or the Supervisor not saying whether there is an MQTT broker: BUG-050) is logged and tried
    again at the next start. states: ha_states.States (tests)."""
    if q("SELECT 1 FROM settings WHERE key=?", REMOVED_KEY):
        return
    try:
        states = states or ha_states.States(token, "essensplaner")
        way = states.current()
        if not states.answered:
            raise RuntimeError("the Supervisor did not say whether there is an MQTT broker")
        with way.batch():
            for key, _ in DAYS:
                way.delete(f"sensor.essensplaner_{key}")
    except Exception:
        log.exception("removing the plan sensors failed")
        return
    q("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", REMOVED_KEY, "1")
    log.info("plan sensors removed (option plan_sensors off)")


def switched_on():
    """The sensors are published again: switching off later removes them again."""
    q("DELETE FROM settings WHERE key=?", REMOVED_KEY)

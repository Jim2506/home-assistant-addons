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
"""
import asyncio
import contextlib
import logging
import time
from datetime import date, timedelta

from app import ha_states

PUBLISH_S = 600
CHECK_S = 60  # how often HA is asked whether the sensors are still there (gone after its restart)
STATE_MAX = 255  # HA limit for a state
DAYS = (("heute", 0), ("morgen", 1))
DEVICE = {"identifiers": ["essensplaner"], "name": "Essensplaner", "model": "Home Assistant add-on"}
log = logging.getLogger("meal_planner.sensors")


def sensor_state(meals):
    """meals: [{title, meal, servings, leftover, frozen?, meat_fish?, thaw?}] of one day -> (state, attributes)."""
    titles = [m["title"] for m in meals]
    state = ", ".join(titles) if titles else "Nichts geplant"
    if len(state) > STATE_MAX:
        state = state[: STATE_MAX - 1] + "…"
    merged = lambda key: list(dict.fromkeys(n for m in meals for n in m.get(key, ())))
    return state, {"meals": meals, "count": len(meals), "frozen": merged("frozen"), "meat_fish": merged("meat_fish"),
                   "thaw": merged("thaw")}


class PlanSensors:
    """read_day(date) -> meals of that day. states: ha_states.States (MQTT or REST); post(entity_id, body) and
    exists(entity_id) replace its methods (tests)."""

    def __init__(self, token, read_day, post=None, today=date.today, interval_s=PUBLISH_S, exists=None, check_s=CHECK_S,
                 states=None):
        self.read_day, self.today, self.interval_s, self.check_s = read_day, today, interval_s, check_s
        self.states = states or ha_states.States(token, "essensplaner")
        self.post = post or self.states.post
        self.exists = exists or self.states.exists
        self.batch = contextlib.nullcontext if post else self.states.batch
        self.wake = asyncio.Event()
        self.loop = None

    def changed(self):
        """Called after a change in the app (also from worker threads): publish soon."""
        if self.loop:
            self.loop.call_soon_threadsafe(self.wake.set)  # asyncio.Event isn't thread-safe
        else:
            self.wake.set()

    def due(self, published):
        """published: (monotonic time, day) of the last publish, or None. True if HA lost the states
        (restarted), the day changed, or the last publish is PUBLISH_S ago."""
        return (published is None or time.monotonic() - published[0] >= self.interval_s
                or published[1] != self.today() or not self.exists("sensor.essensplaner_heute"))

    def publish(self):
        with self.batch():
            for key, offset in DAYS:
                day = self.today() + timedelta(days=offset)
                state, attributes = sensor_state(self.read_day(day))
                self.post(f"sensor.essensplaner_{key}", {"state": state, "attributes": {
                    **attributes, "date": day.isoformat(), "friendly_name": f"Essensplaner {key}",
                    "icon": "mdi:silverware-fork-knife"}, "name": key.capitalize(), "device": DEVICE})

    async def run(self):
        self.loop = asyncio.get_running_loop()
        published, woken = None, False
        while True:
            self.wake.clear()  # before publishing: a change meanwhile wakes the next round
            try:
                if woken or await asyncio.to_thread(self.due, published):
                    await asyncio.to_thread(self.publish)
                    published = (time.monotonic(), self.today())
            except Exception as e:  # HA restarting: try again at the next check
                log.warning("publishing plan sensors failed: %s", e)
                published = None
            try:
                await asyncio.wait_for(self.wake.wait(), self.check_s)
                woken = True
            except TimeoutError:
                woken = False

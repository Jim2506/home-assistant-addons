"""Today's and tomorrow's meals as Home Assistant sensors (decision 0031).

sensor.essensplaner_heute / sensor.essensplaner_morgen: state = the planned titles ("Nichts
geplant" if none), attribute "meals" = [{title, meal, servings, leftover, frozen, meat_fish, thaw}].
"frozen" / "meat_fish" (also per day, without duplicates): ingredients of the categories
"Tiefkühl" and "Fleisch & Fisch" of the meals cooked that day, for a reminder to thaw them
(blueprints/, decision 0032). "thaw": ingredients marked in the planner as being in the freezer
for that meal (decision 0036). For dashboard cards, morning announcements and automations.

Set through HA's REST API (POST /api/states/...). Such states are not stored by HA across its
own restarts, so they are published again every PUBLISH_S, after every change in the planner
and, with the same interval, shortly after midnight.
"""
import asyncio
import logging
from datetime import date, timedelta

import requests

API = "http://supervisor/core/api"
PUBLISH_S = 600
STATE_MAX = 255  # HA limit for a state
DAYS = (("heute", 0), ("morgen", 1))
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
    """read_day(date) -> meals of that day; post(entity_id, body) sends one state (tests replace it)."""

    def __init__(self, token, read_day, post=None, today=date.today, interval_s=PUBLISH_S):
        self.read_day, self.today, self.interval_s = read_day, today, interval_s
        self.post = post or self.http_post
        self.token = token
        self.wake = asyncio.Event()

    def http_post(self, entity_id, body):
        r = requests.post(f"{API}/states/{entity_id}", json=body, timeout=15,
                          headers={"Authorization": f"Bearer {self.token}"})
        if r.status_code >= 400:
            raise RuntimeError(f"{entity_id}: HTTP {r.status_code} {r.text[:200]}")

    def changed(self):
        """Called after a change in the app: publish soon."""
        self.wake.set()

    def publish(self):
        for key, offset in DAYS:
            day = self.today() + timedelta(days=offset)
            state, attributes = sensor_state(self.read_day(day))
            self.post(f"sensor.essensplaner_{key}", {"state": state, "attributes": {
                **attributes, "date": day.isoformat(), "friendly_name": f"Essensplaner {key}",
                "icon": "mdi:silverware-fork-knife"}})

    async def run(self):
        while True:
            try:
                await asyncio.to_thread(self.publish)
            except Exception as e:  # HA restarting: try again next round
                log.warning("publishing plan sensors failed: %s", e)
            try:
                await asyncio.wait_for(self.wake.wait(), self.interval_s)
            except TimeoutError:
                pass
            self.wake.clear()

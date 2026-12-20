"""The day of a person as Home Assistant sensors (decision 0043), for persons who switched them on.

Per person with key k (from their HA person entity, e.g. person.jona -> "jona", else their name):
sensor.ernaehrung_k_kcal_heute (attributes: goal, remaining, entries, date), _kcal_uebrig, _eiweiss_heute,
_kohlenhydrate_heute, _fett_heute (g), _gewicht (latest weight in kg, with its date and BMI).

HA states can be read by every HA user, so the diary stays private unless a person switches the sensors
on in Profil. With the Mosquitto add-on they are MQTT entities, one device per person ("Ernährung <name>"),
renamable and kept across HA's restarts (app/ha_states.py, decision 0055). Without it they are set
through HA's REST API like the Essensplaner's plan sensors (0031): not stored by HA across its restarts,
so every CHECK_S the loop asks HA whether they are still there and publishes them again if not (decision
0046). Published also after every change, when the day changes and every PUBLISH_S. Switching off
deletes them.
"""
import asyncio
import logging
import re
import threading
import time
from datetime import date, datetime

import requests

from app import ha_states

API = "http://supervisor/core/api"
PUBLISH_S = 600
CHECK_S = 60  # how often HA is asked whether the sensors are still there (gone after its restart)
PREFIX = "sensor.ernaehrung_"
# suffix, name, unit, icon
SENSORS = (
    ("kcal_heute", "kcal heute", "kcal", "mdi:fire"),
    ("kcal_uebrig", "kcal übrig", "kcal", "mdi:fire-off"),
    ("eiweiss_heute", "Eiweiß heute", "g", "mdi:food-steak"),
    ("kohlenhydrate_heute", "Kohlenhydrate heute", "g", "mdi:bread-slice"),
    ("fett_heute", "Fett heute", "g", "mdi:water"),
    ("gewicht", "Gewicht", "kg", "mdi:scale-bathroom"),
)
DAILY_SUMS = {"kcal_heute", "eiweiss_heute", "kohlenhydrate_heute", "fett_heute"}
log = logging.getLogger("nutrition_tracker.sensors")


def slug(text):
    """"Jonas Müller" -> "jonas_mueller": the part of an entity id HA would make."""
    text = text.casefold()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:40]


def entity_ids(key):
    return [f"{PREFIX}{key}_{suffix}" for suffix, *_ in SENSORS]


def unique_key(base, taken):
    """base, or base_2, base_3 ... if it is taken."""
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key


def sensor_states(key, name, d):
    """{entity_id: {state, attributes}} of one person. d: {day, totals {kcal, protein, carbs, fat}, goals
    {kcal, ...}, entries, weight: {value, day, bmi} or None}."""
    t, goal = d["totals"], d["goals"].get("kcal")
    remaining = round(goal - t["kcal"]) if goal else None
    weight = d["weight"]
    values = {
        "kcal_heute": (round(t["kcal"]), {"goal": goal and round(goal), "remaining": remaining, "entries": d["entries"]}),
        "kcal_uebrig": (remaining, {"goal": goal and round(goal)}),
        "eiweiss_heute": (round(t["protein"]), {"goal": d["goals"].get("protein")}),
        "kohlenhydrate_heute": (round(t["carbs"]), {"goal": d["goals"].get("carbs")}),
        "fett_heute": (round(t["fat"]), {"goal": d["goals"].get("fat")}),
        "gewicht": (weight and weight["value"], {"measured": weight and weight["day"], "bmi": weight and weight["bmi"]}),
    }
    day_start = datetime.fromisoformat(d["day"]).astimezone().isoformat()  # local midnight, with offset
    device = {"identifiers": [f"ernaehrungstagebuch_{key}"], "name": f"Ernährung {name}", "model": "Home Assistant add-on"}
    out = {}
    for suffix, label, unit, icon in SENSORS:
        state, extra = values[suffix]
        attributes = {"friendly_name": f"Ernährung {name} {label}", "unit_of_measurement": unit, "icon": icon,
                      "state_class": "measurement", "date": d["day"], "person": name, **extra}
        if suffix in DAILY_SUMS:  # sums that start again each day: total since last_reset (review HA-4)
            attributes |= {"state_class": "total", "last_reset": day_start}
        if suffix == "gewicht":
            attributes["device_class"] = "weight"
        out[f"{PREFIX}{key}_{suffix}"] = {"state": "unknown" if state is None else state, "attributes": attributes,
                                          "name": label, "device": device}
    return out


class HaApi:
    """HA's states: reading the persons, and the sensors as MQTT entities or plain states (ha_states,
    decision 0055)."""

    def __init__(self, token, states=None):
        self.headers = {"Authorization": f"Bearer {token}"}
        self.out = states or ha_states.States(token, "ernaehrungstagebuch")

    def states(self):
        r = requests.get(f"{API}/states", headers=self.headers, timeout=15)
        r.raise_for_status()
        return r.json()

    def post(self, entity_id, body):
        self.out.post(entity_id, body)

    def delete(self, entity_id):
        self.out.delete(entity_id)

    def exists(self, entity_id):
        return self.out.exists(entity_id)

    def batch(self):
        return self.out.batch()


class PersonSensors:
    """persons() -> [{id, name, key}] who switched the sensors on; day_of(person id) -> the data of
    sensor_states. api: HaApi (tests replace it)."""

    def __init__(self, api, persons, day_of, interval_s=PUBLISH_S, check_s=CHECK_S, today=date.today):
        self.api, self.persons, self.day_of, self.interval_s, self.check_s, self.today = api, persons, day_of, interval_s, check_s, today
        self.wake = asyncio.Event()
        self.loop = None
        self.lock = threading.Lock()
        self.gone = set()  # keys of persons who switched off: their states are deleted

    def key_for(self, person, taken=()):
        """The entity key for a person: from the HA person entity of their user, else from their name;
        made unique against taken keys."""
        try:
            people = {s["attributes"].get("user_id"): s["entity_id"].removeprefix("person.")
                      for s in self.api.states() if s["entity_id"].startswith("person.")}
        except (requests.RequestException, ValueError, KeyError) as e:
            log.warning("HA persons not readable: %s", e)
            people = {}
        return unique_key(slug(people.get(person["id"]) or person["name"]) or "person", taken)

    def changed(self):
        """Called after a change (also from worker threads): publish soon."""
        if self.loop:
            self.loop.call_soon_threadsafe(self.wake.set)  # asyncio.Event isn't thread-safe
        else:
            self.wake.set()

    def forget(self, key):
        with self.lock:
            self.gone.add(key)
        self.changed()

    def due(self, published):
        """published: (monotonic time, day) of the last publish, or None. True if HA lost the states
        (restarted), the day changed, the last publish is PUBLISH_S ago or states are to be deleted."""
        if published is None or time.monotonic() - published[0] >= self.interval_s or published[1] != self.today():
            return True
        with self.lock:
            if self.gone:
                return True
        persons = self.persons()
        return bool(persons) and not self.api.exists(entity_ids(persons[0]["key"])[0])

    def publish(self):
        with self.lock:
            gone, self.gone = self.gone, set()
        try:
            for key in gone:
                for entity in entity_ids(key):
                    self.api.delete(entity)
        except Exception:
            with self.lock:
                self.gone |= gone  # next round (deleting twice is fine)
            raise
        with self.api.batch():
            for p in self.persons():
                for entity, body in sensor_states(p["key"], p["name"], self.day_of(p["id"])).items():
                    self.api.post(entity, body)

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
                log.warning("publishing sensors failed: %s", e)
                published = None
            try:
                await asyncio.wait_for(self.wake.wait(), self.check_s)
                woken = True
            except TimeoutError:
                woken = False

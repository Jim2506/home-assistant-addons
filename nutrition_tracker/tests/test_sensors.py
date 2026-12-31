"""The day of a person as HA sensors, for persons who switched them on (decision 0043)."""
import asyncio
import contextlib
import uuid
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app import ha_sensors, main, sensor_feed, state
from app.ha_sensors import PersonSensors, sensor_states, slug

TODAY = date.today().isoformat()


class FakeHa:
    """HA's REST API: states by entity id; persons as person.* states."""
    def __init__(self, people=None):
        self.states_ = {f"person.{k}": {"entity_id": f"person.{k}", "attributes": {"user_id": uid}} for k, uid in (people or {}).items()}
        self.deleted = []

    def states(self):
        return list(self.states_.values())

    def post(self, entity_id, body):
        self.states_[entity_id] = {"entity_id": entity_id, **body}

    def delete(self, entity_id):
        self.deleted.append(entity_id)
        self.states_.pop(entity_id, None)

    def exists(self, entity_id):
        return entity_id in self.states_

    def batch(self):
        return contextlib.nullcontext()


@pytest.fixture
def ha(monkeypatch):
    fake = FakeHa({"jona": "u-anna"})  # Anna's HA person entity is person.jona
    monkeypatch.setattr(state, "sensors", PersonSensors(fake, sensor_feed.sensor_persons, sensor_feed.sensor_day))
    return fake


def test_slug_like_home_assistant():
    assert slug("Jonas Müller") == "jonas_mueller"
    assert slug("  Ärger & Spaß!") == "aerger_spass"
    assert slug("🍕") == ""


def test_states_of_a_day():
    d = {"day": "2026-12-21", "totals": {"kcal": 1234.4, "protein": 80.6, "carbs": 120, "fat": 40.2},
         "goals": {"kcal": 2000, "protein": 100, "carbs": None, "fat": None}, "entries": 5,
         "weight": {"value": 82.4, "day": "2026-12-20", "bmi": 25.4}}
    s = sensor_states("jona", "Jona", d)
    assert list(s) == [f"sensor.ernaehrung_jona_{x}" for x in
                       ("kcal_heute", "kcal_uebrig", "eiweiss_heute", "kohlenhydrate_heute", "fett_heute", "gewicht")]
    kcal = s["sensor.ernaehrung_jona_kcal_heute"]
    assert kcal["state"] == 1234 and kcal["attributes"]["remaining"] == 766 and kcal["attributes"]["entries"] == 5
    assert kcal["attributes"]["friendly_name"] == "Ernährung Jona kcal heute" and kcal["attributes"]["unit_of_measurement"] == "kcal"
    assert s["sensor.ernaehrung_jona_kcal_uebrig"]["state"] == 766
    assert s["sensor.ernaehrung_jona_eiweiss_heute"]["state"] == 81
    weight = s["sensor.ernaehrung_jona_gewicht"]
    assert weight["state"] == 82.4 and weight["attributes"]["device_class"] == "weight" and weight["attributes"]["bmi"] == 25.4
    empty = sensor_states("jona", "Jona", {**d, "goals": {}, "weight": None})
    assert empty["sensor.ernaehrung_jona_kcal_uebrig"]["state"] == "unknown"
    assert empty["sensor.ernaehrung_jona_gewicht"]["state"] == "unknown"


@pytest.mark.parametrize("goal, eaten, shown_goal, shown, left", [
    (370, 370.5, 370, 371, -1),     # half a unit rounds up, as Math.round in the app; round() gives 370
    (370, 370.3, 370, 370, 0),
    (370.5, 371.4, 371, 371, 0),    # goal and value rounded, then compared
    (370, 370.45, 370, 371, -1),    # the app rounds a day's sum to tenths first
])
def test_the_sensors_round_as_the_app(goal, eaten, shown_goal, shown, left):
    """BUG-128: the numbers of the Übersicht and the Tagebuch, for kcal and macros."""
    keys = ("kcal", "protein", "carbs", "fat")
    s = sensor_states("jona", "Jona", {"day": "2026-12-21", "totals": dict.fromkeys(keys, eaten), "goals": dict.fromkeys(keys, goal),
                                       "entries": 1, "weight": None})
    for x in ("kcal_heute", "eiweiss_heute", "kohlenhydrate_heute", "fett_heute"):
        sensor = s[f"sensor.ernaehrung_jona_{x}"]
        assert (sensor["state"], sensor["attributes"]["goal"]) == (shown, shown_goal), x
    assert s["sensor.ernaehrung_jona_kcal_heute"]["attributes"]["remaining"] == left
    rest = s["sensor.ernaehrung_jona_kcal_uebrig"]
    assert (rest["state"], rest["attributes"]["goal"]) == (left, shown_goal)


def test_daily_sums_keep_statistics_per_day():
    """Review HA-4: the sums of a day are totals since local midnight, so HA's statistics don't see a fall
    (an entry deleted) as a new day. Remaining kcal and weight stay measurements."""
    d = {"day": "2026-12-21", "totals": {"kcal": 1234, "protein": 80, "carbs": 120, "fat": 40}, "goals": {"kcal": 2000},
         "entries": 5, "weight": None}
    s = sensor_states("jona", "Jona", d)
    start = datetime.fromisoformat(s["sensor.ernaehrung_jona_kcal_heute"]["attributes"]["last_reset"])
    assert (start.date().isoformat(), start.hour, start.minute, start.tzinfo is not None) == ("2026-12-21", 0, 0, True)
    for x in ("kcal_heute", "eiweiss_heute", "kohlenhydrate_heute", "fett_heute"):
        assert s[f"sensor.ernaehrung_jona_{x}"]["attributes"]["state_class"] == "total"
    for x in ("kcal_uebrig", "gewicht"):
        attributes = s[f"sensor.ernaehrung_jona_{x}"]["attributes"]
        assert attributes["state_class"] == "measurement" and "last_reset" not in attributes


def test_each_person_is_a_device():
    """Decision 0055: with Mosquitto, the sensors of a person are entities of the device "Ernährung <name>"."""
    d = {"day": "2026-12-21", "totals": {"kcal": 1, "protein": 1, "carbs": 1, "fat": 1}, "goals": {}, "entries": 1, "weight": None}
    s = sensor_states("jona", "Jona", d)
    kcal = s["sensor.ernaehrung_jona_kcal_heute"]
    assert kcal["name"] == "kcal heute" and kcal["device"]["identifiers"] == ["ernaehrungstagebuch_jona"]
    assert {b["device"]["name"] for b in s.values()} == {"Ernährung Jona"}


def test_sensors_are_off_until_switched_on(client, ha):
    assert client.get("/api/profile").json()["sensors"] == {"available": True, "on": False, "entities": []}
    ha.states_.clear()
    state.sensors.publish()
    assert ha.states_ == {}  # nobody switched them on


def test_switching_on_publishes_the_day_of_that_person(client, ben, ha, make_product):
    oats = make_product()
    client.put("/api/profile", json={"goals": {"kcal": 2000}, "height_cm": 180})
    client.put(f"/api/entries/{uuid.uuid4()}", json={"day": TODAY, "time": "08:00", "product_id": oats["id"], "amount": 100})
    client.put(f"/api/measurements/weight/{TODAY}", json={"value": 81})
    ben.put(f"/api/entries/{uuid.uuid4()}", json={"day": TODAY, "time": "08:00", "name": "Kuchen", "kcal": 500})
    r = client.put("/api/sensors", json={"on": True}).json()
    assert r["on"] and r["entities"][0] == "sensor.ernaehrung_jona_kcal_heute"  # from Anna's HA person entity
    state.sensors.publish()
    assert ha.states_["sensor.ernaehrung_jona_kcal_heute"]["state"] == 370
    assert ha.states_["sensor.ernaehrung_jona_kcal_uebrig"]["state"] == 1630
    assert ha.states_["sensor.ernaehrung_jona_gewicht"]["attributes"]["bmi"] == 25
    assert not any("ben" in e for e in ha.states_)  # Ben didn't switch them on
    assert ben.put("/api/sensors", json={"on": True}).json()["entities"][0] == "sensor.ernaehrung_ben_kcal_heute"  # by name
    state.sensors.publish()
    assert ha.states_["sensor.ernaehrung_ben_kcal_heute"]["state"] == 500


def test_switching_off_deletes_the_sensors(client, ha):
    client.put("/api/sensors", json={"on": True})
    state.sensors.publish()
    assert client.put("/api/sensors", json={"on": False}).json() == {"available": True, "on": False, "entities": []}
    state.sensors.publish()
    assert sorted(ha.deleted) == sorted(ha_sensors.entity_ids("jona"))
    assert not any(e.startswith("sensor.") for e in ha.states_)


def test_keys_stay_unique(ha, monkeypatch):
    ha.states_.clear()  # no HA person entities: by name
    for uid in ("u-1", "u-2"):
        r = TestClient(main.app, headers={"X-Remote-User-Id": uid, "X-Remote-User-Display-Name": "Kim"}).put("/api/sensors", json={"on": True})
        assert r.status_code == 200
    assert [p["key"] for p in sensor_feed.sensor_persons()] == ["kim", "kim_2"]


def test_only_inside_home_assistant_and_for_ha_users(client):
    assert client.get("/api/profile").json()["sensors"]["available"] is False
    r = client.put("/api/sensors", json={"on": True})
    assert r.status_code == 400 and r.json()["detail"] == "Sensoren gibt es nur, wenn das Add-on in Home Assistant läuft."
    assert client.put("/api/sensors", json={"on": False}).status_code == 200


def test_no_sensors_for_the_local_person(ha):
    r = TestClient(main.app).put("/api/sensors", json={"on": True})
    assert r.status_code == 400 and r.json()["detail"] == "Ohne Home-Assistant-Benutzer gibt es keine Sensoren."


def test_a_change_publishes_soon_and_failures_are_retried(caplog):
    async def scenario():
        rounds = []
        sensors = PersonSensors(FakeHa(), lambda: rounds.append(1) or [], lambda pid: None, interval_s=3600)
        sensors.settle_s = 0  # a change right after the start's publish: no settle time here
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        sensors.changed()
        await asyncio.sleep(0.05)
        task.cancel()
        return len(rounds)
    assert asyncio.run(scenario()) == 2

    class Down(FakeHa):
        def delete(self, entity_id):
            raise RuntimeError("HA down")

    sensors = PersonSensors(Down(), lambda: [], lambda pid: None)
    sensors.forget("jona")
    with pytest.raises(RuntimeError):
        sensors.publish()
    assert sensors.gone == {"jona"}  # tried again next round


def test_the_middleware_wakes_the_sensors_after_a_change(client, ha, make_product):
    ha_wake = state.sensors.wake
    assert not ha_wake.is_set()
    client.put(f"/api/entries/{uuid.uuid4()}", json={"day": TODAY, "time": "08:00", "name": "Apfel", "kcal": 52})
    assert ha_wake.is_set()



def test_writes_that_change_no_sum_leave_the_sensors_alone(client, ha, make_product):
    """Products, favorites and searches don't change a day's sums: no publishing for them (decision 0063)."""
    ha_wake = state.sensors.wake
    p = make_product()
    client.put(f"/api/favorites/{p['id']}")
    client.post("/api/searched", json={"product_id": p["id"]})
    assert not ha_wake.is_set()
    client.put(f"/api/measurements/weight/{TODAY}", json={"value": 70})
    assert ha_wake.is_set()


def test_publishes_again_when_home_assistant_lost_the_states():
    """HA forgets states set over its API when it restarts: the next check publishes them again (0046)."""
    fake = FakeHa()
    day = {"day": TODAY, "totals": {"kcal": 0, "protein": 0, "carbs": 0, "fat": 0}, "goals": {}, "entries": 0, "weight": None}
    sensors = PersonSensors(fake, lambda: [{"id": "p", "name": "Anna", "key": "anna"}], lambda pid: day,
                            interval_s=3600, check_s=0.02)
    async def scenario():
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        assert "sensor.ernaehrung_anna_kcal_heute" in fake.states_
        fake.states_.clear()  # HA restarted
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(scenario())
    assert "sensor.ernaehrung_anna_kcal_heute" in fake.states_


def test_publishes_again_when_the_day_changes():
    days, dates = [date(2026, 12, 21)], []
    class Counting(FakeHa):
        def post(self, entity_id, body):
            dates.append(body["attributes"]["date"])
            super().post(entity_id, body)
    day_of = lambda pid: {"day": days[0].isoformat(), "totals": {"kcal": 0, "protein": 0, "carbs": 0, "fat": 0},
                          "goals": {}, "entries": 0, "weight": None}
    sensors = PersonSensors(Counting(), lambda: [{"id": "p", "name": "Anna", "key": "anna"}], day_of,
                            interval_s=3600, check_s=0.02, today=lambda: days[0])
    async def scenario():
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        days[0] = date(2026, 12, 22)  # midnight
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(scenario())
    n = len(ha_sensors.SENSORS)
    assert dates == ["2026-12-21"] * n + ["2026-12-22"] * n


def test_a_change_from_a_worker_thread_wakes_the_loop():
    """Endpoints run in worker threads; asyncio.Event must be set from the loop's thread (0046)."""
    import threading
    rounds = []
    sensors = PersonSensors(FakeHa(), lambda: rounds.append(1) or [], lambda pid: None, interval_s=3600)
    sensors.settle_s = 0  # a change right after the start's publish: no settle time here
    async def scenario():
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        worker = threading.Thread(target=sensors.changed)
        worker.start()
        worker.join()
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(scenario())
    assert len(rounds) == 2

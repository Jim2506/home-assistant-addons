"""Today's and tomorrow's meals as HA sensors (decision 0031)."""
import asyncio
import json
from datetime import date, timedelta

from app import ha_sensors, ha_states, plan, state
from app.ha_sensors import PlanSensors, sensor_state

DAY = date(2026, 12, 21)


def test_state_lists_titles_or_says_nothing_planned():
    meals = [{"title": "Curry", "meal": "Abend", "servings": 2, "leftover": False}]
    assert sensor_state(meals) == ("Curry", {"meals": meals, "count": 1, "frozen": [], "meat_fish": [], "thaw": []})
    assert sensor_state([])[0] == "Nichts geplant"
    long_state, _ = sensor_state([{"title": "x" * 300}])
    assert len(long_state) == 255 and long_state.endswith("…")


class Gone:
    """No plain states left in HA."""
    def delete(self, entity_id):
        pass


def test_publishes_today_and_tomorrow():
    sent = {}
    plans = {DAY: [{"title": "Curry", "meal": None, "servings": 2, "leftover": False}], DAY + timedelta(days=1): []}
    PlanSensors("tok", plans.__getitem__, post=sent.__setitem__, today=lambda: DAY).publish()
    assert sent["sensor.essensplaner_heute"]["state"] == "Curry"
    assert sent["sensor.essensplaner_heute"]["attributes"]["date"] == "2026-12-21"
    assert sent["sensor.essensplaner_heute"]["attributes"]["friendly_name"] == "Essensplaner heute"
    assert sent["sensor.essensplaner_morgen"]["state"] == "Nichts geplant"


def test_with_mosquitto_both_days_are_entities_of_one_device():
    """Decision 0055: MQTT entities "Heute"/"Morgen" on the device "Essensplaner", sent in one connection,
    with their old entity ids."""
    sent = []
    states = ha_states.States("tok", "essensplaner", find_broker=lambda token: {"host": "core-mosquitto"},
                              send=lambda messages, info: sent.append(messages), rest=Gone())
    PlanSensors("tok", lambda d: [], today=lambda: DAY, states=states).publish()
    [messages] = sent
    configs = [json.loads(p) for t, p, _ in messages if t.endswith("/config")]
    assert [(c["name"], c["default_entity_id"], c["device"]["name"]) for c in configs] == [
        ("Heute", "sensor.essensplaner_heute", "Essensplaner"), ("Morgen", "sensor.essensplaner_morgen", "Essensplaner")]


def test_publishes_again_after_a_change():
    async def scenario():
        published = []
        sensors = PlanSensors("tok", lambda d: [], post=lambda e, b: published.append(e), interval_s=3600)
        sensors.settle_s = 0  # a change right after the start's publish: no settle time here
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        sensors.changed()
        await asyncio.sleep(0.05)
        task.cancel()
        return published
    assert len(asyncio.run(scenario())) == 4  # two sensors, twice


def test_failed_publish_does_not_stop_the_loop(caplog):
    async def scenario():
        def fail(entity, body):
            raise RuntimeError("HA down")
        sensors = PlanSensors("tok", lambda d: [], post=fail, interval_s=3600)
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        assert not task.done()
        task.cancel()
    asyncio.run(scenario())
    assert "HA down" in caplog.text


def test_plan_of_day_feeds_the_sensors(client, make_recipe):
    rid = make_recipe("Curry")
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid, "meal": "Abend", "servings": 3})
    assert plan.plan_of_day(date.today()) == [{"title": "Curry", "meal": "Abend", "servings": 3, "leftover": False,
                                               "frozen": [], "meat_fish": [], "thaw": []}]


def test_what_to_thaw_for_a_day(client, make_recipe):
    rid = make_recipe("Gyros-Bowl", ings=[("Hähnchenbrust", 400, "g", "Fleisch & Fisch"), ("Erbsen", 200, "g", "Tiefkühl"),
                                          ("Reis", 150, "g", "Nudeln, Reis & Getreide")])
    other = make_recipe("Lachs", ings=[("Lachsfilet", 2, "Stk.", "Fleisch & Fisch"), ("Erbsen", 100, "g", "Tiefkühl")])
    tomorrow = date.today() + timedelta(days=1)
    client.post("/api/plan", json={"days": [date.today().isoformat(), tomorrow.isoformat()], "recipe_id": rid, "meal_prep": True})
    client.post("/api/plan", json={"day": tomorrow.isoformat(), "recipe_id": other})
    assert plan.plan_of_day(date.today())[0]["frozen"] == ["Erbsen"]
    meals = plan.plan_of_day(tomorrow)
    assert [(m["title"], m["leftover"], m["meat_fish"]) for m in meals] == [("Gyros-Bowl", True, []), ("Lachs", False, ["Lachsfilet"])]
    _, attributes = sensor_state(meals + [{"title": "x", "frozen": ["Erbsen"], "meat_fish": []}])
    assert attributes["frozen"] == ["Erbsen"] and attributes["meat_fish"] == ["Lachsfilet"]  # leftovers need no thawing


def test_changes_wake_the_sensors(client, make_recipe, monkeypatch):
    woken = []
    monkeypatch.setattr(state, "sensors", type("S", (), {"changed": lambda self: woken.append(1)})())
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": make_recipe()})
    client.post("/api/shopping", json={"name": "Kaffee"})  # any change may touch them; wakes coalesce (BUG-005)
    client.get("/api/shopping")  # reading changes nothing
    assert woken == [1, 1]
    assert ha_sensors.DAYS == (("heute", 0), ("morgen", 1))



def test_marked_freezer_ingredients_in_the_sensors(client, make_recipe):
    rid = make_recipe("Bolognese", ings=[("Hackfleisch", 500, "g", "Fleisch & Fisch"), ("Tomaten", 1, "Dose", "Konserven")])
    pid = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid}).json()["id"]
    client.put(f"/api/plan/{pid}", json={"thaw": ["Hackfleisch"]})
    meals = plan.plan_of_day(date.today())
    assert meals[0]["thaw"] == ["Hackfleisch"]
    assert sensor_state(meals)[1]["thaw"] == ["Hackfleisch"]


def run_rounds(sensors, rounds):
    """Runs the loop of sensors for rounds checks (check_s is tiny in these tests)."""
    async def scenario():
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(sensors.check_s * rounds + 0.05)
        task.cancel()
    asyncio.run(scenario())


def test_publishes_again_when_home_assistant_lost_the_states():
    """HA forgets states set over its API when it restarts: the next check publishes them again (0046)."""
    states, asked, calls = {}, [], []
    exists = lambda entity: asked.append(entity) or entity in states
    post = lambda entity, body: (calls.append(entity), states.__setitem__(entity, body))
    sensors = PlanSensors("tok", lambda d: [], post=post, interval_s=3600, exists=exists, check_s=0.02)
    async def scenario():
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        assert len(calls) == 2 and asked  # published once, then only asked
        states.clear()  # HA restarted
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(scenario())
    assert len(calls) == 4 and "sensor.essensplaner_heute" in states


def test_publishes_again_when_the_day_changes():
    days, sent = [DAY], []
    sensors = PlanSensors("tok", lambda d: [], post=lambda e, b: sent.append(b["attributes"]["date"]),
                          today=lambda: days[0], interval_s=3600, exists=lambda e: True, check_s=0.02)
    async def scenario():
        task = asyncio.create_task(sensors.run())
        await asyncio.sleep(0.05)
        days[0] = DAY + timedelta(days=1)  # midnight
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(scenario())
    assert sent == ["2026-12-21", "2026-12-22", "2026-12-22", "2026-12-23"]


def test_a_failed_publish_is_retried_at_the_next_check():
    tries = []
    def flaky(entity, body):
        tries.append(entity)
        if len(tries) == 1:
            raise RuntimeError("HA starting")
    sensors = PlanSensors("tok", lambda d: [], post=flaky, interval_s=3600, exists=lambda e: True, check_s=0.02)
    run_rounds(sensors, 2)
    assert len(tries) == 3  # failed at once, then both sensors


def test_a_change_from_a_worker_thread_wakes_the_loop():
    """Endpoints run in worker threads; asyncio.Event must be set from the loop's thread (0046)."""
    import threading
    sent = []
    sensors = PlanSensors("tok", lambda d: [], post=lambda e, b: sent.append(e), interval_s=3600,
                          exists=lambda e: True)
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
    assert len(sent) == 4


def test_switched_off_the_sensors_are_removed_once():
    """BUG-003: with plan_sensors off, both MQTT entities get an empty retained config (decision 0055), in one
    connection; remembered, so the next start sends nothing, until the option is on again."""
    sent = []
    states = ha_states.States("tok", "essensplaner", find_broker=lambda token: {"host": "core-mosquitto"},
                              send=lambda messages, info: sent.append(messages), rest=Gone())
    ha_sensors.remove_once("tok", states=states)
    [messages] = sent
    assert messages == [(t, "", True) for key, _ in ha_sensors.DAYS for t in (
        f"homeassistant/sensor/essensplaner/essensplaner_{key}/config", f"essensplaner/essensplaner_{key}/state",
        f"essensplaner/essensplaner_{key}/attributes")]
    ha_sensors.remove_once("tok", states=states)
    assert len(sent) == 1
    ha_sensors.switched_on()
    ha_sensors.remove_once("tok", states=states)
    assert len(sent) == 2


def test_without_mosquitto_the_plain_states_are_deleted_and_a_failure_is_tried_again():
    deleted = []

    class Rest:
        fail = True

        def delete(self, entity_id):
            if self.fail:
                raise RuntimeError("HA starting")
            deleted.append(entity_id)

        def batch(self):
            return ha_states.RestStates.batch(self)

    rest = Rest()
    states = ha_states.States("tok", "essensplaner", find_broker=lambda token: None, rest=rest)
    ha_sensors.remove_once("tok", states=states)  # only logged
    rest.fail = False
    ha_sensors.remove_once("tok", states=states)
    assert deleted == ["sensor.essensplaner_heute", "sensor.essensplaner_morgen"]


def test_a_supervisor_error_at_removal_is_tried_again_and_reaches_the_mqtt_entities():
    """BUG-050: an error answer from the Supervisor's MQTT service (e.g. 503 while it starts) says nothing about a
    broker: the plain states alone are not deleted as if there were none, nothing is remembered, and the next start
    with a working Supervisor sends the empty retained configs."""
    deleted, sent = [], []

    class Rest(Gone):
        def delete(self, entity_id):
            deleted.append(entity_id)

        def batch(self):
            return ha_states.RestStates.batch(self)

    def supervisor_starting(token):
        raise ha_states.requests.HTTPError("503 Server Error")
    states = ha_states.States("tok", "essensplaner", find_broker=supervisor_starting,
                              send=lambda messages, info: sent.append(messages), rest=Rest())
    ha_sensors.remove_once("tok", states=states)  # only logged
    assert deleted == [] and sent == []
    states = ha_states.States("tok", "essensplaner", find_broker=lambda token: {"host": "core-mosquitto"},
                              send=lambda messages, info: sent.append(messages), rest=Rest())
    ha_sensors.remove_once("tok", states=states)
    [messages] = sent
    assert ("homeassistant/sensor/essensplaner/essensplaner_heute/config", "", True) in messages

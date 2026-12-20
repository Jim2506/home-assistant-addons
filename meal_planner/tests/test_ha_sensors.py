"""Today's and tomorrow's meals as HA sensors (decision 0031)."""
import asyncio
from datetime import date, timedelta

from app import ha_sensors, main
from app.ha_sensors import PlanSensors, sensor_state

DAY = date(2026, 12, 21)


def test_state_lists_titles_or_says_nothing_planned():
    meals = [{"title": "Curry", "meal": "Abend", "servings": 2, "leftover": False}]
    assert sensor_state(meals) == ("Curry", {"meals": meals, "count": 1, "frozen": [], "meat_fish": [], "thaw": []})
    assert sensor_state([])[0] == "Nichts geplant"
    long_state, _ = sensor_state([{"title": "x" * 300}])
    assert len(long_state) == 255 and long_state.endswith("…")


def test_publishes_today_and_tomorrow():
    sent = {}
    plans = {DAY: [{"title": "Curry", "meal": None, "servings": 2, "leftover": False}], DAY + timedelta(days=1): []}
    PlanSensors("tok", plans.__getitem__, post=sent.__setitem__, today=lambda: DAY).publish()
    assert sent["sensor.essensplaner_heute"]["state"] == "Curry"
    assert sent["sensor.essensplaner_heute"]["attributes"]["date"] == "2026-12-21"
    assert sent["sensor.essensplaner_heute"]["attributes"]["friendly_name"] == "Essensplaner heute"
    assert sent["sensor.essensplaner_morgen"]["state"] == "Nichts geplant"


def test_publishes_again_after_a_change():
    async def scenario():
        published = []
        sensors = PlanSensors("tok", lambda d: [], post=lambda e, b: published.append(e), interval_s=3600)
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
    assert main.plan_of_day(date.today()) == [{"title": "Curry", "meal": "Abend", "servings": 3, "leftover": False,
                                               "frozen": [], "meat_fish": [], "thaw": []}]


def test_what_to_thaw_for_a_day(client, make_recipe):
    rid = make_recipe("Gyros-Bowl", ings=[("Hähnchenbrust", 400, "g", "Fleisch & Fisch"), ("Erbsen", 200, "g", "Tiefkühl"),
                                          ("Reis", 150, "g", "Nudeln, Reis & Getreide")])
    other = make_recipe("Lachs", ings=[("Lachsfilet", 2, "Stk.", "Fleisch & Fisch"), ("Erbsen", 100, "g", "Tiefkühl")])
    tomorrow = date.today() + timedelta(days=1)
    client.post("/api/plan", json={"days": [date.today().isoformat(), tomorrow.isoformat()], "recipe_id": rid, "meal_prep": True})
    client.post("/api/plan", json={"day": tomorrow.isoformat(), "recipe_id": other})
    assert main.plan_of_day(date.today())[0]["frozen"] == ["Erbsen"]
    meals = main.plan_of_day(tomorrow)
    assert [(m["title"], m["leftover"], m["meat_fish"]) for m in meals] == [("Gyros-Bowl", True, []), ("Lachs", False, ["Lachsfilet"])]
    _, attributes = sensor_state(meals + [{"title": "x", "frozen": ["Erbsen"], "meat_fish": []}])
    assert attributes["frozen"] == ["Erbsen"] and attributes["meat_fish"] == ["Lachsfilet"]  # leftovers need no thawing


def test_plan_changes_wake_the_sensors(client, make_recipe, monkeypatch):
    woken = []
    monkeypatch.setattr(main, "sensors", type("S", (), {"changed": lambda self: woken.append(1)})())
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": make_recipe()})
    client.post("/api/shopping", json={"name": "Kaffee"})  # not the plan
    assert woken == [1]
    assert ha_sensors.DAYS == (("heute", 0), ("morgen", 1))



def test_marked_freezer_ingredients_in_the_sensors(client, make_recipe):
    rid = make_recipe("Bolognese", ings=[("Hackfleisch", 500, "g", "Fleisch & Fisch"), ("Tomaten", 1, "Dose", "Konserven")])
    pid = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid}).json()["id"]
    client.put(f"/api/plan/{pid}", json={"thaw": ["Hackfleisch"]})
    meals = main.plan_of_day(date.today())
    assert meals[0]["thaw"] == ["Hackfleisch"]
    assert sensor_state(meals)[1]["thaw"] == ["Hackfleisch"]

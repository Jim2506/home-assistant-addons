"""The household size (decisions 0074, 0078): how many eat per meal. Recipes are planned and bought with
their own servings; meal prep shares the cooked portions out after it, and missing portions are made up."""
from datetime import date, timedelta

import pytest

from app import db
from app.household import shares
from app.routes.plan import GERMAN_DAYS

DAY = (date.today() + timedelta(days=1)).isoformat()


def test_the_household_size_is_stored_and_checked(client):
    assert client.get("/api/household").json() == {"persons": None}
    assert client.put("/api/household", json={"persons": 3}).json() == {"persons": 3}
    assert client.get("/api/household").json() == {"persons": 3}
    for wrong in (0, 21, "drei"):
        r = client.put("/api/household", json={"persons": wrong})
        assert r.status_code == 422 and "Personen" in r.json()["detail"]
    assert client.put("/api/household", json={"persons": None}).json() == {"persons": None}
    assert client.get("/api/household").json() == {"persons": None}


def test_planning_and_the_list_take_the_recipes_servings(client, make_recipe):
    rid = make_recipe("Suppe", servings=4, ings=[("Kartoffeln", 800, "g", "Obst & Gemüse")])
    plan = lambda **body: client.post("/api/plan", json={"day": DAY, "recipe_id": rid, **body}).json()["id"]  # noqa: E731
    servings = lambda pid: db.q("SELECT servings FROM plan WHERE id=?", pid)[0]["servings"]  # noqa: E731

    client.put("/api/household", json={"persons": 3})
    assert servings(plan()) == 4  # the recipe's, whatever the household
    assert servings(plan(servings=6)) == 6  # chosen servings win

    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    shop = client.get("/api/shopping").json()
    assert shop["recipes"][0]["servings"] == 4 and shop["items"][0]["amount"] == 800


def test_week_filling_takes_the_recipes_servings(client, make_recipe):
    make_recipe("Suppe", servings=4, ings=[("Tomaten", 800, "g", "Obst & Gemüse")])
    client.put("/api/household", json={"persons": 3})
    start = date.today() + timedelta(days=7 - date.today().weekday())
    ids = client.post("/api/plan/fill", json={"start": start.isoformat()}).json()["ids"]
    assert [r["servings"] for r in db.q("SELECT servings FROM plan")] == [4] and len(ids) == 1


@pytest.mark.parametrize(("cooked", "days", "persons", "split"), [
    (4, 2, 3, [3, 1]),  # the household eats its fill, the next day gets the rest
    (6, 2, 3, [3, 3]),
    (8, 2, 3, [3, 3]),  # 2 more than needed (left over)
    (3, 2, 3, [3, 0]),  # nothing left for day 2
    (6, 3, None, [2, 2, 2]),  # no household: shared out evenly
    (7, 3, None, [3, 2, 2]),
])
def test_meal_prep_shares_out_what_is_cooked(cooked, days, persons, split):
    assert shares(cooked, days, persons) == split


def test_meal_prep_leaves_what_the_household_doesnt_eat(client, make_recipe):
    rid = make_recipe("Chili", servings=4, ings=[("Bohnen", 400, "g", "Konserven")])
    client.put("/api/household", json={"persons": 3})
    day = date.today() + timedelta(days=1)
    days = [day.isoformat(), (day + timedelta(days=1)).isoformat()]
    ids = client.post("/api/plan", json={"days": days, "recipe_id": rid, "meal_prep": True, "meal": "Abend"}).json()["ids"]
    entries = client.get(f"/api/plan?start={days[0]}&days=2").json()
    assert [(e["id"], e["servings"], e["eats"], e["leftover_of"]) for e in entries] == [(ids[0], 4, 3, None), (ids[1], 1, 1, ids[0])]

    # Too little for the second day: refused with the day named
    r = client.post("/api/plan", json={"days": days, "recipe_id": rid, "servings": 3, "meal_prep": True})
    second = GERMAN_DAYS[(day + timedelta(days=1)).weekday()]
    assert r.status_code == 400 and r.json()["detail"].startswith(f"Für {second} bleibt nichts übrig")
    assert len(db.q("SELECT id FROM plan")) == 2


def test_missing_portions_are_cooked_on_the_cook_day(client, make_recipe):
    rid = make_recipe("Chili", servings=4, ings=[("Bohnen", 400, "g", "Konserven")])
    client.put("/api/household", json={"persons": 3})
    day = date.today() + timedelta(days=1)
    days = [day.isoformat(), (day + timedelta(days=1)).isoformat()]
    cook, leftover = client.post("/api/plan", json={"days": days, "recipe_id": rid, "meal_prep": True}).json()["ids"]
    client.post("/api/shopping/recipes", json={"plan_id": cook})

    assert client.post(f"/api/plan/{leftover}/more", json={"servings": 2}).json() == {"ok": True}
    entries = {e["id"]: e for e in client.get(f"/api/plan?start={days[0]}&days=2").json()}
    assert [(entries[i]["servings"], entries[i]["eats"]) for i in (cook, leftover)] == [(6, 3), (3, 3)]
    shop = client.get("/api/shopping").json()
    assert shop["recipes"][0]["servings"] == 6 and shop["items"][0]["amount"] == 600  # the list buys for them

    single = client.post("/api/plan", json={"day": days[0], "recipe_id": rid, "servings": 2}).json()["id"]
    client.post(f"/api/plan/{single}/more", json={"servings": 1})
    assert db.q("SELECT servings FROM plan WHERE id=?", single) == [{"servings": 3}]
    free = client.post("/api/plan", json={"day": days[0], "title": "Pizza"}).json()["id"]
    assert client.post(f"/api/plan/{free}/more", json={"servings": 1}).status_code == 404
    assert client.post(f"/api/plan/{cook}/more", json={"servings": 0}).status_code == 422

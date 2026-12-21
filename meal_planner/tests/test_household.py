"""The household size (decision 0074): the default servings wherever none are given."""
from datetime import date, timedelta

from app import db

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


def test_planning_and_the_list_take_the_household_size(client, make_recipe):
    rid = make_recipe("Suppe", servings=4, ings=[("Kartoffeln", 800, "g", "Obst & Gemüse")])
    plan = lambda **body: client.post("/api/plan", json={"day": DAY, "recipe_id": rid, **body}).json()["id"]  # noqa: E731
    servings = lambda pid: db.q("SELECT servings FROM plan WHERE id=?", pid)[0]["servings"]  # noqa: E731

    assert servings(plan()) == 4  # no household: the recipe's
    client.put("/api/household", json={"persons": 3})
    assert servings(plan()) == 3
    assert servings(plan(servings=6)) == 6  # chosen servings win

    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    shop = client.get("/api/shopping").json()
    assert shop["recipes"][0]["servings"] == 3
    assert shop["items"][0]["amount"] == 600  # 800 g for 4 → 600 g for 3


def test_week_filling_takes_the_household_size(client, make_recipe):
    make_recipe("Suppe", servings=4, ings=[("Tomaten", 800, "g", "Obst & Gemüse")])
    client.put("/api/household", json={"persons": 3})
    start = date.today() + timedelta(days=7 - date.today().weekday())
    ids = client.post("/api/plan/fill", json={"start": start.isoformat()}).json()["ids"]
    assert [r["servings"] for r in db.q("SELECT servings FROM plan")] == [3] and len(ids) == 1

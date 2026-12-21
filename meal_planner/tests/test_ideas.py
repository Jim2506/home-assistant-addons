"""What to cook (decision 0064): recipes for what is at home, a week filled with variety, a swapped entry."""
import json
from datetime import date, timedelta

import pytest

from app import db, ideas

TODAY = date.today()
VEG, MEAT, PASTA, DAIRY = "Obst & Gemüse", "Fleisch & Fisch", "Nudeln, Reis & Getreide", "Milch, Käse & Eier"


@pytest.mark.parametrize(("have", "name", "same"), [
    ("Zucchini", "Zucchini", True),
    ("zucchini ", "Zucchini", True),
    ("Tomaten", "Tomate", True),
    ("Ei", "Eier", True),
    ("Ei", "Bio-Eier", True),
    ("Ei", "Brei", False),  # too short to be the end of a compound
    ("Tomaten", "Kirschtomaten", True),
    ("Reis", "Basmatireis", True),
    ("Reis", "Reisessig", False),  # the start of a compound is something else
    ("Feta", "Feta light", True),
    ("Möhre", "Karotten", True),
    ("Weißwein", "Weisswein", True),
    ("Feta", "Mozzarella", False),
    ("", "Mozzarella", False),
])
def test_an_entered_food_matches_its_ingredient(have, name, same):
    assert ideas.same_food(have, name) is same


@pytest.mark.parametrize(("ingredients", "key"), [
    ([("Zwiebel", 1, "Stk.", VEG), ("Hähnchenbrust", 400, "g", MEAT), ("Reis", 200, "g", PASTA)], "geflügel"),
    ([("Spaghetti", 250, "g", PASTA), ("Tomaten", 400, "g", VEG)], "nudeln"),
    ([("Penne", 250, "g", PASTA)], "nudeln"),
    ([("Zucchini", 2, "Stk.", VEG), ("Parmesan", 30, "g", DAIRY)], "zucchini"),  # two pieces outweigh 30 g
    ([("Salz", 1, "Prise", "Gewürze, Öle & Soßen")], None),
])
def test_the_main_ingredient_decides_the_variety(ingredients, key):
    ings = [{"name": n, "amount": a, "unit": u, "category": c} for n, a, u, c in ingredients]
    assert ideas.main_key(ings) == key


def recipe(make_recipe, title, *ings, rating=None):
    rid = make_recipe(title, ings=ings)
    if rating:
        db.q("UPDATE recipes SET rating=? WHERE id=?", rating, rid)
    return rid


def test_recipes_for_what_is_at_home(client, make_recipe):
    db.q("INSERT INTO pantry(key, name) VALUES('olivenöl', 'Olivenöl')")
    tart = recipe(make_recipe, "Zucchini-Tarte", ("Zucchini", 2, "Stk.", VEG), ("Feta", 200, "g", DAIRY),
                  ("Blätterteig", 1, "Packung", "Kühlregal"), ("Olivenöl", 2, "EL", "Gewürze, Öle & Soßen"))
    recipe(make_recipe, "Zucchini-Nudeln", ("Zucchini", 3, "Stk.", VEG), ("Spaghetti", 250, "g", PASTA),
           ("Knoblauch", 2, "Stk.", VEG), ("Pfeffer", None, None, "Gewürze, Öle & Soßen"), rating=5)
    recipe(make_recipe, "Linsensuppe", ("Linsen", 200, "g", PASTA))
    found = client.get("/api/plan/with?have=Zucchini, feta,").json()
    assert [(r["title"], r["uses"], r["missing"]) for r in found] == [
        ("Zucchini-Tarte", ["Zucchini", "feta"], ["Blätterteig"]),  # both foods first; oil and spices count as at home
        ("Zucchini-Nudeln", ["Zucchini"], ["Spaghetti", "Knoblauch"]),
    ]
    assert found[0]["id"] == tart and set(found[0]) >= {"thumbnail", "rating", "servings", "last_cooked"}
    assert client.get("/api/plan/with?have=Kaviar").json() == []
    assert client.get("/api/plan/with?have=").status_code == 422


def test_a_week_is_filled_without_repeating_the_main_ingredient(client, make_recipe):
    recipe(make_recipe, "Spaghetti Carbonara", ("Spaghetti", 250, "g", PASTA), rating=5)
    recipe(make_recipe, "Penne all'arrabbiata", ("Penne", 250, "g", PASTA), rating=5)
    recipe(make_recipe, "Hähnchencurry", ("Hähnchenbrust", 400, "g", MEAT), ("Reis", 200, "g", PASTA), rating=4)
    recipe(make_recipe, "Ratatouille", ("Zucchini", 2, "Stk.", VEG), ("Aubergine", 1, "Stk.", VEG))
    taken = make_recipe("Lasagne", ings=[("Lasagneplatten", 250, "g", PASTA)])
    client.post("/api/plan", json={"day": (TODAY + timedelta(days=1)).isoformat(), "recipe_id": taken})
    client.post("/api/plan", json={"day": (TODAY + timedelta(days=2)).isoformat(), "title": "Essen bei Oma"})

    r = client.post("/api/plan/fill", json={"start": (TODAY - timedelta(days=1)).isoformat()}).json()
    plan = client.get(f"/api/plan?start={(TODAY - timedelta(days=1)).isoformat()}&days=7").json()
    filled = [p for p in plan if p["id"] in r["ids"]]
    # The Lasagne already brings pasta to the week: neither pasta dish; past days and planned days stay as they are.
    assert sorted(p["title"] for p in filled) == ["Hähnchencurry", "Ratatouille"]
    assert all(p["day"] >= TODAY.isoformat() and p["day"] not in {(TODAY + timedelta(days=d)).isoformat() for d in (1, 2)}
               for p in filled)
    assert r["added"] == 2 and r["empty"] == 2  # four days without anything from today on, two found a recipe
    assert all(p["servings"] == 2 for p in filled)  # the recipe's servings

    for pid in r["ids"]:  # "Rückgängig" deletes them
        client.delete(f"/api/plan/{pid}")
    assert len(client.get(f"/api/plan?start={TODAY.isoformat()}&days=7").json()) == 2


def in_collection(rid, name, also=None):
    db.q("INSERT OR IGNORE INTO collections(name) VALUES(?)", name)
    db.q("UPDATE recipes SET collection=?, also_in=? WHERE id=?", name, json.dumps(also) if also else None, rid)


def test_a_week_is_filled_from_chosen_collections_in_one_slot_for_the_household(client, make_recipe):
    """Decision 0073: only recipes from the chosen collections (also those that are also in one), the
    chosen slot, the household's servings; a day with a dinner still has room for lunch."""
    soup = recipe(make_recipe, "Tomatensuppe", ("Tomaten", 800, "g", VEG), rating=5)
    curry = recipe(make_recipe, "Hähnchencurry", ("Hähnchenbrust", 400, "g", MEAT), rating=4)
    cake = recipe(make_recipe, "Käsekuchen", ("Quark", 500, "g", DAIRY), rating=5)
    in_collection(soup, "Mittag")
    in_collection(curry, "Abends", also=["Mittag"])
    in_collection(cake, "Kuchen")
    start = TODAY + timedelta(days=7 - TODAY.weekday())  # next Monday: seven free days, whatever today is
    dinner = client.post("/api/plan", json={"day": start.isoformat(), "title": "Pizza", "meal": "Abend"}).json()["id"]

    r = client.post("/api/plan/fill", json={"start": start.isoformat(), "collections": ["mittag"],
                                             "meal": "Mittag", "servings": 3}).json()
    filled = [p for p in client.get(f"/api/plan?start={start.isoformat()}&days=7").json() if p["id"] in r["ids"]]
    assert sorted(p["title"] for p in filled) == ["Hähnchencurry", "Tomatensuppe"]  # no cake
    assert min(p["day"] for p in filled) == start.isoformat()  # the dinner leaves lunch free
    assert all(p["meal"] == "Mittag" and p["servings"] == 3 for p in filled)
    assert dinner not in r["ids"]
    # Kept for next time, with the collection's own spelling
    assert client.get("/api/plan/fill").json() == {"collections": ["Mittag"], "meal": "Mittag", "servings": 3}

    # Lunch is planned now: a second fill for lunch finds no free day; for dinner it would
    again = client.post("/api/plan/fill", json={"start": start.isoformat(), "collections": ["Mittag"], "meal": "Mittag"}).json()
    assert again == {"added": 0, "ids": [], "empty": 5}

    # Renaming keeps the choice; deleting drops it
    cid = db.q("SELECT id FROM collections WHERE name='Mittag'")[0]["id"]
    client.put(f"/api/collections/{cid}", json={"name": "Mittagessen"})
    assert client.get("/api/plan/fill").json()["collections"] == ["Mittagessen"]
    client.delete(f"/api/collections/{cid}")
    assert client.get("/api/plan/fill").json()["collections"] == []


def test_swapping_keeps_to_the_collections_of_the_last_fill(client, make_recipe):
    soup = recipe(make_recipe, "Tomatensuppe", ("Tomaten", 800, "g", VEG), rating=5)
    cake = recipe(make_recipe, "Käsekuchen", ("Quark", 500, "g", DAIRY), rating=5)
    stew = recipe(make_recipe, "Linseneintopf", ("Linsen", 300, "g", PASTA), rating=1)
    in_collection(soup, "Mittag")
    in_collection(stew, "Mittag")
    in_collection(cake, "Kuchen")
    day = TODAY + timedelta(days=1)
    start = day - timedelta(days=day.weekday())
    client.post("/api/plan/fill", json={"start": (start + timedelta(days=14)).isoformat(), "collections": ["Mittag"]})
    pid = client.post("/api/plan", json={"day": day.isoformat(), "recipe_id": soup}).json()["id"]
    assert client.post(f"/api/plan/{pid}/swap", json={}).json()["id"] == stew  # not the better rated cake


def test_fill_choices_are_checked(client):
    start = TODAY.isoformat()
    assert client.post("/api/plan/fill", json={"start": start, "meal": "Mitternacht"}).status_code == 422
    assert client.post("/api/plan/fill", json={"start": start, "servings": 0}).status_code == 422
    assert client.get("/api/plan/fill").json() == {"collections": [], "meal": None, "servings": None}


def test_swapping_an_entry_takes_the_next_suggestion(client, make_recipe):
    soup = recipe(make_recipe, "Tomatensuppe", ("Tomaten", 800, "g", VEG), rating=5)
    curry = recipe(make_recipe, "Hähnchencurry", ("Hähnchenbrust", 400, "g", MEAT), rating=4)
    stew = recipe(make_recipe, "Hähnchen-Eintopf", ("Hähnchenschenkel", 600, "g", MEAT), rating=3)
    salad = recipe(make_recipe, "Linsensalat", ("Linsen", 200, "g", PASTA), rating=2)
    day = TODAY + timedelta(days=1)
    pid = client.post("/api/plan", json={"day": day.isoformat(), "recipe_id": soup, "servings": 3}).json()["id"]
    leftover = client.post("/api/plan", json={"day": (day + timedelta(days=1)).isoformat(), "recipe_id": soup,
                                              "leftover_of": pid}).json()["id"]
    other = client.post("/api/plan", json={"day": day.isoformat(), "title": "Pizza"}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid})

    assert client.post(f"/api/plan/{pid}/swap", json={}).json()["id"] == curry
    entries = {p["id"]: p for p in client.get(f"/api/plan?start={day.isoformat()}&days=2").json()}
    assert (entries[pid]["title"], entries[pid]["servings"]) == ("Hähnchencurry", 3)
    assert entries[leftover]["title"] == "Hähnchencurry"  # the leftover day eats what is cooked
    shop = client.get("/api/shopping").json()
    assert [r["title"] for r in shop["recipes"]] == ["Hähnchencurry"] and [i["name"] for i in shop["items"]] == ["Hähnchenbrust"]

    # "Anderes Rezept" again: what was offered is skipped; the replaced recipe may come back.
    assert client.post(f"/api/plan/{pid}/swap", json={"skip": [curry]}).json()["id"] == soup
    nxt = client.post(f"/api/plan/{pid}/swap", json={"skip": [curry, stew, soup]})
    assert nxt.json()["id"] == salad
    assert client.post(f"/api/plan/{pid}/swap", json={"skip": [curry, stew, soup, salad]}).status_code == 404

    assert client.post(f"/api/plan/{leftover}/swap", json={}).status_code == 400
    assert client.post(f"/api/plan/{other}/swap", json={}).status_code == 400
    assert client.post("/api/plan/99999/swap", json={}).status_code == 404


def test_a_swap_keeps_the_variety_of_the_week(client, make_recipe):
    soup = recipe(make_recipe, "Tomatensuppe", ("Tomaten", 800, "g", VEG), rating=5)
    recipe(make_recipe, "Hähnchencurry", ("Hähnchenbrust", 400, "g", MEAT), rating=4)
    stew = recipe(make_recipe, "Hähnchen-Eintopf", ("Hähnchenschenkel", 600, "g", MEAT), rating=1)
    day = TODAY + timedelta(days=7 - TODAY.weekday())  # next Monday: the whole week is ahead
    client.post("/api/plan", json={"day": day.isoformat(), "recipe_id": stew})
    pid = client.post("/api/plan", json={"day": (day + timedelta(days=1)).isoformat(), "recipe_id": soup}).json()["id"]
    assert client.post(f"/api/plan/{pid}/swap", json={}).status_code == 404  # the curry would be poultry twice

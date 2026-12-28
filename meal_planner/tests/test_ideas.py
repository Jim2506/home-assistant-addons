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
    assert client.get("/api/plan/fill").json() == {"collections": ["Mittag"], "meal": "Mittag"}

    # Lunch is planned now: a second fill for lunch finds no free day; for dinner it would
    again = client.post("/api/plan/fill", json={"start": start.isoformat(), "collections": ["Mittag"], "meal": "Mittag"}).json()
    assert again == {"added": 0, "ids": [], "empty": 5, "leftover_days": 0}  # leftover_days: feature 0002, AC-1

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
    assert client.get("/api/plan/fill").json() == {"collections": [], "meal": None}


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


# --- Feature 0002: "Woche füllen" plans by portions (Reste-Tage from the fill's surplus) ------------

# Seven and more main ingredients that differ (ideas.main_key): no two of them clash in a filled week.
MAINS = (("Hähnchenbrust", MEAT), ("Rinderhack", MEAT), ("Lachsfilet", MEAT), ("Spaghetti", PASTA), ("Reis", PASTA),
         ("Kartoffeln", VEG), ("Zucchini", VEG), ("Kürbis", VEG), ("Linsen", PASTA))
NEXT_MONDAY = TODAY + timedelta(days=7 - TODAY.weekday())  # a whole week ahead, whatever today is


def ranked(make_recipe, *servings):
    """Recipes with these servings that the fill picks in this order (equal scores: the newest first), each
    with its own main ingredient. → their ids, in the given order."""
    ids = {}
    for n in reversed(range(len(servings))):
        name, cat = MAINS[n]
        ids[n] = make_recipe(f"Gericht {n + 1}", servings=servings[n], ings=[(name, 500, "g", cat)])
    return [ids[n] for n in range(len(servings))]


def week(client, start=NEXT_MONDAY):
    """The plan of the week from start, by weekday (0 = start)."""
    days = {}
    for p in client.get(f"/api/plan?start={start.isoformat()}&days=7").json():
        days.setdefault((date.fromisoformat(p["day"]) - start).days, []).append(p)
    return days


def fill(client, **body):
    r = client.post("/api/plan/fill", json={"start": NEXT_MONDAY.isoformat(), **body})
    assert r.status_code == 200
    return r.json()


def test_the_surplus_of_three_days_becomes_a_leftover_day(client, make_recipe):
    """AC-1: household 3, recipes of 4: Mon-Wed cooked, Thursday eats 1 portion of each, Fri-Sun cooked."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": 3})
    r = fill(client)
    assert {k: r[k] for k in ("added", "leftover_days", "empty")} == {"added": 6, "leftover_days": 1, "empty": 0}
    days = week(client)
    assert len(r["ids"]) == 9 and set(r["ids"]) == {p["id"] for meals in days.values() for p in meals}
    for d in (0, 1, 2, 4, 5, 6):  # cook days: one recipe as written
        assert [(p["servings"], p["leftover_of"]) for p in days[d]] == [(4, None)]
    cooks = [days[d][0] for d in (0, 1, 2)]
    assert sorted((p["servings"], p["leftover_of"], p["recipe_id"]) for p in days[3]) == sorted(
        (1, c["id"], c["recipe_id"]) for c in cooks)  # a Reste-Tag of three dishes
    assert all(p["meal"] is None for meals in days.values() for p in meals)


def test_a_big_recipe_gives_the_next_day_its_leftovers(client, make_recipe):
    """AC-2: a recipe of 6 for 3 ranked first: the day after eats the other 3 (plain meal prep)."""
    big, *_ = ranked(make_recipe, 6, 4, 4, 4, 4, 4, 4)
    client.put("/api/household", json={"persons": 3})
    r = fill(client)
    days = week(client)
    monday = days[0]
    assert [(p["recipe_id"], p["servings"], p["eats"], p["leftover_of"]) for p in monday] == [(big, 6, 3, None)]
    assert [(p["recipe_id"], p["servings"], p["leftover_of"]) for p in days[1]] == [(big, 3, monday[0]["id"])]
    assert days[1][0]["leftover_day"] == NEXT_MONDAY.isoformat()
    # Wed-Fri cook 4 each; Saturday eats their 1 + 1 + 1; Sunday cooks again.
    assert (r["added"], r["leftover_days"], r["empty"]) == (5, 2, 0)
    assert sorted(p["leftover_of"] for p in days[5]) == sorted(days[d][0]["id"] for d in (2, 3, 4))


def test_a_surplus_is_taken_oldest_first_over_two_leftover_days(client, make_recipe):
    """AC-1/AC-2 edge: 8 portions for 3: Tuesday eats 3 of them, Thursday the last 2 with 1 of Wednesday's."""
    big, wed, *_ = ranked(make_recipe, 8, 4, 4, 4, 4, 4)
    client.put("/api/household", json={"persons": 3})
    r = fill(client)
    days = week(client)
    cook = days[0][0]
    assert (cook["recipe_id"], cook["servings"], cook["eats"]) == (big, 8, 3)
    assert [(p["recipe_id"], p["servings"], p["leftover_of"]) for p in days[1]] == [(big, 3, cook["id"])]
    assert [p["recipe_id"] for p in days[2]] == [wed] and days[2][0]["leftover_of"] is None
    assert sorted((p["recipe_id"], p["servings"], p["leftover_of"]) for p in days[3]) == sorted(
        [(big, 2, cook["id"]), (wed, 1, days[2][0]["id"])])
    assert (r["added"], r["leftover_days"]) == (5, 2)


@pytest.mark.parametrize(("taken", "leftover_on", "leftover_days"), [
    ((1,), 2, 2),  # Tuesday planned by hand: Wednesday eats Monday's leftovers, over the taken day (Sunday Thu-Sat's)
    ((1, 2), 3, 1),  # Tuesday and Wednesday: Thursday, 3 days after the cook day, still does
    ((1, 2, 3), None, 0),  # up to Thursday: Friday would be 4 days after, the leftovers are not planned
])
def test_leftovers_are_planned_at_most_three_days_after_their_cook_day(client, make_recipe, taken, leftover_on,
                                                                       leftover_days):
    """AC-3 (decision 3 of the user): a recipe of 6 for 3 on Monday, its 3 left over portions."""
    big, *_ = ranked(make_recipe, 6, 4, 4, 4, 4, 4, 4)
    client.put("/api/household", json={"persons": 3})
    for d in taken:
        client.post("/api/plan", json={"day": (NEXT_MONDAY + timedelta(days=d)).isoformat(), "title": "Essen bei Oma"})
    r = fill(client)
    days = week(client)
    cook = days[0][0]
    assert cook["recipe_id"] == big and cook["leftover_of"] is None
    of_monday = [d for d, meals in days.items() for p in meals if p["leftover_of"] == cook["id"]]
    assert of_monday == ([] if leftover_on is None else [leftover_on])
    for d in taken:  # the days planned by hand keep their entry, and only it
        assert [p["title"] for p in days[d]] == ["Essen bei Oma"]
    if leftover_on is None:
        assert days[4][0]["leftover_of"] is None and cook["eats"] == 6  # Friday cooks; Monday's surplus stays unplanned
    assert (r["leftover_days"], r["empty"]) == (leftover_days, 0)


def test_no_leftover_lies_more_than_three_days_after_its_cook_day(client, make_recipe):
    """AC-3, the analysis' example: Tue and Wed taken, so Monday's 1 portion is not eaten on Friday."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": 3})
    for d in (1, 2):
        client.post("/api/plan", json={"day": (NEXT_MONDAY + timedelta(days=d)).isoformat(), "title": "Essen bei Oma"})
    r = fill(client)
    assert r["leftover_days"] == 1  # Sunday eats Thu-Sat's surplus; Monday's ran out on Friday
    entries = {p["id"]: p for meals in week(client).values() for p in meals}
    monday = next(p for p in entries.values() if p["day"] == NEXT_MONDAY.isoformat())
    assert not [p for p in entries.values() if p["leftover_of"] == monday["id"]]
    assert all(p["leftover_of"] is None or p["leftover_of"] in r["ids"] for p in entries.values())
    for p in entries.values():
        if p["leftover_of"]:
            gap = date.fromisoformat(p["day"]) - date.fromisoformat(entries[p["leftover_of"]]["day"])
            assert timedelta(days=1) <= gap <= timedelta(days=3)


def test_the_surplus_of_meals_planned_by_hand_is_not_used(client, make_recipe):
    """Decision 4 of the user: only the fill's own cook days feed the leftover days."""
    ranked(make_recipe, *[4] * 7)
    own = make_recipe("Großer Eintopf", servings=6, ings=[("Linsen", 500, "g", PASTA)])
    client.put("/api/household", json={"persons": 3})
    hand = client.post("/api/plan", json={"day": NEXT_MONDAY.isoformat(), "recipe_id": own}).json()["id"]
    r = fill(client)
    days = week(client)
    assert [p["id"] for p in days[0]] == [hand]
    assert not [p for meals in days.values() for p in meals if p["leftover_of"] == hand]
    assert days[1][0]["leftover_of"] is None and days[1][0]["servings"] == 4  # Tuesday cooks
    assert r["leftover_days"] == 1  # Tue-Thu's surplus: Friday


def test_every_filled_day_feeds_the_household(client, make_recipe):
    """AC-4: no filled day is short of the household (no "N Portionen fehlen"); Mon-Thu eat exactly 3. Fri-Sun
    eat 4 each: their surplus finds no day before the week ends (see test-plan.md on AC-4)."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": 3})
    fill(client)
    eats = {d: sum(p["eats"] for p in meals) for d, meals in week(client).items()}
    assert sorted(eats) == list(range(7))
    assert all(n >= 3 for n in eats.values())
    assert [eats[d] for d in (0, 1, 2, 3)] == [3, 3, 3, 3]


def test_without_a_household_every_day_cooks_a_whole_recipe(client, make_recipe):
    """AC-5: no household size: as before, one recipe per free day at its servings, no leftover entries."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": None})
    r = fill(client)
    assert {k: r[k] for k in ("added", "leftover_days", "empty")} == {"added": 7, "leftover_days": 0, "empty": 0}
    days = week(client)
    assert [[(p["servings"], p["leftover_of"]) for p in days[d]] for d in range(7)] == [[(4, None)]] * 7


def test_servings_for_the_household_leave_nothing_over(client, make_recipe):
    """AC-5: household 3 and "Portionen" 3 in the sheet: every day cooks 3, no leftover entry."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": 3})
    r = fill(client, servings=3)
    assert (r["added"], r["leftover_days"], len(r["ids"])) == (7, 0, 7)
    assert all(p["servings"] == 3 and p["leftover_of"] is None for meals in week(client).values() for p in meals)


def test_recipes_smaller_than_the_household_leave_nothing_over(client, make_recipe):
    """AC-5 edge: recipes of 2 for 3 have no surplus; the planner shows what is missing, as today."""
    ranked(make_recipe, *[2] * 7)
    client.put("/api/household", json={"persons": 3})
    r = fill(client)
    assert (r["added"], r["leftover_days"]) == (7, 0)
    assert not [p for meals in week(client).values() for p in meals if p["leftover_of"]]


def test_leftover_days_take_the_chosen_slot(client, make_recipe):
    """AC-6: with Mittag, the Reste-Tag is a lunch; a dinner on that day stays and doesn't block it."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": 3})
    dinner = client.post("/api/plan", json={"day": (NEXT_MONDAY + timedelta(days=3)).isoformat(),
                                            "title": "Pizza", "meal": "Abend"}).json()["id"]
    r = fill(client, meal="Mittag")
    assert (r["added"], r["leftover_days"]) == (6, 1)
    thursday = week(client)[3]
    assert sorted((p["meal"], p["servings"]) for p in thursday if p["leftover_of"]) == [("Mittag", 1)] * 3
    assert [(p["id"], p["title"], p["meal"]) for p in thursday if not p["leftover_of"]] == [(dinner, "Pizza", "Abend")]


def test_a_day_with_lunch_planned_gets_no_leftovers(client, make_recipe):
    """AC-6: an existing Mittag entry on the day that would be the Reste-Tag: the day keeps it, nothing more."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": 3})
    lunch = client.post("/api/plan", json={"day": (NEXT_MONDAY + timedelta(days=3)).isoformat(),
                                           "title": "Kantine", "meal": "Mittag"}).json()
    r = fill(client, meal="Mittag")
    days = week(client)
    assert [(p["id"], p["title"], p["meal"], p["leftover_of"]) for p in days[3]] == [(lunch["id"], "Kantine", "Mittag", None)]
    assert all(p["meal"] == "Mittag" for meals in days.values() for p in meals)
    # Mon-Wed's surplus can't wait past Thursday's lunch for long: each runs out before 3 portions come together.
    assert (r["added"], r["leftover_days"]) == (6, 0)


@pytest.mark.parametrize("order", ["as returned", "reversed"])
def test_undo_removes_every_entry_of_the_fill(client, make_recipe, order):
    """AC-7: deleting the returned ids (as "Rückgängig" does) leaves the week as it was."""
    ranked(make_recipe, *[4] * 7)
    client.put("/api/household", json={"persons": 3})
    client.post("/api/plan", json={"day": (NEXT_MONDAY + timedelta(days=5)).isoformat(), "title": "Grillen"})
    before = client.get(f"/api/plan?start={NEXT_MONDAY.isoformat()}&days=7").json()
    r = fill(client)
    assert r["leftover_days"] == 1 and len(r["ids"]) == 8  # 5 cook days and 3 leftover entries
    for pid in (r["ids"] if order == "as returned" else r["ids"][::-1]):
        assert client.delete(f"/api/plan/{pid}").status_code == 200
    assert client.get(f"/api/plan?start={NEXT_MONDAY.isoformat()}&days=7").json() == before

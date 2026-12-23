"""Seasons (decision 0078): the model says which seasons a recipe fits; suggestions, "Woche füllen" and
swaps leave out what is out of season on its day. Not determined yet or none given: always in season."""
import json
from datetime import date, timedelta

import pytest

from app import db, ideas, importer, jobs, state
from app.models import RecipeIn

VEG = "Obst & Gemüse"


@pytest.mark.parametrize(("day", "season"), [
    (date(2026, 12, 1), "Winter"), (date(2027, 2, 28), "Winter"), (date(2026, 3, 1), "Frühling"),
    (date(2026, 6, 15), "Sommer"), (date(2026, 9, 1), "Herbst"), (date(2026, 11, 30), "Herbst"),
])
def test_the_season_of_a_day(day, season):
    assert ideas.season_of(day) == season


@pytest.mark.parametrize(("stored", "fits"), [
    (None, True), ("[]", True), ('["Winter"]', True), ('["Herbst", "Winter"]', True), ('["Sommer"]', False),
])
def test_a_recipe_is_in_season(stored, fits):
    assert ideas.in_season({"seasons": stored}, date(2026, 12, 24)) is fits


def test_the_models_seasons_are_normalized():
    assert importer.seasons_of({"seasons": ["Winter", "Herbst", "Karneval"]}) == ["Herbst", "Winter"]
    assert importer.seasons_of({"seasons": []}) == []  # the whole year
    assert importer.seasons_of({}) is None and importer.seasons_of({"seasons": "Winter"}) is None
    assert "seasons" in importer.RECIPE_TOOL["input_schema"]["required"]
    assert "seasons" in importer.FACTS_TOOL["input_schema"]["required"]


def recipe(make_recipe, title, ing, seasons=None, rating=3):
    rid = make_recipe(title, ings=[ing], seasons=seasons)
    db.q("UPDATE recipes SET rating=? WHERE id=?", rating, rid)
    return rid


def next_month(month):
    """The Monday of a week in that month after today."""
    d = date(date.today().year + 1, month, 8)
    return d - timedelta(days=d.weekday())


def test_suggestions_fill_and_swap_leave_out_what_is_out_of_season(client, make_recipe):
    soup = recipe(make_recipe, "Kürbissuppe", ("Kürbis", 1000, "g", VEG), ["Herbst", "Winter"], rating=5)
    asparagus = recipe(make_recipe, "Spargel", ("Spargel", 500, "g", VEG), ["Frühling"], rating=5)
    pasta = recipe(make_recipe, "Nudeln", ("Spaghetti", 250, "g", "Nudeln, Reis & Getreide"), [], rating=4)
    chili = recipe(make_recipe, "Chili", ("Hackfleisch", 500, "g", "Fleisch & Fisch"), None, rating=3)

    winter, spring = next_month(1), next_month(4)
    ids = lambda start: [r["id"] for r in client.get(f"/api/plan/suggestions?start={start}").json()]  # noqa: E731
    assert ids(winter) == [soup, pasta, chili]
    assert ids(spring) == [asparagus, pasta, chili]

    added = client.post("/api/plan/fill", json={"start": winter.isoformat(), "days": 4}).json()["ids"]
    assert [r["recipe_id"] for r in db.q("SELECT recipe_id FROM plan ORDER BY day")] == [soup, pasta, chili]
    assert len(added) == 3

    pid = client.post("/api/plan", json={"day": spring.isoformat(), "recipe_id": pasta}).json()["id"]
    assert client.post(f"/api/plan/{pid}/swap", json={}).json()["id"] == asparagus  # not the soup in April


def test_import_and_editor_keep_the_seasons(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {
        "title": "Kürbissuppe", "servings": 4, "ingredients": [{"name": "Kürbis", "amount": 1, "unit": "Stk."}],
        "steps": ["Kochen"], "seasons": ["Winter", "Herbst"]})
    rid = client.post("/api/recipes/import", json={"caption": "Kürbissuppe ..."}).json()["id"]
    body = lambda **extra: {"title": "Kürbissuppe", "servings": 4, "steps": ["Kochen"], "ingredients": [], **extra}  # noqa: E731
    get = lambda: client.get(f"/api/recipes/{rid}").json()["seasons"]  # noqa: E731
    assert get() == ["Herbst", "Winter"]
    client.put(f"/api/recipes/{rid}", json=body())  # omitted: kept
    assert get() == ["Herbst", "Winter"]
    client.put(f"/api/recipes/{rid}", json=body(seasons=["Winter"]))
    assert get() == ["Winter"]
    client.put(f"/api/recipes/{rid}", json=body(seasons=[]))
    assert get() == []
    r = client.put(f"/api/recipes/{rid}", json=body(seasons=["Fasching"]))
    assert r.status_code == 422 and "Saison" in r.json()["detail"]
    assert "seasons" in RecipeIn.model_fields

    backup = client.get("/api/backup").json()
    backup["recipes"][0]["seasons"] = ["Sommer"]
    db.q("DELETE FROM recipes")
    client.post("/api/backup", json=backup)
    assert client.get("/api/recipes").json()[0]["seasons"] == ["Sommer"]


def test_refreshing_the_facts_keeps_chosen_seasons_and_fills_missing_ones(client, monkeypatch, claude_key):
    answer = {"prep_minutes": 10, "cook_minutes": 30, "seasons": ["Winter"]}
    monkeypatch.setattr(importer, "estimate_facts", lambda r, page=None: answer)
    monkeypatch.setattr(jobs.nutrition, "fill_estimates", lambda rows: None)
    body = {"title": "Eintopf", "servings": 4, "steps": ["Kochen"], "ingredients": [],
            "facts": {"prep_minutes": 5, "cook_minutes": 5}}
    chosen = client.post("/api/recipes", json=body | {"seasons": ["Herbst"]}).json()["id"]
    open_ = client.post("/api/recipes", json=body).json()["id"]
    for rid in (chosen, open_):
        assert client.post(f"/api/recipes/{rid}/facts").json()["facts"]["prep_minutes"] == 10  # "Neu ermitteln"
    got = {r["id"]: r["seasons"] for r in client.get("/api/recipes").json()}
    assert got == {chosen: ["Herbst"], open_: ["Winter"]}

    # The bulk run: a recipe that has its times only gets the seasons
    db.q("UPDATE recipes SET seasons=NULL, facts=? WHERE id=?", json.dumps({"prep_minutes": 99, "cook_minutes": 0}), chosen)
    assert jobs.FactsFiller.incomplete() == [chosen]
    client.post("/api/facts")
    state.facts_filler.join()
    r = client.get(f"/api/recipes/{chosen}").json()
    assert (r["seasons"], r["facts"]["prep_minutes"]) == (["Winter"], 99)

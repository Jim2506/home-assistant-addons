"""Older recipes with today's ingredient rules, and possible duplicates (decision 0068)."""
import json
import os

import pytest

from app import db, duplicates, importer, state, tidy

NO_BATCH = {"batch": None, "batch_result": None}
GARLIC = ("Knoblauchzehen", 2, "Stk.", "Obst & Gemüse")
CHEESE = ("Schmelzkäse light", 200, "g", "Sonstiges")
ONION = ("Zwiebel", 1, "Stk.", "Obst & Gemüse")
TIDIED = {"Knoblauchzehen": {"name": "Knoblauch", "note": None, "prep": None, "category": "Obst & Gemüse"},
          "Schmelzkäse light": {"name": "Schmelzkäse", "note": "light", "prep": None, "category": "Milch, Käse & Eier"}}


@pytest.fixture
def model(monkeypatch):
    """The model's answer: TIDIED by name, the rest unchanged (None)."""
    calls = []

    def tidy_ingredients(ingredients, known_names=()):
        calls.append([i["name"] for i in ingredients])
        return [TIDIED.get(i["name"]) for i in ingredients]
    monkeypatch.setattr(importer, "tidy_ingredients", tidy_ingredients)
    return calls


def ingredients_of(rid):
    return json.loads(db.q("SELECT ingredients FROM recipes WHERE id=?", rid)[0]["ingredients"])


def body(ings, **extra):
    return {"title": "Nudeln", "servings": 2, "steps": ["Kochen"], "ingredients": ings, **extra}


def as_dicts(*ings):
    return [{"name": n, "amount": a, "unit": u, "category": c} for n, a, u, c in ings]


# --- The model's answer ------------------------------------------------------------------------

def test_the_answer_is_read_by_number_and_amounts_are_not_asked(monkeypatch):
    sent = {}

    def call_tool(system, tool, content, missing):
        sent.update(tool=tool["name"], text=content[0]["text"])
        return {"ingredients": [
            {"nr": 2, "name": " Knoblauch ", "note": "", "prep": "gehackt", "category": "Obst & Gemüse"},
            {"nr": 2, "name": "Doppelt", "category": "Sonstiges"},  # the second answer for 2 is ignored
            {"nr": 1, "name": "Käse", "note": "light", "prep": None, "category": "Quatsch"},  # unknown category: kept
            {"nr": 7, "name": "Erfunden"}, {"nr": "3", "name": "Text"}, "kaputt", {"nr": 3, "name": ""},
        ]}
    monkeypatch.setattr(importer, "call_tool", call_tool)
    ings = as_dicts(CHEESE, GARLIC, ONION)
    out = importer.tidy_ingredients(ings, ["Knoblauch"])
    assert out == [{"name": "Käse", "note": "light", "prep": None, "category": "Sonstiges"},
                   {"name": "Knoblauch", "note": None, "prep": "gehackt", "category": "Obst & Gemüse"}, None]
    assert sent["tool"] == "save_tidy"
    assert '"nr": 2, "name": "Knoblauchzehen", "amount": 2' in sent["text"]
    assert sent["text"].endswith("Bereits verwendete Zutatennamen:\nKnoblauch")


def test_no_usable_answer_changes_nothing(monkeypatch):
    monkeypatch.setattr(importer, "call_tool", lambda *a: {"ingredients": "nichts"})
    assert importer.tidy_ingredients(as_dicts(ONION)) == [None]


# --- One recipe in the editor ------------------------------------------------------------------

def test_the_editor_gets_a_proposal_with_the_same_amounts(client, model, claude_key):
    ings = [{**i, "note": None, "prep": "fein"} for i in as_dicts(GARLIC, CHEESE, ONION)]
    r = client.post("/api/recipes/tidy", json={"ingredients": ings}).json()
    assert r["changed"] == 2
    assert [(i["name"], i["amount"], i["unit"], i["note"], i["prep"]) for i in r["ingredients"]] == [
        ("Knoblauch", 2, "Stk.", None, None), ("Schmelzkäse", 200, "g", "light", None), ("Zwiebel", 1, "Stk.", None, "fein")]
    assert model == [["Knoblauchzehen", "Schmelzkäse light", "Zwiebel"]]


def test_a_failing_model_is_a_german_error(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "tidy_ingredients", lambda *a: (_ for _ in ()).throw(RuntimeError("Kein API-Key")))
    r = client.post("/api/recipes/tidy", json={"ingredients": as_dicts(ONION)})
    assert r.status_code == 502 and r.json()["detail"] == "Die Zutaten konnten nicht aufgeräumt werden: Kein API-Key"
    assert client.post("/api/recipes/tidy", json={"ingredients": []}).status_code == 422


def test_saving_the_tidied_ingredients_takes_links_and_marks_along(client, make_recipe):
    rid = make_recipe("Nudeln", ings=(GARLIC, CHEESE, ONION))
    other = make_recipe("Suppe", ings=(GARLIC,))
    db.q("INSERT INTO tracker_products(key,name,product_id) VALUES('knoblauchzehen','Knoblauchzehen',7)")
    db.q("INSERT INTO tracker_products(key,name,product_id) VALUES('schmelzkäse','Schmelzkäse',8)")  # the new name has one
    db.q("INSERT INTO tracker_products(key,name,product_id) VALUES('schmelzkäse light','Schmelzkäse light',9)")
    client.put("/api/pantry", json={"name": "Knoblauchzehen", "have": True})
    lid = client.post("/api/shopping/recipes", json={"recipe_id": rid, "excluded": ["Schmelzkäse light"]}).json()["id"]
    olid = client.post("/api/shopping/recipes", json={"recipe_id": other, "excluded": ["Knoblauchzehen"]}).json()["id"]
    pid = client.post("/api/plan", json={"days": ["2026-12-22"], "recipe_id": rid}).json()
    db.q("UPDATE plan SET thaw=? WHERE recipe_id=?", json.dumps(["Knoblauchzehen", "Knoblauch"]), rid)
    tidied = [{"name": "Knoblauch", "amount": 2, "unit": "Stk.", "category": "Obst & Gemüse"},
              {"name": "Schmelzkäse", "amount": 200, "unit": "g", "note": "light", "category": "Milch, Käse & Eier"},
              {"name": "Zwiebel", "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"}]
    assert client.put(f"/api/recipes/{rid}", json=body(tidied, tidied=True)).status_code == 200
    links = {r["key"]: r["product_id"] for r in db.q("SELECT key, product_id FROM tracker_products")}
    assert links == {"knoblauchzehen": 7, "knoblauch": 7, "schmelzkäse": 8, "schmelzkäse light": 9}
    assert client.get("/api/pantry").json() == ["Knoblauch", "Knoblauchzehen"]  # the soup still uses the old name
    excluded = {r["id"]: json.loads(r["excluded"]) for r in db.q("SELECT id, excluded FROM shopping_recipes")}
    assert excluded == {lid: ["schmelzkäse"], olid: ["knoblauchzehen"]}
    assert json.loads(db.q("SELECT thaw FROM plan")[0]["thaw"]) == ["Knoblauch"]
    assert db.q("SELECT id, tidied FROM recipes ORDER BY id") == [{"id": rid, "tidied": 1}, {"id": other, "tidied": 0}]
    assert pid


def test_a_tidied_recipe_saved_in_the_background_wakes_the_plan_sensors(client, make_recipe, monkeypatch):
    """The bulk run and a batch's answers save through tidy.save, outside any request (BUG-005)."""
    rid = make_recipe("Nudeln", ings=(GARLIC,))
    woken = []
    monkeypatch.setattr(state, "sensors", type("Sensors", (), {"changed": lambda self: woken.append(1)})())
    assert tidy.save(rid, [{"name": "Knoblauch", "amount": 2, "unit": "Stk.", "category": "Obst & Gemüse"}])
    assert woken
    woken.clear()
    assert not tidy.save(rid + 1000, [])  # gone meanwhile: nothing changed
    assert not woken
    monkeypatch.setattr(state, "sensors", None)  # plan sensors switched off
    assert tidy.save(rid, [{"name": "Knoblauch", "amount": 3, "unit": "Stk.", "category": "Obst & Gemüse"}])


def test_an_edit_without_tidying_keeps_the_mark_and_moves_nothing(client, make_recipe):
    rid = make_recipe("Nudeln", ings=(GARLIC,))
    client.put("/api/pantry", json={"name": "Knoblauchzehen", "have": True})
    client.put(f"/api/recipes/{rid}", json=body(as_dicts(("Knoblauch", 2, "Stk.", "Obst & Gemüse"))))
    assert client.get("/api/pantry").json() == ["Knoblauchzehen"]
    assert db.q("SELECT tidied FROM recipes") == [{"tidied": 0}]


def test_a_rename_by_hand_keeps_what_is_left_off_and_thawed(client, make_recipe):
    """Decision 0075: the list and the plan follow the new name of this recipe's ingredient; product
    links and the pantry don't (a new name typed in may be another ingredient)."""
    rid = make_recipe("Nudeln", ings=(GARLIC, ONION))
    db.q("INSERT INTO tracker_products(key,name,product_id) VALUES('knoblauchzehen','Knoblauchzehen',7)")
    lid = client.post("/api/shopping/recipes", json={"recipe_id": rid, "excluded": ["Knoblauchzehen"]}).json()["id"]
    client.post("/api/plan", json={"days": ["2026-12-22"], "recipe_id": rid})
    db.q("UPDATE plan SET thaw=? WHERE recipe_id=?", json.dumps(["Knoblauchzehen"]), rid)
    renamed = as_dicts(("Knoblauch", 2, "Stk.", "Obst & Gemüse"), ("Zwiebel", 1, "Stk.", "Obst & Gemüse"))
    assert client.put(f"/api/recipes/{rid}", json=body(renamed)).status_code == 200
    assert json.loads(db.q("SELECT excluded FROM shopping_recipes WHERE id=?", lid)[0]["excluded"]) == ["knoblauch"]
    assert json.loads(db.q("SELECT thaw FROM plan")[0]["thaw"]) == ["Knoblauch"]
    assert [i["name"] for i in client.get("/api/shopping").json()["items"]] == ["Zwiebel"]  # still left off
    assert db.q("SELECT key FROM tracker_products") == [{"key": "knoblauchzehen"}]


def test_only_ingredients_in_the_same_place_with_the_same_amount_count_as_renamed():
    old = as_dicts(GARLIC, CHEESE, ONION)
    new = as_dicts(("Knoblauch", 2, "Stk.", "x"), ("Käse", 100, "g", "x"), ("zwiebel ", 1, "Stk.", "x"), ("Salz", None, None, "x"))
    assert tidy.renames(old, new) == {"knoblauchzehen": "Knoblauch"}


PESTO = ("Knoblauch", "Basilikum", "Käse")


PASSED_ON = {
    # (name, the name it had) per row; which name has Basilikum's marks then: told by the editor, or guessed
    # without it (None: can't be told from a rename then)
    "removed": (["Knoblauch", "Käse"], "Basilikum", "Basilikum"),
    "inserted": ([("Olivenöl", None), "Knoblauch", "Basilikum", "Käse"], "Basilikum", "Basilikum"),
    "renamed": (["Knoblauch", ("Thai-Basilikum", "Basilikum"), "Käse"], "Thai-Basilikum", "Thai-Basilikum"),
    "two names swapped": (["Knoblauch", ("Käse", "Basilikum"), ("Basilikum", "Käse")], "Basilikum", "Basilikum"),
    "renamed, the one before removed": ([("Thai-Basilikum", "Basilikum"), "Käse"], "Thai-Basilikum", "Basilikum"),
    "removed, the one after renamed": (["Knoblauch", ("Emmentaler", "Käse")], "Basilikum", None),
    "removed, a new one in its place": (["Knoblauch", ("Minze", None), "Käse"], "Basilikum", None),
    "a name the recipe never had": ([("Knoblauch", "KNOBLAUCH "), ("Pesto", "Petersilie"), "Käse"], "Basilikum", None),
    "renamed to one already there": (["Knoblauch", ("Käse", "Basilikum"), "Käse"], "Käse", "Basilikum"),
}


@pytest.mark.parametrize("case, told", [(c, told) for c in PASSED_ON for told in (True, False) if told or PASSED_ON[c][2]])
def test_only_a_renamed_ingredient_passes_its_product_and_marks_on(client, make_recipe, case, told):
    """BUG-211: ingredients were compared by position, so the one after a removed one took over what belonged to it."""
    rows, known, guessed = PASSED_ON[case]
    rid = make_recipe("Pesto", ings=[(n, 2, "Stk.", "Sonstiges") for n in PESTO])
    db.q("INSERT INTO tracker_products(key,name,product_id) VALUES('basilikum','Basilikum',7)")
    client.put("/api/pantry", json={"name": "Basilikum", "have": True})
    client.post("/api/shopping/recipes", json={"recipe_id": rid, "excluded": ["Basilikum"]})
    client.post("/api/plan", json={"days": ["2026-12-22"], "recipe_id": rid})
    db.q("UPDATE plan SET thaw=?", json.dumps(["Basilikum"]))
    rows = [(r, r) if isinstance(r, str) else r for r in rows]
    ings = [{"name": n, "amount": 2, "unit": "Stk.", **({"old_name": old} if told else {})} for n, old in rows]
    r = client.put(f"/api/recipes/{rid}", json=body(ings, tidied=True))
    assert r.status_code == 200, r.text
    now = known if told else guessed
    both = sorted({"Basilikum", now})  # the old name keeps its product and stays at home: other recipes may use it
    assert db.q("SELECT name, product_id FROM tracker_products ORDER BY name") == [{"name": n, "product_id": 7} for n in both]
    assert client.get("/api/pantry").json() == both
    assert json.loads(db.q("SELECT excluded FROM shopping_recipes")[0]["excluded"]) == [now.lower()]
    assert json.loads(db.q("SELECT thaw FROM plan")[0]["thaw"]) == [now]


def test_the_name_an_ingredient_had_is_not_stored(client, model, claude_key):
    """BUG-211: it only says what was renamed; also a name longer than today's limit, from an older version, is taken."""
    ings = [{**i, "old_name": "Zwiebeln"} for i in as_dicts(ONION)]
    rid = client.post("/api/recipes", json=body(ings)).json()["id"]
    assert "old_name" not in ingredients_of(rid)[0]
    assert "old_name" not in client.post("/api/recipes/tidy", json={"ingredients": ings}).json()["ingredients"][0]
    long = "Zwiebel " * 40 + "rot"
    db.q("UPDATE recipes SET ingredients=? WHERE id=?", json.dumps([{**ings[0], "name": long}]), rid)
    client.post("/api/shopping/recipes", json={"recipe_id": rid, "excluded": []})
    db.q("UPDATE shopping_recipes SET excluded=?", json.dumps([long.lower()]))
    assert client.put(f"/api/recipes/{rid}", json=body([{**ings[0], "old_name": long}])).status_code == 200
    assert json.loads(db.q("SELECT excluded FROM shopping_recipes")[0]["excluded"]) == ["zwiebel"]
    assert "old_name" not in ingredients_of(rid)[0]
    assert client.put(f"/api/recipes/{rid}", json=body([{**ings[0], "old_name": "x" * 100_000}])).status_code == 200
    r = client.put(f"/api/recipes/{rid}", json=body([{**ings[0], "old_name": 5}]))
    assert r.status_code == 422 and "Bisheriger Name" in r.json()["detail"]


def test_new_recipes_follow_todays_rules_already(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {
        "title": "Import", "servings": 2, "ingredients": as_dicts(ONION), "steps": [], "warnings": []})
    monkeypatch.setattr(importer, "estimate_ingredients", lambda items: {})
    client.post("/api/recipes/import", json={"caption": "Zwiebel"})
    client.post("/api/recipes", json=body(as_dicts(ONION)))
    assert db.q("SELECT tidied FROM recipes") == [{"tidied": 1}, {"tidied": 1}]


# --- All older recipes in the background ---------------------------------------------------------

def test_all_older_recipes_are_tidied_in_the_background(client, make_recipe, model, claude_key):
    a = make_recipe("A", ings=(GARLIC, ONION))
    b = make_recipe("B", ings=(CHEESE,))
    make_recipe("Leer")
    done = client.post("/api/recipes", json=body(as_dicts(GARLIC))).json()["id"]
    client.put("/api/pantry", json={"name": "Knoblauchzehen", "have": True})
    assert client.get("/api/tidy").json() == {
        "missing": 2, "running": False, "done": 0, "failed": 0, "changed": 0, "total": 0, "error": None, **NO_BATCH}
    assert client.post("/api/tidy").json()["total"] == 2
    state.tidier.join()
    assert client.get("/api/tidy").json() == {
        "missing": 0, "running": False, "done": 2, "failed": 0, "changed": 2, "total": 2, "error": None, **NO_BATCH}
    assert [i["name"] for i in ingredients_of(a)] == ["Knoblauch", "Zwiebel"]
    assert ingredients_of(b)[0] | {"amount": 200} == {"name": "Schmelzkäse", "note": "light", "prep": None, "amount": 200,
                                                      "unit": "g", "category": "Milch, Käse & Eier"}
    assert [i["name"] for i in ingredients_of(done)] == ["Knoblauchzehen"]  # typed by hand: left alone
    assert client.get("/api/pantry").json() == ["Knoblauch", "Knoblauchzehen"]
    assert sorted(model) == [["Knoblauchzehen", "Zwiebel"], ["Schmelzkäse light"]]
    assert os.path.isfile(f"{db.DB}.before-tidy.bak")


def test_the_bulk_run_stops_after_failures_in_a_row(client, make_recipe, monkeypatch, claude_key):
    calls = []

    def fail(ingredients, known_names=()):
        calls.append(1)
        raise RuntimeError("Kein API-Key")
    monkeypatch.setattr(importer, "tidy_ingredients", fail)
    for t in "ABCDE":
        make_recipe(t, ings=(ONION,))
    client.post("/api/tidy")
    state.tidier.join()
    status = client.get("/api/tidy").json()
    assert len(calls) == tidy.Tidier.STOP_AFTER == 3
    assert (status["missing"], status["failed"], status["running"], status["error"]) == (5, 3, False, "Kein API-Key")


def test_nothing_to_tidy_starts_nothing(client, claude_key):
    assert client.post("/api/tidy").json()["running"] is False
    assert not os.path.exists(f"{db.DB}.before-tidy.bak")


# --- Duplicates ---------------------------------------------------------------------------------

def test_the_same_title_is_a_possible_duplicate(client, make_recipe):
    a = make_recipe("Chili sin Carne", ings=(ONION,))
    b = make_recipe("chili  sin carne!", ings=(GARLIC,))
    make_recipe("Chili con Carne", ings=(CHEESE,))
    assert client.get("/api/recipes/duplicates").json() == [{
        "a": {"id": a, "title": "Chili sin Carne", "thumbnail": None},
        "b": {"id": b, "title": "chili  sin carne!", "thumbnail": None}, "reason": "title"}]


SPICE = "Gewürze, Öle & Soßen"


def test_mostly_the_same_ingredients_is_a_possible_duplicate(client, make_recipe):
    base = (("Nudeln", 200, "g", "x"), ("Tomaten", 400, "g", "x"), ("Zwiebeln", 1, "Stk.", "x"), ("Knoblauch", 2, "Stk.", "x"))
    a = make_recipe("Pasta", ings=base)
    b = make_recipe("Tomatennudeln", ings=(("Nudel", 250, "g", "x"), ("Tomate", 3, "Stk.", "x"), ("Zwiebel", 1, "Stk.", "x"),
                                           ("Knoblauchzehen", 1, "Stk.", "x"), ("Salz", None, None, SPICE)))
    make_recipe("Andere Pasta", ings=base[:3] + (("Speck", 100, "g", "x"), ("Sahne", 200, "ml", "x")))  # 3 of 6
    make_recipe("Kurz", ings=base[:3])  # too few to compare
    assert [(p["a"]["id"], p["b"]["id"], p["reason"]) for p in client.get("/api/recipes/duplicates").json()] == [
        (a, b, "ingredients")]


def test_spices_dont_make_recipes_the_same():
    spices = [{"name": n, "category": SPICE} for n in ("Salz", "Pfeffer", "Öl", "Paprika", "Chili")]
    assert duplicates.ingredient_keys(spices) == set()


def test_a_pair_marked_as_no_duplicate_is_not_shown_again(client, make_recipe):
    a = make_recipe("Suppe", ings=(ONION,))
    b = make_recipe("Suppe", ings=(GARLIC,))
    assert client.post("/api/recipes/duplicates/ignore", json={"a": b, "b": a}).json() == {"ok": True}
    assert client.post("/api/recipes/duplicates/ignore", json={"a": a, "b": b}).status_code == 200  # twice is fine
    assert client.get("/api/recipes/duplicates").json() == []
    assert client.post("/api/recipes/duplicates/ignore", json={"a": a, "b": 999}).status_code == 404
    assert client.post("/api/recipes/duplicates/ignore", json={"a": a, "b": a}).status_code == 404
    client.delete(f"/api/recipes/{b}")
    assert db.q("SELECT * FROM not_duplicates") == []  # gone with the recipe


def test_an_import_that_looks_like_a_saved_recipe_gets_a_warning(client, make_recipe, monkeypatch, claude_key):
    make_recipe("Linsensuppe", ings=(ONION,))
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {
        "title": "Linsensuppe", "servings": 2, "ingredients": as_dicts(ONION), "steps": [], "warnings": []})
    monkeypatch.setattr(importer, "estimate_ingredients", lambda items: {})
    r = client.post("/api/recipes/import", json={"caption": "Linsensuppe"}).json()
    assert r["warnings"] == ["Ähnlich wie „Linsensuppe“, vielleicht doppelt."]


def test_the_backup_keeps_which_recipes_are_tidied(client, make_recipe):
    make_recipe("Alt", ings=(ONION,))
    client.post("/api/recipes", json=body(as_dicts(ONION), title="Neu"))
    data = client.get("/api/backup").json()
    assert [(r["title"], r["tidied"]) for r in data["recipes"]] == [("Alt", False), ("Neu", True)]
    db.q("DELETE FROM recipes")
    client.post("/api/backup", json=data)
    assert db.q("SELECT title, tidied FROM recipes ORDER BY id") == [{"title": "Alt", "tidied": 0}, {"title": "Neu", "tidied": 1}]

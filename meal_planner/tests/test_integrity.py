"""Data integrity (decision 0045): ids never given twice, merging keeps what was left off, and requests
at the same moment don't make doubles."""
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app import db, recipe_collections, recipes, schema, shopping

TODAY = date.today().isoformat()


def at_once(fn, n=8):
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(lambda _: fn(), range(n)))


# --- Ids --------------------------------------------------------------------------------------------


def test_the_id_of_a_deleted_plan_entry_is_not_given_again(client, make_recipe):
    rid = make_recipe("Suppe")
    first = client.post("/api/plan", json={"day": TODAY, "recipe_id": rid}).json()["id"]
    newest = client.post("/api/plan", json={"day": TODAY, "recipe_id": rid}).json()["id"]
    client.delete(f"/api/plan/{newest}")
    again = client.post("/api/plan", json={"day": TODAY, "recipe_id": rid}).json()["id"]
    assert again > newest > first  # the Ernährungstagebuch still knows `newest` as eaten


def test_the_id_of_a_deleted_recipe_is_not_given_again(client, make_recipe):
    make_recipe("Suppe")
    newest = make_recipe("Salat")
    client.delete(f"/api/recipes/{newest}")
    assert make_recipe("Kuchen") > newest


def test_migration_keeps_rows_columns_and_ids(tmp_path, monkeypatch):
    path = tmp_path / "v14.db"
    monkeypatch.setattr(db, "DB", str(path))
    c = sqlite3.connect(path, isolation_level=None)
    c.row_factory = sqlite3.Row  # as migrate() runs the steps
    for stmt in schema.SCHEMA:
        c.execute(stmt)
    for _, step in schema.MIGRATIONS[:14]:
        step(c)
    c.execute("PRAGMA user_version=14")  # as left by 0.26.1
    c.execute("INSERT INTO recipes(id,title,servings,ingredients,steps,rating) VALUES(3,'Suppe',2,'[]','[]',5),(9,'Salat',1,'[]','[]',NULL)")
    c.execute("INSERT INTO plan(id,day,recipe_id,servings,meal,thaw) VALUES(4,?,3,2,'Mittag','[\"Erbsen\"]')", (TODAY,))
    c.close()
    schema.init_db()
    for table in ("plan", "recipes"):
        sql = db.q("SELECT sql FROM sqlite_master WHERE name=?", table)[0]["sql"]
        assert "id INTEGER PRIMARY KEY AUTOINCREMENT" in sql
    assert db.q("SELECT id, title, rating FROM recipes ORDER BY id") == [
        {"id": 3, "title": "Suppe", "rating": 5}, {"id": 9, "title": "Salat", "rating": None}]
    assert db.q("SELECT id, meal, thaw FROM plan") == [{"id": 4, "meal": "Mittag", "thaw": '["Erbsen"]'}]
    db.q("DELETE FROM recipes WHERE id=9")
    assert db.q("INSERT INTO recipes(title,servings,ingredients,steps) VALUES('Neu',2,'[]','[]')") == 10


# --- Merging ingredients -------------------------------------------------------------------------------


def test_merging_keeps_what_was_left_off(client, make_recipe):
    rid = make_recipe("Pasta", ings=[("Knoblauchzehen", 2, "Stk.", "Obst & Gemüse"), ("Erbsen", 100, "g", "Tiefkühl")])
    client.put("/api/pantry", json={"name": "Knoblauchzehen", "have": True})
    pid = client.post("/api/plan", json={"day": TODAY, "recipe_id": rid}).json()["id"]
    client.put(f"/api/plan/{pid}", json={"thaw": ["Knoblauchzehen", "Erbsen"]})
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    assert "Knoblauchzehen" not in {i["name"] for i in client.get("/api/shopping").json()["items"]}
    client.post("/api/ingredients/merge", json={"names": ["Knoblauchzehen"], "target": "Knoblauch"})
    assert "Knoblauch" not in {i["name"] for i in client.get("/api/shopping").json()["items"]}  # still left off
    assert client.get("/api/pantry").json() == ["Knoblauch"]
    week = {p["id"]: p["thaw"] for p in client.get(f"/api/plan?start={TODAY}&days=1").json()}
    assert week[pid] == ["Knoblauch", "Erbsen"]
    excluded = json.loads(db.q("SELECT excluded FROM shopping_recipes")[0]["excluded"])
    assert excluded == ["knoblauch", "erbsen"]


def test_merging_into_a_name_that_is_already_there_keeps_one(client, make_recipe):
    rid = make_recipe("Pasta", ings=[("Knoblauchzehen", 2, "Stk.", "Obst & Gemüse"), ("Knoblauch", 1, "Stk.", "Obst & Gemüse")])
    pid = client.post("/api/plan", json={"day": TODAY, "recipe_id": rid}).json()["id"]
    client.put(f"/api/plan/{pid}", json={"thaw": ["Knoblauch", "Knoblauchzehen"]})
    client.put("/api/pantry", json={"name": "Knoblauch", "have": True})
    client.put("/api/pantry", json={"name": "Knoblauchzehen", "have": True})
    client.post("/api/ingredients/merge", json={"names": ["Knoblauchzehen"], "target": "Knoblauch"})
    assert client.get("/api/pantry").json() == ["Knoblauch"]
    assert {p["id"]: p["thaw"] for p in client.get(f"/api/plan?start={TODAY}&days=1").json()}[pid] == ["Knoblauch"]


def test_merging_moves_the_link_to_a_tracker_product(client, make_recipe):
    make_recipe("Brot", ings=[("Frischkäse light", 1, "Packung", "Sonstiges")])
    db.q("INSERT INTO tracker_products(key,name,product_id) VALUES('frischkäse light','Frischkäse light',100)")
    client.post("/api/ingredients/merge", json={"names": ["Frischkäse light"], "target": "Frischkäse"})
    assert db.q("SELECT product_id FROM tracker_products WHERE key='frischkäse'") == [{"product_id": 100}]


# --- At the same moment ----------------------------------------------------------------------------


def test_a_plan_entry_goes_on_the_list_once_however_often_it_is_tapped(client, make_recipe):
    rid = make_recipe("Suppe", ings=[("Linsen", 200, "g", "Sonstiges")])
    pid = client.post("/api/plan", json={"day": TODAY, "recipe_id": rid}).json()["id"]
    replies = at_once(lambda: client.post("/api/shopping/recipes", json={"plan_id": pid}))
    assert {r.status_code for r in replies} == {200}
    assert len({r.json()["id"] for r in replies}) == 1
    assert db.q("SELECT count(*) n FROM shopping_recipes")[0]["n"] == 1


def test_a_collection_is_made_once(client):
    replies = at_once(lambda: client.post("/api/collections", json={"name": "Suppen"}))
    assert sorted(r.status_code for r in replies) == [200] + [409] * 7


def hold_both(monkeypatch, module, name):
    """Two requests wait for each other after module.name (they have read and not written yet), or the second
    one can't get there because it waits for the first one's write lock."""
    real, both = getattr(module, name), threading.Barrier(2, timeout=1)

    def held(*a, **k):
        out = real(*a, **k)
        try:
            both.wait()
        except threading.BrokenBarrierError:
            pass
        return out
    monkeypatch.setattr(module, name, held)


def test_a_week_put_on_the_list_twice_at_once_is_on_it_once(client, make_recipe, monkeypatch):
    """BUG-143: both requests found the plan entry not on the list yet; the later one ended in a server error."""
    client.post("/api/plan", json={"day": TODAY, "recipe_id": make_recipe("Suppe")})
    hold_both(monkeypatch, shopping, "excluded_json")
    week = {"start": TODAY, "end": (date.today() + timedelta(days=1)).isoformat()}
    replies = at_once(lambda: client.post("/api/shopping/recipes/range", json=week), 2)
    assert [r.status_code for r in replies] == [200, 200]
    assert sorted(r.json()["added"] for r in replies) == [0, 1]
    assert db.q("SELECT count(*) n FROM shopping_recipes")[0]["n"] == 1


def test_two_collections_renamed_to_one_name_at_once(client, monkeypatch):
    """BUG-143: both requests found the name free; the later one is refused in German, not an error."""
    ids = [client.post("/api/collections", json={"name": n}).json()["id"] for n in ("Suppen", "Eintöpfe")]
    hold_both(monkeypatch, recipe_collections, "refuse_taken")
    with ThreadPoolExecutor(2) as pool:
        replies = sorted(pool.map(lambda cid: client.put(f"/api/collections/{cid}", json={"name": "Warmes"}), ids),
                         key=lambda r: r.status_code)
    assert [r.status_code for r in replies] == [200, 409]
    assert replies[1].json()["detail"] == "Die Sammlung „Warmes“ gibt es schon"


def test_a_recipe_saved_while_ingredients_are_merged_keeps_its_change(client, make_recipe, monkeypatch):
    """BUG-143: the merge wrote back the ingredients it had read, over a recipe saved in between."""
    rid = make_recipe("Suppe", ings=[("Knoblauchzehen", 2, "Stk.", "Sonstiges")])
    read, saves = recipes.recipe_ingredients, []
    changed = {"title": "Suppe", "servings": 2, "steps": ["Kochen"],
               "ingredients": [{"name": "Lauch", "amount": 1, "unit": "Stk.", "category": "Sonstiges"}]}

    def read_then_save(c):
        rows = read(c)
        saves.append(threading.Thread(target=client.put, args=(f"/api/recipes/{rid}",), kwargs={"json": changed}))
        saves[0].start()
        saves[0].join(0.5)  # done by then, unless it has to wait for the merge
        return rows
    monkeypatch.setattr(recipes, "recipe_ingredients", read_then_save)
    r = client.post("/api/ingredients/merge", json={"names": ["Knoblauchzehen"], "target": "Knoblauch"})
    assert r.json() == {"recipes": 1}
    saves[0].join(10)
    assert [i["name"] for i in client.get(f"/api/recipes/{rid}").json()["ingredients"]] == ["Lauch"]

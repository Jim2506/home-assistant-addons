"""Automatic categories (decision 0076): known names from the recipes, new ones from the model in one call."""
from datetime import UTC, datetime, timedelta

import pytest
from app import categories, claude, db


@pytest.fixture
def model(monkeypatch):
    """The model's answers: calls records each request's names; answer maps name -> category."""
    calls, answer = [], {}

    def call_tool(system, tool, content, missing, max_tokens=8000):
        names = content[0]["text"].split("\n")
        calls.append(names)
        assert tool["name"] == "save_categories"
        return {"items": [{"name": n, "category": answer[n]} for n in names if n in answer]}

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(claude, "call_tool", call_tool)
    return calls, answer


def body(*ingredients):
    return {"title": "Salat", "servings": 2, "ingredients": [{"name": n, "category": c} for n, c in ingredients]}


def test_editor_leaves_the_category_out_known_names_take_theirs(client, model):
    calls, _ = model
    client.post("/api/recipes", json=body(("Gurke", "Obst & Gemüse"), ("Feta", "Milch, Käse & Eier")))
    r = client.post("/api/recipes", json=body(("gurke", None), ("Feta", None), ("Essig", "Gewürze, Öle & Soßen"))).json()
    assert [i["category"] for i in r["ingredients"]] == ["Obst & Gemüse", "Milch, Käse & Eier", "Gewürze, Öle & Soßen"]
    assert calls == []  # nothing new: no request


def test_new_names_are_asked_together_once(client, model):
    calls, answer = model
    answer.update({"Halloumi": "Milch, Käse & Eier", "Granatapfel": "Obst & Gemüse"})
    r = client.post("/api/recipes", json=body(("Halloumi", None), ("Granatapfel", None), ("halloumi", None))).json()
    assert [i["category"] for i in r["ingredients"]] == ["Milch, Käse & Eier", "Obst & Gemüse", "Milch, Käse & Eier"]
    assert calls == [["Halloumi", "Granatapfel"]]
    rid = r["id"]
    client.put(f"/api/recipes/{rid}", json=body(("Halloumi", None), ("Granatapfel", None)))
    assert len(calls) == 1  # now known from the saved recipe


def test_without_an_answer_the_names_stay_sonstiges(client, model, monkeypatch):
    calls, _ = model
    r = client.post("/api/recipes", json=body(("Wundertüte", None))).json()
    assert r["ingredients"][0]["category"] == "Sonstiges"  # the model left it out
    monkeypatch.setattr(claude, "call_tool", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("weg")))
    assert client.post("/api/recipes", json=body(("Zauberpulver", None))).json()["ingredients"][0]["category"] == "Sonstiges"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert client.post("/api/recipes", json=body(("Feenstaub", None))).status_code == 200


def test_the_request_counts_against_the_persons_limit(client, model, monkeypatch):
    calls, answer = model
    answer["Tofu"] = "Milch, Käse & Eier"
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    client.post("/api/recipes", json=body(("Tofu", None)))
    assert claude.used_today("local") == 1
    r = client.post("/api/recipes", json=body(("Tempeh", None))).json()  # limit reached: saved anyway
    assert (r["ingredients"][0]["category"], len(calls)) == ("Sonstiges", 1)


def test_omitted_category_is_still_sonstiges(client):
    """Other clients (backups, older pages) that leave the field out: as before, no request."""
    r = client.post("/api/recipes", json={"title": "Brot", "servings": 1, "ingredients": [{"name": "Mehl"}]}).json()
    assert r["ingredients"][0]["category"] == "Sonstiges"


# --- The shopping list (decision 0077) ------------------------------------------------------------

def items(client):
    return {i["name"]: (i["category"], i["category_pending"] is not None) for i in client.get("/api/shopping").json()["items"]}


def later(minutes):
    return datetime.now(UTC) + timedelta(minutes=minutes)


def test_items_by_hand_take_a_known_category_and_the_others_wait(client, model):
    calls, answer = model
    client.post("/api/recipes", json=body(("Milch", "Milch, Käse & Eier")))
    for name in ("milch", "Klopapier", "Spülmittel"):
        client.post("/api/shopping", json={"name": name})
    assert items(client) == {"milch": ("Milch, Käse & Eier", False), "Klopapier": ("Sonstiges", True),
                             "Spülmittel": ("Sonstiges", True)}
    assert categories.sort_in_list(later(1)) == 0  # the list is still being written
    assert calls == []
    answer.update({"Klopapier": "Sonstiges", "Spülmittel": "Konserven & Vorräte"})
    assert categories.sort_in_list(later(3)) == 2
    assert calls == [["Klopapier", "Spülmittel"]]  # one call for all
    assert items(client)["Spülmittel"] == ("Konserven & Vorräte", False)
    client.post("/api/shopping/check", json={"name": "Spülmittel", "unit": None, "checked": True})
    client.delete("/api/shopping/checked")
    client.post("/api/shopping", json={"name": "spülmittel"})  # learned: sorted in at once
    assert items(client)["spülmittel"] == ("Konserven & Vorräte", False)
    assert categories.sort_in_list(later(30)) == 0 and len(calls) == 1


def test_no_item_waits_longer_than_ten_minutes(client, model):
    calls, _ = model
    client.post("/api/shopping", json={"name": "Kerzen"})
    db.q("UPDATE shopping SET category_pending=?", (datetime.now(UTC) - timedelta(minutes=9)).isoformat())
    client.post("/api/shopping", json={"name": "Batterien"})  # just now
    assert categories.sort_in_list(later(0.5)) == 0
    assert categories.sort_in_list(later(1.5)) == 2  # the first waited ten minutes
    assert items(client) == {"Kerzen": ("Sonstiges", False), "Batterien": ("Sonstiges", False)}


def test_without_a_key_nothing_waits(client):
    client.post("/api/shopping", json={"name": "Kerzen"})
    assert items(client) == {"Kerzen": ("Sonstiges", False)}


def test_items_added_in_ha_wait_too(client, model):
    from app.shopping import TodoStore
    TodoStore.add("Alufolie")
    assert items(client) == {"Alufolie": ("Sonstiges", True)}


def test_edit_an_item_category_everywhere_and_its_quantity(client, model, make_recipe):
    rid = make_recipe("Suppe", 2, [("Kartoffeln", 500, "g", "Sonstiges"), ("Salz", None, None, "Gewürze, Öle & Soßen")])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    client.post("/api/shopping", json={"name": "Kerzen"})
    r = client.put("/api/shopping/item", json={"name": "kartoffeln", "category": "Obst & Gemüse"})
    assert r.status_code == 200
    assert items(client)["Kartoffeln"] == ("Obst & Gemüse", False)
    assert client.get(f"/api/recipes/{rid}").json()["ingredients"][0]["category"] == "Obst & Gemüse"  # kept on rebuild
    client.put("/api/shopping/item", json={"name": "Kerzen", "category": "Sonstiges"})
    assert items(client)["Kerzen"] == ("Sonstiges", False)  # chosen: no longer waits
    assert categories.known()["kerzen"] == "Sonstiges"

    client.put("/api/shopping/item", json={"name": "Kartoffeln", "amount": 1, "unit": "kg"})
    rows = [(i["name"], i["amount"], i["unit"], i["manual"]) for i in client.get("/api/shopping").json()["items"]]
    assert ("Kartoffeln", 1, "kg", 1) in rows and ("Kartoffeln", 500, "g", 0) not in rows
    client.put(f"/api/shopping/recipes/{client.get('/api/shopping').json()['recipes'][0]['id']}", json={"servings": 2})
    assert ("Kartoffeln", 500, "g", 0) not in [(i["name"], i["amount"], i["unit"], i["manual"])
                                               for i in client.get("/api/shopping").json()["items"]]  # stays hidden
    client.put("/api/shopping/item", json={"name": "Salz", "amount": None, "unit": None})
    assert [(i["amount"], i["unit"]) for i in client.get("/api/shopping").json()["items"] if i["name"] == "Salz"] == [(None, None)]
    assert client.put("/api/shopping/item", json={"name": "Gibtsnicht", "category": "Sonstiges"}).status_code == 404
    assert client.put("/api/shopping/item", json={"name": "Salz", "category": "Quatsch"}).status_code == 422


def test_a_waiting_item_still_waits_after_its_quantity_changed(client, model):
    calls, answer = model
    answer.update({"Grillanzünder": "Konserven & Vorräte", "Kerzen": "Konserven & Vorräte"})
    client.post("/api/shopping", json={"name": "Grillanzünder"})
    client.post("/api/shopping", json={"name": "Kerzen"})
    client.put("/api/shopping/item", json={"name": "Grillanzünder", "amount": 1, "unit": "Packung"})
    client.put("/api/shopping/item", json={"name": "Kerzen", "amount": 2, "unit": None, "category": "Sonstiges"})
    assert items(client) == {"Grillanzünder": ("Sonstiges", True), "Kerzen": ("Sonstiges", False)}
    assert categories.sort_in_list(later(3)) == 1
    assert calls == [["Grillanzünder"]]  # a chosen category is not asked again
    rows = {i["name"]: (i["category"], i["amount"], i["unit"]) for i in client.get("/api/shopping").json()["items"]}
    assert rows == {"Grillanzünder": ("Konserven & Vorräte", 1, "Packung"), "Kerzen": ("Sonstiges", 2, None)}


def test_learned_categories_are_in_the_backup(client, model):
    client.post("/api/shopping", json={"name": "Kerzen"})
    client.put("/api/shopping/item", json={"name": "Kerzen", "category": "Konserven & Vorräte"})
    backup = client.get("/api/backup").json()
    assert {"name": "Kerzen", "count": 1, "category": "Konserven & Vorräte"} in backup["manual_history"]
    db.q("DELETE FROM manual_history")
    assert client.post("/api/backup", json=backup).status_code == 200
    assert categories.known()["kerzen"] == "Konserven & Vorräte"

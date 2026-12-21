"""Automatic categories (decision 0076): known names from the recipes, new ones from the model in one call."""
import pytest
from app import claude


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

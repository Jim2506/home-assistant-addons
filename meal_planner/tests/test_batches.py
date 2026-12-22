"""The bulk runs through the Message Batches API (decision 0069): times and nutrition with the ingredient
values, and tidying older recipes. The Anthropic side (app/claude.py) is faked here; its own tests are in
test_claude.py."""
import json
import os

import pytest

from app import batches, claude, db, state

ONION = {"name": "Zwiebel", "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"}
GARLIC = {"name": "Knoblauchzehen", "amount": 2, "unit": "Stk.", "category": "Obst & Gemüse"}
FACTS = {"prep_minutes": 10, "cook_minutes": 20, "times_from_text": False, "nutrition": {"kcal": 400}}


@pytest.fixture
def anthropic(monkeypatch):
    """The batch side of app/claude.py: sent requests, the batch's state and its answers by custom_id."""
    fake = {"sent": [], "status": "in_progress", "answers": {}, "submit_error": None}

    def submit(requests):
        if fake["submit_error"]:
            raise RuntimeError(fake["submit_error"])
        fake["sent"].append(requests)
        return f"msgbatch_{len(fake['sent'])}"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(claude, "submit_batch", submit)
    monkeypatch.setattr(claude, "batch_status", lambda bid: fake["status"])
    monkeypatch.setattr(claude, "batch_results", lambda bid, missing: dict(fake["answers"]))
    return fake


def recipe(title, ings, facts=None, tidied=0, seasons=()):
    return db.q("INSERT INTO recipes(title,servings,ingredients,steps,facts,tidied,seasons) VALUES(?,2,?,'[\"Kochen\"]',?,?,?)",
                title, json.dumps(ings), json.dumps(facts) if facts else None, tidied,
                None if seasons is None else json.dumps(list(seasons)))


def result(status):
    """The batch result without the time it ended (decision 0075)."""
    r = dict(status["batch_result"])
    assert r.pop("ended")[:4].isdigit()
    return r


def ids_sent(fake):
    return [r["custom_id"] for r in fake["sent"][-1]]


def values_answer(*names):
    return {"ingredients": [{"name": n, "kcal": 40, "protein": 1, "carbs": 9, "fat": 0,
                             "grams_per_unit": [{"unit": "Stk.", "grams": 80}]} for n in names]}


# --- Times and nutrition --------------------------------------------------------------------------------

def test_facts_and_values_go_as_one_batch_and_are_stored_when_it_ends(client, anthropic):
    a = recipe("Suppe", [ONION])
    b = recipe("Salat", [GARLIC], facts={"prep_minutes": 5, "cook_minutes": 0, "nutrition": None})
    assert client.post("/api/facts", json={"batch": True}).status_code == 200
    state.batches.join()
    assert sorted(ids_sent(anthropic)) == sorted([f"save_facts-{a}", "save_values-0"])
    status = client.get("/api/facts").json()
    assert (status["running"], status["missing"], status["batch"]["state"], status["batch"]["total"]) == (False, 2, "waiting", 2)

    state.batches.check()  # still running at Anthropic: nothing changes
    assert client.get("/api/facts").json()["batch"]["state"] == "waiting"

    anthropic["status"] = "ended"
    anthropic["answers"] = {f"save_facts-{a}": FACTS, "save_values-0": values_answer("Zwiebel", "Knoblauchzehen")}
    state.batches.check()
    status = client.get("/api/facts").json()
    assert (status["missing"], status["batch"], result(status)) == (0, None, {"done": 2, "failed": 0, "error": None})
    assert client.get(f"/api/recipes/{a}").json()["facts"]["prep_minutes"] == 10
    assert client.get(f"/api/recipes/{b}").json()["facts"]["prep_minutes"] == 5  # had times already
    assert {r["key"] for r in db.q("SELECT key FROM ingredient_estimates")} == {"zwiebel", "knoblauchzehen"}
    assert db.q("SELECT * FROM settings WHERE key LIKE 'batch:%'") == []
    # Every page and phone can announce it once (decision 0075); a new batch clears it
    batches_now = client.get("/api/batches").json()
    assert batches_now["tidy"] is None and batches_now["facts"]["ended"] == status["batch_result"]["ended"]
    recipe("Neu", [ONION])
    client.post("/api/facts", json={"batch": True})
    state.batches.join()
    assert client.get("/api/batches").json()["facts"] is None


def test_a_recipe_without_seasons_gets_only_them(client, anthropic):
    """Decision 0078: the times stay, the seasons come; a recipe whose seasons were chosen meanwhile keeps them."""
    a = recipe("Kürbissuppe", [], facts={"prep_minutes": 5, "cook_minutes": 30}, seasons=None)
    b = recipe("Spargel", [], facts={"prep_minutes": 5, "cook_minutes": 30}, seasons=None)
    client.post("/api/facts", json={"batch": True})
    state.batches.join()
    assert sorted(ids_sent(anthropic)) == sorted([f"save_facts-{a}", f"save_facts-{b}"])
    db.q("UPDATE recipes SET seasons='[\"Sommer\"]' WHERE id=?", b)
    anthropic["status"] = "ended"
    anthropic["answers"] = {f"save_facts-{a}": FACTS | {"seasons": ["Winter", "Herbst"]}, f"save_facts-{b}": FACTS | {"seasons": []}}
    state.batches.check()
    got = {r["id"]: r for r in (client.get(f"/api/recipes/{i}").json() for i in (a, b))}
    assert (got[a]["seasons"], got[a]["facts"]["prep_minutes"]) == (["Herbst", "Winter"], 5)
    assert got[b]["seasons"] == ["Sommer"]
    assert client.get("/api/facts").json()["missing"] == 0


def test_while_a_batch_waits_nothing_starts_twice(client, anthropic, monkeypatch):
    recipe("Suppe", [ONION])
    spent = []
    monkeypatch.setattr(claude, "spend_or_429", lambda person: spent.append(person))
    client.post("/api/facts", json={"batch": True})
    state.batches.join()
    client.post("/api/facts", json={"batch": True})
    client.post("/api/facts")  # not now either: the same recipes would be paid for twice
    state.batches.join()
    assert len(anthropic["sent"]) == 1 and len(spent) == 1
    assert client.get("/api/facts").json()["running"] is False


def test_a_failed_answer_leaves_the_recipe_missing(client, anthropic):
    a = recipe("Suppe", [{"name": "Wasser", "amount": None, "unit": None}])
    b = recipe("Brot", [{"name": "Mehl", "amount": None, "unit": None}])
    client.post("/api/facts", json={"batch": True})
    state.batches.join()
    anthropic["status"] = "ended"
    anthropic["answers"] = {f"save_facts-{a}": FACTS, f"save_facts-{b}": RuntimeError("Claude hat diese Anfrage nicht beantwortet (expired)")}
    state.batches.check()
    status = client.get("/api/facts").json()
    assert result(status) == {"done": 1, "failed": 1, "error": "Claude hat diese Anfrage nicht beantwortet (expired)"}
    assert status["missing"] == 1


def test_values_typed_in_meanwhile_are_kept(client, anthropic):
    a = recipe("Suppe", [{"name": "Wasser", "amount": None, "unit": None}])
    client.post("/api/facts", json={"batch": True})
    state.batches.join()
    db.q("UPDATE recipes SET facts=? WHERE id=?", json.dumps({"prep_minutes": 99, "cook_minutes": 0}), a)
    anthropic["status"] = "ended"
    anthropic["answers"] = {f"save_facts-{a}": FACTS}
    state.batches.check()
    assert client.get(f"/api/recipes/{a}").json()["facts"]["prep_minutes"] == 99


def test_a_restart_keeps_waiting_for_the_batch(client, anthropic, monkeypatch):
    a = recipe("Suppe", [{"name": "Wasser", "amount": None, "unit": None}])
    client.post("/api/facts", json={"batch": True})
    state.batches.join()
    monkeypatch.setattr(state, "batches", batches.Batches())  # the add-on started again
    assert client.get("/api/facts").json()["batch"]["state"] == "waiting"
    anthropic["status"] = "ended"
    anthropic["answers"] = {f"save_facts-{a}": FACTS}
    state.batches.check()
    assert client.get("/api/facts").json()["missing"] == 0


def test_sending_fails_with_a_message(client, anthropic):
    recipe("Suppe", [ONION])
    anthropic["submit_error"] = "Der Anthropic-API-Key wird nicht angenommen."
    client.post("/api/facts", json={"batch": True})
    state.batches.join()
    status = client.get("/api/facts").json()
    assert status["batch"] is None and status["batch_result"]["error"] == "Der Anthropic-API-Key wird nicht angenommen."


def test_an_unreadable_batch_is_asked_again_later(client, anthropic, monkeypatch):
    recipe("Suppe", [ONION])
    client.post("/api/facts", json={"batch": True})
    state.batches.join()

    def offline(bid):
        raise RuntimeError("Claude ist nicht erreichbar.")
    monkeypatch.setattr(claude, "batch_status", offline)
    state.batches.check()
    assert client.get("/api/facts").json()["batch"]["state"] == "waiting"


# --- Tidying older recipes ------------------------------------------------------------------------------

def test_older_recipes_are_tidied_through_a_batch(client, anthropic):
    a = recipe("Pesto", [GARLIC, ONION])
    b = recipe("Aioli", [GARLIC])
    recipe("Neu", [GARLIC], tidied=1)
    client.put("/api/pantry", json={"name": "Knoblauchzehen", "have": True})
    client.post("/api/tidy", json={"batch": True})
    state.batches.join()
    assert sorted(ids_sent(anthropic)) == sorted([f"save_tidy-{a}", f"save_tidy-{b}"])
    assert os.path.isfile(f"{db.DB}.before-tidy.bak")
    assert client.get("/api/tidy").json()["batch"]["total"] == 2

    db.q("UPDATE recipes SET ingredients=? WHERE id=?", json.dumps([GARLIC, ONION]), b)  # edited meanwhile
    garlic = {"nr": 1, "name": "Knoblauch", "note": None, "prep": None, "category": "Obst & Gemüse"}
    anthropic["status"] = "ended"
    anthropic["answers"] = {f"save_tidy-{a}": {"ingredients": [garlic]}, f"save_tidy-{b}": {"ingredients": [garlic]}}
    state.batches.check()
    status = client.get("/api/tidy").json()
    assert result(status) == {"done": 1, "failed": 1, "changed": 1, "error": None}
    assert status["missing"] == 1  # the edited one can be tidied again
    names = {r["id"]: [i["name"] for i in json.loads(r["ingredients"])] for r in db.q("SELECT id, ingredients FROM recipes")}
    assert (names[a], names[b]) == (["Knoblauch", "Zwiebel"], ["Knoblauchzehen", "Zwiebel"])
    assert client.get("/api/pantry").json() == ["Knoblauch", "Knoblauchzehen"]


def test_a_deleted_recipe_is_skipped(client, anthropic):
    a = recipe("Pesto", [GARLIC])
    client.post("/api/tidy", json={"batch": True})
    state.batches.join()
    client.delete(f"/api/recipes/{a}")
    anthropic["status"] = "ended"
    anthropic["answers"] = {f"save_tidy-{a}": {"ingredients": []}}
    state.batches.check()
    assert result(client.get("/api/tidy").json()) == {"done": 0, "failed": 0, "changed": 0, "error": None}

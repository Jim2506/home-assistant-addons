"""A recipe in several collections (decision 0071): its own collection plus also_in."""
import json

from app import db


def recipe(client, title="Suppe", collection="Abends", also_in=None):
    body = {"title": title, "servings": 2, "collection": collection, "steps": ["Kochen"],
            "ingredients": [{"name": "Wasser", "amount": 1, "unit": "l"}]}
    if also_in is not None:
        body["also_in"] = also_in
    return client.post("/api/recipes", json=body).json()


def counts(client):
    return {c["name"]: (c["count"], c["alone"]) for c in client.get("/api/collections").json()}


def test_a_recipe_can_be_in_more_collections(client):
    r = recipe(client, also_in=["schnell", "Abends", "Schnell", "Vegetarisch"])
    assert (r["collection"], r["also_in"]) == ("Abends", ["schnell", "Vegetarisch"])  # each once, not its own
    recipe(client, "Salat", "Schnell")
    assert counts(client) == {"Abends": (1, 0), "schnell": (2, 1), "Vegetarisch": (1, 0)}


def test_editing_keeps_the_others_unless_sent(client):
    r = recipe(client, also_in=["Schnell"])
    body = {**r, "collection": "Schnell"}
    body.pop("also_in")
    edited = client.put(f"/api/recipes/{r['id']}", json=body).json()
    assert (edited["collection"], edited["also_in"]) == ("Schnell", [])  # the new own one is no "other" one
    edited = client.put(f"/api/recipes/{r['id']}", json={**body, "also_in": ["Abends"]}).json()
    assert edited["also_in"] == ["Abends"]
    assert db.q("SELECT also_in FROM recipes")[0]["also_in"] == '["Abends"]'
    edited = client.put(f"/api/recipes/{r['id']}", json={**body, "also_in": []}).json()
    assert edited["also_in"] == [] and db.q("SELECT also_in FROM recipes")[0]["also_in"] is None


def test_renaming_a_collection_renames_it_everywhere(client):
    r = recipe(client, also_in=["Schnell"])
    cid = next(c["id"] for c in client.get("/api/collections").json() if c["name"] == "Schnell")
    client.put(f"/api/collections/{cid}", json={"name": "Fix"})
    assert client.get(f"/api/recipes/{r['id']}").json()["also_in"] == ["Fix"]


def test_deleting_a_collection_keeps_recipes_in_their_others(client):
    a = recipe(client, "A", "Abends", also_in=["Schnell", "Party"])
    b = recipe(client, "B", "Schnell", also_in=["Abends"])
    c = recipe(client, "C", "Abends")
    assert counts(client)["Abends"] == (3, 1)
    cid = next(x["id"] for x in client.get("/api/collections").json() if x["name"] == "Abends")
    assert client.delete(f"/api/collections/{cid}").json() == {"moved": 1}
    got = {r["title"]: (r["collection"], r["also_in"]) for r in client.get("/api/recipes").json()}
    assert got == {"A": ("Schnell", ["Party"]), "B": ("Schnell", []), "C": ("Unsortiert", [])}
    assert a and b and c


def test_the_backup_keeps_the_other_collections(client):
    recipe(client, also_in=["Schnell"])
    data = client.get("/api/backup").json()
    assert data["recipes"][0]["also_in"] == ["Schnell"]
    db.q("DELETE FROM recipes")
    db.q("DELETE FROM collections WHERE name <> 'Unsortiert'")
    client.post("/api/backup", json=data)
    assert json.loads(db.q("SELECT also_in FROM recipes")[0]["also_in"]) == ["Schnell"]
    assert {c["name"] for c in client.get("/api/collections").json()} == {"Abends", "Schnell"}

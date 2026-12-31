"""The backup file (decision 0065): one person's diary, profile, measurements, own recipes and favourites,
with all products; restoring adds to the person who restores it."""
import base64
import uuid

import pytest

from app import backup as backup_service
from app import db

DAY = "2026-12-21"
JPEG = b"\xff\xd8\xff backup picture"


def new_id():
    return str(uuid.uuid4())


def fill(client, ben, make_product):
    """Anna: profile, a product with picture as favourite, a recipe shared with Ben and her favourite, a product
    entry, a recipe entry, a quick entry, a deleted entry and a weight. Ben: an entry of his own."""
    oats = make_product("Haferflocken", ean="4000000000006", photo=base64.b64encode(JPEG).decode(),
                        portions=[{"name": "Schale", "grams": 50}])
    milk = make_product("Milch", kcal=64, protein=3.4, carbs=4.8, fat=3.5)
    ben.get("/api/profile")  # Ben has opened the tracker once, so Anna can share with him
    client.put("/api/profile", json={"height_cm": 170, "start_weight": 70, "target_weight": 65, "goals": {"kcal": 1800},
                                     "noon_from": "11:30", "evening_from": "17:00"})
    client.put(f"/api/favorites/{oats['id']}")
    rid = client.post("/api/recipes", json={"name": "Porridge", "servings": 2, "items": [
        {"product_id": oats["id"], "amount": 2, "unit": "portion", "portion": "Schale"},
        {"product_id": milk["id"], "amount": 300, "unit": "ml"}]}).json()["id"]
    client.put(f"/api/recipes/{rid}/sharing", json={"persons": [ben.get("/api/profile").json()["person"]["id"]]})
    client.put(f"/api/recipes/{rid}/favorite")
    for body in ({"product_id": oats["id"], "amount": 1, "unit": "portion", "portion": "Schale", "time": "07:30"},
                 {"recipe_id": rid, "amount": 1, "unit": "portion", "portion": "Portion", "time": "12:30"},
                 {"name": "Kuchen", "kcal": 350, "time": "15:30"}):
        assert client.put(f"/api/entries/{new_id()}", json={"day": DAY, **body}).status_code == 200
    gone = new_id()
    client.put(f"/api/entries/{gone}", json={"day": DAY, "time": "20:00", "name": "Chips", "kcal": 500})
    client.delete(f"/api/entries/{gone}")
    client.put(f"/api/measurements/weight/{DAY}", json={"value": 69.5})
    ben.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "09:00", "name": "Brötchen", "kcal": 250})


def state_of(client):
    """What a person sees: diary of the day, profile, favourites, recipes, measurements."""
    entries = client.get(f"/api/entries?from={DAY}&to={DAY}").json()
    profile = client.get("/api/profile").json()
    recipes = client.get("/api/recipes").json()
    return {
        "entries": sorted((e["time"], e["slot"], e["name"], e["kcal"], e["amount"], e["unit"], e["portion"],
                           bool(e["product_id"]), bool(e["recipe_id"]), bool(e["image"])) for e in entries),
        "profile": {k: profile[k] for k in ("height_cm", "start_weight", "target_weight", "goals", "noon_from", "evening_from")},
        "favorites": sorted(p["name"] for p in client.get("/api/favorites").json()),
        "recipes": [(r["name"], r["totals"]["kcal"], r["favorite"], len(r["shared_with"]), [i["name"] for i in r["items"]])
                    for r in recipes if r["mine"]],
        "weights": db.q("SELECT day, value FROM measurements WHERE kind='weight'"),
    }


def wipe():
    for table in ("entries", "recipe_items", "recipe_shares", "recipe_favorites", "recipes", "favorites", "measurements",
                  "profiles", "products"):
        db.q(f"DELETE FROM {table}")


def test_backup_round_trip(client, ben, make_product, tmp_path):
    fill(client, ben, make_product)
    before = state_of(client)
    r = client.get("/api/backup")
    assert r.headers["content-disposition"].startswith('attachment; filename="ernaehrungstagebuch-')
    backup = r.json()
    assert backup["format"] == "ernaehrungstagebuch" and backup["person"] == "Anna"
    assert len(backup["entries"]) == 3 and not any(e["name"] in ("Chips", "Brötchen") for e in backup["entries"])
    assert base64.b64decode(next(p for p in backup["products"] if p["name"] == "Haferflocken")["photo"]) == JPEG
    wipe()

    assert client.post("/api/backup", json=backup).json() == {"entries": 3, "recipes": 1, "products": 2, "measurements": 1, "linked": 0}
    assert state_of(client) == before
    oats = db.q("SELECT id, image FROM products WHERE name='Haferflocken'")[0]
    assert (tmp_path / f"p{oats['id']}.jpg").read_bytes() == JPEG
    assert db.q("SELECT image FROM entries WHERE name='Haferflocken'")[0]["image"] == oats["image"]


def test_a_restore_that_fails_partway_leaves_nothing_behind(client, ben, make_product, tmp_path, monkeypatch):
    """Review BE-5: product and recipe pictures written before a later step fails are removed with the rollback."""
    fill(client, ben, make_product)
    [recipe] = [r for r in client.get("/api/recipes").json() if r["mine"]]
    items = [{k: i[k] for k in ("product_id", "amount", "unit", "portion")} for i in recipe["items"]]
    assert client.put(f"/api/recipes/{recipe['id']}", json={"name": "Porridge", "servings": 2, "items": items,
                                                            "photo": base64.b64encode(JPEG).decode()}).status_code == 200
    backup = client.get("/api/backup").json()
    assert backup["recipes"][0]["photo"]
    wipe()
    for f in tmp_path.glob("*.jpg"):
        f.unlink()

    def fail(*a, **k):
        raise RuntimeError("disk full")
    insert_entry = backup_service.insert_entry
    monkeypatch.setattr(backup_service, "insert_entry", fail)  # after the products and recipes
    with pytest.raises(RuntimeError):
        client.post("/api/backup", json=backup)
    assert db.q("SELECT id FROM products") == [] and db.q("SELECT id FROM recipes") == []
    assert [f.name for f in tmp_path.iterdir() if f.suffix in (".jpg", ".tmp")] == []
    monkeypatch.setattr(backup_service, "insert_entry", insert_entry)
    assert client.post("/api/backup", json=backup).json()["recipes"] == 1
    assert sorted(f.name[0] for f in tmp_path.glob("*.jpg")) == ["p", "r"]


def test_restoring_twice_adds_nothing_and_overwrites_nothing(client, ben, make_product):
    fill(client, ben, make_product)
    backup = client.get("/api/backup").json()
    client.put("/api/profile", json={"goals": {"kcal": 2000}})
    client.put(f"/api/measurements/weight/{DAY}", json={"value": 68})
    before = state_of(client)
    assert client.post("/api/backup", json=backup).json() == {"entries": 0, "recipes": 0, "products": 0, "measurements": 0, "linked": 0}
    assert state_of(client) == before


def test_the_file_moves_to_another_person(client, ben, make_product):
    """Restored by Ben (as on another installation, where Anna's entries aren't): everything becomes his."""
    fill(client, ben, make_product)
    backup = client.get("/api/backup").json()
    anna = state_of(client)
    assert ben.post("/api/backup", json=backup).json()["entries"] == 0  # here Anna's entries are taken (same ids)
    wipe()
    assert ben.post("/api/backup", json=backup).json() == {"entries": 3, "recipes": 1, "products": 2, "measurements": 1, "linked": 0}
    got = state_of(ben)
    assert {k: v for k, v in got.items() if k != "recipes"} == {k: v for k, v in anna.items() if k != "recipes"}
    assert got["recipes"] == [("Porridge", anna["recipes"][0][1], True, 0, ["Haferflocken", "Milch"])]  # not shared with himself
    assert state_of(client)["entries"] == []


def test_a_product_already_here_is_used_and_missing_ones_are_left_out(client, make_product):
    oats = make_product("Haferflocken", ean="4000000000006")
    backup = {"format": "ernaehrungstagebuch", "products": [
        {"id": 50, "name": "Hafer (alt)", "ean": "4000000000006", "kcal": 1}],
        "favorites": [50, 51], "entries": [
            {"id": new_id(), "day": DAY, "time": "08:00", "slot": "morning", "product": 50, "name": "Hafer", "amount": 40,
             "unit": "g", "grams": 40, "kcal": 148, "basis": {"kcal": 370, "portions": []}, "image": "thumbs/p50.jpg"},
            {"id": new_id(), "day": DAY, "time": "08:05", "slot": "morning", "product": 51, "name": "Weg", "kcal": 10,
             "image": "thumbs/p51.jpg"},
            {"id": new_id(), "day": DAY, "time": "13:00", "slot": "noon", "planner_recipe_id": 7, "name": "Curry",
             "amount": 1, "unit": "portion", "portion": "Portion", "kcal": 600, "image": "planner/thumbs/7.jpg",
             "basis": {"kcal": 600, "portions": [{"name": "Portion", "grams": 100}], "per_portion": True}}]}
    assert client.post("/api/backup", json=backup).json()["products"] == 0
    rows = {e["name"]: e for e in client.get(f"/api/entries?from={DAY}&to={DAY}").json()}
    assert rows["Hafer"]["product_id"] == oats["id"] and rows["Weg"]["product_id"] is None and rows["Weg"]["image"] is None
    assert rows["Curry"]["image"] == "planner/thumbs/7.jpg" and rows["Curry"]["basis"]["per_portion"] is True
    assert [p["id"] for p in client.get("/api/favorites").json()] == [oats["id"]]
    # Changing the amount of a restored entry scales its kept values, as for any entry.
    r = client.put(f"/api/entries/{rows['Hafer']['id']}", json={"day": DAY, "time": "08:00", "product_id": oats["id"], "amount": 80,
                                                                 "unit": "g", "base": rows["Hafer"]["updated"]})
    assert r.status_code == 200 and r.json()["kcal"] == 296


def test_a_broken_product_picture_is_left_off_when_restoring(client):
    """The products are stored inside the restore's own transaction (BUG-085)."""
    backup = {"format": "ernaehrungstagebuch", "products": [
        {"id": 1, "name": "Butter", "kcal": 740, "photo": base64.b64encode(b"not a jpeg").decode()},
        {"id": 2, "name": "Quark", "kcal": 67, "photo": base64.b64encode(JPEG).decode()}]}
    assert client.post("/api/backup", json=backup).json()["products"] == 2
    images = {p["name"]: p["image"] for p in client.get("/api/products").json()}
    assert images["Butter"] is None and images["Quark"].startswith("thumbs/p")


def test_backup_rejects_other_files(client):
    r = client.post("/api/backup", json={"format": "essensplaner", "recipes": []})
    assert r.status_code == 422 and r.json()["detail"] == "Ungültige Eingabe: Format"


def test_a_backup_keeps_the_meals_moved_by_new_slot_times_and_a_restore_moves_nothing(client, ben):
    """Feature 0005: entries re-slotted by a change of „Abend ab“ are saved with their new meal; restoring the file,
    also by a person with other slot times, inserts them as they are and re-slots nothing."""
    tea = new_id()
    client.put(f"/api/entries/{tea}", json={"day": DAY, "time": "15:00", "name": "Kuchen", "kcal": 420})
    assert client.put("/api/profile", json={"noon_from": "11:00", "evening_from": "17:00"}).json()["moved"][0]["id"] == tea
    backup = client.get("/api/backup").json()
    assert [(e["time"], e["slot"]) for e in backup["entries"]] == [("15:00", "noon")]
    wipe()
    ben.put("/api/profile", json={"noon_from": "11:00", "evening_from": "15:00"})  # kept: a restore adds no profile over it
    assert ben.post("/api/backup", json=backup).json()["entries"] == 1
    assert ben.get("/api/profile").json()["evening_from"] == "15:00"
    assert [(e["time"], e["slot"]) for e in ben.get(f"/api/entries?from={DAY}&to={DAY}").json()] == [("15:00", "noon")]


@pytest.mark.parametrize("times, restored", [
    ({"noon_from": "18:00", "evening_from": "12:00"}, ("11:00", "15:00")),
    ({"noon_from": "14:00", "evening_from": "14:00"}, ("11:00", "15:00")),  # equal: nothing would be Mittag
    ({"noon_from": "16:00"}, ("11:00", "15:00")),  # the missing time is the default one, 15:00
    ({"evening_from": "10:00"}, ("11:00", "15:00")),
    ({"noon_from": "12:00"}, ("12:00", "15:00")),  # possible times stay, also with one missing
    ({"noon_from": "11:30", "evening_from": "17:00"}, ("11:30", "17:00")),
])
def test_a_restore_replaces_impossible_slot_times_by_the_default_ones(client, ben, make_product, times, restored):
    """BUG-106: a file changed by hand with „Abend ab“ not after „Mittag ab“ is restored whole, with the default times."""
    fill(client, ben, make_product)
    before = state_of(client)
    backup = client.get("/api/backup").json()
    backup["profile"] = {k: v for k, v in backup["profile"].items() if k not in ("noon_from", "evening_from")} | times
    wipe()
    assert client.post("/api/backup", json=backup).status_code == 200
    after = state_of(client)
    assert (after["profile"]["noon_from"], after["profile"]["evening_from"]) == restored
    before["profile"] |= {"noon_from": restored[0], "evening_from": restored[1]}
    assert after == before  # everything else as in the file

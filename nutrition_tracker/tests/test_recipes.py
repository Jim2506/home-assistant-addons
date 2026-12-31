"""Own recipes ("Meine Rezepte") with sharing, recipe entries in the diary, and the week sums."""
import base64
import os
import threading
import uuid

import pytest

from app import config, db, recipes, schema
from app.routes import favorites as favorite_routes
from app.routes import recipes as recipe_routes

DAY = "2026-12-21"  # a Monday


def new_id():
    return str(uuid.uuid4())


@pytest.fixture
def shake(client, make_product):
    """Milch mit Proteinpulver: 300 ml milk (64 kcal / 100 g) + 30 g powder (380 kcal / 100 g), one portion."""
    milk = make_product("Milch", kcal=64, protein=3.4, carbs=4.8, fat=3.5)
    powder = make_product("Proteinpulver", kcal=380, protein=80, carbs=6, fat=5, portions=[{"name": "Messlöffel", "grams": 30}])
    r = client.post("/api/recipes", json={"name": "Milch mit Proteinpulver", "servings": 1, "items": [
        {"product_id": milk["id"], "amount": 300, "unit": "ml"},
        {"product_id": powder["id"], "amount": 1, "unit": "portion", "portion": "Messlöffel"}]})
    assert r.status_code == 200, r.text
    return r.json()


def enter_recipe(client, rid, amount=1, unit="portion", portion="Portion", eid=None, **body):
    eid = eid or new_id()
    r = client.put(f"/api/entries/{eid}", json={"day": DAY, "time": "08:00", "recipe_id": rid, "amount": amount, "unit": unit,
                                                "portion": portion, **body})
    assert r.status_code == 200, r.text
    return r.json()


# --- Recipes ----------------------------------------------------------------------------------------

def test_recipe_values_per_portion_and_per_100_g(shake):
    assert shake["mine"] and shake["owner"]["name"] == "Anna" and not shake["shared_all"]
    assert shake["grams"] == 330 and shake["portion_grams"] == 330
    assert shake["totals"]["kcal"] == round(192 + 114, 1)
    assert shake["per_portion"]["protein"] == round(10.2 + 24, 1)
    assert shake["basis"]["portions"] == [{"name": "Portion", "grams": 330}]
    assert shake["basis"]["kcal"] == pytest.approx(306 * 100 / 330, abs=0.01)
    assert [(i["name"], i["grams"]) for i in shake["items"]] == [("Milch", 300), ("Proteinpulver", 30)]


def test_servings_and_cooked_weight(client, make_product):
    pasta = make_product("Nudeln", kcal=350, protein=12, carbs=70, fat=1.5)
    r = client.post("/api/recipes", json={"name": "Auflauf", "servings": 5, "total_grams": 1500, "items": [
        {"product_id": pasta["id"], "amount": 500}]}).json()
    assert r["grams"] == 1500 and r["portion_grams"] == 300
    assert r["per_portion"]["kcal"] == 350  # 1750 / 5
    assert r["basis"]["kcal"] == pytest.approx(1750 * 100 / 1500, abs=0.01)


def test_recipe_needs_items_with_kcal_and_known_units(client, make_product):
    assert client.post("/api/recipes", json={"name": "Leer", "items": []}).status_code == 422
    nothing = make_product("Gewürz", kcal=None)
    r = client.post("/api/recipes", json={"name": "X", "items": [{"product_id": nothing["id"], "amount": 1}]})
    assert r.status_code == 400 and "kcal" in r.json()["detail"]
    oats = make_product()
    r = client.post("/api/recipes", json={"name": "X", "items": [{"product_id": oats["id"], "amount": 1, "unit": "piece"}]})
    assert r.status_code == 400 and "Gewicht" in r.json()["detail"]


def test_recipe_follows_product_changes_and_keeps_deleted_products(client, shake):
    milk = shake["items"][0]["product_id"]
    p = client.get(f"/api/products/{milk}").json()
    client.put(f"/api/products/{milk}", json={**p, "name": "Milch 1,5 %", "kcal": 47})
    r = client.get(f"/api/recipes/{shake['id']}").json()
    assert r["items"][0]["name"] == "Milch 1,5 %" and r["items"][0]["kcal"] == 141
    client.delete(f"/api/products/{milk}")
    r = client.get(f"/api/recipes/{shake['id']}").json()
    assert r["items"][0]["product_id"] is None and r["items"][0]["kcal"] == 141
    # Saving again keeps the item without product, referred to by its number.
    items = [{"item": 0, "amount": 300, "unit": "ml"},
             {"product_id": r["items"][1]["product_id"], "amount": 2, "unit": "portion", "portion": "Messlöffel"}]
    saved = client.put(f"/api/recipes/{shake['id']}", json={"name": "Shake", "servings": 2, "items": items}).json()
    assert saved["name"] == "Shake" and [i["grams"] for i in saved["items"]] == [300, 60]
    assert client.put(f"/api/recipes/{shake['id']}", json={"name": "Shake", "items": [{"item": 1, "amount": 1}]}).status_code == 400


def test_a_product_in_a_recipe_cant_lose_its_kcal(client, ben, shake):
    """BUG-036: recipes follow the product, so without kcal they would silently count it as 0; refused, naming
    the recipes this person sees (others' private ones only counted). The recipe keeps its values."""
    milk = shake["items"][0]["product_id"]
    ben.post("/api/recipes", json={"name": "Bens Kakao", "items": [{"product_id": milk, "amount": 200, "unit": "ml"}]})
    p = client.get(f"/api/products/{milk}").json()
    r = client.put(f"/api/products/{milk}", json={**p, "kcal": None})
    assert r.status_code == 400
    assert r.json()["detail"] == ("„Milch“ steckt in Rezepten (Milch mit Proteinpulver, 1 weiteres). "
                                  "Ohne kcal lassen sie sich nicht mehr berechnen.")
    assert client.get(f"/api/products/{milk}").json()["kcal"] == 64
    after = client.get(f"/api/recipes/{shake['id']}").json()
    assert after["items"][0]["basis"]["kcal"] == 64 and after["totals"] == shake["totals"]


def test_a_product_in_a_recipe_already_without_kcal_can_still_be_changed(client, shake):
    """BUG-036: only removing kcal is refused; a product without kcal from before (installs older than the fix)
    can still be renamed while a recipe uses it."""
    milk = shake["items"][0]["product_id"]
    with db.tx() as c:
        db.run(c, "UPDATE products SET kcal=NULL WHERE id=?", milk)
    p = client.get(f"/api/products/{milk}").json()
    r = client.put(f"/api/products/{milk}", json={**p, "name": "Hafermilch"})
    assert r.status_code == 200 and r.json()["name"] == "Hafermilch"


def right_after(monkeypatch, module, name, change):
    """Someone else's change() comes right after the next call of module.name, which a route checks or reads with:
    → a function that waits for it and gives its answer."""
    real, answers = getattr(module, name), []
    other = threading.Thread(target=lambda: answers.append(change()))

    def read_then_change(*a, **k):
        monkeypatch.setattr(module, name, real)  # change() may come through here too
        found = real(*a, **k)
        other.start()
        other.join(0.5)  # done by then, unless it has to wait for the route's write lock
        return found
    monkeypatch.setattr(module, name, read_then_change)

    def answer():
        other.join(10)
        return answers[0]
    return answer


def saved_while(client, monkeypatch, change, rid, items):
    """Saves a recipe (new without rid) while someone else's change() comes right after its products were read:
    → (the answer to the save, the answer to change())."""
    changed = right_after(monkeypatch, recipe_routes, "item_rows", change)
    body = {"name": "Kakao", "items": items}
    r = client.put(f"/api/recipes/{rid}", json=body) if rid else client.post("/api/recipes", json=body)
    return r, changed()


@pytest.fixture(params=[False, True], ids=["new", "changed"])
def milk_and_recipe(request, client, make_product):
    """(a product, the id of a recipe without it to change, or None to make a new one)"""
    milk, oats = make_product("Milch", kcal=64), make_product()
    if not request.param:
        return milk, None
    return milk, client.post("/api/recipes", json={"name": "Brei", "items": [{"product_id": oats["id"], "amount": 50}]}).json()["id"]


def test_a_product_deleted_while_a_recipe_is_saved_is_let_go(client, ben, milk_and_recipe, monkeypatch):
    """BUG-145: the products were read before the recipe took the write lock, so the recipe pointed to a product
    that no longer exists; now it keeps the values without the product, as when it is deleted later."""
    milk, rid = milk_and_recipe
    r, gone = saved_while(client, monkeypatch, lambda: ben.delete(f"/api/products/{milk['id']}"), rid,
                          [{"product_id": milk["id"], "amount": 200}])
    assert (r.status_code, gone.status_code) == (200, 200)
    item = client.get(f"/api/recipes/{r.json()['id']}").json()["items"][0]
    assert (item["product_id"], item["name"], item["kcal"]) == (None, "Milch", 128)


def test_a_product_cant_lose_its_kcal_while_a_recipe_is_saved(client, ben, milk_and_recipe, monkeypatch):
    """BUG-145: the check of BUG-036 found no recipe with the product yet and let its kcal go."""
    milk, rid = milk_and_recipe
    r, change = saved_while(client, monkeypatch, lambda: ben.put(f"/api/products/{milk['id']}", json={**milk, "kcal": None}), rid,
                            [{"product_id": milk["id"], "amount": 200}])
    assert r.status_code == 200
    assert change.status_code == 400 and "steckt in Rezepten" in change.json()["detail"]
    assert client.get(f"/api/products/{milk['id']}").json()["kcal"] == 64


def test_a_refused_recipe_stores_no_picture(client, milk_and_recipe):
    milk, rid = milk_and_recipe
    client.delete(f"/api/products/{milk['id']}")
    body = {"name": "Kakao", "items": [{"product_id": milk["id"], "amount": 200}],
            "photo": base64.b64encode(b"\xff\xd8\xff\xe0fake").decode()}
    r = client.put(f"/api/recipes/{rid}", json=body) if rid else client.post("/api/recipes", json=body)
    assert (r.status_code, r.json()["detail"]) == (404, "Produkt nicht gefunden")
    assert [f for f in os.listdir(config.THUMBS) if f.startswith("r") or f.endswith(".tmp")] == []
    assert [x["name"] for x in client.get("/api/recipes").json()] == (["Brei"] if rid else [])


def test_recipes_shared_with_the_person_are_named(client, ben, make_product):
    """BUG-036: recipes shared with everyone or with this person are named, not just counted."""
    milk = make_product("Milch", kcal=64)
    client.get("/api/profile")  # Anna known, so Ben can share with her
    for name, sharing in (("Kakao", {"all": True}), ("Latte", {"persons": ["u-anna"]}), ("Bens Tee", None)):
        rid = ben.post("/api/recipes", json={"name": name, "items": [{"product_id": milk["id"], "amount": 200, "unit": "ml"}]}).json()["id"]
        if sharing:
            assert ben.put(f"/api/recipes/{rid}/sharing", json=sharing).status_code == 200
    r = client.put(f"/api/products/{milk['id']}", json={**milk, "kcal": None})
    assert r.status_code == 400 and "(Kakao, Latte, 1 weiteres)" in r.json()["detail"]


def test_a_product_in_no_recipe_can_lose_its_kcal(client, make_product):
    """BUG-020: such a product may lose its kcal; entering it is refused then (the app checks first)."""
    milk = make_product("Milch", kcal=64)
    assert client.put(f"/api/products/{milk['id']}", json={**milk, "kcal": None}).status_code == 200
    r = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "product_id": milk["id"], "amount": 300, "unit": "ml"})
    assert r.status_code == 400 and "keine kcal" in r.json()["detail"]


def test_recipe_items_follow_the_weight_of_a_portion(client, shake):
    """Review NT-7: a changed portion weighs the item anew; a removed one leaves its grams as g."""
    powder = shake["items"][1]["product_id"]
    p = client.get(f"/api/products/{powder}").json()
    client.put(f"/api/products/{powder}", json={**p, "portions": [{"name": "Messlöffel", "grams": 25}]})
    item = client.get(f"/api/recipes/{shake['id']}").json()["items"][1]
    assert (item["amount"], item["unit"], item["portion"], item["grams"], item["kcal"]) == (1, "portion", "Messlöffel", 25, 95)
    client.put(f"/api/products/{powder}", json={**p, "portions": []})
    item = client.get(f"/api/recipes/{shake['id']}").json()["items"][1]
    assert (item["amount"], item["unit"], item["portion"], item["grams"]) == (25, "g", None, 25)
    # The recipe can be saved again as it is.
    r = client.get(f"/api/recipes/{shake['id']}").json()
    items = [{"product_id": i["product_id"], "amount": i["amount"], "unit": i["unit"], "portion": i["portion"]} for i in r["items"]]
    assert client.put(f"/api/recipes/{shake['id']}", json={"name": r["name"], "servings": 1, "items": items}).status_code == 200


def test_recipe_search_folds_umlauts(client, make_product):
    oats = make_product()
    client.post("/api/recipes", json={"name": "Müsli mit Äpfeln", "items": [{"product_id": oats["id"], "amount": 50}]})
    assert [r["name"] for r in client.get("/api/recipes?q=äpfeln MÜSLI").json()] == ["Müsli mit Äpfeln"]
    assert client.get("/api/recipes?q=birne").json() == []


# --- Sharing ----------------------------------------------------------------------------------------

def test_recipes_are_private_by_default(client, ben, shake):
    assert ben.get("/api/recipes").json() == []
    assert ben.get(f"/api/recipes/{shake['id']}").status_code == 404
    r = ben.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "recipe_id": shake["id"], "amount": 1,
                                                  "unit": "portion", "portion": "Portion"})
    assert r.status_code == 404


def test_share_with_everyone_shows_creator_and_only_creator_edits(client, ben, shake):
    ben.get("/api/profile")  # Ben opened the tracker once
    shared = client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True}).json()
    assert shared["shared_all"]
    seen = ben.get("/api/recipes").json()
    assert [(r["name"], r["owner"]["name"], r["mine"], r["shared_with"]) for r in seen] == [("Milch mit Proteinpulver", "Anna", False, [])]
    body = {"name": "Meins", "items": [{"product_id": shake["items"][0]["product_id"], "amount": 1}]}
    r = ben.put(f"/api/recipes/{shake['id']}", json=body)
    assert r.status_code == 403 and r.json()["detail"] == "Nur Anna kann dieses Rezept ändern."
    assert ben.delete(f"/api/recipes/{shake['id']}").status_code == 403
    assert ben.put(f"/api/recipes/{shake['id']}/sharing", json={"all": False}).status_code == 403


def test_share_with_chosen_persons_and_unshare(client, ben, shake):
    assert client.get("/api/persons").json() == []
    ben.get("/api/profile")
    assert client.get("/api/persons").json() == [{"id": "u-ben", "name": "Ben"}]
    assert client.put(f"/api/recipes/{shake['id']}/sharing", json={"persons": ["u-nobody"]}).status_code == 400
    r = client.put(f"/api/recipes/{shake['id']}/sharing", json={"persons": ["u-ben"]}).json()
    assert r["shared_with"] == ["u-ben"] and not r["shared_all"]
    assert [x["id"] for x in ben.get("/api/recipes").json()] == [shake["id"]]
    client.put(f"/api/recipes/{shake['id']}/sharing", json={})
    assert ben.get("/api/recipes").json() == []


def test_copy_as_own_recipe(client, ben, shake):
    ben.get("/api/profile")
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    copy = ben.post(f"/api/recipes/{shake['id']}/copy").json()
    assert copy["mine"] and copy["name"] == "Milch mit Proteinpulver" and not copy["shared_all"]
    assert copy["totals"] == shake["totals"]
    assert client.get(f"/api/recipes/{copy['id']}").status_code == 404  # Ben's copy is private
    own_copy = client.post(f"/api/recipes/{shake['id']}/copy").json()
    assert own_copy["name"] == "Milch mit Proteinpulver (Kopie)"


def test_recipe_favourites_per_person(client, ben, shake):
    ben.get("/api/profile")
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    assert ben.put(f"/api/recipes/{shake['id']}/favorite").status_code == 200
    assert ben.get(f"/api/recipes/{shake['id']}").json()["favorite"] is True
    assert client.get(f"/api/recipes/{shake['id']}").json()["favorite"] is False
    ben.delete(f"/api/recipes/{shake['id']}/favorite")
    assert ben.get(f"/api/recipes/{shake['id']}").json()["favorite"] is False


# --- Recipe entries ---------------------------------------------------------------------------------

def test_enter_portions_or_grams_of_a_recipe(client, shake):
    e = enter_recipe(client, shake["id"])
    assert (e["name"], e["recipe_id"], e["product_id"], e["grams"]) == ("Milch mit Proteinpulver", shake["id"], None, 330)
    assert e["kcal"] == pytest.approx(306, abs=0.2)
    half = enter_recipe(client, shake["id"], amount=165, unit="g", portion=None)
    assert half["kcal"] == pytest.approx(153, abs=0.2)


def test_entries_keep_values_when_the_recipe_changes_unshares_or_is_deleted(client, ben, shake):
    ben.get("/api/profile")
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    e = enter_recipe(ben, shake["id"])
    client.put(f"/api/recipes/{shake['id']}", json={"name": "Shake", "servings": 2, "items": [
        {"product_id": shake["items"][0]["product_id"], "amount": 300, "unit": "ml"}]})
    client.put(f"/api/recipes/{shake['id']}/sharing", json={})
    # Ben changes the amount: scaled from the copy taken when he entered it, though he can't see the recipe now.
    again = enter_recipe(ben, shake["id"], amount=2, eid=e["id"])
    assert again["name"] == "Milch mit Proteinpulver" and again["kcal"] == pytest.approx(2 * e["kcal"], abs=0.2)
    client.delete(f"/api/recipes/{shake['id']}")
    entry = ben.get(f"/api/diary?day={DAY}").json()["entries"][0]
    assert entry["recipe_id"] is None and entry["kcal"] == again["kcal"]


def test_an_entry_of_a_recipe_deleted_meanwhile_is_saved_with_the_phones_values(client, shake):
    """BUG-017: an own recipe entered offline and deleted on another device before the sync."""
    fallback = {"name": shake["name"], "brand": None, "basis": shake["basis"]}
    client.delete(f"/api/recipes/{shake['id']}")
    e = enter_recipe(client, shake["id"], amount=2, fallback=fallback)
    assert (e["recipe_id"], e["name"]) == (None, "Milch mit Proteinpulver")
    assert e["kcal"] == pytest.approx(2 * (0.64 * 300 + 3.8 * 30), abs=0.5)


def test_entry_is_product_or_recipe(client, shake):
    r = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "recipe_id": shake["id"],
                                                     "product_id": shake["items"][0]["product_id"], "amount": 1})
    assert r.status_code == 400


def test_recent_lists_recipes_with_their_last_amount(client, make_product, shake):
    oats = make_product()
    client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "07:00", "product_id": oats["id"], "amount": 50})
    enter_recipe(client, shake["id"], amount=1.5)
    entered = client.get("/api/recent?slot=morning").json()["entered"]
    assert [(x["name"], x.get("recipe", False), x["last_amount"]) for x in entered] == [
        ("Milch mit Proteinpulver", True, 1.5), ("Haferflocken", False, 50)]


def test_recent_leaves_out_recipes_no_longer_visible(client, ben, shake):
    ben.get("/api/profile")
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    enter_recipe(ben, shake["id"])
    client.put(f"/api/recipes/{shake['id']}/sharing", json={})
    assert ben.get("/api/recent?slot=morning").json()["entered"] == []


def test_recent_others_list_recipes_with_their_last_amount(client, make_product, shake):
    """Feature 0004 AC-1: an own recipe entered at another meal is in "others" with recipe=true."""
    oats = make_product()
    client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "07:00", "product_id": oats["id"], "amount": 50})
    enter_recipe(client, shake["id"], amount=1.5)
    got = client.get("/api/recent?slot=noon").json()
    assert got["entered"] == []
    assert [(x["name"], x.get("recipe", False), x["last_amount"], x["last_unit"]) for x in got["others"]] == [
        ("Milch mit Proteinpulver", True, 1.5, "portion"), ("Haferflocken", False, 50, "g")]


def test_recent_others_leave_out_recipes_no_longer_visible(client, ben, shake):
    """Feature 0004 AC-2: as test_recent_leaves_out_recipes_no_longer_visible, for the other meals."""
    ben.get("/api/profile")
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    enter_recipe(ben, shake["id"])
    assert [x["name"] for x in ben.get("/api/recent?slot=evening").json()["others"]] == ["Milch mit Proteinpulver"]
    client.put(f"/api/recipes/{shake['id']}/sharing", json={})
    assert ben.get("/api/recent?slot=evening").json()["others"] == []


def test_recent_others_stay_full_when_a_recipe_among_them_is_no_longer_visible(client, ben, shake, make_product):
    """Feature 0004: a recipe left out of the other meals (no longer shared) makes room for the next item, so
    the section still holds ten."""
    ben.get("/api/profile")
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    for i in range(10):
        p = make_product(f"Produkt {i}")
        ben.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": f"07:{i:02}", "product_id": p["id"], "amount": 100})
    enter_recipe(ben, shake["id"], time="07:30")  # the latest of the other meals
    client.put(f"/api/recipes/{shake['id']}/sharing", json={})
    others = ben.get("/api/recent?slot=evening").json()["others"]
    assert [x["name"] for x in others] == [f"Produkt {i}" for i in range(9, -1, -1)]


def test_bulk_copy_keeps_the_recipe(client, shake):
    e = enter_recipe(client, shake["id"])
    copy = client.post("/api/entries/bulk", json={"action": "copy", "ids": [e["id"]], "new_ids": [new_id()], "day": "2026-12-22"}).json()
    assert copy["entries"][0]["recipe_id"] == shake["id"]


# --- Week -------------------------------------------------------------------------------------------

def test_week_sums_per_day_from_monday(client, make_product):
    oats = make_product()
    client.put("/api/profile", json={"goals": {"kcal": 2000}})
    for day, amount in (("2026-12-21", 100), ("2026-12-23", 50), ("2026-12-27", 200), ("2026-12-28", 100)):
        client.put(f"/api/entries/{new_id()}", json={"day": day, "time": "08:00", "product_id": oats["id"], "amount": amount})
    gone = new_id()
    client.put(f"/api/entries/{gone}", json={"day": "2026-12-22", "time": "08:00", "product_id": oats["id"], "amount": 100})
    client.delete(f"/api/entries/{gone}")
    w = client.get("/api/week?day=2026-12-24").json()
    assert w["start"] == "2026-12-21" and [d["day"] for d in w["days"]][-1] == "2026-12-27"
    assert [d["kcal"] for d in w["days"]] == [370, 0, 185, 0, 0, 0, 740]
    assert [d["count"] for d in w["days"]] == [1, 0, 1, 0, 0, 0, 1]
    assert w["totals"]["kcal"] == 1295 and w["goals"]["kcal"] == 2000
    assert w["days"][0]["sugar"] == 0


def test_week_is_private(client, ben, make_product):
    oats = make_product()
    client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "product_id": oats["id"], "amount": 100})
    assert ben.get(f"/api/week?day={DAY}").json()["totals"]["kcal"] == 0


def test_entry_of_a_deleted_product_or_recipe_can_still_be_changed(client, make_product, shake):
    oats = make_product()
    e = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "product_id": oats["id"], "amount": 50}).json()
    r = enter_recipe(client, shake["id"])
    client.delete(f"/api/products/{oats['id']}")
    client.delete(f"/api/recipes/{shake['id']}")
    for entry, amount in ((e, 100), (r, 2)):
        changed = client.put(f"/api/entries/{entry['id']}", json={"day": DAY, "time": "09:00", "amount": amount,
                                                                   "unit": entry["unit"], "portion": entry["portion"]})
        assert changed.status_code == 200, changed.text
        assert changed.json()["kcal"] == pytest.approx(entry["kcal"] * 2, abs=0.2) and changed.json()["name"] == entry["name"]


@pytest.mark.parametrize("module, check, method, path, kind", [
    (favorite_routes, "get_product", "PUT", "/api/favorites/{pid}", "products"),
    (favorite_routes, "get_product", "POST", "/api/searched", "products"),
    (recipe_routes, "get_recipe", "PUT", "/api/recipes/{rid}/favorite", "recipes"),
    (recipe_routes, "get_recipe", "PUT", "/api/recipes/{rid}/sharing", "recipes"),
    (recipe_routes, "other_persons", "PUT", "/api/recipes/{rid}/sharing", "recipes"),
], ids=["favorite", "searched", "recipe-favorite", "sharing", "sharing-persons"])
def test_marking_or_sharing_something_deleted_meanwhile_leaves_no_row(client, ben, shake, monkeypatch, module, check, method, path, kind):
    """BUG-149: checked before the write lock was taken, the mark or share was stored for what was gone by then."""
    ben.get("/api/profile")
    pid, rid = shake["items"][0]["product_id"], shake["id"]
    gone = right_after(monkeypatch, module, check, lambda: client.delete(f"/api/{kind}/{pid if kind == 'products' else rid}"))

    def send():
        return client.request(method, path.format(pid=pid, rid=rid), json={"product_id": pid, "persons": ["u-ben"]}).status_code
    assert send() in (200, 404) and gone().status_code == 200  # 404: deleted before the answer was read
    with db.tx() as c:
        assert db.orphans(c, schema.REFERENCES) == []
    assert send() == 404


# --- Pictures and quick items (decision 0075) --------------------------------------------------------

JPEG = base64.b64encode(b"\xff\xd8\xff\xe0 recipe").decode()


def picture(rid):
    """The stored picture of a recipe (the app serves thumbs/ from the folder it started with)."""
    path = f"{config.THUMBS}/r{rid}.jpg"
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def test_a_recipe_has_a_picture_that_entries_copies_and_backups_keep(client, ben, shake):
    body = {"name": shake["name"], "servings": 1, "items": [
        {"product_id": i["product_id"], "amount": i["amount"], "unit": i["unit"], "portion": i["portion"]} for i in shake["items"]]}
    r = client.put(f"/api/recipes/{shake['id']}", json=body | {"photo": JPEG}).json()
    assert r["image"].startswith(f"thumbs/r{shake['id']}.jpg?v=")
    assert picture(shake["id"]) == base64.b64decode(JPEG)
    assert enter_recipe(client, shake["id"])["image"] == r["image"]
    assert client.put(f"/api/recipes/{shake['id']}", json=body).json()["image"] == r["image"]  # kept
    assert client.put(f"/api/recipes/{shake['id']}", json=body | {"photo": "bm9wZQ=="}).status_code == 415

    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    ben.get("/api/profile")
    copy = ben.post(f"/api/recipes/{shake['id']}/copy").json()
    assert copy["image"].startswith(f"thumbs/r{copy['id']}.jpg") and picture(copy["id"])
    backup = client.get("/api/backup").json()
    assert backup["recipes"][0]["photo"] == JPEG

    assert client.put(f"/api/recipes/{shake['id']}", json=body | {"drop_photo": True}).json()["image"] is None
    assert picture(shake["id"]) is None
    client.put(f"/api/recipes/{shake['id']}", json=body | {"photo": JPEG})
    client.delete(f"/api/recipes/{shake['id']}")
    entry = client.get(f"/api/diary?day={DAY}").json()["entries"][0]
    assert entry["image"] is None and entry["kcal"]  # the values stay, the picture went with the recipe
    assert picture(shake["id"]) is None and picture(copy["id"])  # the copy has its own


def recipe_body(r, **more):
    return {"name": r["name"], "servings": 1, "items": [
        {"product_id": i["product_id"], "amount": i["amount"], "unit": i["unit"], "portion": i["portion"]} for i in r["items"]]} | more


def test_a_recipe_deleted_while_it_is_copied_is_copied_whole(client, ben, shake, monkeypatch):
    """BUG-146: the recipe was read before the copy took the write lock, so the copy had no ingredients and 0 kcal."""
    client.put(f"/api/recipes/{shake['id']}", json=recipe_body(shake, photo=JPEG))
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    gone = right_after(monkeypatch, recipe_routes, "get_recipe", lambda: client.delete(f"/api/recipes/{shake['id']}"))
    r = ben.post(f"/api/recipes/{shake['id']}/copy")
    assert (r.status_code, gone().status_code) == (200, 200)
    copy = r.json()
    assert ([i["name"] for i in copy["items"]], copy["totals"]["kcal"]) == (["Milch", "Proteinpulver"], 306)
    assert picture(copy["id"]) == base64.b64decode(JPEG) and picture(shake["id"]) is None
    assert ben.post(f"/api/recipes/{shake['id']}/copy").status_code == 404


def test_a_copy_that_fails_leaves_no_picture(client, shake, monkeypatch):
    """BUG-146: the copied picture goes again when the copy isn't saved after all."""
    client.put(f"/api/recipes/{shake['id']}", json=recipe_body(shake, photo=JPEG))

    def full(*a):
        raise RuntimeError("database or disk is full")
    monkeypatch.setattr(recipes, "run", full)  # the row's link to its picture, after the file was written
    with pytest.raises(RuntimeError):
        client.post(f"/api/recipes/{shake['id']}/copy")
    assert [f for f in os.listdir(config.THUMBS) if f.startswith("r") or f.endswith(".tmp")] == [f"r{shake['id']}.jpg"]


def test_a_recipe_one_may_not_change_is_refused_before_its_picture_is_checked(client, ben, shake):
    """Like a product: 404 or 403, not 415 for a photo that would not be stored anyway."""
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"all": True})
    body = recipe_body(shake, photo="bm9wZQ==")
    assert ben.put(f"/api/recipes/{shake['id']}", json=body).status_code == 403
    assert client.put("/api/recipes/999", json=body).status_code == 404


def test_a_recipe_picture_is_shown_only_to_who_sees_the_recipe_or_ate_it(client, ben, shake):
    """Recipe ids are sequential: the picture folder must not show private recipes' pictures (decision 0082)."""
    body = {"name": shake["name"], "servings": 1, "items": [
        {"product_id": i["product_id"], "amount": i["amount"], "unit": i["unit"], "portion": i["portion"]} for i in shake["items"]]}
    client.put(f"/api/recipes/{shake['id']}", json=body | {"photo": JPEG})
    path = f"/thumbs/r{shake['id']}.jpg?v=1"
    r = client.get(path)
    assert r.status_code == 200 and r.content == base64.b64decode(JPEG) and r.headers["content-type"] == "image/jpeg"
    assert ben.get(path).status_code == 404  # private
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"persons": ["u-ben"]})
    assert ben.get(path).status_code == 200
    enter_recipe(ben, shake["id"])
    client.put(f"/api/recipes/{shake['id']}/sharing", json={"persons": []})
    assert ben.get(path).status_code == 200  # still in Ben's diary
    assert ben.get(f"/thumbs/r{shake['id'] + 1}.jpg").status_code == 404
    assert client.get("/thumbs/r999.jpg").status_code == 404


def test_a_recipe_item_without_product(client, shake):
    """A pinch of salt or a spoon of oil: values as a whole, times the count, no weight."""
    items = [{"product_id": i["product_id"], "amount": i["amount"], "unit": i["unit"], "portion": i["portion"]} for i in shake["items"]]
    r = client.put(f"/api/recipes/{shake['id']}", json={"name": "Shake", "servings": 1, "items": [
        *items, {"quick": {"name": "Honig (1 TL)", "kcal": 20, "carbs": 5}, "amount": 2}]}).json()
    honey = r["items"][2]
    assert (honey["quick"], honey["product_id"], honey["kcal"], honey["carbs"], honey["grams"]) == (True, None, 40, 10, 0)
    assert r["grams"] == shake["grams"] and r["totals"]["kcal"] == pytest.approx(shake["totals"]["kcal"] + 40, abs=0.2)
    # The editor sends it again as it is shown
    again = client.put(f"/api/recipes/{shake['id']}", json={"name": "Shake", "servings": 1, "items": [
        *items, {"quick": {"name": "Honig (1 TL)", "kcal": 20, "carbs": 5}, "amount": 1}]}).json()
    assert again["items"][2]["kcal"] == 20
    assert client.put(f"/api/recipes/{shake['id']}", json={"name": "Shake", "servings": 1, "items": [
        {"quick": {"name": "", "kcal": 20}, "amount": 1}]}).status_code == 422

    only = client.post("/api/recipes", json={"name": "Salz und Öl", "servings": 2, "items": [
        {"quick": {"name": "Olivenöl (1 EL)", "kcal": 90, "fat": 10}, "amount": 2}]}).json()
    assert only["per_portion"]["kcal"] == 90 and only["basis"]["per_portion"]  # no weight: entered in portions
    assert enter_recipe(client, only["id"], amount=1.5)["kcal"] == 135


@pytest.mark.parametrize("unit", ["g", "ml", "piece"])
def test_an_own_recipe_without_weight_only_by_portions(client, unit):
    """BUG-102: the refusal named the Essensplaner, though it is an own recipe."""
    r = client.post("/api/recipes", json={"name": "Kakao", "servings": 1, "items": [
        {"quick": {"name": "Kakao fertig", "kcal": 300}, "amount": 1}]}).json()
    a = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "recipe_id": r["id"], "amount": 200, "unit": unit})
    assert a.status_code == 400 and a.json()["detail"] == "Für „Kakao“ ist kein Gewicht bekannt. Bitte in Portionen eintragen."

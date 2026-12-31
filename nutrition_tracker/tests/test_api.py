"""API: persons, profile, products, diary, favourites and recent items."""
import base64
import io
import logging
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from app import bls, claude, config, db, llm, main, off, persons, product_data, products
from app.routes import products as product_routes
from conftest import REAL_CALL_TOOL
from open_food_facts import EAN, JPEG, MILK, pictures_done

DAY = "2026-12-21"


def new_id():
    return str(uuid.uuid4())


def enter(client, product_id=None, eid=None, **body):
    eid = eid or new_id()
    body = {"day": DAY, "time": "08:00", **({"product_id": product_id, "amount": 50} if product_id else {}), **body}
    r = client.put(f"/api/entries/{eid}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


# --- Persons and profile ---------------------------------------------------------------------------

def test_person_comes_from_the_ingress_headers(client):
    me = client.get("/api/profile").json()["person"]
    assert me == {"id": "u-anna", "name": "Anna", "identified": True}
    assert db.q("SELECT id, name FROM persons") == [{"id": "u-anna", "name": "Anna"}]


def test_without_headers_everything_belongs_to_one_local_person():
    me = TestClient(main.app).get("/api/profile").json()["person"]
    assert me == {"id": "local", "name": "Ich", "identified": False}


def test_without_headers_inside_home_assistant_the_request_is_refused(monkeypatch, caplog):
    """Ingress always sends the user; if it ever doesn't, everyone would share one diary (review 2026-12-22 BE-4)."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "t")
    request = Request({"type": "http", "method": "GET", "path": "/api/profile", "headers": []})
    with caplog.at_level(logging.WARNING, logger="nutrition_tracker.persons"), pytest.raises(HTTPException) as e:
        persons.person(request)
    assert e.value.status_code == 403 and "without Home Assistant user headers" in caplog.text


def test_last_seen_is_written_once_a_day(client):
    client.get("/api/profile")
    db.q("UPDATE persons SET last_seen='2026-01-01T00:00:00'")
    client.get("/api/profile")
    assert db.q("SELECT last_seen FROM persons")[0]["last_seen"] == "2026-01-01T00:00:00"  # the same day: not written again
    persons.seen["u-anna"] = ("Anna", "2026-01-01")  # as if the day had changed
    client.get("/api/profile")
    assert db.q("SELECT last_seen FROM persons")[0]["last_seen"] > "2026-01-01T00:00:00"


def test_renamed_ha_user_is_updated(client):
    client.get("/api/profile")
    TestClient(main.app, headers={"X-Remote-User-Id": "u-anna", "X-Remote-User-Name": "anna.m"}).get("/api/profile")
    assert db.q("SELECT name FROM persons") == [{"name": "anna.m"}]


def test_profile_defaults(client):
    p = client.get("/api/profile").json()
    assert p["goals"] == {"kcal": None, "protein": None, "carbs": None, "fat": None}
    assert (p["noon_from"], p["evening_from"]) == ("11:00", "15:00")
    assert p["llm"] is False


def test_profile_is_saved_per_person(client, ben):
    body = {"height_cm": 180, "start_weight": 90, "target_weight": 80, "goals": {"kcal": 2200, "protein": 140, "carbs": 220, "fat": 70},
            "noon_from": "11:30", "evening_from": "16:00"}
    p = client.put("/api/profile", json=body).json()
    assert p["goals"]["kcal"] == 2200 and p["noon_from"] == "11:30" and p["height_cm"] == 180
    assert ben.get("/api/profile").json()["goals"]["kcal"] is None


def test_a_goal_of_0_is_no_goal(client):
    """BUG-022: 0 means "no goal" for every goal, kcal as well as the macros; stored as null for the sensors and the report."""
    body = {"goals": {"kcal": 0, "protein": 0, "carbs": 200, "fat": 0}}
    r = client.put("/api/profile", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["goals"] == {"kcal": None, "protein": None, "carbs": 200, "fat": None}
    assert db.q("SELECT kcal, protein, carbs, fat FROM profiles") == [{"kcal": None, "protein": None, "carbs": 200, "fat": None}]
    r = client.put("/api/profile", json={"goals": {"kcal": -5}})
    assert r.status_code == 422 and r.json()["detail"] == "Ungültige Eingabe: Ziele kcal"


def test_profile_rejects_slots_in_wrong_order_and_bad_times(client):
    r = client.put("/api/profile", json={"noon_from": "16:00", "evening_from": "15:00"})
    assert r.status_code == 400 and "später" in r.json()["detail"]
    r = client.put("/api/profile", json={"noon_from": "25:00"})
    assert r.status_code == 422 and r.json()["detail"] == "Ungültige Eingabe: Mittag ab"


# --- Products -----------------------------------------------------------------------------------

def test_products_are_shared_between_persons(client, ben, make_product):
    p = make_product()
    assert [x["id"] for x in ben.get("/api/products").json()] == [p["id"]]


def test_product_search_matches_every_word_and_umlauts(client, make_product):
    make_product("Äpfel", brand="Bio")
    make_product("Apfelmus")
    make_product("Haferflocken", brand="Kölln")
    assert [p["name"] for p in client.get("/api/products", params={"q": "äpf"}).json()] == ["Äpfel"]
    assert [p["name"] for p in client.get("/api/products", params={"q": "kölln hafer"}).json()] == ["Haferflocken"]
    assert client.get("/api/products", params={"q": "milch"}).json() == []


def test_product_search_puts_what_the_person_eats_first(client, ben, make_product):
    a, b = make_product("Joghurt natur"), make_product("Joghurt griechisch")
    enter(client, b["id"])
    enter(client, b["id"])
    enter(ben, a["id"])
    assert [p["name"] for p in client.get("/api/products", params={"q": "joghurt"}).json()] == ["Joghurt griechisch", "Joghurt natur"]
    assert [p["name"] for p in ben.get("/api/products", params={"q": "joghurt"}).json()] == ["Joghurt natur", "Joghurt griechisch"]


def test_duplicate_ean_is_refused(client, make_product):
    make_product(ean="4006040000006")
    r = client.post("/api/products", json={"name": "Anders", "ean": "4006040000006"})
    assert r.status_code == 409 and "schon gespeichert" in r.json()["detail"]


def while_the_picture_loads(monkeypatch, do):
    """do() runs while the next request fetches a product's picture, between its first look at it and its save."""
    real = product_routes.jpeg_of

    def fetch(b):
        monkeypatch.setattr(product_routes, "jpeg_of", real)  # do() may save products itself
        do()
        return real(b)
    monkeypatch.setattr(product_routes, "jpeg_of", fetch)


def test_changing_a_product_deleted_meanwhile_is_not_found(client, ben, make_product, monkeypatch):
    """BUG-144: deleted by someone else while the picture loads: 404, not an error, and no picture stays behind."""
    pid = make_product("Milch")["id"]
    while_the_picture_loads(monkeypatch, lambda: ben.delete(f"/api/products/{pid}"))
    photo = base64.b64encode(b"\xff\xd8\xff\xe0fake").decode()
    r = client.put(f"/api/products/{pid}", json={"name": "Vollmilch", "kcal": 64, "photo": photo})
    assert (r.status_code, r.json()["detail"]) == (404, "Produkt nicht gefunden")
    assert not os.path.exists(f"{config.THUMBS}/p{pid}.jpg")


def test_kcal_added_meanwhile_are_not_removed_from_a_recipe(client, ben, make_product, monkeypatch):
    """BUG-144: the check that a recipe's product keeps its kcal looks at the product as it is when it is saved."""
    pid = make_product("Milch", kcal=None)["id"]

    def kcal_and_recipe():
        assert ben.put(f"/api/products/{pid}", json={"name": "Milch", "kcal": 64}).status_code == 200
        assert client.post("/api/recipes", json={"name": "Kakao", "items": [
            {"product_id": pid, "amount": 200, "unit": "g"}]}).status_code == 200
    while_the_picture_loads(monkeypatch, kcal_and_recipe)
    r = client.put(f"/api/products/{pid}", json={"name": "Milch", "kcal": None})
    assert r.status_code == 400 and "steckt in Rezepten (Kakao)" in r.json()["detail"]
    assert client.get(f"/api/products/{pid}").json()["kcal"] == 64


@pytest.mark.parametrize("change", [False, True], ids=["new", "changed"])
def test_two_manual_saves_of_one_ean_at_once_refuse_the_later_one(client, ben, make_product, monkeypatch, change):
    """BUG-092: both requests check the EAN before either saves it; the later one is refused in German, not an error."""
    ids = [make_product(name)["id"] for name in ("Hafermilch", "Vollmilch")] if change else [None, None]
    free, checked = product_data.duplicate_ean, threading.Barrier(2, timeout=1)

    def check(*a):
        free(*a)
        try:
            checked.wait()  # both have checked, or the other one waits for this save
        except threading.BrokenBarrierError:
            pass
    monkeypatch.setattr(product_data, "duplicate_ean", check)

    def save(c, pid):
        body = {"name": "Milch", "kcal": 64, "ean": "40084060"}
        return c.put(f"/api/products/{pid}", json=body) if change else c.post("/api/products", json=body)
    with ThreadPoolExecutor(2) as pool:
        saves = [pool.submit(save, c, pid) for c, pid in zip((client, ben), ids, strict=True)]
        answers = sorted((s.result() for s in saves), key=lambda r: r.status_code)
    assert [r.status_code for r in answers] == [200, 409], [r.text for r in answers]
    assert answers[1].json()["detail"] == "Dieses Produkt ist schon gespeichert: „Milch“."
    assert len(db.q("SELECT id FROM products WHERE ean='40084060'")) == 1


def test_invalid_ean_is_refused_in_german(client):
    r = client.post("/api/products", json={"name": "X", "ean": "4006040000005"})
    assert r.status_code == 422 and r.json()["detail"] == "Ungültige Eingabe: EAN"


def test_lookup_prefers_own_product_then_open_food_facts(client, make_product, monkeypatch):
    own = make_product(ean="4006040000006")
    assert client.get("/api/products/lookup", params={"ean": "4006040000006"}).json()["product"]["id"] == own["id"]
    monkeypatch.setattr(products, "lookup_off", lambda ean: {"ean": ean, "name": "Milch", "source": "openfoodfacts"})
    assert client.get("/api/products/lookup", params={"ean": "40084060"}).json()["draft"]["name"] == "Milch"
    monkeypatch.setattr(products, "lookup_off", lambda ean: None)
    assert client.get("/api/products/lookup", params={"ean": "40084060"}).status_code == 404
    assert client.get("/api/products/lookup", params={"ean": "123"}).status_code == 400


def test_open_food_facts_search_returns_drafts(client, monkeypatch):
    asked = []
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: asked.append(auto) or [{"ean": "40084060", "name": text}])
    assert client.get("/api/products/off", params={"text": "Milch"}).json() == [{"ean": "40084060", "name": "Milch"}]
    client.get("/api/products/off", params={"text": "Milch", "auto": 1})  # started by the app (decision 0079)
    assert asked == [False, True]
    assert client.get("/api/products/off", params={"text": "M"}).status_code == 422

    def down(text, auto=False):
        raise RuntimeError("Open Food Facts nicht erreichbar: timeout")
    monkeypatch.setattr(products, "search_off", down)
    assert client.get("/api/products/off", params={"text": "Milch"}).status_code == 502


def test_too_many_open_food_facts_searches_answer_429(client, monkeypatch):
    import types

    from app import off
    monkeypatch.setitem(off.PER_MINUTE, "search", 1)
    monkeypatch.setattr(products.requests, "get", lambda *a, **k: types.SimpleNamespace(
        status_code=200, raise_for_status=lambda: None, json=lambda: {"products": []}))
    assert client.get("/api/products/off", params={"text": "Milch"}).json() == []
    assert client.get("/api/products/off", params={"text": "milch"}).json() == []  # kept, not asked again
    r = client.get("/api/products/off", params={"text": "Quark"})
    assert r.status_code == 429 and "1 Suchen pro Minute" in r.json()["detail"]


def test_picking_an_open_food_facts_result_saves_it_once(client, monkeypatch):
    calls = []

    def lookup(ean):
        calls.append(ean)
        return {"ean": ean, "name": "Vollmilch", "brand": "Weihenstephan", "quantity": "1 l", "package_grams": 1000,
                "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
                **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    monkeypatch.setattr(products, "lookup_off", lookup)
    first = client.post("/api/products/off", json={"ean": "40084060"}).json()
    again = client.post("/api/products/off", json={"ean": "40084060"}).json()
    assert first["id"] == again["id"] and first["name"] == "Vollmilch" and first["kcal"] == 64
    assert calls == ["40084060"]


def test_a_pick_with_a_slow_picture_is_saved_without_it(client, monkeypatch):
    """BUG-078: lookup and picture share one deadline, below the app's wait; a picture that misses it is left off."""
    monkeypatch.setattr(off, "OFF_DEADLINE_S", 1, raising=False)

    def lookup(ean):
        time.sleep(0.7)
        return {"ean": ean, "name": "Vollmilch", "source": "openfoodfacts", "kcal": 64,
                "image_url": "https://images.openfoodfacts.org/milch.jpg"}

    def picture(url, **k):  # quick enough for a deadline of its own, too slow for what the lookup left
        time.sleep(0.7)
        r = product_data.requests.Response()
        r.status_code, r.raw = 200, io.BytesIO(b"\xff\xd8\xff\xe0fake")
        return r
    monkeypatch.setattr(products, "lookup_off", lookup)
    monkeypatch.setattr(product_data.requests, "get", picture)
    r = client.post("/api/products/off", json={"ean": "40084060"})
    assert r.status_code == 200 and (r.json()["name"], r.json()["image"]) == ("Vollmilch", None)


def test_two_saves_of_one_open_food_facts_product_at_once_get_the_same_product(client, ben, monkeypatch):
    """BUG-070: both requests find no product with this EAN before Open Food Facts answers; the later one gets
    the product the other one saved, not an error."""
    both_asked = threading.Barrier(2, timeout=10)

    def lookup(ean):
        both_asked.wait()
        return {"ean": ean, "name": "Vollmilch", "source": "openfoodfacts", "kcal": 64}
    monkeypatch.setattr(products, "lookup_off", lookup)
    with ThreadPoolExecutor(2) as pool:
        saves = [pool.submit(c.post, "/api/products/off", json={"ean": "40084060"}) for c in (client, ben)]
        answers = [s.result() for s in saves]
    assert [r.status_code for r in answers] == [200, 200], [r.text for r in answers]
    assert answers[0].json()["id"] == answers[1].json()["id"]
    assert len(client.get("/api/products", params={"q": "Vollmilch"}).json()) == 1


def test_two_picks_of_one_bls_food_at_once_get_the_same_product(client, ben, monkeypatch):
    """BUG-084: both requests hold the food's draft before either saves it; the later one gets the product the
    other one saved, not a second one."""
    both_there, product_in = threading.Barrier(2, timeout=10), product_routes.ProductIn

    def product(**draft):
        both_there.wait()
        return product_in(**draft)
    food = client.get("/api/products/bls", params={"text": "Gulasch"}).json()[0]
    monkeypatch.setattr(product_routes, "ProductIn", product)
    with ThreadPoolExecutor(2) as pool:
        picks = [pool.submit(c.post, "/api/products/bls", json={"code": food["bls_code"]}) for c in (client, ben)]
        answers = [p.result() for p in picks]
    assert [r.status_code for r in answers] == [200, 200], [r.text for r in answers]
    assert answers[0].json()["id"] == answers[1].json()["id"]
    assert [(r["name"], r["bls_code"]) for r in db.q("SELECT name, bls_code FROM products WHERE name=?", food["name"])] == [
        (food["name"], food["bls_code"])]


def test_unusable_open_food_facts_data_is_refused_not_a_failure(client, monkeypatch):
    """BUG-037: data that can't be stored as a product is a final answer for this EAN (422), not an outside
    service failure (502) the app would wait out forever."""
    monkeypatch.setattr(products, "lookup_off", lambda ean: {
        "ean": ean, "name": "Kaputt", "brand": None, "quantity": None, "package_grams": None, "piece_grams": None,
        "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts", "kcal": 1100})
    r = client.post("/api/products/off", json={"ean": "40084060"})
    assert (r.status_code, r.json()["detail"]) == (422, "Open Food Facts liefert für dieses Produkt unbrauchbare Daten.")
    assert client.get("/api/products", params={"q": "Kaputt"}).json() == []


# --- A faster pick: the search's draft, the picture afterwards (feature 0007) ----------------------------------

def search_milk(client):
    [draft] = client.get("/api/products/off", params={"text": "Vollmilch"}).json()
    return draft


def pick(client, ean=EAN, **more):
    return client.post("/api/products/off", json={"ean": ean, **more})


def test_a_pick_is_saved_from_the_search_result(client, open_food_facts):
    """AC-1: Open Food Facts isn't asked for the product again, and it is saved as the search listed it."""
    listed, saved = search_milk(client), pick(client)
    assert saved.status_code == 200, saved.text
    kept = ("ean", "name", "brand", "quantity", "package_grams", "portions", "source", *products.NUTRIENTS)
    assert {k: saved.json()[k] for k in kept} == {k: listed[k] for k in kept}
    assert (listed["name"], listed["kcal"], listed["portions"]) == ("Vollmilch", 64, [{"name": "1 Glas", "grams": 200}])
    assert open_food_facts.asked["product"] == [] and len(open_food_facts.asked["search"]) == 1


def eans(n):
    """n valid EAN-8s Open Food Facts doesn't know here."""
    return [f"{7000000 + i}{check}" for i in range(n) for check in range(10) if products.valid_ean(f"{7000000 + i}{check}")]


def test_a_pick_works_when_the_product_reads_are_used_up(client, ben, open_food_facts):
    """AC-1: 15 product reads a minute; a product someone's search listed needs none. AC-2: another one is refused."""
    search_milk(client)
    unknown = eans(16)
    assert [client.get("/api/products/lookup", params={"ean": e}).status_code for e in unknown[:15]] == [404] * 15
    refused = pick(client, unknown[15])
    assert refused.status_code == 429 and "nur 15 Abfragen pro Minute" in refused.json()["detail"]
    saved = pick(ben)
    assert saved.status_code == 200, saved.text
    assert saved.json()["name"] == "Vollmilch"


@pytest.mark.parametrize("kept", ["never-searched", "too-old", "restarted"])
def test_a_pick_without_the_search_result_asks_once(client, open_food_facts, monkeypatch, kept):
    """AC-2: as before the feature."""
    if kept != "never-searched":
        search_milk(client)
    if kept == "too-old":
        monkeypatch.setattr(off, "CACHE_S", 0)
    if kept == "restarted":
        off.forget()
    r = pick(client)
    assert (r.status_code, r.json()["name"], r.json()["kcal"]) == (200, "Vollmilch", 64)
    assert len(open_food_facts.asked["product"]) == 1


def test_a_pick_open_food_facts_can_not_answer(client, open_food_facts):
    """AC-2: 404 and 502 in German as before (429 above, 422 in test_unusable_open_food_facts_data_…)."""
    unknown = pick(client, "4006040000006")
    assert (unknown.status_code, unknown.json()["detail"]) == (404, "Produkt nicht gefunden")
    open_food_facts.down = True
    down = pick(client)
    assert (down.status_code, down.json()["detail"]) == (502, "Open Food Facts nicht erreichbar. Bitte später noch einmal versuchen.")
    assert db.q("SELECT id FROM products") == []


@pytest.mark.parametrize("searched", [False, True])
def test_a_pick_takes_nothing_but_the_ean_from_the_app(client, open_food_facts, searched):
    """AC-2: what is labelled Open Food Facts comes from there."""
    if searched:
        search_milk(client)
    p = pick(client, name="Falsch", kcal=1, source="manual", portions=[], image_url="https://images.openfoodfacts.org/falsch.jpg").json()
    assert (p["name"], p["kcal"], p["source"], p["portions"]) == ("Vollmilch", 64, "openfoodfacts", [{"name": "1 Glas", "grams": 200}])
    assert open_food_facts.asked["picture"] == [MILK["image_front_url"]]


def test_a_pick_does_not_wait_for_a_slow_picture(client, open_food_facts):
    """AC-3: at most 1.5 s for the picture, so an answer within 3 s."""
    open_food_facts.hold_pictures()
    r = open_food_facts.answer_without_picture(lambda: pick(client), within=3)
    assert (r.status_code, r.json()["name"], r.json()["image"]) == (200, "Vollmilch", None)
    assert len(open_food_facts.asked["picture"]) == 1


def test_a_pick_with_a_quick_picture_has_it_at_once(client, open_food_facts):
    """AC-3: as before the feature."""
    p = pick(client).json()
    assert re.fullmatch(rf"thumbs/p{p['id']}\.jpg\?v=\d+", p["image"])
    with open(f"{config.THUMBS}/p{p['id']}.jpg", "rb") as f:
        assert f.read() == JPEG


def test_a_late_picture_reaches_the_entries_and_recipes_saved_meanwhile(client, ben, make_product, slow_picture):
    """AC-4: entries and recipe items copy the picture when they are saved, and here there was none yet. The entries'
    updated stays, or a change waiting on a phone would be refused (409)."""
    other = make_product()
    pid = slow_picture.answer_without_picture(lambda: pick(client)).json()["id"]
    mine, his = enter(client, pid), enter(ben, pid)
    oats = enter(client, other["id"])
    recipe = client.post("/api/recipes", json={"name": "Müsli", "servings": 1, "items": [
        {"product_id": pid, "amount": 200, "unit": "ml"}, {"product_id": other["id"], "amount": 50, "unit": "g"}]}).json()
    before = db.q("SELECT id, updated FROM entries ORDER BY id")
    assert mine["image"] is None and [i["image"] for i in recipe["items"]] == [None, None]
    slow_picture.let_pictures_come()
    assert pictures_done()
    image = client.get(f"/api/products/{pid}").json()["image"]
    assert re.fullmatch(rf"thumbs/p{pid}\.jpg\?v=\d+", image) and os.path.exists(f"{config.THUMBS}/p{pid}.jpg")
    assert {r["id"]: r["image"] for r in db.q("SELECT id, image FROM entries")} == {mine["id"]: image, his["id"]: image, oats["id"]: None}
    assert [i["image"] for i in client.get(f"/api/recipes/{recipe['id']}").json()["items"]] == [image, None]
    assert db.q("SELECT id, updated FROM entries ORDER BY id") == before
    waiting = client.put(f"/api/entries/{mine['id']}", json={
        "day": DAY, "time": "08:00", "product_id": pid, "amount": 60, "base": mine["updated"]})
    assert (waiting.status_code, waiting.json()["image"]) == (200, image)


def test_an_entry_of_a_picked_product_deleted_meanwhile_gets_no_picture(client, slow_picture):
    """AC-5."""
    pid = slow_picture.answer_without_picture(lambda: pick(client)).json()["id"]
    entry = enter(client, pid)
    assert client.delete(f"/api/products/{pid}").status_code == 200
    slow_picture.let_pictures_come()
    assert pictures_done()
    assert db.q("SELECT id, name, product_id, image FROM entries") == [
        {"id": entry["id"], "name": "Vollmilch", "product_id": None, "image": None}]
    assert db.q("SELECT id FROM products") == [] and not os.path.exists(f"{config.THUMBS}/p{pid}.jpg")


def test_two_picks_at_once_load_the_picture_once(client, ben, open_food_facts, monkeypatch):
    """AC-7: both find no product with this EAN; one saves it and loads its picture, the other one gets the same product."""
    both_there, lookup = threading.Barrier(2, timeout=10), products.lookup_off

    def together(ean):
        both_there.wait()
        return lookup(ean)
    monkeypatch.setattr(products, "lookup_off", together)
    with ThreadPoolExecutor(2) as pool:
        answers = [p.result() for p in [pool.submit(pick, c) for c in (client, ben)]]
    assert [r.status_code for r in answers] == [200, 200], [r.text for r in answers]
    assert answers[0].json()["id"] == answers[1].json()["id"]
    assert pictures_done() and len(open_food_facts.asked["picture"]) == 1
    [saved] = db.q("SELECT id, image FROM products WHERE ean=?", EAN)
    assert saved["image"].startswith(f"thumbs/p{saved['id']}.jpg?v=")


def test_estimated_generic_food(client, monkeypatch, claude_key):
    monkeypatch.setattr(llm, "estimate_food", lambda name: {
        "known": True, "name": "Kartoffeln, gekocht", "kcal": 72, "protein": 2, "carbs": 15, "fat": 0.1,
        "saturated_fat": None, "sugar": 0.8, "fiber": 1.7, "salt": 0, "piece_grams": 90,
        "portions": [{"name": "Portion", "grams": 200}, {"name": "", "grams": 5}]})
    d = client.post("/api/products/estimate", json={"name": "Kartoffeln"}).json()["draft"]
    assert d["source"] == "estimate" and d["name"] == "Kartoffeln, gekocht" and d["piece_grams"] == 90
    assert d["portions"] == [{"name": "Portion", "grams": 200}]
    saved = client.post("/api/products", json=d).json()
    assert saved["source"] == "estimate"


def test_estimate_of_something_unknown(client, monkeypatch, claude_key):
    monkeypatch.setattr(llm, "estimate_food", lambda name: {"known": False, "name": name})
    r = client.post("/api/products/estimate", json={"name": "Schrank"})
    assert r.status_code == 422 and "Schrank" in r.json()["detail"]


def test_without_api_key_the_model_is_not_called(client, monkeypatch):
    monkeypatch.setattr(llm, "call_tool", REAL_CALL_TOOL)  # conftest replaces it; ANTHROPIC_API_KEY is unset there
    r = client.post("/api/products/estimate", json={"name": "Reis"})
    assert r.status_code == 503 and "API-Key" in r.json()["detail"]  # refused before counting (BUG-001)


def test_photos_are_read_into_a_draft(client, monkeypatch, claude_key):
    monkeypatch.setattr(llm, "read_product", lambda images: {"found": True, "name": "Skyr", "brand": "Arla", "kcal": "63",
                                                               "protein": 11, "package_grams": 450})
    d = client.post("/api/products/read", json={"images": ["eA=="]}).json()["draft"]
    assert (d["name"], d["brand"], d["kcal"], d["package_grams"], d["source"]) == ("Skyr", "Arla", 63, 450, "photo")


def test_claude_actions_are_capped_per_person(client, ben, monkeypatch, claude_key):
    """Decision 0050: refused with 429 before Claude is asked; each person has their own budget."""
    calls = []
    monkeypatch.setattr(llm, "read_barcode", lambda image: calls.append(1) or "4006040000006")
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    assert client.post("/api/products/barcode", json={"image": "eA=="}).status_code == 200
    for path, body in (("/api/products/barcode", {"image": "eA=="}), ("/api/products/read", {"images": ["eA=="]}),
                       ("/api/products/estimate", {"name": "Reis"})):
        r = client.post(path, json=body)
        assert r.status_code == 429 and "aufgebraucht" in r.json()["detail"], path
    assert len(calls) == 1
    assert ben.post("/api/products/barcode", json={"image": "eA=="}).status_code == 200


def test_refused_claude_requests_dont_count(client, monkeypatch):
    """BUG-001, decision 0050: an invalid request, or one without an API key, costs no action."""
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    for path, body in (("/api/products/read", {"images": []}), ("/api/products/barcode", {}),
                       ("/api/products/estimate", {"name": " "})):
        assert client.post(path, json=body).status_code == 422, path
        r = client.post(path, json={"images": ["eA=="], "image": "eA==", "name": "Reis"})  # no key (conftest)
        assert (r.status_code, r.json()["detail"]) == (503, claude.NO_KEY), path
    assert claude.used_today("u-anna") == 0
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "read_barcode", lambda image: "4006040000006")
    assert client.post("/api/products/barcode", json={"image": "eA=="}).status_code == 200
    assert claude.used_today("u-anna") == 1


def test_deleting_a_product_keeps_the_diary(client, make_product):
    p = make_product()
    client.put(f"/api/favorites/{p['id']}")
    e = enter(client, p["id"])
    assert client.delete(f"/api/products/{p['id']}").json() == {"ok": True}
    day = client.get("/api/diary", params={"day": DAY}).json()
    assert day["entries"][0]["name"] == "Haferflocken" and day["entries"][0]["kcal"] == e["kcal"]
    assert day["entries"][0]["product_id"] is None
    assert client.get("/api/favorites").json() == []


def test_an_entry_of_a_product_deleted_meanwhile_is_saved_with_the_phones_values(client, make_product):
    """BUG-017: entered offline, the product deleted on another device before the sync: the entry is kept with
    the values the phone sent (fallback), without the product, like entries of deleted products."""
    p = make_product(brand="Kölln", portions=[{"name": "Schale", "grams": 40}])
    fallback = {"name": p["name"], "brand": p["brand"],
                "basis": {k: p[k] for k in ("kcal", "protein", "carbs", "fat", "portions")}}
    old = enter(client, p["id"], amount=50, fallback=fallback)
    assert old["product_id"] == p["id"]  # the product is here: the fallback isn't used
    client.delete(f"/api/products/{p['id']}")
    e = enter(client, p["id"], amount=2, unit="portion", portion="Schale", fallback=fallback)
    assert (e["product_id"], e["name"], e["brand"], e["grams"], e["kcal"], e["basis"]["kcal"]) == (None, "Haferflocken", "Kölln", 80, 296, 370)
    # An amount change of an entry made before the product was deleted (the phone still has its product).
    again = enter(client, p["id"], eid=old["id"], amount=100, fallback=fallback, base=old["updated"])
    assert (again["product_id"], again["kcal"]) == (None, 370)
    r = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "product_id": p["id"], "amount": 50})
    assert r.status_code == 404  # without the phone's values it can't be saved
    r = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "product_id": p["id"], "amount": 50,
                                                     "fallback": {**fallback, "basis": {"kcal": -1}}})
    assert r.status_code == 422 and "Werte vom Handy" in r.json()["detail"]


# --- Diary --------------------------------------------------------------------------------------

def test_entry_copies_the_values_of_the_amount(client, make_product):
    p = make_product(saturated_fat=1.2, sugar=0.7, fiber=10, salt=0.02)
    e = enter(client, p["id"], amount=60, time="07:30")
    assert e["name"] == "Haferflocken" and e["grams"] == 60 and e["slot"] == "morning"
    assert (e["kcal"], e["protein"], e["carbs"], e["fat"], e["fiber"]) == (222, 8.1, 35.2, 4.2, 6)
    assert e["basis"]["kcal"] == 370


def test_sending_an_entry_twice_changes_nothing(client, make_product):
    p = make_product()
    eid = new_id()
    enter(client, p["id"], eid=eid)
    enter(client, p["id"], eid=eid)
    assert len(client.get("/api/diary", params={"day": DAY}).json()["entries"]) == 1


def test_values_are_rounded_as_the_app_shows_them(client, make_product):
    """BUG-150: exact halves of a tenth go up, as on the phone; the day's kcal changed by 1 once the entry was sent."""
    assert enter(client, name="Kuchen", kcal=370.45, fat=12.25)["kcal"] == 370.5
    day = client.get("/api/diary", params={"day": DAY}).json()
    assert (day["totals"]["kcal"], day["totals"]["fat"]) == (370.5, 12.3)
    p = make_product("Brot", kcal=149, protein=8, carbs=45, fat=2, portions=[{"name": "Krümel", "grams": 12.5}])
    assert enter(client, p["id"], amount=25)["kcal"] == 37.3  # 37.25
    assert enter(client, p["id"], amount=0.5, unit="portion", portion="Krümel")["grams"] == 6.3  # 6.25


@pytest.mark.parametrize("quick", [True, False], ids=["quick", "product"])
def test_an_entry_from_before_the_rounding_sent_again_is_still_the_same(client, make_product, quick):
    """BUG-150: stored with round() (370.4), its change sent again after the update (the answer got lost): nothing
    to do, not "changed on another device". A real change from the older state is still refused."""
    if quick:
        body, stored = {"name": "Kuchen", "kcal": 370.45, "fat": 12.25}, {"kcal": 370.4, "fat": 12.2}
    else:
        bread = make_product("Brot", kcal=149, protein=8, carbs=45, fat=2, portions=[{"name": "Krümel", "grams": 12.5}])
        body = {"product_id": bread["id"], "amount": 0.5, "unit": "portion", "portion": "Krümel"}
        stored = {"grams": 6.2, "kcal": 9.2}
    first = enter(client, **{**body, "time": "07:00"})
    sent = {**body, "eid": first["id"], "base": first["updated"]}
    now = enter(client, **sent)
    db.q(f"UPDATE entries SET {','.join(k + '=?' for k in stored)} WHERE id=?", *stored.values(), first["id"])
    again = enter(client, **sent)
    assert again == {**now, **stored}  # as it was stored, with its "updated"
    unknown = {k: v for k, v in sent.items() if k != "base"}
    assert enter(client, **unknown)["updated"] == now["updated"]
    r = client.put(f"/api/entries/{first['id']}", json={"day": DAY, "time": "09:00", **body, "base": first["updated"]})
    assert r.status_code == 409
    # Entered anew from the current state: rounded as the phone shows it.
    e = enter(client, **{**sent, "base": now["updated"]})
    assert (e["kcal"], e["updated"] > now["updated"]) == (370.5 if quick else 9.4, True)


def test_a_change_by_a_tenth_from_an_older_state_is_refused(client):
    """BUG-150: 370.4 is not taken for 370.5 sent again."""
    first = enter(client, name="Kuchen", kcal=300)
    enter(client, eid=first["id"], name="Kuchen", kcal=370.4, base=first["updated"])
    r = client.put(f"/api/entries/{first['id']}", json={"day": DAY, "time": "08:00", "name": "Kuchen", "kcal": 370.5, "base": first["updated"]})
    assert r.status_code == 409


def test_units_portion_piece_and_package(client, make_product):
    p = make_product("Brot", kcal=250, protein=8, carbs=45, fat=2, piece_grams=50, package_grams=500,
                     portions=[{"name": "Scheibe", "grams": 40}])
    assert enter(client, p["id"], amount=2, unit="portion", portion="Scheibe")["grams"] == 80
    assert enter(client, p["id"], amount=1, unit="piece")["kcal"] == 125
    assert enter(client, p["id"], amount=0.5, unit="package")["grams"] == 250
    r = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "product_id": p["id"], "amount": 1,
                                                     "unit": "portion", "portion": "Laib"})
    assert r.status_code == 400 and "kein Gewicht" in r.json()["detail"]


def test_product_without_kcal_cannot_be_entered(client, make_product):
    p = make_product("Gewürz", kcal=None)
    r = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "product_id": p["id"], "amount": 1})
    assert r.status_code == 400 and "keine kcal" in r.json()["detail"]


def test_quick_entry(client):
    e = enter(client, name="Kuchen beim Bäcker", kcal=420, fat=20, time="16:00")
    assert (e["name"], e["kcal"], e["fat"], e["protein"], e["slot"], e["product_id"]) == ("Kuchen beim Bäcker", 420, 20, None, "evening", None)
    r = client.put(f"/api/entries/{new_id()}", json={"day": DAY, "time": "08:00", "name": "Ohne kcal"})
    assert r.status_code == 400


def test_changing_the_product_does_not_rewrite_the_diary(client, make_product):
    p = make_product()
    e = enter(client, p["id"], amount=100)
    client.put(f"/api/products/{p['id']}", json={"name": "Haferflocken zart", "kcal": 400})
    again = enter(client, p["id"], eid=e["id"], amount=50)  # amount changed: scales the copy
    assert again["kcal"] == 185 and again["name"] == "Haferflocken"
    assert enter(client, p["id"], amount=100)["kcal"] == 400  # a new entry uses the new values


def test_slot_follows_the_time_and_the_persons_slot_times(client, make_product):
    p = make_product()
    assert [enter(client, p["id"], time=t)["slot"] for t in ("10:59", "11:00", "14:59", "15:00")] == ["morning", "noon", "noon", "evening"]
    client.put("/api/profile", json={"noon_from": "12:00", "evening_from": "17:00"})
    assert enter(client, p["id"], time="11:30")["slot"] == "morning"
    assert enter(client, p["id"], time="11:30", slot="evening")["slot"] == "evening"  # chosen explicitly


def test_diary_sums_per_slot_and_day(client, make_product):
    p = make_product(kcal=100, protein=10, carbs=10, fat=1)
    client.put("/api/profile", json={"goals": {"kcal": 2000}})
    enter(client, p["id"], amount=100, time="08:00")
    enter(client, p["id"], amount=200, time="12:00")
    enter(client, name="Riegel", kcal=150, time="20:00")
    enter(client, p["id"], amount=100, day="2026-12-22")
    d = client.get("/api/diary", params={"day": DAY}).json()
    assert [e["time"] for e in d["entries"]] == ["08:00", "12:00", "20:00"]
    assert d["slots"]["morning"]["kcal"] == 100 and d["slots"]["noon"]["kcal"] == 200 and d["slots"]["evening"]["kcal"] == 150
    assert d["totals"]["kcal"] == 450 and d["totals"]["protein"] == 30
    assert d["goals"]["kcal"] == 2000


def test_diary_is_private(client, ben, make_product):
    p = make_product()
    e = enter(client, p["id"])
    assert ben.get("/api/diary", params={"day": DAY}).json()["entries"] == []
    ben.delete(f"/api/entries/{e['id']}")
    ben.post("/api/entries/bulk", json={"action": "move", "ids": [e["id"]], "day": "2026-12-25"})
    assert client.get("/api/diary", params={"day": DAY}).json()["entries"][0]["id"] == e["id"]
    r = ben.put(f"/api/entries/{e['id']}", json={"day": DAY, "time": "08:00", "name": "X", "kcal": 1})
    assert r.status_code == 409


def test_delete_and_restore(client, make_product):
    p = make_product()
    e = enter(client, p["id"])
    client.delete(f"/api/entries/{e['id']}")
    client.delete(f"/api/entries/{e['id']}")  # twice is fine
    assert client.get("/api/diary", params={"day": DAY}).json()["entries"] == []
    assert client.post("/api/entries/bulk", json={"action": "restore", "ids": [e["id"]]}).json()["changed"] == 1
    assert len(client.get("/api/diary", params={"day": DAY}).json()["entries"]) == 1


def test_bulk_move_to_another_day_and_slot(client, make_product):
    p = make_product()
    a, b = enter(client, p["id"], time="08:00"), enter(client, p["id"], time="12:00")
    r = client.post("/api/entries/bulk", json={"action": "move", "ids": [a["id"], b["id"]], "day": "2026-12-22", "slot": "evening"}).json()
    assert r["changed"] == 2 and {e["slot"] for e in r["entries"]} == {"evening"}
    assert client.get("/api/diary", params={"day": DAY}).json()["entries"] == []
    moved = client.get("/api/diary", params={"day": "2026-12-22"}).json()["entries"]
    assert [e["time"] for e in moved] == ["08:00", "12:00"]  # times stay
    assert client.post("/api/entries/bulk", json={"action": "move", "ids": [a["id"]]}).status_code == 400


def test_bulk_copy_makes_new_entries_once(client, make_product):
    p = make_product()
    a, b = enter(client, p["id"], time="08:00"), enter(client, name="Kaffee", kcal=20, time="08:05")
    new = [new_id(), new_id()]
    body = {"action": "copy", "ids": [a["id"], b["id"]], "new_ids": new, "day": "2026-12-22"}
    assert client.post("/api/entries/bulk", json=body).json()["changed"] == 2
    assert client.post("/api/entries/bulk", json=body).json()["changed"] == 2  # sent twice: still two copies
    copied = client.get("/api/diary", params={"day": "2026-12-22"}).json()["entries"]
    assert sorted(e["id"] for e in copied) == sorted(new) and {e["name"] for e in copied} == {"Haferflocken", "Kaffee"}
    assert len(client.get("/api/diary", params={"day": DAY}).json()["entries"]) == 2
    r = client.post("/api/entries/bulk", json={**body, "new_ids": [new_id()]})
    assert r.status_code == 400


def test_entry_id_must_look_like_an_id(client):
    r = client.put("/api/entries/x", json={"day": DAY, "time": "08:00", "name": "X", "kcal": 1})
    assert r.status_code == 422 and r.json()["detail"] == "Ungültige Eingabe: Eintrag"


# --- Changing the slot times moves the entries that followed them (feature 0005) ---------------------

def slot_times(client, noon, evening, **body):
    """PUT api/profile with these slot times; the answer must be 200."""
    r = client.put("/api/profile", json={"noon_from": noon, "evening_from": evening, **body})
    assert r.status_code == 200, r.text
    return r.json()


def slots_by_id(client, start="2026-12-01", end="2026-12-31"):
    return {e["id"]: e["slot"] for e in client.get(f"/api/entries?from={start}&to={end}").json()}


def test_changing_the_slot_times_moves_an_entry_that_followed_them(client):
    """AC-1: 15:00 was Abend under 11:00 / 15:00; with Abend ab 17:00 it is Mittag, in the diary and its sums."""
    e = enter(client, name="Kuchen", kcal=420, time="15:00")
    assert e["slot"] == "evening"
    p = slot_times(client, "11:00", "17:00")
    assert p["moved"] == [{"id": e["id"], "day": DAY, "from": "evening", "to": "noon"}]
    assert (p["noon_from"], p["evening_from"]) == ("11:00", "17:00")
    d = client.get("/api/diary", params={"day": DAY}).json()
    assert [x["slot"] for x in d["entries"]] == ["noon"]
    assert d["slots"]["noon"]["kcal"] == 420 and d["slots"]["evening"]["kcal"] == 0
    assert client.get("/api/profile").json()["evening_from"] == "17:00"
    assert "moved" not in client.get("/api/profile").json()  # GET api/profile stays as it is


def test_changing_the_slot_times_moves_entries_of_every_day_and_in_both_directions(client):
    """AC-1 (decision at Gate A: all of the person's days): earlier borders move entries into the later meal,
    later borders into the earlier one; an entry exactly on a new border belongs to the meal that starts there."""
    old = enter(client, name="Brötchen", kcal=250, time="10:30", day="2026-12-01")  # Frühstück
    lunch = enter(client, name="Suppe", kcal=300, time="14:00", day="2026-12-10")  # Mittag
    tea = enter(client, name="Kuchen", kcal=420, time="15:00", day="2026-12-21")  # Abend
    late = enter(client, name="Brot", kcal=200, time="19:00", day="2026-12-24")  # Abend, stays Abend
    p = slot_times(client, "10:30", "14:00")
    assert sorted(p["moved"], key=lambda m: m["day"]) == [
        {"id": old["id"], "day": "2026-12-01", "from": "morning", "to": "noon"},
        {"id": lunch["id"], "day": "2026-12-10", "from": "noon", "to": "evening"},
    ]
    assert slots_by_id(client) == {old["id"]: "noon", lunch["id"]: "evening", tea["id"]: "evening", late["id"]: "evening"}
    p = slot_times(client, "12:00", "17:00")
    assert sorted((m["id"], m["from"], m["to"]) for m in p["moved"]) == sorted([
        (old["id"], "noon", "morning"), (lunch["id"], "evening", "noon"), (tea["id"], "evening", "noon")])
    assert slots_by_id(client) == {old["id"]: "morning", lunch["id"]: "noon", tea["id"]: "noon", late["id"]: "evening"}


def test_an_entry_whose_meal_was_chosen_apart_from_its_time_keeps_it(client, make_product):
    """AC-2: a meal that already differed from the time under the old times counts as chosen by hand and never
    moves: picked in the form or with a meal's „+“ (10:30 and 16:00 as Mittag) or moved with „Verschieben“."""
    early = enter(client, name="Apfel", kcal=80, time="10:30", slot="noon")
    tea = enter(client, name="Kuchen", kcal=420, time="16:00", slot="noon")
    p = make_product()
    moved = enter(client, p["id"], time="08:00")
    client.post("/api/entries/bulk", json={"action": "move", "ids": [moved["id"]], "slot": "evening", "day": DAY})
    kept = {early["id"]: "noon", tea["id"]: "noon", moved["id"]: "evening"}
    # Times under which none of them agrees with its time (one that comes to agree follows the rule from then on).
    for noon, evening in (("11:00", "16:00"), ("12:00", "14:00"), ("10:45", "15:30"), ("07:00", "09:00"), ("11:00", "15:00")):
        r = slot_times(client, noon, evening)
        assert r["moved"] == [], (noon, evening)
        assert slots_by_id(client) == kept, (noon, evening)


def test_an_entry_that_matched_the_old_times_by_chance_moves(client):
    """AC-2, open question 2 as decided: an entry whose chosen meal happened to match its time follows the rule."""
    e = enter(client, name="Salat", kcal=150, time="12:00", slot="noon")  # chosen, but 12:00 is Mittag anyway
    p = slot_times(client, "13:00", "17:00")
    assert p["moved"] == [{"id": e["id"], "day": DAY, "from": "noon", "to": "morning"}]
    assert slots_by_id(client) == {e["id"]: "morning"}


def test_changing_the_slot_times_moves_only_the_persons_entries_not_deleted_ones(client, ben):
    """AC-3: Ben's 15:00 (Abend under his own times) stays when Anna changes hers; a deleted entry of Anna's is
    not changed, not in moved, and comes back with its old meal when it is restored."""
    mine = enter(client, name="Kuchen", kcal=420, time="15:00")
    gone = enter(client, name="Chips", kcal=500, time="15:30")
    client.delete(f"/api/entries/{gone['id']}")
    his = enter(ben, name="Kuchen", kcal=420, time="15:00")
    assert his["slot"] == "evening"
    p = slot_times(client, "11:00", "17:00")
    assert [m["id"] for m in p["moved"]] == [mine["id"]]
    assert slots_by_id(ben) == {his["id"]: "evening"}
    assert (ben.get("/api/profile").json()["noon_from"], ben.get("/api/profile").json()["evening_from"]) == ("11:00", "15:00")
    assert db.q("SELECT slot, deleted FROM entries WHERE id=?", gone["id"]) == [{"slot": "evening", "deleted": 1}]
    assert client.post("/api/entries/bulk", json={"action": "restore", "ids": [gone["id"]]}).json()["changed"] == 1
    assert slots_by_id(client)[gone["id"]] == "evening"  # restored later: keeps its slot (now chosen by hand)


def test_saving_the_profile_without_new_slot_times_moves_nothing(client):
    """AC-4: goals or body data changed with the same times: no entry changes, moved is empty. That includes
    the first save of a profile with the default times 11:00 / 15:00."""
    a = enter(client, name="Kuchen", kcal=420, time="15:00")
    b = enter(client, name="Apfel", kcal=80, time="10:30", slot="noon")
    before = client.get(f"/api/entries?from={DAY}&to={DAY}").json()
    p = slot_times(client, "11:00", "15:00", goals={"kcal": 1800})
    assert p["moved"] == [] and p["goals"]["kcal"] == 1800
    slot_times(client, "12:00", "17:00")
    assert slots_by_id(client) == {a["id"]: "noon", b["id"]: "noon"}
    stamps = {e["id"]: e["updated"] for e in client.get(f"/api/entries?from={DAY}&to={DAY}").json()}
    p = slot_times(client, "12:00", "17:00", height_cm=170, start_weight=70)
    assert p["moved"] == [] and p["height_cm"] == 170
    after = client.get(f"/api/entries?from={DAY}&to={DAY}").json()
    assert {e["id"]: e["updated"] for e in after} == stamps
    assert {e["id"] for e in before} == {e["id"] for e in after}


def test_slot_times_in_the_wrong_order_are_refused_and_move_nothing(client):
    """AC-1 error case: the 400 check stays, and a refused save changes no entry."""
    e = enter(client, name="Kuchen", kcal=420, time="15:00")
    r = client.put("/api/profile", json={"noon_from": "17:00", "evening_from": "16:00"})
    assert r.status_code == 400 and r.json()["detail"] == "Abend muss später beginnen als Mittag."
    assert slots_by_id(client) == {e["id"]: "evening"}
    assert slot_times(client, "11:00", "17:00")["moved"] == [{"id": e["id"], "day": DAY, "from": "evening", "to": "noon"}]


def test_a_reslotted_entry_keeps_its_updated_stamp(client, make_product):
    """AC-5: re-slotting doesn't change updated, so a change made offline on another phone from the state before
    (base) is accepted, not refused with 409."""
    p = make_product()
    e = enter(client, p["id"], amount=50, time="15:00")
    slot_times(client, "11:00", "17:00")
    [now] = client.get(f"/api/entries?from={DAY}&to={DAY}").json()
    assert (now["slot"], now["updated"]) == ("noon", e["updated"])
    r = client.put(f"/api/entries/{e['id']}", json={"day": DAY, "time": "15:00", "product_id": p["id"], "amount": 80,
                                                    "base": e["updated"]})
    assert r.status_code == 200, r.text
    assert r.json()["grams"] == 80


def test_saving_the_same_slot_times_again_after_an_undo_moves_nothing(client):
    """AC-7 on the server: the undo is the bulk move back to the old meal; the entry then counts as chosen by hand,
    and saving the same times again leaves it there."""
    e = enter(client, name="Kuchen", kcal=420, time="15:00")
    [m] = slot_times(client, "11:00", "17:00")["moved"]
    r = client.post("/api/entries/bulk", json={"action": "move", "ids": [m["id"]], "slot": m["from"]})
    assert r.status_code == 200 and r.json()["changed"] == 1
    assert client.get("/api/profile").json()["evening_from"] == "17:00"  # the new times stay
    assert slot_times(client, "11:00", "17:00")["moved"] == []
    assert slots_by_id(client) == {e["id"]: "evening"}


# --- Favourites and recent items ----------------------------------------------------------------

def test_favorites_are_per_person(client, ben, make_product):
    p = make_product()
    client.put(f"/api/favorites/{p['id']}")
    client.put(f"/api/favorites/{p['id']}")
    assert [f["id"] for f in client.get("/api/favorites").json()] == [p["id"]]
    assert client.get(f"/api/products/{p['id']}").json()["favorite"] is True
    assert ben.get(f"/api/products/{p['id']}").json()["favorite"] is False
    assert ben.get("/api/favorites").json() == []
    client.delete(f"/api/favorites/{p['id']}")
    assert client.get("/api/favorites").json() == []


def test_recent_per_slot_with_last_amount(client, make_product):
    oats, bread = make_product(), make_product("Brot", portions=[{"name": "Scheibe", "grams": 40}])
    enter(client, oats["id"], amount=50, time="07:00", day="2026-12-20")
    enter(client, oats["id"], amount=70, time="07:00")
    enter(client, bread["id"], amount=2, unit="portion", portion="Scheibe", time="12:00")
    morning = client.get("/api/recent", params={"slot": "morning"}).json()["entered"]
    assert [(p["name"], p["last_amount"]) for p in morning] == [("Haferflocken", 70)]
    noon = client.get("/api/recent", params={"slot": "noon"}).json()["entered"]
    assert [(p["name"], p["last_amount"], p["last_unit"], p["last_portion"]) for p in noon] == [("Brot", 2, "portion", "Scheibe")]


def test_recent_lists_the_other_meals_below_the_slots_own(client, make_product):
    """Feature 0004 AC-1: "others" holds what was entered in the other two slots, latest first, with the amount of
    its latest entry outside the slot; "entered" and "searched" stay as they were."""
    oats = make_product(portions=[{"name": "Esslöffel", "grams": 10}])
    bread = make_product("Brot", portions=[{"name": "Scheibe", "grams": 40}])
    skyr = make_product("Skyr", kcal=63)
    enter(client, oats["id"], amount=50, time="07:00", day="2026-12-19", slot="morning")
    enter(client, oats["id"], amount=3, unit="portion", portion="Esslöffel", time="07:00", day="2026-12-20", slot="morning")
    enter(client, bread["id"], amount=2, unit="portion", portion="Scheibe", time="12:00", day="2026-12-20", slot="noon")
    enter(client, skyr["id"], amount=150, time="19:00", slot="evening")
    client.post("/api/searched", json={"product_id": skyr["id"]})
    got = client.get("/api/recent", params={"slot": "evening"}).json()
    assert set(got) == {"entered", "others", "searched"}
    assert [(p["name"], p["last_amount"]) for p in got["entered"]] == [("Skyr", 150)]
    assert [(p["name"], p["last_amount"], p["last_unit"], p["last_portion"]) for p in got["others"]] == [
        ("Brot", 2, "portion", "Scheibe"), ("Haferflocken", 3, "portion", "Esslöffel")]
    assert got["others"][0]["id"] == bread["id"] and got["others"][0]["kcal"] == 370
    assert [p["name"] for p in got["searched"]] == ["Skyr"]
    # from the morning the evening's Skyr and the noon's Brot are the others; Haferflocken is the slot's own
    morning = client.get("/api/recent", params={"slot": "morning"}).json()
    assert [p["name"] for p in morning["entered"]] == ["Haferflocken"]
    assert [p["name"] for p in morning["others"]] == ["Skyr", "Brot"]


def test_recent_others_leave_out_the_slots_own_and_deleted_entries(client, make_product):
    """Feature 0004 AC-1: an item already in "entered" is not listed twice, though it was eaten later in another
    slot; a deleted entry doesn't count."""
    oats, bread = make_product(), make_product("Brot")
    enter(client, oats["id"], amount=40, time="19:00", day="2026-12-20", slot="evening")
    enter(client, oats["id"], amount=60, time="07:00", slot="morning")
    gone = enter(client, bread["id"], amount=80, time="12:00", slot="noon")
    client.delete(f"/api/entries/{gone['id']}")
    got = client.get("/api/recent", params={"slot": "evening"}).json()
    assert [(p["name"], p["last_amount"]) for p in got["entered"]] == [("Haferflocken", 40)]
    assert got["others"] == []


def test_recent_others_are_at_most_ten_after_leaving_out_the_slots_own(client, make_product):
    """Feature 0004 AC-1: up to 10 rows, even when the latest entries of other slots are all in "entered"."""
    both = [make_product(f"Beides {n}")["id"] for n in range(5)]
    noon = [make_product(f"Mittag {n}")["id"] for n in range(12)]
    for n, pid in enumerate(noon):
        enter(client, pid, time=f"12:{n:02d}", slot="noon")
    for n, pid in enumerate(both):
        enter(client, pid, time="19:00", day="2026-12-20", slot="evening")
        enter(client, pid, time=f"13:{n:02d}", slot="noon")  # later than all the others
    got = client.get("/api/recent", params={"slot": "evening"}).json()
    assert sorted(p["id"] for p in got["entered"]) == sorted(both)
    assert [p["id"] for p in got["others"]] == noon[::-1][:10]


def test_recent_others_are_private_and_without_quick_entries(client, ben, make_product):
    """Feature 0004 AC-2: another person's entries never show, nor quick entries (no product or recipe)."""
    oats, bread = make_product(), make_product("Brot")
    enter(ben, oats["id"], amount=50, time="07:00", slot="morning")
    enter(client, name="Kuchen beim Bäcker", kcal=420, time="12:00", slot="noon")
    enter(client, bread["id"], amount=80, time="12:00", slot="noon")
    assert [p["name"] for p in client.get("/api/recent", params={"slot": "evening"}).json()["others"]] == ["Brot"]
    assert [p["name"] for p in ben.get("/api/recent", params={"slot": "evening"}).json()["others"]] == ["Haferflocken"]
    assert ben.get("/api/recent", params={"slot": "morning"}).json()["others"] == []


def test_last_searched_keeps_the_latest_ten(client, make_product):
    ids = [make_product(f"Produkt {n}")["id"] for n in range(12)]
    for pid in ids:
        client.post("/api/searched", json={"product_id": pid})
    client.post("/api/searched", json={"product_id": ids[5]})
    searched = [p["id"] for p in client.get("/api/recent").json()["searched"]]
    assert searched[0] == ids[5] and len(searched) == 10 and ids[0] not in searched


def test_entries_between_two_days_for_the_phone(client, ben, make_product):
    oats = make_product()
    a = enter(client, oats["id"], day="2026-12-20")
    enter(client, oats["id"], day="2026-12-22")
    enter(client, oats["id"], day="2026-12-24")
    gone = enter(client, oats["id"], day="2026-12-21")
    client.delete(f"/api/entries/{gone['id']}")
    got = client.get("/api/entries?from=2026-12-20&to=2026-12-22").json()
    assert [e["day"] for e in got] == ["2026-12-20", "2026-12-22"] and got[0]["basis"]["kcal"] == 370 and got[0]["id"] == a["id"]
    assert ben.get("/api/entries?from=2026-12-20&to=2026-12-24").json() == []
    assert client.get("/api/entries?from=2026-12-22&to=2026-12-20").status_code == 400
    assert client.get("/api/entries?from=2026-01-01&to=2026-12-31").status_code == 400


def test_claude_usage_is_the_add_ons_not_a_persons(client, ben):
    """KI-Nutzung (decision 0051): every person sees all calls; a call holds no personal data."""
    from types import SimpleNamespace
    claude.log_call("food", "claude-haiku-5-5", SimpleNamespace(input_tokens=1500, output_tokens=300), True)
    for who in (client, ben):
        calls = who.get("/api/claude/usage").json()["calls"]
        assert [(c["purpose"], c["model"]) for c in calls] == [("food", "claude-haiku-5-5")]
        assert "person" not in calls[0]


def test_broken_options_are_logged(tmp_path, caplog):
    """Review MP-15: the add-on starts with the defaults and the log says why."""
    broken = tmp_path / "options.json"
    broken.write_text("[]", encoding="utf-8")
    assert config.read_options(str(broken)) == {}
    assert "holds no options" in caplog.text
    assert config.read_options(str(tmp_path / "missing.json")) == {}


@pytest.fixture
def logging_restored():
    root, access = logging.getLogger(), logging.getLogger("uvicorn.access")
    levels = root.level, access.level
    yield
    root.setLevel(levels[0])
    access.setLevel(levels[1])


def test_log_level_option(logging_restored):
    """Review HA-6: the option sets the level; uvicorn's line per request only at debug."""
    access = logging.getLogger("uvicorn.access")
    assert config.setup_logging({}) == logging.INFO and access.level == logging.WARNING
    assert config.setup_logging({"log_level": "debug"}) == logging.DEBUG and access.level == logging.DEBUG
    assert config.setup_logging({"log_level": "warning"}) == logging.WARNING
    assert logging.getLogger().level == logging.WARNING and access.level == logging.WARNING
    assert config.setup_logging({"log_level": "laut"}) == logging.INFO



def test_api_answers_carry_the_add_on_version(client, monkeypatch):
    """Review FE-10: an open page compares it with the version it was loaded with."""
    monkeypatch.setattr(config, "VERSION", "1.2.3")
    assert client.get("/api/health").headers["x-addon-version"] == "1.2.3"
    assert client.get("/api/does-not-exist").headers["x-addon-version"] == "1.2.3"
    assert "x-addon-version" not in client.get("/").headers


def test_general_foods_are_products_that_start_with_the_word_first(client, foods):
    """Decision 0079: the general foods are found like own products, by each of their names and in the plural;
    the name that is the word comes first, then those starting with it."""
    assert foods == 168
    found = client.get("/api/products", params={"q": "lauch"}).json()
    assert [p["name"] for p in found] == ["Lauch/Porree", "Frühlingszwiebel/Lauchzwiebel", "Knoblauch", "Schnittlauch"]
    first = lambda text: client.get("/api/products", params={"q": text}).json()[0]["name"]
    assert first("porree") == "Lauch/Porree"
    assert first("Karotten") == first("möhren") == "Möhre/Karotte"
    assert first("tomaten") == "Tomate"
    assert first("Hüttenkäse") == "Körniger Frischkäse/Hüttenkäse"
    assert not client.get("/api/products", params={"q": "eis"}).json()[0]["name"].startswith("Ei,")  # 3 letters: no plural
    leek = found[0]
    assert (leek["source"], leek["ean"], leek["piece_grams"], leek["kcal"]) == ("generic", None, 200, 36)
    body = {k: leek[k] for k in ("name", "kcal", "protein", "carbs", "fat", "piece_grams", "source")} | {"piece_grams": 150}
    assert client.put(f"/api/products/{leek['id']}", json=body).json()["piece_grams"] == 150  # editable like any product


def test_the_bls_search_finds_foods_and_dishes_and_a_pick_becomes_a_product(client):
    """Decision 0080: the whole Bundeslebensmittelschlüssel is searched locally; cooked variants only when typed,
    the general foods not twice; a picked food is a product (once)."""
    goulash = client.get("/api/products/bls", params={"text": "Gulasch"}).json()
    assert goulash[0]["name"] == "Gulasch (mit Rindfleisch)" and goulash[0]["source"] == "generic"
    assert set(goulash[0]) >= {"bls_code", "kcal", "protein", "carbs", "fat", "salt"}
    names = lambda text: [d["name"] for d in client.get("/api/products/bls", params={"text": text}).json()]
    assert not {"Broccoli gekocht", "Broccoli gedünstet", "Broccoli tiefgefroren"} & set(names("broccoli"))
    assert "Broccoli gekocht" in names("Broccoli gekocht")
    assert "Porree/Lauch, roh" not in names("porree")  # one of the general foods (Lauch/Porree)
    assert names("Erbsensuppen")[0].startswith("Erbsensuppe")  # a plural finds the singular
    assert not [n for n in names("Sardelle") if n.startswith("Sardelle")]  # erratum 6: no corrected values
    assert bls.food("S121000")["kcal"] == 316  # erratum 3: Blütenhonig 318 kcal without oligosaccharides twice
    pick = client.post("/api/products/bls", json={"code": goulash[0]["bls_code"]}).json()
    assert (pick["name"], pick["source"], pick["ean"], pick["kcal"]) == ("Gulasch (mit Rindfleisch)", "generic", None, goulash[0]["kcal"])
    assert pick["bls_code"] == goulash[0]["bls_code"]
    assert client.post("/api/products/bls", json={"code": goulash[0]["bls_code"]}).json()["id"] == pick["id"]
    assert "Gulasch (mit Rindfleisch)" not in names("Gulasch")  # it is a product now: found among the own ones
    assert client.get("/api/products", params={"q": "gulasch"}).json()[0]["id"] == pick["id"]
    assert client.post("/api/products/bls", json={"code": "Z999999"}).status_code == 404
    r = client.post("/api/products/bls", json={"code": "Gulasch"})
    assert r.status_code == 422 and "BLS-Code" in r.json()["detail"]

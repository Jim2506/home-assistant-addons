"""With the Essensplaner (decision 0042): its recipes, "Gegessen?", its products moved here, and the
check that only it may call api/link/... The Essensplaner is faked (FakePlanner)."""
import base64
import threading
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import catalog, db, link, main, state
from app.routes import diary as diary_routes
from conftest import ANNA, BEN
from open_food_facts import PICTURE_URL, pictures_done

TODAY = date.today().isoformat()
LASAGNE = {"id": 7, "title": "Lasagne", "servings": 4, "thumbnail": "thumbs/7.jpg", "collection": "Pasta",
           "nutrition": {"kcal": 650, "protein": 32, "carbs": 55, "fat": 30, "basis": "ingredients"}}
SALAD = {"id": 8, "title": "Linsensalat", "servings": 2, "thumbnail": None, "collection": "Salate",
         "nutrition": {"kcal": 420, "protein": 21, "carbs": 48, "fat": 12, "basis": "estimate"}}
JPEG = b"\xff\xd8\xff\xe0fake"


class Reply:
    def __init__(self, status, data=None, content=b"", kind="application/json"):
        self.status_code, self.ok, self._data, self.content = status, status < 400, data, content
        self.headers = {"content-type": kind}

    def json(self):
        return self._data


class FakePlanner:
    """The Essensplaner's side of the link; calls from the test client count as its calls."""
    def __init__(self, recipes=(LASAGNE, SALAD)):
        self.recipes = {r["id"]: r for r in recipes}
        self.plan = []  # [{id, day, recipe_id, title}] for api/link/plan
        self.calls = []

    def available(self):
        return True

    def calls_from(self, ip):
        return ip == "testclient"

    admits = link.Partner.admits  # the real rule, with calls_from above
    picture = link.Partner.picture

    def call(self, method, path, request=None, **kw):
        self.calls.append((method, path))
        if path == "/api/link/recipes":
            return Reply(200, list(self.recipes.values()))
        if path.startswith("/api/link/recipes/"):
            r = self.recipes.get(int(path.rsplit("/", 1)[1]))
            return Reply(200, r) if r else Reply(404, {"detail": "Rezept nicht gefunden"})
        if path == "/api/link/plan":
            return Reply(200, self.plan)
        if path == "/thumbs/7.jpg":
            return Reply(200, content=JPEG, kind="image/jpeg")
        if path == "/thumbs/9.jpg":  # a page where a picture should be
            return Reply(200, content=b"<script>alert(1)</script>", kind="text/html")
        return Reply(404, {"detail": "Nicht gefunden"})


@pytest.fixture
def planner(monkeypatch):
    fake = FakePlanner()
    monkeypatch.setattr(state, "planner", fake)
    return fake


def new_id():
    return str(uuid.uuid4())


def test_link_calls_are_refused_from_anyone_but_the_essensplaner(client):
    """Without the Essensplaner (or from the browser) api/link/... answers 403, also for the products."""
    for method, path in (("GET", "/api/link/products"), ("POST", "/api/link/eaten"), ("GET", "/api/link/eaten?plans=1"),
                         ("POST", "/api/link/products/import"), ("DELETE", f"/api/link/entries/{new_id()}")):
        r = client.request(method, path, json={})
        assert r.status_code == 403 and r.json()["detail"] == "Nur der Essensplaner darf das.", path


def test_without_the_essensplaner_there_are_no_planner_recipes(client):
    assert client.get("/api/planner/recipes").json() == []
    assert client.get("/api/profile").json()["planner"] is False


def test_planner_recipes_with_values_per_portion(client, planner):
    assert client.get("/api/profile").json()["planner"] is True
    found = client.get("/api/planner/recipes").json()
    assert [r["name"] for r in found] == ["Lasagne", "Linsensalat"]
    lasagne = found[0]
    assert lasagne["planner"] is True and lasagne["image"] == "planner/thumbs/7.jpg" and not lasagne["estimated"]
    assert lasagne["per_portion"]["kcal"] == 650 and lasagne["per_portion"]["sugar"] is None
    assert lasagne["basis"]["per_portion"] and lasagne["basis"]["portions"] == [{"name": "Portion", "grams": 100}]
    assert found[1]["estimated"] and found[1]["image"] is None
    assert [r["name"] for r in client.get("/api/planner/recipes?q=linsen").json()] == ["Linsensalat"]
    assert client.get("/api/planner/recipes/7").json()["name"] == "Lasagne"
    assert client.get("/api/planner/recipes/99").status_code == 404


def test_odd_answers_of_the_essensplaner_are_german_errors(client, planner, monkeypatch):
    """Review NT-10: an HTML page instead of JSON is a 502 with a German message, not a 500."""
    class Html(Reply):
        def json(self):
            raise ValueError("Expecting value")
    monkeypatch.setattr(planner, "call", lambda *a, **k: Html(200, kind="text/html"))
    r = client.get("/api/planner/recipes")
    assert (r.status_code, r.json()["detail"]) == (502, "Der Essensplaner hat unerwartet geantwortet.")
    monkeypatch.setattr(planner, "call", lambda *a, **k: Html(500, kind="text/html"))
    r = client.get("/api/planner/recipes/7")
    assert (r.status_code, r.json()["detail"]) == (500, "Der Essensplaner hat die Anfrage abgelehnt.")


def test_the_planners_pictures_come_through_the_tracker(client, planner):
    r = client.get("/planner/thumbs/7.jpg")
    assert r.status_code == 200 and r.content == JPEG and r.headers["content-type"] == "image/jpeg"
    assert client.get("/planner/thumbs/8.jpg").status_code == 404
    assert client.get("/planner/thumbs/..%2Fmeal_planner.db").status_code == 404
    assert client.get("/planner/thumbs/9.jpg").status_code == 404  # only a JPEG is passed on (decision 0082)
    assert client.get("/planner/thumbs/index.html").status_code == 422


def test_an_essensplaner_recipe_is_entered_by_portions(client, planner):
    eid = new_id()
    e = client.put(f"/api/entries/{eid}", json={"day": TODAY, "time": "19:00", "planner_recipe_id": 7, "amount": 1.5,
                                                "unit": "portion", "portion": "Portion"}).json()
    assert e["name"] == "Lasagne" and e["planner_recipe_id"] == 7 and e["image"] == "planner/thumbs/7.jpg"
    assert e["kcal"] == 975 and e["protein"] == 48 and e["grams"] is None and e["slot"] == "evening"
    # Changing the amount scales the copy: no call to the Essensplaner, even if it is gone meanwhile.
    planner.recipes.clear()
    e = client.put(f"/api/entries/{eid}", json={"day": TODAY, "time": "19:30", "planner_recipe_id": 7, "amount": 1,
                                                "unit": "portion", "portion": "Portion"}).json()
    assert e["kcal"] == 650 and e["time"] == "19:30"
    assert client.get(f"/api/diary?day={TODAY}").json()["totals"]["kcal"] == 650


@pytest.fixture
def asked_without_lock(planner, monkeypatch):
    """Every call to the Essensplaner fails the test if the request holds the write lock meanwhile."""
    asked = planner.call

    def slow(method, path, request=None, **kw):
        assert db._open.get() is None  # no transaction of this request is open
        with db.connect() as other:  # another writer gets the lock at once
            other.execute("PRAGMA busy_timeout=0")
            other.execute("UPDATE products SET name=name")
        return asked(method, path, request, **kw)
    monkeypatch.setattr(planner, "call", slow)
    return planner


def test_the_essensplaner_is_asked_without_holding_the_write_lock(client, asked_without_lock):
    """Review 2026-12-22 BE-3: while the Essensplaner answers (it may ask the tracker back), others can write."""
    e = client.put(f"/api/entries/{new_id()}", json={"day": TODAY, "time": "19:00", "planner_recipe_id": 7, "amount": 1,
                                                    "unit": "portion", "portion": "Portion"}).json()
    assert e["name"] == "Lasagne" and e["kcal"] == 650


@pytest.fixture
def lasagne_turned_into_oats(client, make_product, asked_without_lock, monkeypatch):
    """An entry of the Essensplaner's Lasagne that another device turns into a product after the next change of it
    has read it (so no call seemed needed): → (its url, the body of that change, its state before)."""
    url, oats = f"/api/entries/{new_id()}", make_product()
    body = {"day": TODAY, "time": "19:00", "planner_recipe_id": 7, "amount": 1, "unit": "portion", "portion": "Portion"}
    before = client.put(url, json=body).json()
    asked_without_lock.calls.clear()
    real = diary_routes.own_entry

    def read_then_change(*a):
        monkeypatch.setattr(diary_routes, "own_entry", real)
        found = real(*a)
        other = threading.Thread(target=client.put, args=(url,), kwargs={"json": {
            "day": TODAY, "time": "19:00", "product_id": oats["id"], "amount": 50}})
        other.start()
        other.join(10)
        return found
    monkeypatch.setattr(diary_routes, "own_entry", read_then_change)
    return url, {**body, "amount": 2}, before


def test_an_entry_changed_meanwhile_asks_the_essensplaner_without_the_write_lock(client, asked_without_lock, lasagne_turned_into_oats):
    """BUG-147: the recipe turned out to be needed only inside the transaction, and was asked for right there."""
    url, body, _ = lasagne_turned_into_oats
    r = client.put(url, json=body)
    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["kcal"], r.json()["product_id"]) == ("Lasagne", 1300, None)
    assert asked_without_lock.calls == [("GET", "/api/link/recipes/7")]  # once


def test_an_entry_changed_meanwhile_is_refused_without_asking_the_essensplaner(client, asked_without_lock, lasagne_turned_into_oats):
    """BUG-147: made from an older state, it is refused anyway (decision 0045)."""
    url, body, before = lasagne_turned_into_oats
    r = client.put(url, json={**body, "base": before["updated"]})
    assert (r.status_code, r.json()["detail"]) == (409, "Der Eintrag wurde inzwischen auf einem anderen Gerät geändert.")
    assert asked_without_lock.calls == []
    assert client.get(f"/api/diary?day={TODAY}").json()["entries"][0]["name"] == "Haferflocken"


def test_an_entry_changed_meanwhile_whose_recipe_is_gone_takes_the_phones_values(client, asked_without_lock, lasagne_turned_into_oats):
    """BUG-147: the late answer counts like the early one: 404 with the phone's values saves them (BUG-043)."""
    url, body, before = lasagne_turned_into_oats
    asked_without_lock.recipes.clear()
    e = client.put(url, json={**body, "fallback": {"name": "Lasagne", "brand": None, "basis": before["basis"]}}).json()
    assert (e["name"], e["kcal"], e["planner_recipe_id"], e["product_id"]) == ("Lasagne", 1300, None, None)


@pytest.mark.parametrize("unit, portion", [("g", None), ("ml", None), ("piece", None)])
def test_an_essensplaner_recipe_only_by_portions(client, planner, unit, portion):
    """Review NT-6: its "100 g" are a portion, so 150 g would silently be 1.5 portions."""
    r = client.put(f"/api/entries/{new_id()}", json={"day": TODAY, "time": "19:00", "planner_recipe_id": 7, "amount": 150,
                                                     "unit": unit, "portion": portion})
    assert r.status_code == 400 and r.json()["detail"] == "Für „Lasagne“ ist kein Gewicht bekannt. Bitte in Portionen eintragen."


def test_an_essensplaner_recipe_deleted_meanwhile_is_saved_with_the_phones_values(client, planner, monkeypatch):
    """BUG-043: entered offline, deleted in the Essensplaner before the sync: the values the phone showed, without
    the link. Without them it is refused as before; with the Essensplaner down the change still waits (502)."""
    lasagne = client.get("/api/planner/recipes/7").json()
    fallback = {"name": lasagne["name"], "brand": None, "basis": lasagne["basis"]}
    body = {"day": TODAY, "time": "19:00", "planner_recipe_id": 7, "amount": 1.5, "unit": "portion", "portion": "Portion"}
    planner.recipes.clear()
    r = client.put(f"/api/entries/{new_id()}", json=body)
    assert (r.status_code, r.json()["detail"]) == (404, "Rezept nicht gefunden")
    e = client.put(f"/api/entries/{new_id()}", json={**body, "fallback": fallback}).json()
    assert (e["planner_recipe_id"], e["name"], e["kcal"], e["protein"], e["grams"]) == (None, "Lasagne", 975, 48, None)
    assert e["basis"]["per_portion"] is True
    def down(*a, **k):
        raise link.Unavailable()
    monkeypatch.setattr(planner, "call", down)
    r = client.put(f"/api/entries/{new_id()}", json={**body, "fallback": fallback})
    assert (r.status_code, r.json()["detail"]) == (502, "Der Essensplaner ist gerade nicht erreichbar.")


# Broken recipes of the Essensplaner (review ARCH-4, TEST-3): left out of the list, refused alone, repaired when usable.
BROKEN = [None, "x", 5, [], {"title": "ohne id"}, {"id": "9", "title": "id als Text"}, {"id": 10, "title": None},
          {"id": True, "title": "bool"}, {"id": 11, "title": "  "}]
MESSY = {"id": 12, "title": "x" * 1000, "servings": "4", "thumbnail": ["thumbs/12.jpg"], "collection": {"a": 1},
         "nutrition": {"kcal": "650", "protein": "viel", "carbs": -5, "fat": 1e9, "basis": ["estimate"]}, "extra": True}


def test_broken_essensplaner_recipes(client, planner, monkeypatch):
    monkeypatch.setattr(planner, "call", lambda method, path, **k: Reply(200, [*BROKEN, MESSY]))
    [r] = client.get("/api/planner/recipes").json()
    assert (r["id"], r["name"], r["servings"], r["image"], r["collection"], r["estimated"]) == (12, "x" * 200, None, None, None, False)
    assert (r["per_portion"]["kcal"], r["per_portion"]["protein"], r["per_portion"]["carbs"], r["per_portion"]["fat"]) == (650, None, None, None)
    for broken in (*BROKEN, {"id": 12, "title": "Ohne Werte", "nutrition": "x"}):
        monkeypatch.setattr(planner, "call", lambda method, path, broken=broken, **k: Reply(200, broken))
        r = client.get("/api/planner/recipes/12")
        if isinstance(broken, dict) and broken.get("id") == 12:
            assert r.status_code == 200 and r.json()["per_portion"]["kcal"] is None
        else:
            assert (r.status_code, r.json()["detail"]) == (502, "Der Essensplaner hat ein unbrauchbares Rezept geschickt.")
    # Without kcal it can't be entered (as before), with a German message.
    r = client.put(f"/api/entries/{new_id()}", json={"day": TODAY, "time": "19:00", "planner_recipe_id": 12, "amount": 1,
                                                     "unit": "portion", "portion": "Portion"})
    assert r.status_code == 400 and "keine kcal" in r.json()["detail"]


@pytest.mark.parametrize("answer", [{"recipes": []}, "x", None])
def test_a_recipe_list_that_is_no_list(client, planner, monkeypatch, answer):
    monkeypatch.setattr(planner, "call", lambda method, path, **k: Reply(200, answer))
    assert client.get("/api/planner/recipes").json() == []


def test_an_essensplaner_recipe_without_the_essensplaner(client):
    r = client.put(f"/api/entries/{new_id()}", json={"day": TODAY, "time": "19:00", "planner_recipe_id": 7, "amount": 1,
                                                     "unit": "portion", "portion": "Portion"})
    assert r.status_code == 502 and r.json()["detail"] == "Der Essensplaner ist gerade nicht erreichbar."


def eaten(plan_id=11, day=TODAY, meal="Abend", headers=ANNA, **extra):
    body = {"plan_id": plan_id, "recipe_id": 7, "day": day, "meal": meal, "name": "Lasagne", "thumbnail": "thumbs/7.jpg",
            "kcal": 650, "protein": 32, "carbs": 55, "fat": 30, **extra}
    return TestClient(main.app, headers=headers).post("/api/link/eaten", json=body)


def test_gegessen_records_a_portion_for_the_person(planner):
    r = eaten()
    assert r.status_code == 200, r.text
    e = r.json()
    assert (e["name"], e["amount"], e["unit"], e["portion"], e["kcal"], e["slot"], e["plan_id"], e["planner_recipe_id"]) == \
        ("Lasagne", 1, "portion", "Portion", 650, "evening", 11, 7)
    assert e["image"] == "planner/thumbs/7.jpg" and e["grams"] is None
    assert eaten().json()["id"] == e["id"]  # tapped twice: still one entry
    anna, ben = TestClient(main.app, headers=ANNA), TestClient(main.app, headers=BEN)
    assert anna.get("/api/link/eaten?plans=11,12").json() == {"11": e["id"]}
    assert ben.get("/api/link/eaten?plans=11,12").json() == {}  # Ben's diary is his own
    assert [x["name"] for x in anna.get(f"/api/diary?day={TODAY}").json()["entries"]] == ["Lasagne"]
    assert ben.get(f"/api/diary?day={TODAY}").json()["entries"] == []
    # Undo from the Essensplaner: the entry is deleted, and the meal can be recorded again.
    assert anna.delete(f"/api/link/entries/{e['id']}").status_code == 200
    assert anna.get("/api/link/eaten?plans=11").json() == {}
    assert eaten().json()["id"] != e["id"]


def test_gegessen_on_another_day_uses_the_meal_or_the_evening(planner):
    e = eaten(day="2026-12-01", meal="Frühstück").json()
    assert (e["day"], e["slot"], e["time"]) == ("2026-12-01", "morning", "08:00")
    e = eaten(plan_id=12, day="2026-12-01", meal=None).json()
    assert (e["slot"], e["time"]) == ("evening", "19:00")


@pytest.mark.parametrize("noon, evening, meal, slot, time", [
    ("13:00", "17:00", "Mittag", "noon", "13:30"),  # 12:30 would be Frühstück
    ("07:30", "15:00", "Frühstück", "morning", "00:30"),
    ("11:00", "20:00", "Abend", "evening", "20:30"),
    ("11:00", "20:00", None, "evening", "20:30"),
    ("13:00", "13:20", "Mittag", "noon", "13:00"),  # shorter than half an hour: its start
    ("11:00", "23:45", "Abend", "evening", "23:45"),  # not past midnight
])
def test_gegessen_on_another_day_gets_a_time_inside_the_meal(planner, noon, evening, meal, slot, time):
    """BUG-077: the fixed time of a meal only while it lies in it by the person's „Mittag ab“ / „Abend ab“."""
    anna = TestClient(main.app, headers=ANNA)
    assert anna.put("/api/profile", json={"noon_from": noon, "evening_from": evening}).status_code == 200
    e = eaten(day="2026-12-01", meal=meal).json()
    assert (e["slot"], e["time"]) == (slot, time)


def test_gegessen_without_recipe_is_a_portion_of_the_given_kcal(planner):
    e = eaten(plan_id=13, recipe_id=None, name="Pizza beim Italiener", thumbnail=None, protein=None, carbs=None, fat=None,
              kcal=900, portions=2).json()
    assert (e["name"], e["kcal"], e["protein"], e["amount"], e["image"]) == ("Pizza beim Italiener", 1800, None, 2, None)
    assert eaten(plan_id=14, kcal=None).status_code == 422  # kcal are needed


def test_a_recorded_meal_copied_in_the_diary_is_not_recorded_twice(client, planner):
    e = eaten().json()
    r = client.post("/api/entries/bulk", json={"action": "copy", "ids": [e["id"]], "day": "2026-12-02", "new_ids": [new_id()]})
    assert r.json()["entries"][0]["plan_id"] is None
    changed = client.put(f"/api/entries/{e['id']}", json={"day": TODAY, "time": "20:00", "planner_recipe_id": 7, "amount": 2,
                                                          "unit": "portion", "portion": "Portion"}).json()
    assert changed["plan_id"] == 11 and changed["kcal"] == 1300  # changed in the diary: still the planned meal


def test_products_moved_from_the_essensplaner(client, planner, make_product):
    essensplaner = TestClient(main.app)  # its calls come from its own address
    oats = make_product("Haferflocken", ean="4006381333931")
    photo = base64.b64encode(JPEG).decode()
    body = {"products": [
        {"ref": 1, "name": "Kernige Haferflocken", "ean": "4006381333931", "kcal": 372},  # same EAN: the one here
        {"ref": 2, "name": "Frischkäse light", "brand": "Exquisa", "kcal": 160, "fat": 9, "portions": [{"name": "Löffel", "grams": 20}],
         "photo": photo},
        {"ref": 3, "name": "frischkäse LIGHT", "brand": "exquisa", "kcal": 160},  # same name and brand
        {"ref": 4, "name": "Butter", "kcal": 740, "photo": base64.b64encode(b"not a jpeg").decode()},
    ]}
    ids = essensplaner.post("/api/link/products/import", json=body).json()["ids"]
    assert ids["1"] == oats["id"] and ids["2"] == ids["3"] and len(set(ids.values())) == 3
    cheese = client.get(f"/api/products/{ids['2']}").json()
    assert cheese["portions"] == [{"name": "Löffel", "grams": 20}] and cheese["image"].startswith(f"thumbs/p{ids['2']}.jpg")
    assert client.get(f"/api/products/{ids['4']}").json()["image"] is None  # broken picture: without
    assert essensplaner.post("/api/link/products/import", json=body).json()["ids"] == ids  # sent again: nothing new
    assert len(client.get("/api/products").json()) == 3


@pytest.mark.parametrize("ean", ["4006381333931", None])
def test_a_product_saved_while_the_same_one_moves_here_is_used(client, planner, monkeypatch, ean):
    """BUG-085: someone saves the same product while the moved one's picture is prepared: that one is used,
    not a refused move (same EAN) or a second product (same name and brand)."""
    jpeg_of, saved = catalog.jpeg_of, []

    def saved_meanwhile(b):
        if not saved:
            with db.tx() as c:
                saved.append(db.run(c, "INSERT INTO products(name, ean, created) VALUES('Quark', ?, ?)", ean, TODAY))
        return jpeg_of(b)
    monkeypatch.setattr(catalog, "jpeg_of", saved_meanwhile)
    r = TestClient(main.app).post("/api/link/products/import", json={"products": [
        {"ref": 1, "name": "Quark", "ean": ean, "kcal": 67, "photo": base64.b64encode(JPEG).decode()}]})
    assert r.status_code == 200, r.text
    assert r.json()["ids"] == {"1": saved[0]}
    assert [p["id"] for p in client.get("/api/products").json()] == saved


def test_the_essensplaner_uses_the_products_here(client, planner, make_product):
    essensplaner = TestClient(main.app)
    oats = make_product()
    assert [p["name"] for p in essensplaner.get("/api/link/products").json()] == ["Haferflocken"]
    made = essensplaner.post("/api/link/products", json={"name": "Quark", "kcal": 67}).json()
    assert essensplaner.put(f"/api/link/products/{made['id']}", json={"name": "Magerquark", "kcal": 67}).json()["name"] == "Magerquark"
    assert essensplaner.get(f"/api/link/products/{oats['id']}").json()["name"] == "Haferflocken"
    client.post("/api/recipes", json={"name": "Müsli", "items": [{"product_id": oats["id"], "amount": 50}]})
    r = essensplaner.put(f"/api/link/products/{oats['id']}", json={"name": "Haferflocken", "kcal": None})
    assert r.status_code == 400 and r.json()["detail"].startswith("„Haferflocken“ steckt in Rezepten")  # BUG-036
    assert essensplaner.delete(f"/api/link/products/{made['id']}").status_code == 200
    assert essensplaner.get("/api/link/products/lookup?ean=123").status_code == 400


def test_the_essensplaner_does_not_wait_for_a_slow_picture_either(client, planner, slow_picture):
    """Feature 0007, AC-3 and AC-4: with the products here, the Essensplaner's „Speichern“ gets the same quick answer,
    and it reads the picture once it is there."""
    essensplaner = TestClient(main.app)
    made = slow_picture.answer_without_picture(lambda: essensplaner.post("/api/link/products", json={
        "name": "Quark", "kcal": 67, "source": "openfoodfacts", "image_url": PICTURE_URL}))
    assert (made.status_code, made.json()["image"]) == (200, None), made.text
    slow_picture.let_pictures_come()
    assert pictures_done()
    pid = made.json()["id"]
    assert essensplaner.get(f"/api/link/products/{pid}").json()["image"].startswith(f"thumbs/p{pid}.jpg?v=")


def test_real_partner_without_home_assistant_refuses_link_calls(client, monkeypatch):
    monkeypatch.setattr(state, "planner", link.Partner("nutrition_tracker", "meal_planner", 8099, "MEAL_PLANNER_URL"))
    assert client.get("/api/link/products").status_code == 403
    monkeypatch.setenv("MEAL_PLANNER_URL", "http://localhost:8099")  # local development: open
    assert client.get("/api/link/products").status_code == 200


def test_an_essensplaner_recipe_is_in_kuerzlich_eingetragen(client, planner):
    """Decision 0075: from the last entry's copy, so without asking the Essensplaner."""
    eaten(day="2026-12-01", portions=2)
    planner.calls.clear()
    [r] = client.get("/api/recent?slot=evening").json()["entered"]
    assert (r["planner"], r["id"], r["name"], r["image"], r["per_portion"]["kcal"], r["last_amount"], r["last_unit"]) == \
        (True, 7, "Lasagne", "planner/thumbs/7.jpg", 650, 2, "portion")
    assert planner.calls == []


def test_an_essensplaner_recipe_of_another_meal_is_in_the_others(client, planner):
    """Feature 0004 AC-1: eaten at Abend, it shows at Frühstück under the other meals, from the entry's copy."""
    eaten(day="2026-12-01", portions=2)
    planner.calls.clear()
    got = client.get("/api/recent?slot=morning").json()
    assert got["entered"] == []
    [r] = got["others"]
    assert (r["planner"], r["id"], r["name"], r["image"], r["per_portion"]["kcal"], r["last_amount"], r["last_unit"]) == \
        (True, 7, "Lasagne", "planner/thumbs/7.jpg", 650, 2, "portion")
    assert planner.calls == []


def test_a_restored_diary_finds_its_plan_entries_again(client, planner, monkeypatch):
    """Decision 0075: by the plan entry's id, day and recipe on the same installation; after a move by day and
    name; and not when the Essensplaner can't be asked."""
    planner.plan = [{"id": 11, "day": "2026-12-01", "recipe_id": 7, "title": "Lasagne"}]
    first = eaten(day="2026-12-01").json()
    second = eaten(plan_id=12, day="2026-12-02").json()
    backup = client.get("/api/backup").json()
    assert {e["plan_id"] for e in backup["entries"]} == {11, 12}
    for e in (first, second):
        client.delete(f"/api/entries/{e['id']}")
    for e in backup["entries"]:
        e["id"] = new_id()
    # 11 is still planned; plan entry 12 is now 21 with recipe 70 (the Essensplaner was restored elsewhere)
    planner.plan.append({"id": 21, "day": "2026-12-02", "recipe_id": 70, "title": "lasagne"})
    assert client.post("/api/backup", json=backup).json()["linked"] == 2
    assert TestClient(main.app, headers=ANNA).get("/api/link/eaten?plans=11,21").json().keys() == {"11", "21"}
    assert {e["planner_recipe_id"] for e in client.get("/api/diary?day=2026-12-02").json()["entries"]} == {70}

    def gone(*args, **kwargs):  # the Essensplaner can't be asked: the entries come without
        raise link.Unavailable("meal_planner")
    monkeypatch.setattr(planner, "call", gone)
    for e in backup["entries"]:
        e["id"] = new_id()
    assert client.post("/api/backup", json=backup).json()["linked"] == 0

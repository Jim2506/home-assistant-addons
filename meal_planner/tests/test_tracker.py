"""With the Ernährungstagebuch (decision 0042): products moved there and used from there, its link
calls for recipes, and "Gegessen?". The Ernährungstagebuch is faked (FakeTracker)."""
import base64
import json
import re
import threading
import time
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db, link, main, off, state, tracker_bridge

JPEG = b"\xff\xd8\xff\xe0fake"
ANNA = {"X-Remote-User-Id": "u-anna", "X-Remote-User-Display-Name": "Anna"}


class Reply:
    def __init__(self, status, data=None, content=b"", kind="application/json"):
        self.status_code, self.ok, self._data, self.content = status, status < 400, data, content
        self.headers = {"content-type": kind}

    def json(self):
        return self._data

    def raise_for_status(self):
        if not self.ok:
            raise link.requests.HTTPError(str(self.status_code))


class FakeTracker:
    """The Ernährungstagebuch's link endpoints, in memory; calls from the test client count as its calls."""
    def __init__(self, products=()):
        self.products = {p["id"]: p for p in products}
        self.imported, self.eaten, self.calls, self.users = [], {}, [], []
        self.up = True
        self.gone = False  # with up = False: not installed, else only stopped

    def available(self):
        return self.up

    def absent(self):
        return self.gone

    @property
    def not_installed(self):  # the last answer, without asking the Supervisor again
        return self.gone and not self.up

    def calls_from(self, ip):
        return ip == "testclient"

    admits = link.Partner.admits  # the real rule, with calls_from above
    picture = link.Partner.picture

    def call(self, method, path, request=None, json=None, params=None, **kw):
        if not self.up:
            raise link.Unavailable("nutrition_tracker")
        self.calls.append((method, path))
        if request is not None:
            self.users.append(request.headers.get("x-remote-user-id"))
        if path == "/api/link/products/import":
            self.imported += json["products"]
            ids = {}
            for p in json["products"]:
                same = [x for x in self.products.values() if (x.get("ean") == p["ean"] if p.get("ean") else
                        not x.get("ean") and (x["name"], x.get("brand") or None) == (p["name"], p.get("brand") or None))]
                if same:  # as the real one: the product with this EAN, or without one this name and brand, is used
                    ids[str(p["ref"])] = same[0]["id"]
                    continue
                new = 100 + len(self.products)
                self.products[new] = {**{k: v for k, v in p.items() if k not in ("ref", "photo")}, "id": new,
                                      "created": date.today().isoformat(),
                                      "image": f"thumbs/p{new}.jpg?v=1" if p["photo"] else None}
                ids[str(p["ref"])] = new
            return Reply(200, {"ids": ids})
        if path == "/api/link/products" and method == "GET":
            return Reply(200, sorted(self.products.values(), key=lambda p: p["name"]))
        if path == "/api/link/products" and method == "POST":
            new = 100 + len(self.products)
            self.products[new] = {**json, "id": new, "image": None}
            return Reply(200, self.products[new])
        if path == "/api/link/products/lookup":
            found = [p for p in self.products.values() if p.get("ean") == params["ean"]]
            return Reply(200, {"product": found[0]}) if found else Reply(404, {"detail": "Produkt nicht gefunden"})
        if path.startswith("/api/link/products/"):
            pid = int(path.rsplit("/", 1)[1])
            if pid not in self.products:
                return Reply(404, {"detail": "Produkt nicht gefunden"})
            if method == "PUT":
                if any(json.get("ean") and x.get("ean") == json["ean"] for i, x in self.products.items() if i != pid):
                    return Reply(409, {"detail": "Dieses Produkt ist schon gespeichert."})
                self.products[pid] = {**json, "id": pid, "image": self.products[pid].get("image"),
                                      "created": self.products[pid].get("created")}
            if method == "DELETE":
                del self.products[pid]
                return Reply(200, {"ok": True})
            return Reply(200, self.products[pid])
        if path == "/api/link/eaten" and method == "POST":
            entry = {"id": f"entry-{len(self.eaten) + 1:04d}", **json}
            self.eaten[entry["id"]] = entry
            return Reply(200, entry)
        if path == "/api/link/eaten":
            asked = params["plans"].split(",")
            return Reply(200, {str(e["plan_id"]): i for i, e in self.eaten.items() if str(e["plan_id"]) in asked})
        if path.startswith("/api/link/entries/"):
            self.eaten.pop(path.rsplit("/", 1)[1], None)
            return Reply(200, {"ok": True})
        if path == "/thumbs/p100.jpg":
            return Reply(200, content=JPEG, kind="image/jpeg")
        if path == "/thumbs/p101.jpg":  # a page where a picture should be
            return Reply(200, content=b"<script>alert(1)</script>", kind="text/html")
        return Reply(404, {"detail": "Nicht gefunden"})


@pytest.fixture
def tracker(monkeypatch):
    fake = FakeTracker()
    monkeypatch.setattr(state, "tracker", fake)
    return fake


def own_product(client, name="Frischkäse light", **values):
    r = client.post("/api/products", json={"name": name, "kcal": 160, "protein": 7, "carbs": 4, "fat": 12, **values})
    assert r.status_code == 200, r.text
    return r.json()


def test_without_the_ernaehrungstagebuch_everything_stays_here(client, make_recipe):
    assert client.get("/api/tracker").json() == {"linked": False, "products_wait": False}
    p = own_product(client)
    assert [x["id"] for x in client.get("/api/products").json()] == [p["id"]]
    assert client.get("/api/tracker/eaten?start=2026-12-14").json() == {"linked": False, "eaten": {}}
    rid = make_recipe("Lasagne")
    r = client.post("/api/tracker/eaten", json={"recipe_id": rid, "kcal": 600})
    assert r.status_code == 424 and r.json()["detail"] == "Das Ernährungstagebuch ist gerade nicht erreichbar."


def test_link_calls_only_from_the_ernaehrungstagebuch(client):
    for path in ("/api/link/recipes", "/api/link/recipes/1", "/api/link/plan?start=2026-12-01"):
        r = client.get(path)
        assert r.status_code == 403 and r.json()["detail"] == "Nur das Ernährungstagebuch darf das."


def test_own_products_move_once_with_their_links(client, make_recipe, monkeypatch):
    cheese = own_product(client, ean="4006381333931")
    with open(f"{config.THUMBS}/p{cheese['id']}.jpg", "wb") as f:
        f.write(JPEG)
    db.q("UPDATE products SET image=? WHERE id=?", f"thumbs/p{cheese['id']}.jpg?v=1", cheese["id"])
    butter = own_product(client, "Butter", kcal=740, portions=[{"name": "Stück", "grams": 10}])
    client.put("/api/ingredients/product", json={"name": "Frischkäse", "product_id": cheese["id"]})
    fake = FakeTracker()
    monkeypatch.setattr(state, "tracker", fake)
    listed = client.get("/api/products").json()  # the first look finds the Ernährungstagebuch: the move
    assert [(p["name"], p["ingredients"]) for p in listed] == [("Butter", []), ("Frischkäse light", ["Frischkäse"])]
    sent = {p["ref"]: p for p in fake.imported}
    assert base64.b64decode(sent[cheese["id"]]["photo"]) == JPEG and sent[butter["id"]]["photo"] is None
    assert sent[butter["id"]]["portions"] == [{"name": "Stück", "grams": 10}] and sent[cheese["id"]]["ean"] == "4006381333931"
    assert listed[1]["image"] == "tracker/thumbs/p100.jpg?v=1"  # its picture comes through this add-on
    r = client.get("/tracker/thumbs/p100.jpg")
    assert r.content == JPEG and r.headers["content-type"] == "image/jpeg"
    assert client.get("/tracker/thumbs/p101.jpg").status_code == 404  # only a JPEG is passed on (decision 0082)
    assert client.get("/tracker/thumbs/index.html").status_code == 422
    assert tracker_bridge.setting("products_moved") == date.today().isoformat()
    client.get("/api/products")
    assert len(fake.imported) == 2  # only once
    # The own products and links stay as they were, for a time without the Ernährungstagebuch.
    fake.up = False
    assert [p["name"] for p in client.get("/api/products").json()] == ["Butter", "Frischkäse light"]
    assert client.get(f"/api/products/{cheese['id']}").json()["ingredients"] == ["Frischkäse"]


def test_a_failed_move_is_tried_again_later(client, monkeypatch):
    own_product(client)
    fake = FakeTracker()
    monkeypatch.setattr(state, "tracker", fake)
    monkeypatch.setattr(fake, "call", lambda *a, **k: Reply(422, {"detail": "Ungültige Eingabe"}))
    assert [p["name"] for p in client.get("/api/products").json()] == ["Frischkäse light"]  # still the own ones
    assert tracker_bridge.setting("products_moved") is None and state.move_failed["at"]
    monkeypatch.setattr(state, "move_failed", {"at": time.monotonic() - tracker_bridge.MOVE_RETRY - 1})
    monkeypatch.setattr(fake, "call", FakeTracker.call.__get__(fake))
    assert client.get("/api/products").json()[0]["id"] == 100


def test_reading_recipes_doesnt_move_the_products(client, make_recipe, monkeypatch):
    """Review MP-5: the move uploads pictures; recipes, the facts poll and the sensors must not wait for it.
    It runs at startup, and from the product pages."""
    own_product(client)
    rid = make_recipe("Lasagne", ings=[("Frischkäse", 100, "g", "Milch, Käse & Eier")])
    fake = FakeTracker()
    monkeypatch.setattr(state, "tracker", fake)
    client.get(f"/api/recipes/{rid}")
    client.get("/api/facts")
    assert fake.imported == [] and tracker_bridge.setting("products_moved") is None
    tracker_bridge.move_at_startup(delay=0)
    assert len(fake.imported) == 1 and tracker_bridge.setting("products_moved")


def test_the_tracker_products_are_asked_by_one_caller_at_a_time(monkeypatch):
    """Others get the last list while one waits for the Ernährungstagebuch (review MP-5)."""
    fake = FakeTracker([{"id": 100, "name": "Quark", "image": None}])
    monkeypatch.setattr(state, "tracker", fake)
    products = tracker_bridge.TrackerProducts()
    assert list(products.get()) == [100]
    entered, release = threading.Event(), threading.Event()
    answer = fake.call

    def slow(*a, **k):
        entered.set()
        release.wait(5)
        return answer(*a, **k)
    monkeypatch.setattr(fake, "call", slow)
    fake.products[101] = {"id": 101, "name": "Skyr", "image": None}
    products.changed()
    asking = threading.Thread(target=products.get)
    asking.start()
    assert entered.wait(5)
    started = time.monotonic()
    assert list(products.get()) == [100]  # the last list, at once
    assert time.monotonic() - started < 1
    products.changed()  # a change while it asks: that answer may be old, so the next get asks again
    release.set()
    asking.join(5)
    monkeypatch.setattr(fake, "call", answer)
    fake.products[102] = {"id": 102, "name": "Feta", "image": None}
    assert sorted(products.get()) == [100, 101, 102]


def test_products_are_kept_in_the_ernaehrungstagebuch(client, tracker):
    made = client.post("/api/products", json={"name": "Quark", "ean": "4006381333931", "kcal": 67}).json()
    assert made["id"] == 100 and ("POST", "/api/link/products") in tracker.calls
    assert client.put("/api/ingredients/product", json={"name": "Quark", "product_id": 100}).status_code == 200
    assert client.put("/api/ingredients/product", json={"name": "Quark", "product_id": 5}).status_code == 404
    assert client.get("/api/products/lookup?ean=4006381333931").json()["product"]["ingredients"] == ["Quark"]
    changed = client.put("/api/products/100", json={"name": "Magerquark", "kcal": 67}).json()
    assert changed["name"] == "Magerquark" and changed["ingredients"] == ["Quark"]
    assert client.delete("/api/products/100").status_code == 200
    assert 100 not in tracker.products and db.q("SELECT * FROM tracker_products") == []
    assert db.q("SELECT * FROM products") == []  # nothing stored here


def test_product_calls_wait_longer_than_the_trackers_open_food_facts_deadline(client, tracker):
    """BUG-078: the tracker's wait for Open Food Facts < this add-on's wait for the tracker < the app's wait. In between
    15 s each for a busy database (db.py), first the tracker's (BUG-107: it saved the product, and the Essensplaner said
    it was unreachable), then this add-on's; 2 s for the tracker's own work."""
    waits, call = [], tracker.call

    def noting(method, path, **k):
        waits.append((method, k.pop("timeout", 10)))
        return call(method, path, **k)
    tracker.call = noting
    body = {"name": "Quark", "ean": "4006381333931", "kcal": 67}
    pid = client.post("/api/products", json=body).json()["id"]
    client.put(f"/api/products/{pid}", json=body)
    client.get("/api/products/lookup?ean=4006381333931")
    js = (Path(off.__file__).parent / "static/js/product-form.js").read_text(encoding="utf-8")
    app_s = int(re.search(r"LOOKUP_MS = (\d+);", js)[1]) / 1000
    assert [m for m, _ in waits] == ["POST", "PUT", "GET"]
    assert all(off.OFF_DEADLINE_S + 15 + 2 <= s <= app_s - 15 for _, s in waits), (off.OFF_DEADLINE_S, waits, app_s)


def test_backup_and_restore_after_the_move(client, tracker):
    """Review MP-3 / TEST-4: once the products live in the Ernährungstagebuch, the backup has them (with this
    add-on's links and their pictures), and restoring puts them back there, not into the old table."""
    client.get("/api/products")  # the (empty) move
    made = client.post("/api/products", json={"name": "Quark", "ean": "4006381333931", "kcal": 67}).json()
    tracker.products[made["id"]]["image"] = "thumbs/p100.jpg?v=1"
    client.put("/api/ingredients/product", json={"name": "Magerquark", "product_id": made["id"]})
    backup = client.get("/api/backup").json()
    [p] = backup["products"]
    assert (p["name"], p["links"], base64.b64decode(p["photo"])) == ("Quark", ["Magerquark"], JPEG)
    del tracker.products[made["id"]]
    db.q("DELETE FROM tracker_products")
    assert client.post("/api/backup", json=backup).status_code == 200
    [back] = tracker.products.values()
    assert (back["ean"], base64.b64decode(tracker.imported[-1]["photo"])) == ("4006381333931", JPEG)
    assert db.q("SELECT name, product_id FROM tracker_products") == [{"name": "Magerquark", "product_id": back["id"]}]
    assert db.q("SELECT * FROM products") == []  # not into the old table
    client.post("/api/backup", json=backup)  # twice: the same product
    assert len(tracker.products) == 1


def test_a_backup_while_the_tracker_is_stopped_is_refused(client, tracker):
    """BUG-152: after the move the own table has the products of that day; while the Ernährungstagebuch is stopped a
    backup is refused instead of holding them. The app asks api/backup/check first, to show the message."""
    db.q("INSERT INTO products(id,name,kcal) VALUES(1,?,?)", "Quark von früher", 60)
    client.get("/api/products")  # the move
    tracker.up = False
    for path in ("/api/backup", "/api/backup/check"):
        r = client.get(path)
        assert r.status_code == 424 and "starte es" in r.json()["detail"], path
        assert "content-disposition" not in r.headers
    tracker.up = True
    assert client.get("/api/backup/check").status_code == 200
    assert [p["name"] for p in client.get("/api/backup").json()["products"]] == ["Quark von früher"]  # from there


def test_a_backup_without_the_tracker_installed_has_the_own_products(client, tracker):
    """BUG-152: the Ernährungstagebuch was removed for good: the own products are the ones in use again."""
    client.get("/api/products")  # the (empty) move
    tracker.up, tracker.gone = False, True
    own_product(client, "Quark")
    assert client.get("/api/backup/check").status_code == 200
    assert [p["name"] for p in client.get("/api/backup").json()["products"]] == ["Quark"]


def test_a_backup_before_the_move_has_the_own_products(client, tracker):
    """BUG-152: never moved: the own table is current, whether the Ernährungstagebuch runs or not."""
    tracker.up = False
    own_product(client, "Quark")
    assert client.get("/api/backup/check").status_code == 200
    assert [p["name"] for p in client.get("/api/backup").json()["products"]] == ["Quark"]


def test_a_backup_right_after_the_tracker_started_works(client, tracker, monkeypatch):
    """BUG-152: the kept answer still says "stopped"; the question behind absent() finds it running."""
    client.get("/api/products")  # the (empty) move
    tracker.products[100] = {"id": 100, "name": "Quark", "image": None}
    tracker.up = False

    def absent():
        tracker.up = True  # what asking the Supervisor again finds
        return False
    monkeypatch.setattr(tracker, "absent", absent)
    assert [p["name"] for p in client.get("/api/backup").json()["products"]] == ["Quark"]


def test_a_backup_the_tracker_stops_answering_is_refused(client, tracker, monkeypatch):
    """BUG-152: stopped less than a minute ago (still taken for running), or during the pictures: no file either."""
    client.get("/api/products")  # the (empty) move
    made = client.post("/api/products", json={"name": "Quark", "kcal": 67}).json()
    tracker.products[made["id"]]["image"] = "thumbs/p100.jpg?v=1"
    call = tracker.call

    def failing(at):
        def answer(method, path, **k):
            if path.startswith(at):
                raise link.Unavailable("nutrition_tracker")
            return call(method, path, **k)
        return answer
    monkeypatch.setattr(tracker, "call", failing("/thumbs/"))
    assert client.get("/api/backup").status_code == 424
    monkeypatch.setattr(tracker, "call", failing("/api/link/products"))
    for path in ("/api/backup", "/api/backup/check"):
        r = client.get(path)
        assert r.status_code == 424 and r.json()["detail"] == "Das Ernährungstagebuch ist gerade nicht erreichbar.", path


def test_a_restore_the_tracker_refuses_changes_nothing(client, tracker, monkeypatch):
    client.get("/api/products")
    backup = {"format": "essensplaner", "recipes": [{"title": "Suppe", "servings": 2, "ingredients": [], "steps": []}],
              "products": [{"name": "Quark", "links": ["Quark"]}]}
    tracker.up = False
    monkeypatch.setattr(tracker_bridge, "in_tracker", lambda move=True: True)
    r = client.post("/api/backup", json=backup)
    assert r.status_code == 424 and db.q("SELECT * FROM recipes") == []


def test_a_restore_with_products_while_the_tracker_is_stopped_is_refused(client, tracker):
    """BUG-030: after the move the products belong in the Ernährungstagebuch; while it is stopped a restore
    with products is refused before anything is written, not put into the old table no one reads."""
    client.get("/api/products")  # the (empty) move
    backup = {"format": "essensplaner", "recipes": [{"title": "Suppe", "servings": 2, "ingredients": [], "steps": []}],
              "products": [{"name": "Quark", "links": ["Quark"]}]}
    tracker.up = False
    r = client.post("/api/backup", json=backup)
    assert r.status_code == 424 and "starte es" in r.json()["detail"]
    assert db.q("SELECT * FROM recipes") == [] and db.q("SELECT * FROM products") == []
    assert db.q("SELECT * FROM ingredient_products") == []
    # Without products the restore doesn't need it.
    del backup["products"]
    assert client.post("/api/backup", json=backup).status_code == 200


def test_a_restore_before_the_move_keeps_the_products_here(client, tracker):
    """BUG-030: never moved (the Ernährungstagebuch not started yet): the products stay here and move later."""
    tracker.up = False
    backup = {"format": "essensplaner", "recipes": [], "products": [{"name": "Quark", "links": ["Quark"]}]}
    assert client.post("/api/backup", json=backup).status_code == 200
    assert [p["name"] for p in db.q("SELECT name FROM products")] == ["Quark"]


def test_a_restore_without_the_tracker_installed_has_the_products_here(client, tracker):
    """BUG-219: the Ernährungstagebuch was removed for good: the own products are in use, so a file with products goes
    there, also one saved in that state."""
    client.get("/api/products")  # the (empty) move
    tracker.up, tracker.gone = False, True
    pid = own_product(client, "Quark")["id"]
    client.put("/api/ingredients/product", json={"name": "Magerquark", "product_id": pid})
    backup = client.get("/api/backup").json()
    client.delete(f"/api/products/{pid}")
    r = client.post("/api/backup", json=backup)
    assert r.status_code == 200, r.text
    assert [(p["name"], p["ingredients"]) for p in client.get("/api/products").json()] == [("Quark", ["Magerquark"])]


# --- Changing products while the Ernährungstagebuch is stopped or gone (BUG-220, decision 0105) ---

EAN = "4006381333931"
STOPPED = ("Das Ernährungstagebuch läuft nicht oder ist nicht erreichbar. Die Produkte liegen dort: starte es und versuche es "
           "dann noch einmal.")


def own_rows():
    return [db.q(f"SELECT * FROM {t} ORDER BY 1") for t in ("products", "ingredient_products", "tracker_products", "loose_ingredients")]


@pytest.mark.parametrize("method, path, body", [
    ("POST", "/api/products", {"name": "Skyr", "kcal": 63}),
    ("PUT", "/api/products/1", {"name": "Magerquark", "kcal": 67}),
    ("DELETE", "/api/products/1", None),
    ("PUT", "/api/ingredients/product", {"name": "Sahne", "product_id": 1}),
    ("PUT", "/api/ingredients/product", {"name": "Quark", "product_id": None}),
])
def test_product_changes_while_the_tracker_is_stopped_are_refused(client, tracker, method, path, body):
    """BUG-220: they went into the own tables, which no one reads once the Ernährungstagebuch runs again."""
    db.q("INSERT INTO products(id,name,kcal) VALUES(1,'Quark',60)")
    db.q("INSERT INTO ingredient_products(key,name,product_id) VALUES('quark','Quark',1)")
    client.get("/api/products")  # the move
    client.put("/api/ingredients/loose", json={"name": "Sahne", "loose": True})
    before = own_rows()
    tracker.up = False
    r = client.request(method, path, json=body)
    assert (r.status_code, r.json().get("detail")) == (424, STOPPED)
    assert own_rows() == before
    # Looking at them still works, and once it runs again the same change does too.
    assert [(p["name"], p["ingredients"]) for p in client.get("/api/products").json()] == [("Quark", ["Quark"])]
    assert client.get("/api/products/1").json()["name"] == "Quark"
    assert tracker_bridge.setting("products_moved")


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/api/products/1", None),
    ("PUT", "/api/products/1", {"name": "Quark mager", "kcal": 67}),
    ("DELETE", "/api/products/1", None),
    ("PUT", "/api/ingredients/product", {"name": "Sahne", "product_id": 1}),
    ("PUT", "/api/ingredients/product", {"name": "Quark", "product_id": None}),
])
def test_an_id_counts_only_where_it_came_from(client, monkeypatch, method, path, body):
    """The own products and the Ernährungstagebuch's have the same small ids (its general foods). The page was opened
    with the one and is used with the other: 409 and nothing changed, in both directions, also with a new, empty
    Ernährungstagebuch. An app still cached on a phone sends no store: as before."""
    def send(store):
        if body and "product_id" in body:
            return client.request(method, path, json={**body, "store": store} if store else body)
        return client.request(method, path + (f"?store={store}" if store else ""), json=body)

    def refused(store, source):
        before = own_rows(), {i: dict(p) for i, p in state.tracker.products.items()}
        r = send(store)
        assert r.status_code == 409 and source in r.json()["detail"] and "noch einmal" in r.json()["detail"], r.text
        assert (own_rows(), state.tracker.products) == before

    db.q("INSERT INTO products(id,name,kcal) VALUES(1,'Quark',60)")
    db.q("INSERT INTO ingredient_products(key,name,product_id) VALUES('quark','Quark',1)")
    [own] = client.get("/api/products").json()
    assert client.get("/api/products/1").json()["store"] == own["store"]
    apple = {"id": 1, "name": "Apfel", "kcal": 58, "source": "generic", "image": None, "created": date.today().isoformat()}
    fake = reinstalled(monkeypatch, [dict(apple)])
    listed = client.get("/api/products").json()  # the move
    [there] = {p["store"] for p in listed}
    refused(own["store"], "aus dem Ernährungstagebuch")
    fake.up = False
    assert send(own["store"]).status_code == (200 if method == "GET" else 424)
    fake.gone = True
    refused(there, "aus dem Essensplaner")
    fake = reinstalled(monkeypatch, [dict(apple)])
    [new] = {p["store"] for p in client.get("/api/products").json()}
    refused(there, "aus dem Ernährungstagebuch")
    assert send(None).status_code == 200  # an older app
    fake.products[1] = dict(apple)
    assert send(new).status_code == 200


def test_every_answer_says_where_its_product_is_from(client, monkeypatch):
    def stores():
        made = client.post("/api/products", json={"name": "Skyr", "ean": EAN}).json()
        answers = [made, client.get(f"/api/products/{made['id']}").json(), client.get(f"/api/products/lookup?ean={EAN}").json()["product"],
                   client.put(f"/api/products/{made['id']}?store={made['store']}", json={"name": "Skyr", "ean": EAN}).json(),
                   *client.get("/api/products").json()]
        assert client.delete(f"/api/products/{made['id']}?store={made['store']}").status_code == 200
        return {a["store"] for a in answers}
    [own] = stores()
    reinstalled(monkeypatch)
    [there] = stores()
    assert own != there


def test_no_model_or_open_food_facts_for_a_product_that_could_not_be_saved(client, tracker, monkeypatch):
    """BUG-220: refused before the paid reading of photos and the search, not only at „Speichern“. A barcode that is
    known still shows its product."""
    from app import importer, products
    tracker.up = False
    db.q("INSERT INTO products(id,name,ean) VALUES(1,'Quark',?)", EAN)
    db.q("INSERT INTO settings(key,value) VALUES('products_moved','2026-12-01')")
    asked = []
    monkeypatch.setattr(importer, "read_product", lambda images: asked.append("photos"))
    monkeypatch.setattr(importer, "read_barcode", lambda image: asked.append("barcode"))
    monkeypatch.setattr(products, "lookup_off", lambda ean: asked.append("off"))
    photo = base64.b64encode(JPEG).decode()
    for r in (client.post("/api/products/read", json={"images": [photo]}), client.post("/api/products/barcode", json={"image": photo}),
              client.get("/api/products/lookup?ean=4006040000006")):
        assert (r.status_code, r.json()["detail"]) == (424, STOPPED)
    assert asked == []
    assert client.get(f"/api/products/lookup?ean={EAN}").json()["product"]["name"] == "Quark"


def test_changing_recipes_works_while_the_tracker_is_stopped(client, tracker, make_recipe):
    """BUG-220: only product actions are refused. Merging ingredient names takes the links along in both tables, and
    "Kein Produkt nötig" is kept here."""
    tracker.products[100] = {"id": 100, "name": "Magerquark", "image": None}
    client.get("/api/products")  # the (empty) move
    client.put("/api/ingredients/product", json={"name": "Speisequark", "product_id": 100})
    make_recipe("Quarkspeise", ings=[("Speisequark", 500, "g", "Kühlregal")])
    tracker.up = False
    r = client.post("/api/ingredients/merge", json={"names": ["Speisequark"], "target": "Quark"})
    assert r.status_code == 200, r.text
    assert client.put("/api/ingredients/loose", json={"name": "Salz", "loose": True}).status_code == 200
    tracker.up = True
    assert ("Quark", 100) in [(x["name"], x["product_id"]) for x in db.q("SELECT * FROM tracker_products")]


def test_the_app_knows_that_the_products_wait_for_the_tracker(client, tracker):
    """BUG-220: for the notice on the products page; from the last answer, the Supervisor isn't asked again."""
    tracker.absent = lambda: pytest.fail("asked the Supervisor")
    tracker.up = False
    assert client.get("/api/tracker").json() == {"linked": False, "products_wait": False}  # never moved
    tracker.up = True
    client.get("/api/products")  # the (empty) move
    assert client.get("/api/tracker").json() == {"linked": True, "products_wait": False}
    tracker.up = False
    assert client.get("/api/tracker").json() == {"linked": False, "products_wait": True}
    tracker.gone = True
    assert client.get("/api/tracker").json() == {"linked": False, "products_wait": False}


def reinstalled(monkeypatch, products=()):
    fake = FakeTracker(products)
    monkeypatch.setattr(state, "tracker", fake)
    return fake


def test_own_products_move_again_after_the_tracker_was_uninstalled(client, tracker, monkeypatch):
    """BUG-219/220: made or restored while it wasn't installed, they move to the new Ernährungstagebuch, which starts
    empty: links to the old one's ids would point to its unrelated new products."""
    client.get("/api/products")  # the (empty) move
    old = client.post("/api/products", json={"name": "Quark", "kcal": 67}).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Quark", "product_id": old})
    tracker.up, tracker.gone = False, True
    skyr = own_product(client, "Skyr")
    assert client.put("/api/ingredients/product", json={"name": "Joghurt", "product_id": skyr["id"]}).status_code == 200
    today = date.today().isoformat()
    fake = reinstalled(monkeypatch, [{"id": old, "name": "Banane", "source": "generic", "image": None, "created": today}])
    listed = client.get("/api/products").json()
    assert [(p["name"], p["ingredients"]) for p in listed] == [("Banane", []), ("Skyr", ["Joghurt"])]
    assert tracker_bridge.setting("products_moved") == today and tracker_bridge.setting("tracker_gone") is None
    client.get("/api/products")
    assert len(fake.imported) == 1  # only once
    assert [p["name"] for p in db.q("SELECT name FROM products")] == ["Skyr"]  # they stay here too, as the first time


# It came back with its old data (a backup of Home Assistant): its products are older than the day it was gone.

QUARK, BUTTER, FETA, SAHNE = ({"id": n, "name": name, "ean": ean, "brand": None, "kcal": kcal, "source": "manual", "portions": [],
                               "image": None, "created": "2026-01-02"}
                              for n, name, ean, kcal in ((1, "Quark", EAN, 67), (2, "Butter", None, 740), (3, "Feta", None, 260),
                                                         (4, "Sahne", None, 300)))


@pytest.fixture
def was_gone(client, monkeypatch):
    """Own products Quark, Butter, Feta and Sahne (ids 11 to 14, each linked to its name) moved to an Ernährungstagebuch
    that got them as 1 to 4. There, Feta was then deleted, Butter renamed, and Sahne unlinked and marked as needing
    none. Then it was uninstalled. Returns back(): it is there again, with that data → the products."""
    for p in (QUARK, BUTTER, FETA, SAHNE):
        db.q("INSERT INTO products(id,name,ean,kcal,source,created) VALUES(?,?,?,?,'manual','2026-01-01')",
             p["id"] + 10, p["name"], p["ean"], p["kcal"])
        db.q("INSERT INTO ingredient_products(key,name,product_id) VALUES(?,?,?)", p["name"].lower(), p["name"], p["id"] + 10)
    fake = reinstalled(monkeypatch, [dict(p) for p in (QUARK, BUTTER, FETA, SAHNE)])
    client.get("/api/products")  # the move
    client.delete("/api/products/3")
    client.put("/api/products/2", json={"name": "Butter mild", "kcal": 740})
    client.put("/api/ingredients/product", json={"name": "Sahne", "product_id": None})
    client.put("/api/ingredients/loose", json={"name": "Sahne", "loose": True})
    fake.up, fake.gone = False, True
    tracker_bridge.move_at_startup(delay=0)  # noticed

    def back():
        fake.up, fake.gone, fake.imported, fake.calls = True, False, [], []
        listed = client.get("/api/products").json()
        assert tracker_bridge.setting("products_moved") and tracker_bridge.setting("tracker_gone") is None
        return {p["name"]: p["ingredients"] for p in listed}
    back.fake = fake
    return back


OLD_DATA = {"Quark": ["Quark"], "Butter mild": ["Butter"], "Sahne": []}


def test_a_tracker_back_with_its_old_data_stays_as_it_was(client, was_gone):
    """Nothing was changed meanwhile: nothing moves, and what was deleted, renamed or unlinked there stays so."""
    before = {i: dict(p) for i, p in was_gone.fake.products.items()}
    links = db.q("SELECT * FROM tracker_products ORDER BY key")
    assert was_gone() == OLD_DATA
    assert was_gone.fake.products == before and was_gone.fake.imported == []
    assert db.q("SELECT * FROM tracker_products ORDER BY key") == links


def test_what_was_changed_meanwhile_goes_to_a_tracker_with_its_old_data(client, was_gone):
    """Only that: new products and links, changed values (its own newer ones stay), and removed links."""
    was_gone.fake.products[1]["protein"] = 13  # added there after the first move
    skyr = own_product(client, "Skyr")["id"]
    assert client.put("/api/products/11", json={"name": "Quark", "ean": EAN, "kcal": 70}).status_code == 200
    for name, pid in (("Joghurt", skyr), ("Butter", None), ("Hirtenkäse", 13)):
        assert client.put("/api/ingredients/product", json={"name": name, "product_id": pid}).status_code == 200
    assert was_gone() == {**OLD_DATA, "Butter mild": [], "Skyr": ["Joghurt"], "Feta": ["Hirtenkäse"]}  # Feta: chosen again
    quark = was_gone.fake.products[1]
    assert (quark["kcal"], quark["protein"], quark["name"]) == (70, 13, "Quark")
    assert sorted(p["name"] for p in was_gone.fake.imported) == ["Feta", "Skyr"]


def test_no_product_needed_said_meanwhile_counts_there_too(client, was_gone):
    """Milch was linked only there: here it had no product, and was marked as needing none."""
    db.q("INSERT INTO tracker_products(key,name,product_id) VALUES('milch','Milch',1)")
    client.put("/api/ingredients/loose", json={"name": "Milch", "loose": True})
    assert was_gone() == OLD_DATA


def test_a_product_column_added_by_an_update_meanwhile_is_no_change(client, was_gone):
    gone = json.loads(tracker_bridge.setting("tracker_gone"))
    for p in gone["products"].values():
        del p["salt"]
    db.q("UPDATE settings SET value=? WHERE key='tracker_gone'", json.dumps(gone))
    client.put("/api/products/11", json={"name": "Quark", "ean": EAN, "kcal": 70, "salt": 1})
    assert was_gone() == OLD_DATA
    assert was_gone.fake.products[1]["kcal"] == 70 and [m for m, _ in was_gone.fake.calls if m != "GET"] == ["PUT"]


def test_a_changed_product_gone_there_is_added(client, was_gone):
    """Changed here, but deleted there, or its new EAN belongs to another product there: nothing is overwritten."""
    client.put("/api/products/13", json={"name": "Feta", "kcal": 200})
    was_gone.fake.products[9] = {**QUARK, "id": 9, "name": "Schmand", "ean": "4006040000006"}
    client.put("/api/products/14", json={"name": "Sahne", "kcal": 300, "ean": "4006040000006"})
    assert was_gone() == {**OLD_DATA, "Feta": ["Feta"], "Schmand": []}  # Sahne: needs no product
    assert next(p for p in was_gone.fake.products.values() if p["name"] == "Feta")["kcal"] == 200
    assert was_gone.fake.products[9]["kcal"] == 67 and was_gone.fake.products[4]["ean"] is None


def test_a_new_own_photo_goes_to_a_tracker_with_its_old_data(client, was_gone):
    client.put("/api/products/11", json={"name": "Quark", "ean": EAN, "kcal": 67, "photo": base64.b64encode(JPEG).decode()})
    was_gone()
    assert base64.b64decode(was_gone.fake.products[1]["photo"]) == JPEG


def test_a_restore_meanwhile_goes_to_a_tracker_with_its_old_data(client, was_gone):
    backup = {"format": "essensplaner", "recipes": [], "products": [{"name": "Quark", "ean": EAN, "kcal": 1, "links": ["Quark", "Topfen"]},
                                                                    {"name": "Skyr", "links": ["Skyr"]}]}
    assert client.post("/api/backup", json=backup).status_code == 200
    assert was_gone() == {**OLD_DATA, "Quark": ["Quark", "Topfen"], "Skyr": ["Skyr"]}
    assert was_gone.fake.products[1]["kcal"] == 67


def test_a_deleted_own_id_given_again_is_a_new_product(client, was_gone):
    """The own ids are given again (BUG-221): the new product must not be taken for a change of the old one."""
    assert client.delete("/api/products/14").status_code == 200
    skyr = own_product(client, "Skyr")
    assert skyr["id"] == 14
    client.put("/api/ingredients/product", json={"name": "Sahne", "product_id": 14})
    assert was_gone() == {**OLD_DATA, "Skyr": ["Sahne"]}
    assert was_gone.fake.products[4]["name"] == "Sahne"


@pytest.mark.parametrize("rename", ["merge", "edit"])
def test_a_link_that_followed_a_renamed_ingredient_is_no_new_choice(client, was_gone, make_recipe, rename):
    """Renaming takes the links along in both tables: the one there counts, unless it was chosen meanwhile."""
    names = ("Butter", "Quark", "Sahne")
    rid = make_recipe("Kuchen", ings=[(n, 100, "g", "Kühlregal") for n in names])
    skyr = own_product(client, "Skyr")["id"]
    client.put("/api/ingredients/product", json={"name": "Quark", "product_id": skyr})
    if rename == "merge":
        for n in names:
            assert client.post("/api/ingredients/merge", json={"names": [n], "target": f"Bio {n}"}).status_code == 200
    else:
        r = client.get(f"/api/recipes/{rid}").json()
        body = {k: r[k] for k in ("title", "servings", "steps")}
        body["tidied"] = True
        body["ingredients"] = [{"name": f"Bio {i['name']}", "old_name": i["name"], "amount": 100, "unit": "g"} for i in r["ingredients"]]
        assert client.put(f"/api/recipes/{rid}", json=body).status_code == 200
    assert was_gone() == {"Quark": [], "Butter mild": ["Bio Butter", "Butter"], "Sahne": [], "Skyr": ["Bio Quark", "Quark"]}


def test_only_a_clear_not_installed_lets_the_products_move_again(client, tracker):
    """Stopped, or no clear answer from the Supervisor: the move stays done, whatever is asked for. Clearly gone at the
    start of the add-on: its products are the ones in use from then on."""
    client.get("/api/products")  # the (empty) move
    client.put("/api/ingredients/product", json={"name": "Quark", "product_id": client.post("/api/products", json={"name": "Quark"}).json()["id"]})
    links = db.q("SELECT * FROM tracker_products")
    tracker.up = False
    for path in ("/api/products", "/api/backup", "/api/backup/check", "/api/tracker", "/api/facts"):
        client.get(path)
    client.post("/api/products", json={"name": "Skyr"})
    tracker_bridge.move_at_startup(delay=0)
    assert tracker_bridge.setting("products_moved") and tracker_bridge.setting("tracker_gone") is None
    tracker.gone = True
    tracker_bridge.move_at_startup(delay=0)
    assert tracker_bridge.setting("products_moved") is None and tracker_bridge.setting("tracker_gone")
    assert db.q("SELECT * FROM tracker_products") == links  # nothing deleted yet


def test_a_failed_second_move_changes_nothing(client, tracker, monkeypatch):
    client.get("/api/products")
    client.put("/api/ingredients/product", json={"name": "Quark", "product_id": client.post("/api/products", json={"name": "Quark"}).json()["id"]})
    tracker.up, tracker.gone = False, True
    own_product(client, "Skyr")
    links = db.q("SELECT * FROM tracker_products")
    fake = reinstalled(monkeypatch)
    answering(fake, "/api/link/products", Reply(500))  # the list that tells old links from valid ones
    assert [p["name"] for p in client.get("/api/products").json()] == ["Skyr"]  # still the own ones
    assert db.q("SELECT * FROM tracker_products") == links and tracker_bridge.setting("tracker_gone")


def test_recipe_nutrition_uses_the_products_there(client, tracker, make_recipe):
    tracker.products[100] = {"id": 100, "name": "Frischkäse light", "brand": None, "kcal": 160, "protein": 7, "carbs": 4, "fat": 12,
                             "piece_grams": None, "package_grams": 200, "image": "thumbs/p100.jpg?v=1", "portions": []}
    client.get("/api/products")  # the (empty) move
    client.put("/api/ingredients/product", json={"name": "Frischkäse", "product_id": 100})
    rid = make_recipe("Brot mit Frischkäse", servings=2, ings=[("Frischkäse", 1, "Packung", "Kühlregal")])
    r = client.get(f"/api/recipes/{rid}").json()
    assert r["ingredients"][0]["product"] == {"id": 100, "name": "Frischkäse light", "brand": None, "image": "tracker/thumbs/p100.jpg?v=1"}
    assert r["nutrition"]["kcal"] == 160 and r["nutrition"]["basis"] == "ingredients"
    # The Ernährungstagebuch's recipes list: only recipes with kcal.
    make_recipe("Ohne Werte", ings=[("Unbekanntes", None, None, "Sonstiges")])
    tracker_side = TestClient(main.app)  # the Ernährungstagebuch calls from its own address
    found = tracker_side.get("/api/link/recipes").json()
    assert [(x["title"], x["nutrition"]["kcal"]) for x in found] == [("Brot mit Frischkäse", 160)]
    assert set(found[0]) == {"id", "title", "servings", "thumbnail", "collection", "nutrition"}
    assert tracker_side.get(f"/api/link/recipes/{rid}").json()["title"] == "Brot mit Frischkäse"


def test_the_plan_for_the_trackers_restore(client, tracker, make_recipe):
    """Decision 0075: plan entries with a recipe, so a restored "Gegessen?" finds its plan entry again."""
    rid = make_recipe("Lasagne")
    pid = client.post("/api/plan", json={"day": "2026-12-02", "recipe_id": rid}).json()["id"]
    client.post("/api/plan", json={"day": "2026-12-02", "title": "Pizza bestellen"})  # no recipe: not asked for
    client.post("/api/plan", json={"day": "2027-01-10", "recipe_id": rid})  # outside the range
    tracker_side = TestClient(main.app)
    assert tracker_side.get("/api/link/plan?start=2026-12-01&days=31").json() == [
        {"id": pid, "day": "2026-12-02", "recipe_id": rid, "title": "Lasagne"}]
    assert tracker_side.get("/api/link/plan?start=2026-12-01&days=400").status_code == 422


def test_the_shopping_list_shows_the_product_there(client, tracker, make_recipe):
    tracker.products[100] = {"id": 100, "name": "Magerquark", "brand": "Milsani", "kcal": 67, "image": None, "portions": []}
    client.get("/api/products")  # the (empty) move
    client.put("/api/ingredients/product", json={"name": "Quark", "product_id": 100})
    rid = make_recipe("Quarkspeise", ings=[("Quark", 500, "g", "Kühlregal")])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    [item] = client.get("/api/shopping").json()["items"]
    assert item["product"] == {"id": 100, "name": "Magerquark", "brand": "Milsani", "image": None}
    tracker.up = False  # stopped: the list still loads, without the products there
    r = client.get("/api/shopping")
    assert r.status_code == 200 and r.json()["items"][0]["product"] is None


# --- Broken answers of the Ernährungstagebuch (review ARCH-4, TEST-3) -----------------------------

MESSY = {"id": 103, "name": "x" * 1000, "brand": ["Arla"], "kcal": "160", "protein": "viel", "fat": -1, "package_grams": "200",
         "portions": [None, {"name": "Scheibe", "grams": "30"}, {"name": "", "grams": 5}, {"name": "Riese", "grams": 1e9}],
         "source": "irgendwas", "image": 5, "extra": {"nested": True}}
BROKEN = [None, "x", 5, [], {"name": "ohne id"}, {"id": "101", "name": "id als Text"}, {"id": 102, "name": None},
          {"id": True, "name": "bool"}, {"id": 104, "name": "   "}]


def answering(tracker, path, reply):
    """The fake Ernährungstagebuch, with reply for GET path."""
    real = tracker.call

    def call(method, p, *a, **k):
        return reply if (method, p) == ("GET", path) else real(method, p, *a, **k)
    tracker.call = call


def test_broken_products_are_left_out_and_messy_ones_repaired(client, tracker, make_recipe):
    client.get("/api/products")  # the (empty) move
    answering(tracker, "/api/link/products", Reply(200, [*BROKEN, MESSY]))
    [p] = client.get("/api/products").json()
    assert (p["id"], p["name"], p["brand"], p["kcal"], p["protein"], p["fat"], p["package_grams"]) == (103, "x" * 200, None, 160, None, None, 200)
    assert (p["portions"], p["source"], p["image"], p["ingredients"]) == ([{"name": "Scheibe", "grams": 30}], "manual", None, [])
    # Recipe nutrition uses it as repaired.
    tracker.products[103] = MESSY
    assert client.put("/api/ingredients/product", json={"name": "Frischkäse", "product_id": 103}).status_code == 200
    rid = make_recipe("Brot", servings=1, ings=[("Frischkäse", 1, "Packung", "Kühlregal")])
    state.tracker_products.changed()
    assert client.get(f"/api/recipes/{rid}").json()["nutrition"]["kcal"] == 320  # the package of 200 g, from "200"


@pytest.mark.parametrize("reply", [Reply(200, {"products": []}), Reply(200, "x"), Reply(200, None)])
def test_a_product_list_that_is_no_list_gives_no_products(client, tracker, reply):
    client.get("/api/products")
    answering(tracker, "/api/link/products", reply)
    assert client.get("/api/products").json() == []
    state.tracker_products.changed()
    assert state.tracker_products.get() == {}


def test_a_broken_single_product_is_refused_in_german(client, tracker):
    client.get("/api/products")
    for broken in (None, [], {"id": 104, "name": None}):
        answering(tracker, "/api/link/products/104", Reply(200, broken))
        r = client.get("/api/products/104")
        assert r.status_code == 502 and r.json()["detail"] == "Das Ernährungstagebuch hat ein unbrauchbares Produkt geschickt."


def test_an_unreadable_answer_is_refused_in_german(client, tracker):
    class NoJson(Reply):
        def json(self):
            raise ValueError("no JSON")
    client.get("/api/products")
    answering(tracker, "/api/link/products", NoJson(200))
    r = client.get("/api/products")
    assert r.status_code == 502 and r.json()["detail"] == "Das Ernährungstagebuch hat unlesbar geantwortet."
    answering(tracker, "/api/link/products/lookup", Reply(200, ["x"]))
    r = client.get("/api/products/lookup", params={"ean": "4006040000006"})
    assert r.status_code == 502 and r.json()["detail"] == "Das Ernährungstagebuch hat unlesbar geantwortet."


def plan(client, day, recipe_id=None, title=None, meal="Abend"):
    body = {"day": day, "meal": meal, **({"recipe_id": recipe_id, "servings": 2} if recipe_id else {"title": title})}
    r = client.post("/api/plan", json=body)
    assert r.status_code == 200, r.text
    return db.q("SELECT id FROM plan ORDER BY id DESC LIMIT 1")[0]["id"]


def test_gegessen_records_a_portion_for_the_tapping_person(client, tracker, make_recipe):
    rid = make_recipe("Lasagne", servings=4)
    db.q("UPDATE recipes SET facts=?, thumbnail='thumbs/1.jpg' WHERE id=?",
           '{"nutrition": {"kcal": 650, "protein": 32, "carbs": 55, "fat": 30}}', rid)
    pid = plan(client, "2026-12-15", rid)
    assert client.get("/api/tracker").json() == {"linked": True, "products_wait": False}
    e = client.post("/api/tracker/eaten", json={"plan_id": pid}, headers=ANNA).json()
    assert {k: e[k] for k in ("plan_id", "recipe_id", "day", "meal", "name", "thumbnail", "portions", "kcal", "protein")} == \
        {"plan_id": pid, "recipe_id": rid, "day": "2026-12-15", "meal": "Abend", "name": "Lasagne", "thumbnail": "thumbs/1.jpg",
         "portions": 1, "kcal": 650, "protein": 32}
    assert tracker.users[-1] == "u-anna"  # the HA user is passed on
    marks = client.get("/api/tracker/eaten?start=2026-12-14", headers=ANNA).json()
    assert marks == {"linked": True, "eaten": {str(pid): e["id"]}}
    assert client.delete(f"/api/tracker/entries/{e['id']}", headers=ANNA).status_code == 200
    assert client.get("/api/tracker/eaten?start=2026-12-14").json()["eaten"] == {}


def test_gegessen_without_known_kcal_asks_for_them(client, tracker, make_recipe):
    pid = plan(client, "2026-12-15", title="Pizza beim Italiener", meal=None)
    r = client.post("/api/tracker/eaten", json={"plan_id": pid})
    assert r.status_code == 409 and r.json()["detail"] == "Für „Pizza beim Italiener“ sind keine kcal bekannt."
    e = client.post("/api/tracker/eaten", json={"plan_id": pid, "kcal": 900}).json()
    assert (e["name"], e["kcal"], e["recipe_id"], e["meal"]) == ("Pizza beim Italiener", 900, None, None)
    assert client.post("/api/tracker/eaten", json={"plan_id": 999}).status_code == 404
    assert client.post("/api/tracker/eaten", json={}).status_code == 400


def test_gegessen_from_the_cooking_mode_is_today(client, tracker, make_recipe):
    rid = make_recipe("Linsensuppe")
    e = client.post("/api/tracker/eaten", json={"recipe_id": rid, "kcal": 420}).json()
    assert (e["plan_id"], e["day"], e["name"], e["kcal"]) == (None, date.today().isoformat(), "Linsensuppe", 420)


def test_ernaehrungstagebuch_down_shows_no_marks(client, tracker, make_recipe):
    plan(client, "2026-12-15", make_recipe("Lasagne"))
    tracker.call = lambda *a, **k: Reply(500, {"detail": "kaputt"})
    assert client.get("/api/tracker/eaten?start=2026-12-14").json() == {"linked": True, "eaten": {}}

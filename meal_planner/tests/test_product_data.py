"""Products as both add-ons store them (app/product_data.py) and the German validation errors
(app/validation.py; decision 0084). The same file in both add-ons (tests/test_shared.py)."""
import base64
import io
import re
import sqlite3
import threading
import time
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app import config, off, product_data
from app.db import q, tx
from app.product_data import ProductIn
from app.validation import german_detail
from open_food_facts import JPEG as LATE_JPEG
from open_food_facts import PICTURE_URL, Answer, pictures_done

JPEG = b"\xff\xd8\xff\xe0fake"


def picture(status=200, content=JPEG, location=None):
    r = product_data.requests.Response()
    r.status_code, r.raw = status, io.BytesIO(content)
    if location:
        r.headers["Location"] = location
    return r


def test_product_pictures_only_from_open_food_facts(monkeypatch):
    replies = {"https://images.openfoodfacts.org/a.jpg": picture(),
               "https://images.openfoodfacts.org/moved.jpg": picture(302, b"", "http://172.30.32.1/"),
               "https://images.openfoodfacts.org/big.jpg": picture(content=JPEG + b"x" * config.PHOTO_MAX_BYTES),
               "https://images.openfoodfacts.org/text": picture(content=b"<html>")}
    asked = []

    def get(url, **k):
        assert k["allow_redirects"] is False
        asked.append(url)
        return replies[url]
    monkeypatch.setattr(product_data.requests, "get", get)
    assert product_data.off_image("https://images.openfoodfacts.org/a.jpg") == JPEG
    for url in list(replies)[1:]:
        assert product_data.off_image(url) is None
    for url in ("https://evilopenfoodfacts.org/a.jpg", "http://images.openfoodfacts.org/a.jpg", "https://172.30.32.1/a.jpg", None):
        assert product_data.off_image(url) is None
    assert len(asked) == 4


def test_a_picture_that_trickles_in_is_ended_by_the_deadline(monkeypatch):
    """BUG-078: requests' timeout counts per read. The wait ends at the deadline, and so does the download."""
    monkeypatch.setattr(off, "OFF_DEADLINE_S", 0.3, raising=False)
    sent, closed = [], threading.Event()

    class Trickle:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            closed.set()

        def iter_content(self, size):
            for part in (JPEG, *[b"x"] * 30):
                sent.append(part)
                yield part
                time.sleep(0.1)
    monkeypatch.setattr(product_data.requests, "get", lambda url, **k: Trickle())
    started = time.monotonic()
    assert product_data.off_image("https://images.openfoodfacts.org/a.jpg") is None
    assert time.monotonic() - started < 1.5
    assert closed.wait(5) and len(sent) < 20


def test_no_picture_is_asked_for_once_the_deadline_is_past(monkeypatch):
    monkeypatch.setattr(product_data.requests, "get", lambda url, **k: pytest.fail("asked for the picture"))
    assert product_data.off_image("https://images.openfoodfacts.org/a.jpg", time.monotonic()) is None


def test_own_photo_must_be_a_small_jpeg(monkeypatch):
    assert product_data.photo_bytes(base64.b64encode(JPEG).decode()) == JPEG
    monkeypatch.setattr(config, "PHOTO_MAX_BYTES", 10)
    for photo, status in (("kein base64!", 415), (base64.b64encode(b"\x89PNG").decode(), 415),
                          (base64.b64encode(JPEG + b"x" * 10).decode(), 413)):
        with pytest.raises(HTTPException) as e:
            product_data.photo_bytes(photo)
        assert e.value.status_code == status


def test_product_model_checks_the_ean_and_empties():
    p = ProductIn(name=" Milch ", ean=" 4006381333931 ", brand="", portions=[{"name": "Glas", "grams": 200}])
    assert (p.name, p.ean, p.brand) == ("Milch", "4006381333931", None)
    with pytest.raises(ValidationError):
        ProductIn(name="Milch", ean="4006381333932")  # wrong check digit


def test_write_product_inserts_updates_and_refuses_a_taken_ean():
    milk = ProductIn(name="Milch", ean="4006381333931", kcal=64.44, portions=[{"name": "Glas", "grams": 200}])
    with tx() as c:
        pid = product_data.write_product(c, milk, JPEG)
    row = q("SELECT * FROM products WHERE id=?", pid)[0]
    assert (row["name"], row["kcal"], row["portions"], row["source"]) == ("Milch", 64.4, '[{"name": "Glas", "grams": 200.0}]', "manual")
    assert row["image"].startswith(f"thumbs/p{pid}.jpg?v=") and Path(config.THUMBS, f"p{pid}.jpg").read_bytes() == JPEG
    with tx() as c:
        assert product_data.same_product(c, ProductIn(name="Andere", ean="4006381333931")) == pid
        assert product_data.same_product(c, ProductIn(name="Milch")) is None  # without EAN: name and brand
        other = product_data.write_product(c, ProductIn(name="Hafermilch", brand="Oat"), None)
        assert product_data.same_product(c, ProductIn(name="hafermilch", brand="OAT")) == other
    with pytest.raises(HTTPException) as e, tx() as c:
        product_data.write_product(c, ProductIn(name="Kopie", ean="4006381333931"), None, other)
    assert e.value.status_code == 409 and "Milch" in e.value.detail
    with tx() as c:
        product_data.write_product(c, milk.model_copy(update={"name": "Vollmilch"}), None, pid)  # its own EAN is fine
    row = q("SELECT name, image FROM products WHERE id=?", pid)[0]
    assert row["name"] == "Vollmilch" and row["image"].startswith(f"thumbs/p{pid}.jpg")  # no new picture: the old one stays


def test_validation_errors_name_the_fields_in_german():
    labels = {"items": "Zutaten", "amount": "Menge"}
    errors = [{"loc": ("body", "items", 1, "amount")}, {"loc": ("body", "items", 1, "amount")}, {"loc": ("query", "x")},
              {"loc": ("body",)}]
    assert german_detail(errors, labels) == "Ungültige Eingabe: Zutaten 2. Menge, x, Anfrage"


def test_a_picture_is_written_whole_and_removed_with_its_transaction(tmp_path):
    """Review BE-5: temp file and os.replace, so a reader never sees half a picture; a new picture written in a
    transaction that rolls back is removed, one that was there before stays."""
    new, old = tmp_path / "p1.jpg", tmp_path / "p2.jpg"
    old.write_bytes(b"old")
    with pytest.raises(RuntimeError), tx():
        product_data.write_picture(str(new), JPEG)
        product_data.write_picture(str(old), JPEG)
        assert new.read_bytes() == JPEG
        raise RuntimeError
    assert not new.exists() and old.read_bytes() == JPEG
    with tx():
        product_data.write_picture(str(new), JPEG)
    assert new.read_bytes() == JPEG
    assert sorted(f.name for f in tmp_path.iterdir() if f.suffix == ".tmp") == []


# --- A picture that is slow comes after the answer (feature 0007) ----------------------------------------------

QUARK = {"name": "Quark", "kcal": 67, "source": "openfoodfacts", "image_url": PICTURE_URL}


def save_quark(client, off_service, **values):
    """„Speichern“ of a draft from Open Food Facts while its picture is held."""
    r = off_service.answer_without_picture(lambda: client.post("/api/products", json={**QUARK, **values}))
    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["image"]) == (values.get("name", "Quark"), None)
    return r.json()["id"]


def picture_files():
    """The pictures and leftovers of writing them; each test has a folder of its own."""
    return sorted(f.name for f in Path(config.THUMBS).iterdir() if f.suffix in (".jpg", ".tmp"))


def test_saving_does_not_wait_for_a_slow_picture(client, open_food_facts):
    """AC-3: at most 1.5 s for the picture (PICTURE_WAIT, as the user decided), so an answer within 3 s."""
    open_food_facts.hold_pictures()
    r = open_food_facts.answer_without_picture(lambda: client.post("/api/products", json=QUARK), within=3)
    assert (r.status_code, r.json()["name"], r.json()["kcal"], r.json()["image"]) == (200, "Quark", 67, None)
    assert open_food_facts.asked["picture"] == [PICTURE_URL]
    assert product_data.PICTURE_WAIT == 1.5


@pytest.mark.parametrize("seconds", [0, 0.3])
def test_a_quick_picture_is_in_the_answer(client, open_food_facts, seconds):
    """AC-3: as before the feature."""
    open_food_facts.picture_takes = seconds
    p = client.post("/api/products", json=QUARK).json()
    assert re.fullmatch(rf"thumbs/p{p['id']}\.jpg\?v=\d+", p["image"])
    assert Path(config.THUMBS, f"p{p['id']}.jpg").read_bytes() == LATE_JPEG


def test_a_late_picture_is_added_to_the_product(client, slow_picture):
    """AC-4; and wait_for_pictures() really tells whether one is still on its way (the tests rely on it)."""
    pid = save_quark(client, slow_picture)
    assert product_data.wait_for_pictures(0) is False
    assert client.get(f"/api/products/{pid}").json()["image"] is None and picture_files() == []
    slow_picture.let_pictures_come()
    assert product_data.wait_for_pictures(10) is True
    p = client.get(f"/api/products/{pid}").json()
    assert re.fullmatch(rf"thumbs/p{pid}\.jpg\?v=\d+", p["image"]) and (p["name"], p["kcal"]) == ("Quark", 67)
    assert Path(config.THUMBS, f"p{pid}.jpg").read_bytes() == LATE_JPEG and picture_files() == [f"p{pid}.jpg"]
    assert len(slow_picture.asked["picture"]) == 1


def test_a_product_changed_meanwhile_still_gets_its_late_picture(client, slow_picture):
    """AC-4, AC-5: the late picture changes nothing but the picture."""
    pid = save_quark(client, slow_picture)
    assert client.put(f"/api/products/{pid}", json={"name": "Magerquark", "kcal": 66}).status_code == 200
    slow_picture.let_pictures_come()
    assert pictures_done()
    p = client.get(f"/api/products/{pid}").json()
    assert (p["name"], p["kcal"]) == ("Magerquark", 66) and p["image"].startswith(f"thumbs/p{pid}.jpg?v=")


def test_an_own_photo_saved_meanwhile_stays(client, slow_picture):
    """AC-5."""
    pid = save_quark(client, slow_picture)
    photo = base64.b64encode(JPEG).decode()
    own = client.put(f"/api/products/{pid}", json={"name": "Quark", "kcal": 67, "photo": photo}).json()["image"]
    slow_picture.let_pictures_come()
    assert pictures_done()
    assert own and client.get(f"/api/products/{pid}").json()["image"] == own
    assert Path(config.THUMBS, f"p{pid}.jpg").read_bytes() == JPEG and picture_files() == [f"p{pid}.jpg"]


@pytest.mark.parametrize("next_one", [False, True], ids=["deleted", "another-saved-after-it"])
def test_a_product_deleted_meanwhile_stays_deleted(client, slow_picture, next_one):
    """AC-5: no row and no file. The product saved after it doesn't get the picture either: in the Essensplaner it
    has the deleted one's id, because SQLite gives that to the next row there (products has no AUTOINCREMENT)."""
    pid, left = save_quark(client, slow_picture), []
    assert client.delete(f"/api/products/{pid}").status_code == 200
    if next_one:
        left = [{"id": client.post("/api/products", json={"name": "Skyr", "kcal": 63}).json()["id"], "name": "Skyr", "image": None}]
    slow_picture.let_pictures_come()
    assert pictures_done()
    assert q("SELECT id, name, image FROM products") == left and picture_files() == []


@pytest.mark.parametrize("late", [False, True], ids=["at-once", "late"])
@pytest.mark.parametrize("picture", [Answer(404), Answer(content=b"<html>"), off.requests.ConnectionError("down")],
                         ids=["404", "not-a-jpeg", "unreachable"])
def test_a_picture_that_fails_leaves_a_usable_product(client, slow_picture, picture, late):
    """AC-5."""
    slow_picture.picture = picture
    if not late:
        slow_picture.let_pictures_come()
    pid = save_quark(client, slow_picture)
    slow_picture.let_pictures_come()
    assert pictures_done()
    assert client.get(f"/api/products/{pid}").json()["image"] is None and picture_files() == []
    assert client.put(f"/api/products/{pid}", json={"name": "Magerquark", "kcal": 66}).json()["name"] == "Magerquark"


def test_a_picture_that_misses_its_deadline_is_left_out(client, slow_picture, monkeypatch):
    """AC-5: off.OFF_DEADLINE_S ends the wait in the background too; what arrives afterwards is dropped."""
    monkeypatch.setattr(off, "OFF_DEADLINE_S", 0.5)
    pid = save_quark(client, slow_picture)
    assert pictures_done()  # though the picture is still held
    slow_picture.let_pictures_come()
    time.sleep(0.2)
    assert client.get(f"/api/products/{pid}").json()["image"] is None and picture_files() == []


def test_a_late_picture_that_can_not_be_stored_is_logged(client, slow_picture, monkeypatch, caplog):
    """AC-5: the database is busy (a restore); the product stays without picture, and no file is left behind."""
    pid, store = save_quark(client, slow_picture), product_data.store_product_image

    def busy(c, *a):
        store(c, *a)
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(product_data, "store_product_image", busy)
    slow_picture.let_pictures_come()
    assert pictures_done()
    assert client.get(f"/api/products/{pid}").json()["image"] is None and picture_files() == []
    assert "database is locked" in caplog.text


def test_a_refused_product_loads_no_picture(client, open_food_facts):
    """AC-7: only the request that saves the product downloads its picture."""
    assert client.post("/api/products", json={**QUARK, "ean": "4006381333931"}).status_code == 200
    r = client.post("/api/products", json={**QUARK, "ean": "4006381333931"})
    assert (r.status_code, r.json()["detail"]) == (409, "Dieses Produkt ist schon gespeichert: „Quark“.")
    assert pictures_done() and len(open_food_facts.asked["picture"]) == 1

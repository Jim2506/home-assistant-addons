"""Products as both add-ons store them (app/product_data.py) and the German validation errors
(app/validation.py; decision 0084). The same file in both add-ons (tests/test_shared.py)."""
import base64
import io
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

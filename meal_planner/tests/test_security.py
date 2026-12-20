"""Boundaries (decision 0044): only ingress inside HA, links from outside only to public addresses,
and the model's answer cleaned before it is stored."""
import io

import pytest
from fastapi.testclient import TestClient

from app import importer, main, nutrition
from conftest import REAL_ESTIMATE_INGREDIENTS

JPEG = b"\xff\xd8\xff\xe0fake"


# --- Only through ingress -------------------------------------------------------------------------


def test_inside_home_assistant_only_ingress_is_answered(client, monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "t0ken")
    stranger = TestClient(main.app, client=("172.30.33.66", 50000))  # another add-on on the internal network
    for path in ("/api/recipes", "/", "/js/app.js"):
        r = stranger.get(path)
        assert r.status_code == 403 and r.json()["detail"] == "Nur über Home Assistant erreichbar."
    assert stranger.delete("/api/shopping").status_code == 403
    assert client.get("/api/recipes").status_code == 200  # the browser through ingress


def test_the_watchdog_reaches_the_health_check(monkeypatch):
    """The Supervisor's watchdog (config.yaml) calls from the internal network, not through ingress (0046)."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "t0ken")
    supervisor = TestClient(main.app, client=("172.30.32.1", 50000))
    assert supervisor.get("/api/health").json() == {"ok": True}


def test_outside_home_assistant_everything_is_answered(monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    assert TestClient(main.app, client=("192.168.1.20", 50000)).get("/api/recipes").status_code == 200


# --- Links from outside ---------------------------------------------------------------------------


def Page(status=200, content=b"", location=None):
    """A real requests.Response with a body that is read as a stream."""
    r = importer.requests.Response()
    r.status_code, r.raw = status, io.BytesIO(content)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    if location:
        r.headers["Location"] = location
    return r


def page(*args, **kwargs):
    """What a URL answers, made anew for each request (a response is read only once)."""
    return lambda: Page(*args, **kwargs)


@pytest.fixture
def web(monkeypatch):
    """A fake internet: {url: page(...)}; host names resolve as given in web.dns (default: a public address)."""
    pages, dns, asked = {}, {}, []

    def get(url, **k):
        assert k["allow_redirects"] is False and k["stream"] is True
        asked.append(url)
        r = pages[url]()
        r.url = url
        return r

    monkeypatch.setattr(importer.requests, "get", get)
    monkeypatch.setattr(importer, "resolve", lambda host: dns.get(host, {"93.184.215.14"}))
    return pages, dns, asked


@pytest.mark.parametrize("url, addresses", [
    ("http://homeassistant:8123/api/states", {"172.30.32.1"}),
    ("http://localhost:8099/api/backup", {"127.0.0.1"}),
    ("http://router.fritz.box/", {"192.168.178.1"}),
    ("http://[::1]/", {"::1"}),
    ("http://metadata/", {"169.254.169.254"}),
    ("http://mixed.example/", {"93.184.215.14", "10.0.0.5"}),
])
def test_links_into_the_own_network_are_not_fetched(web, url, addresses):
    pages, dns, asked = web
    dns[importer.urlparse(url).hostname] = addresses
    with pytest.raises(RuntimeError, match="eigenen Netz"):
        importer.fetch_page(url)
    assert asked == []


def test_every_redirect_is_checked(web):
    pages, dns, asked = web
    pages["https://blog.example/rezept"] = page(301, location="https://www.blog.example/rezept")
    pages["https://www.blog.example/rezept"] = page(302, location="http://homeassistant:8123/api/")
    dns["homeassistant"] = {"172.30.32.1"}
    with pytest.raises(RuntimeError, match="eigenen Netz"):
        importer.fetch_page("https://blog.example/rezept")
    assert asked == ["https://blog.example/rezept", "https://www.blog.example/rezept"]
    pages["https://www.blog.example/rezept"] = page(200, content="<p>Suppe</p>".encode())
    assert importer.fetch_page("https://blog.example/rezept") == ("<p>Suppe</p>", "https://www.blog.example/rezept")


def test_endless_redirects_and_huge_pages_are_refused(web):
    pages, dns, asked = web
    pages["https://loop.example/"] = page(302, location="https://loop.example/")
    with pytest.raises(RuntimeError, match="Weiterleitungen"):
        importer.fetch_page("https://loop.example/")
    pages["https://big.example/"] = page(content=b"x" * (importer.PAGE_MAX_BYTES + 1))
    with pytest.raises(RuntimeError, match="zu groß"):
        importer.fetch_page("https://big.example/")


def test_thumbnails_must_be_pictures(web):
    pages, dns, asked = web
    pages["https://cdn.example/a.jpg"] = page(content=JPEG)
    pages["https://cdn.example/b.webp"] = page(content=b"RIFF\x00\x00\x00\x00WEBPVP8 ")
    pages["https://cdn.example/secret"] = page(content=b'{"token": "abc"}')
    pages["https://cdn.example/huge.jpg"] = page(content=JPEG + b"x" * importer.IMAGE_MAX_BYTES)
    dns["internal"] = {"172.30.33.7"}
    assert importer.fetch_image("https://cdn.example/a.jpg") == JPEG
    assert importer.fetch_image("https://cdn.example/b.webp").startswith(b"RIFF")
    assert importer.fetch_image("https://cdn.example/secret") is None
    assert importer.fetch_image("https://cdn.example/huge.jpg") is None
    assert importer.fetch_image("http://internal:8100/api/link/products") is None


def test_an_imported_recipe_keeps_only_a_real_picture(client, monkeypatch, tmp_path):
    recipe = {"title": "Suppe", "servings": 2, "steps": [], "warnings": [], "thumbnail": "http://internal/x",
              "ingredients": [{"name": "Linsen", "amount": 200, "unit": "g", "category": "Sonstiges"}]}
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(recipe))
    monkeypatch.setattr(importer, "fetch_image", lambda url: None)
    rid = client.post("/api/recipes/import", json={"caption": "Text"}).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"] is None
    monkeypatch.setattr(importer, "fetch_image", lambda url: JPEG)
    rid = client.post("/api/recipes/import", json={"caption": "Text", "force": True}).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"] == f"thumbs/{rid}.jpg"
    assert (tmp_path / f"{rid}.jpg").read_bytes() == JPEG


# --- The model's answer ---------------------------------------------------------------------------

ODD_ANSWER = {
    "recipe_found": True, "title": "  Linsensuppe ", "servings": "4", "steps": ["Kochen.", None, 3, "  "],
    "ingredients": [
        {"name": "Linsen", "amount": "200", "unit": "g", "category": "Nudeln, Reis & Getreide"},
        {"name": None, "amount": 1, "unit": "Stk."},
        {"amount": 2},
        "Salz",
        {"name": "Butter", "amount": "1/2", "unit": "Packung", "category": "Konserven & Vorräte"},
        {"name": "Brühe", "amount": "1,5", "unit": "Liter", "category": "Getränke?"},
        {"name": "Pfeffer", "amount": "etwas", "unit": None, "note": 5, "prep": "  gemahlen "},
        {"name": "Zucker", "amount": True},
        {"name": "Mehl", "amount": -3, "unit": "g"},
        {"name": "x" * 300, "amount": 1},
    ],
}


def test_odd_model_answers_are_cleaned():
    r = importer.clean_recipe(ODD_ANSWER)
    assert r["title"] == "Linsensuppe" and r["servings"] is None and r["steps"] == ["Kochen."]
    assert [(i["name"][:10], i["amount"], i["unit"], i["category"]) for i in r["ingredients"]] == [
        ("Linsen", 200.0, "g", "Nudeln, Reis & Getreide"),
        ("Butter", 0.5, "Packung", "Konserven & Vorräte"),
        ("Brühe", 1.5, None, "Sonstiges"),
        ("Pfeffer", None, None, "Sonstiges"),
        ("Zucker", None, None, "Sonstiges"),
        ("Mehl", None, "g", "Sonstiges"),
        ("x" * 10, 1.0, None, "Sonstiges"),
    ]
    assert r["ingredients"][3]["note"] is None and r["ingredients"][3]["prep"] == "gemahlen"
    assert len(r["ingredients"][-1]["name"]) == 100
    assert r["warnings"] == ["3 Zutat(en) ohne Namen ausgelassen, bitte prüfen."]


@pytest.mark.parametrize("answer", [None, "Rezept", [], {"ingredients": "Linsen, Salz"}, {"ingredients": [{"name": ""}]}])
def test_unusable_model_answers_give_a_german_error(monkeypatch, answer):
    monkeypatch.setattr(importer, "extract_recipe", lambda *a, **k: {"recipe_found": True, **answer} if isinstance(answer, dict) else answer)
    with pytest.raises(RuntimeError) as e:
        importer.import_one(caption="Linsensuppe mit Salz")
    assert str(e.value) in ("Modell hat kein Rezept geliefert", "keine Zutaten erkannt")


def test_an_odd_answer_does_not_break_the_shopping_list(client, monkeypatch):
    monkeypatch.setattr(importer, "extract_recipe", lambda *a, **k: dict(ODD_ANSWER))
    monkeypatch.setattr(nutrition, "fill_estimates", lambda recipes: 0)
    r = client.post("/api/recipes/import", json={"caption": "Linsensuppe"})
    assert r.status_code == 200, r.text
    assert client.post("/api/shopping/recipes", json={"recipe_id": r.json()["id"]}).status_code == 200
    items = {i["name"]: (i["amount"], i["unit"]) for i in client.get("/api/shopping").json()["items"]}
    assert items["Linsen"] == (200, "g") and items["Butter"] == (0.5, "Packung")


def test_estimates_survive_odd_answers(monkeypatch):
    monkeypatch.setattr(importer, "call_tool", lambda *a, **k: {"ingredients": [
        "Linsen", None, {"name": 5}, {"name": "Linsen", "kcal": "viel", "grams_per_unit": [{"unit": ["Stk."], "grams": 5}, "x"]},
        {"name": "Butter", "kcal": 740, "grams_per_unit": [{"unit": "EL", "grams": 12}]}]})
    out = REAL_ESTIMATE_INGREDIENTS([{"name": "Linsen"}, {"name": "Butter", "units": ["EL"]}])
    assert out["linsen"]["kcal"] is None and out["linsen"]["unit_grams"] == {}
    assert out["butter"]["kcal"] == 740 and out["butter"]["unit_grams"] == {"EL": 12}


def test_long_shopping_items_are_refused(client):
    assert client.post("/api/shopping", json={"name": "x" * 201}).status_code == 422

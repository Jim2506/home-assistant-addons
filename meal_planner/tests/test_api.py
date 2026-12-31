"""API tests: FastAPI TestClient against a temporary SQLite database, importer stubbed."""
import json
import logging
import os
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import UTC, date, datetime, timedelta

import pytest

from app import categories, claude, config, db, importer, jobs, nutrition, schema, share, shopping, state
from app.names import name_key
from app.plan import plan_of_day
from app.routes import recipes as recipe_routes

ONION = ("Zwiebel", 1, "Stk.", "Obst & Gemüse")
FLOUR = ("Mehl", 0.5, "kg", "Nudeln, Reis & Getreide")
MILK = ("Milch", 1, "l", "Milch, Käse & Eier")

TODAY = date.today()


def plan(client, recipe_id, day=TODAY, servings=None):
    return client.post("/api/plan", json={"day": day.isoformat(), "recipe_id": recipe_id, "servings": servings}).json()["id"]


def items(client):
    return {i["name"]: (i["amount"], i["unit"], i["checked"]) for i in client.get("/api/shopping").json()["items"]}


def check(client, name, value=True):
    item = next(i for i in client.get("/api/shopping").json()["items"] if i["name"] == name)
    client.post("/api/shopping/check", json={"name": name, "unit": item["unit"], "checked": value})


# --- Import -----------------------------------------------------------------------

FAKE_RECIPE = {"recipe_found": True, "title": "Suppe", "servings": None, "steps": ["Kochen"],
               "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "ABC"],
               "thumbnail": None}


def test_import_stores_recipe_with_default_servings(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    r = client.post("/api/recipes/import", json={"caption": "Text", "collection": "Mittag"})
    assert r.status_code == 200
    rec = client.get(f"/api/recipes/{r.json()['id']}").json()
    assert (rec["title"], rec["servings"], rec["collection"], len(rec["ingredients"])) == ("Suppe", 2, "Mittag", 3)
    assert rec["servings_guessed"] == 1  # the text didn't say


def test_guessed_servings_flag(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {**FAKE_RECIPE, "servings": 4})
    rid = client.post("/api/recipes/import", json={"caption": "Text"}).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["servings_guessed"] == 0

    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    rid = client.post("/api/recipes/import", json={"caption": "Text"}).json()["id"]
    rec = client.get(f"/api/recipes/{rid}").json()
    client.put(f"/api/recipes/{rid}", json={k: rec[k] for k in ("title", "servings", "collection", "ingredients", "steps")})
    assert client.get(f"/api/recipes/{rid}").json()["servings_guessed"] == 0  # checked in the editor


def test_import_needs_url_or_caption(client):
    assert client.post("/api/recipes/import", json={}).status_code == 400


def test_an_import_link_must_be_http(client):
    """It is kept as the recipe's source link (decision 0082)."""
    r = client.post("/api/recipes/import", json={"url": "javascript:alert(1)", "caption": "Pfannkuchen mit Mehl und Ei"})
    assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Link")


def test_an_import_link_without_scheme_gets_https(client, monkeypatch, claude_key):
    """BUG-009: "www.chefkoch.de/…" as typed is completed, not refused; other schemes and non-hosts stay refused."""
    seen = []
    monkeypatch.setattr(importer, "import_one", lambda url, *a, **k: seen.append(url) or {**FAKE_RECIPE, "source_url": url})
    r = client.post("/api/recipes/import", json={"url": " www.example.com/a "})
    assert r.status_code == 200 and seen == ["https://www.example.com/a"]
    assert client.post("/api/recipes/import", json={"url": "example.com"}).status_code == 200
    assert seen[-1] == "https://example.com"
    for url in ("javascript:alert(1)", "data:text/html,x", "ftp://example.com/a", "rezept", "//example.com/a"):
        r = client.post("/api/recipes/import", json={"url": url})
        assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Link"), url


def test_an_overlong_import_text_is_refused_before_claude(client, monkeypatch):
    """A whole web page pasted by mistake is not sent to the model uncut (BUG-007)."""
    def never(*a, **k):
        raise AssertionError("import_one must not run")
    monkeypatch.setattr(importer, "import_one", never)
    for endpoint in ("/api/recipes/import", "/api/imports"):
        r = client.post(endpoint, json={"caption": "x" * (importer.CAPTION_LIMIT + 1)})
        assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Text")
        r = client.post(endpoint, json={"caption": "Pfannkuchen", "collection": "x" * 201})
        assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Sammlung")


def test_a_long_recipe_text_is_imported(client, monkeypatch, claude_key):
    seen = {}
    monkeypatch.setattr(importer, "import_one", lambda url, caption, *a, **k: seen.update(caption=caption) or dict(FAKE_RECIPE))
    text = "x" * importer.CAPTION_LIMIT
    assert client.post("/api/recipes/import", json={"caption": text}).status_code == 200
    assert seen["caption"] == text


def test_import_error_is_returned_as_german_detail(client, monkeypatch, claude_key):
    def fail(*a, **k):
        raise RuntimeError("kein Rezept im Text: Rezept in den Kommentaren")
    monkeypatch.setattr(importer, "import_one", fail)
    r = client.post("/api/recipes/import", json={"url": "https://www.instagram.com/p/x/"})
    assert r.status_code == 422
    assert r.json()["detail"].startswith("kein Rezept")


@pytest.fixture
def login_seen(client, monkeypatch):
    """Records which cookie file and note the import endpoint hands to the importer."""
    seen = {}
    monkeypatch.setattr(importer, "import_one", lambda url, caption, cookies, cookie_note=None, known_names=():
                        seen.update(cookies=cookies, note=cookie_note) or dict(FAKE_RECIPE))

    def post(**opts):
        monkeypatch.setattr(config, "OPTS", opts)
        assert client.post("/api/recipes/import", json={"url": "https://www.instagram.com/p/x/", "force": True}).status_code == 200
        return seen["cookies"], seen["note"]
    return post


def test_import_without_login_options(login_seen, claude_key):
    assert login_seen() == (None, None)


def test_import_passes_existing_cookie_file(login_seen, tmp_path, claude_key):
    (tmp_path / "cookies.txt").write_text("# Netscape")
    assert login_seen(instagram_cookies=str(tmp_path / "cookies.txt")) == (str(tmp_path / "cookies.txt"), None)


def test_import_names_missing_cookie_file(login_seen, tmp_path, claude_key):
    cookies, note = login_seen(instagram_cookies=str(tmp_path / "missing.txt"))
    assert cookies is None
    assert note == f"Cookie-Datei {tmp_path / 'missing.txt'} nicht gefunden"


def test_session_id_becomes_cookie_file_and_wins(login_seen, tmp_path, claude_key):
    (tmp_path / "cookies.txt").write_text("# Netscape")
    cookies, note = login_seen(instagram_sessionid=" 123%3Aabc ", instagram_cookies=str(tmp_path / "cookies.txt"))
    assert (cookies, note) == (config.SESSION_COOKIES, None)
    assert "\tsessionid\t123%3Aabc\n" in Path(cookies).read_text(encoding="utf-8")


def test_invalid_session_id_is_named(login_seen, claude_key):
    assert login_seen(instagram_sessionid="abc def") == (None, "Instagram-Session-ID ungültig")


def test_cleared_session_id_removes_cookie_file(login_seen, claude_key):
    login_seen(instagram_sessionid="123")
    assert os.path.exists(config.SESSION_COOKIES)
    login_seen()
    assert not os.path.exists(config.SESSION_COOKIES)


def test_import_passes_known_ingredient_names(client, monkeypatch, make_recipe, claude_key):
    make_recipe("A", ings=[("Knoblauch", 1, "Stk.", "Obst & Gemüse"), ONION, ("Schmelzkäse", 100, "g", "Milch, Käse & Eier")])
    make_recipe("B", ings=[("knoblauch", 2, "Stk.", "Obst & Gemüse"), ("Knoblauch ", 1, "TL", "Obst & Gemüse"), ONION])
    make_recipe("C", ings=[("Zwiebel", 2, "Stk.", "Obst & Gemüse")])
    seen = {}
    monkeypatch.setattr(importer, "import_one", lambda url, caption, cookies, cookie_note=None, known_names=():
                        seen.update(names=known_names) or dict(FAKE_RECIPE))
    client.post("/api/recipes/import", json={"caption": "Text"})
    # most frequent first, one spelling per name (the most used one), stripped
    assert seen["names"] == ["Zwiebel", "Knoblauch", "Schmelzkäse"]


def test_no_known_names_without_recipes(client, monkeypatch, claude_key):
    seen = {}
    monkeypatch.setattr(importer, "import_one", lambda *a, known_names=(), **k: seen.update(names=known_names) or dict(FAKE_RECIPE))
    client.post("/api/recipes/import", json={"caption": "Text"})
    assert seen["names"] == []


# --- Recipes & plan ---------------------------------------------------------------

def test_recipe_detail_and_404(client, make_recipe):
    rid = make_recipe("A", ings=[ONION])
    assert client.get(f"/api/recipes/{rid}").json()["ingredients"][0]["name"] == "Zwiebel"
    assert client.get("/api/recipes/999").status_code == 404


def test_plan_validates_input(client, make_recipe):
    rid = make_recipe()
    assert client.post("/api/plan", json={"day": "kein-datum", "recipe_id": rid}).status_code == 422
    assert client.post("/api/plan", json={"day": TODAY.isoformat(), "recipe_id": 999}).status_code == 404
    assert client.post("/api/plan", json={"day": TODAY.isoformat(), "recipe_id": rid, "servings": 0}).status_code == 422
    assert client.get("/api/plan?start=nope").status_code == 422


def test_plan_defaults_to_recipe_servings_and_filters_range(client, make_recipe):
    rid = make_recipe(servings=3)
    plan(client, rid, TODAY)
    plan(client, rid, TODAY + timedelta(days=7))
    week = client.get(f"/api/plan?start={TODAY}&days=7").json()
    assert [(p["day"], p["servings"], p["list_id"]) for p in week] == [(TODAY.isoformat(), 3, None)]


def test_delete_recipe_cascades(client, make_recipe):
    rid = make_recipe(ings=[ONION])
    pid = plan(client, rid)
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    thumb = os.path.join(config.THUMBS, f"{rid}.jpg")
    open(thumb, "wb").close()
    client.delete(f"/api/recipes/{rid}")
    assert client.get(f"/api/plan?start={TODAY}").json() == []
    assert client.get("/api/shopping").json() == {"recipes": [], "items": [], "pantry": [], "frequent": []}
    assert not os.path.exists(thumb)


# --- Shopping list ------------------------------------------------------------------

def test_add_plan_entry_scales_and_is_idempotent(client, make_recipe):
    pid = plan(client, make_recipe(servings=2, ings=[ONION, FLOUR]), servings=4)
    first = client.post("/api/shopping/recipes", json={"plan_id": pid}).json()["id"]
    assert client.post("/api/shopping/recipes", json={"plan_id": pid}).json()["id"] == first
    assert items(client) == {"Zwiebel": (2, "Stk.", 0), "Mehl": (1000, "g", 0)}
    assert client.get(f"/api/plan?start={TODAY}").json()[0]["list_id"] == first


def test_checked_items_are_unchecked_only_when_more_is_needed(client, make_recipe):
    a = make_recipe("A", 2, [ONION, FLOUR])
    b = make_recipe("B", 2, [ONION, MILK])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, a)})
    check(client, "Zwiebel")
    check(client, "Mehl")
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, b)})
    assert items(client) == {"Zwiebel": (2, "Stk.", 0), "Mehl": (500, "g", 1), "Milch": (1000, "ml", 0)}


def test_removing_a_recipe_keeps_checks(client, make_recipe):
    a = make_recipe("A", 2, [ONION])
    b = make_recipe("B", 2, [ONION])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, a)})
    lb = client.post("/api/shopping/recipes", json={"plan_id": plan(client, b)}).json()["id"]
    check(client, "Zwiebel")
    client.delete(f"/api/shopping/recipes/{lb}")
    assert items(client) == {"Zwiebel": (1, "Stk.", 1)}


def test_clear_checked_hides_derived_and_deletes_manual(client, make_recipe):
    a = make_recipe("A", 2, [ONION, FLOUR])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, a)})
    client.post("/api/shopping", json={"name": "Brot"})
    check(client, "Mehl")
    check(client, "Brot")
    client.delete("/api/shopping/checked")
    assert items(client) == {"Zwiebel": (1, "Stk.", 0)}
    # a rebuild (another recipe without flour) must not bring the flour back
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, make_recipe("B", 2, [ONION]))})
    assert "Mehl" not in items(client)
    # ... but needing more flour does
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, a)})
    assert items(client)["Mehl"] == (1000, "g", 0)


def test_clear_removes_only_the_named_items_that_are_checked(client, make_recipe):
    """BUG-167: what another phone has just ticked stays; name as name_key compares it, exact unit."""
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, make_recipe(ings=[ONION, FLOUR, MILK]))})
    for name in ("Weißbrot", "Kaffee", "Tee"):
        client.post("/api/shopping", json={"name": name})
    for name in ("Mehl", "Milch", "Weißbrot", "Kaffee"):
        check(client, name)
    named = [("mehl", "g"), ("Milch", "Stk."), ("WEISSBROT", None), ("Tee", None), ("Fehlt", None)]
    answer = client.post("/api/shopping/clear", json={"items": [{"name": n, "unit": u} for n, u in named]})
    assert answer.json() == {"ok": True}
    assert {n: c for n, (*_, c) in items(client).items()} == {"Zwiebel": 0, "Milch": 1, "Kaffee": 1, "Tee": 0}
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, make_recipe("B", 2, [ONION]))})
    assert "Mehl" not in items(client)  # hidden like before, not deleted
    assert client.post("/api/shopping/clear", json={"items": []}).json() == {"ok": True}
    assert items(client)["Kaffee"][2] == 1  # none named: none removed
    refused = client.post("/api/shopping/clear", json={"items": [{"name": "", "unit": None}]})
    assert refused.status_code == 422 and "Name" in refused.json()["detail"]
    assert client.post("/api/shopping/clear", json={}).status_code == 422


def test_manual_items_survive_rebuilds(client, make_recipe):
    client.post("/api/shopping", json={"name": "Kaffee"})
    lid = client.post("/api/shopping/recipes", json={"plan_id": plan(client, make_recipe(ings=[ONION]))}).json()["id"]
    client.delete(f"/api/shopping/recipes/{lid}")
    assert items(client) == {"Kaffee": (None, None, 0)}
    assert client.post("/api/shopping", json={"name": "  "}).status_code == 400


def test_range_adds_only_missing_plan_entries(client, make_recipe):
    rid = make_recipe(ings=[ONION])
    p1 = plan(client, rid, TODAY)
    plan(client, rid, TODAY + timedelta(days=1))
    plan(client, rid, TODAY + timedelta(days=10))
    client.post("/api/shopping/recipes", json={"plan_id": p1})
    body = {"start": TODAY.isoformat(), "end": (TODAY + timedelta(days=7)).isoformat()}
    added = client.post("/api/shopping/recipes/range", json=body).json()
    assert added["added"] == 1 and len(added["ids"]) == 1  # the ids, to take them off again (undo)
    assert client.post("/api/shopping/recipes/range", json=body).json() == {"added": 0, "ids": []}
    assert items(client)["Zwiebel"] == (2, "Stk.", 0)


def test_standalone_recipe_and_validation(client, make_recipe):
    rid = make_recipe(servings=2, ings=[ONION])
    client.post("/api/shopping/recipes", json={"recipe_id": rid, "servings": 6})
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    recipes = client.get("/api/shopping").json()["recipes"]
    assert [(r["servings"], r["plan_id"], r["day"]) for r in recipes] == [(6, None, None), (2, None, None)]
    assert items(client)["Zwiebel"] == (4, "Stk.", 0)
    assert client.post("/api/shopping/recipes", json={}).status_code == 400
    assert client.post("/api/shopping/recipes", json={"plan_id": 999}).status_code == 404
    assert client.post("/api/shopping/recipes", json={"recipe_id": 999}).status_code == 404


def test_list_recipe_servings_stop_at_100_like_every_other_servings_field(client, make_recipe):
    rid = make_recipe(servings=2, ings=[ONION])
    r = client.post("/api/shopping/recipes", json={"recipe_id": rid, "servings": 101})
    assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Portionen")
    assert client.get("/api/shopping").json()["recipes"] == []
    assert client.post("/api/shopping/recipes", json={"recipe_id": rid, "servings": 100}).status_code == 200
    assert items(client)["Zwiebel"] == (50, "Stk.", 0)


def test_deleting_plan_entry_takes_it_off_the_list(client, make_recipe):
    pid = plan(client, make_recipe(ings=[ONION]))
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    client.delete(f"/api/plan/{pid}")
    assert client.get("/api/shopping").json() == {"recipes": [], "items": [], "pantry": [], "frequent": []}


def test_items_sorted_unchecked_first_then_store_order(client):
    for name, cat in [("Zucker", "Sonstiges"), ("Apfel", "Obst & Gemüse"), ("Unbekannt", "Gibt es nicht"), ("Brot", "Brot & Backwaren")]:
        db.q("INSERT INTO shopping(name,category) VALUES(?,?)", name, cat)
    db.q("INSERT INTO shopping(name,category,checked) VALUES('Milch','Milch, Käse & Eier',1)")
    assert [i["name"] for i in client.get("/api/shopping").json()["items"]] == ["Apfel", "Brot", "Zucker", "Unbekannt", "Milch"]


def test_clear_all(client, make_recipe):
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, make_recipe(ings=[ONION]))})
    client.post("/api/shopping", json={"name": "Kaffee"})
    client.delete("/api/shopping")
    assert client.get("/api/shopping").json() == {"recipes": [], "items": [], "pantry": [], "frequent": []}


# --- A change of the app's queue that is sent again (decision 0103) ------------------------------------

def tick_change(client, change_id, checked=True):
    body = {"name": "Milch", "unit": None, "checked": checked, "change_id": change_id}
    r = client.post("/api/shopping/check", json={k: v for k, v in body.items() if v is not None or k == "unit"})
    assert r.status_code == 200
    return r.json()


def at_once(call, n=8):
    with ThreadPoolExecutor(n) as pool:
        return [f.result() for f in [pool.submit(call) for _ in range(n)]]


@pytest.mark.parametrize("other", ["unticks", "clears and adds again"])
def test_a_tick_sent_again_changes_nothing(client, other):
    """BUG-138: the phone never saw the answer, and another one has changed the item since. Also after a restart."""
    client.post("/api/shopping", json={"name": "Milch"})
    assert tick_change(client, "tick-1") == {"updated": 1}
    if other == "unticks":
        check(client, "Milch", False)
    else:
        client.post("/api/shopping/clear", json={"items": [{"name": "Milch"}]})
        client.post("/api/shopping", json={"name": "Milch"})
    schema.init_db()
    assert tick_change(client, "tick-1") == {"updated": 1}  # answered as the first time
    assert items(client)["Milch"][2] == 0
    tick_change(client, "tick-2")
    assert items(client)["Milch"][2] == 1


def test_an_added_item_sent_again_is_there_once(client):
    """BUG-135: also when both requests come at once; the second one gets the first answer."""
    add = lambda: client.post("/api/shopping", json={"name": "Brot", "change_id": "add-1"})
    replies = at_once(add)
    assert {r.status_code for r in replies} == {200}
    [item] = client.get("/api/shopping").json()["items"]
    assert {r.json()["id"] for r in replies} == {item["id"]}
    assert db.q("SELECT count FROM manual_history") == [{"count": 1}]
    client.delete("/api/shopping")
    assert add().json() == {"id": item["id"]}
    assert items(client) == {}  # removed since: it doesn't come back


def test_a_clearing_and_its_undo_sent_again_change_nothing(client):
    """BUG-135: what was done since stays."""
    client.post("/api/shopping", json={"name": "Milch"})
    check(client, "Milch")
    clear = lambda: client.post("/api/shopping/clear", json={"items": [{"name": "Milch"}], "change_id": "clear-1"}).json()
    undo = lambda: client.post("/api/shopping/restore", json={
        "items": [{"name": "Milch", "checked": True, "manual": True}], "change_id": "undo-1"}).json()
    assert clear() == {"ok": True} and items(client) == {}
    assert undo() == {"ok": True} and list(items(client)) == ["Milch"]
    assert clear() == {"ok": True} and list(items(client)) == ["Milch"]
    client.delete("/api/shopping")
    assert undo() == {"ok": True} and items(client) == {}


def test_a_change_without_an_id_counts_every_time(client):
    """An app from before, still open."""
    client.post("/api/shopping", json={"name": "Milch"})
    for checked in (True, False, True):
        tick_change(client, None, checked)
        assert items(client)["Milch"][2] == checked
    assert db.q("SELECT * FROM applied_changes") == []


def test_only_the_latest_changes_are_remembered(client, monkeypatch):
    monkeypatch.setattr(shopping, "KEEP_CHANGES", 3)
    for n in range(5):
        tick_change(client, f"tick-{n}")
    tick_change(client, "tick-4")
    assert [r["id"] for r in db.q("SELECT id FROM applied_changes ORDER BY seq")] == ["tick-2", "tick-3", "tick-4"]


def test_a_change_that_failed_is_applied_when_it_is_sent_again(client, monkeypatch):
    """The id and the change are written together or not at all."""
    client.post("/api/shopping", json={"name": "Milch"})
    real = shopping.check_by_key

    def fails(*a):
        real(*a)
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(shopping, "check_by_key", fails)
    with pytest.raises(sqlite3.OperationalError):
        tick_change(client, "tick-1")
    monkeypatch.setattr(shopping, "check_by_key", real)
    assert items(client)["Milch"][2] == 0
    assert tick_change(client, "tick-1") == {"updated": 1}
    assert items(client)["Milch"][2] == 1


def test_an_odd_change_id_is_refused(client):
    for odd in ("", "x" * 101, 5):
        r = client.post("/api/shopping/check", json={"name": "Milch", "checked": True, "change_id": odd})
        assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Änderung")


# --- Undo of removals (decision 0048) ----------------------------------------------

def shopping_state(client):
    data = client.get("/api/shopping").json()
    return ([(r["plan_id"], r["recipe_id"], r["servings"], r["excluded"]) for r in data["recipes"]],
            sorted((i["name"], i["amount"], i["unit"], i["checked"], i["manual"]) for i in data["items"]))


def test_emptying_the_list_can_be_undone(client, make_recipe):
    a = make_recipe("A", 2, [ONION, FLOUR])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, a), "servings": 4, "excluded": ["Mehl"]})
    client.post("/api/shopping/recipes", json={"recipe_id": make_recipe("B", 2, [ONION, MILK])})
    client.post("/api/shopping", json={"name": "Kaffee"})
    check(client, "Kaffee")
    check(client, "Milch")
    client.delete("/api/shopping/checked")  # Milch hidden, Kaffee gone
    client.post("/api/shopping", json={"name": "Brot"})
    check(client, "Zwiebel")
    before = shopping_state(client)
    removed = client.delete("/api/shopping").json()
    assert shopping_state(client) == ([], [])
    assert client.post("/api/shopping/restore", json=removed).json() == {"ok": True}
    assert shopping_state(client) == before
    assert "Milch" not in items(client)  # still cleared


def test_taking_a_recipe_off_can_be_undone(client, make_recipe):
    a, b = make_recipe("A", 2, [ONION]), make_recipe("B", 2, [ONION, FLOUR])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, a)})
    lb = client.post("/api/shopping/recipes", json={"plan_id": plan(client, b), "servings": 3}).json()["id"]
    check(client, "Mehl")
    before = shopping_state(client)
    removed = client.delete(f"/api/shopping/recipes/{lb}").json()
    assert [r["servings"] for r in removed["recipes"]] == [3]
    client.post("/api/shopping/restore", json=removed)
    assert shopping_state(client) == before  # Mehl checked again
    client.post("/api/shopping/restore", json=removed)  # twice (a retry): still once on the list
    assert shopping_state(client) == before


def test_clearing_checked_items_can_be_undone(client, make_recipe):
    """The app sends back what it removed (also offline): manual items again, derived ones visible."""
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, make_recipe(ings=[ONION, FLOUR]))})
    client.post("/api/shopping", json={"name": "Brot"})
    check(client, "Mehl")
    check(client, "Brot")
    removed = [i for i in client.get("/api/shopping").json()["items"] if i["checked"]]
    before = shopping_state(client)
    client.delete("/api/shopping/checked")
    client.post("/api/shopping/restore", json={"items": removed})
    assert shopping_state(client) == before


def test_restore_skips_what_is_gone(client, make_recipe):
    pid = plan(client, make_recipe(ings=[ONION]))
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    removed = client.delete("/api/shopping").json()
    client.delete(f"/api/plan/{pid}")
    client.post("/api/shopping/restore", json=removed)
    assert shopping_state(client) == ([], [])
    r = client.post("/api/shopping/restore", json={"items": [{"name": ""}]})
    assert r.status_code == 422 and r.json()["detail"] == "Ungültige Eingabe: Artikel 1. Name"


def waiting(client):
    """{name: (category, since when it waits for one)} of the list."""
    return {i["name"]: (i["category"], i["category_pending"]) for i in client.get("/api/shopping").json()["items"]}


def sort_in(monkeypatch, category="Konserven & Vorräte"):
    """Three minutes later the model gives every waiting item this category."""
    monkeypatch.setattr(categories, "guess", lambda names, person: {name_key(n): category for n in names})
    return categories.sort_in_list(datetime.now(UTC) + timedelta(minutes=3))


def remove(client, how):
    """Removes everything ("Liste leeren") or what is ticked ("Erledigte entfernen") → what the undo sends."""
    if how == "clear all":
        return client.delete("/api/shopping").json()
    ticked = [i for i in client.get("/api/shopping").json()["items"] if i["checked"]]
    client.post("/api/shopping/clear", json={"items": [{"name": i["name"], "unit": i["unit"]} for i in ticked]})
    return {"items": ticked}


@pytest.mark.parametrize("how", ["clear all", "clear checked"])
def test_a_waiting_item_still_waits_after_the_undo(client, monkeypatch, claude_key, how):
    """BUG-168: it came back without its mark and stayed in "Sonstiges"."""
    client.post("/api/shopping", json={"name": "Grillanzünder"})
    db.q("UPDATE shopping SET category_pending=?", (datetime.now(UTC) - timedelta(minutes=1)).isoformat(timespec="seconds"))
    check(client, "Grillanzünder")
    before = waiting(client)
    removed = remove(client, how)
    assert waiting(client) == {}
    assert client.post("/api/shopping/restore", json=removed).status_code == 200
    assert waiting(client) == before and before["Grillanzünder"][1]  # since the same moment
    assert sort_in(monkeypatch) == 1
    assert waiting(client) == {"Grillanzünder": ("Konserven & Vorräte", None)}


@pytest.mark.parametrize("how", ["clear all", "clear checked"])
def test_an_item_sorted_in_before_the_undo_keeps_its_category(client, monkeypatch, claude_key, how):
    """BUG-168: another phone removed it and undoes that with the list from before."""
    client.post("/api/shopping", json={"name": "Grillanzünder"})
    check(client, "Grillanzünder")
    old = {"items": client.get("/api/shopping").json()["items"]}
    assert sort_in(monkeypatch) == 1
    client.post("/api/shopping/restore", json=old)  # still on the list
    assert waiting(client) == {"Grillanzünder": ("Konserven & Vorräte", None)}
    remove(client, how)
    client.post("/api/shopping/restore", json=old)
    assert waiting(client) == {"Grillanzünder": ("Konserven & Vorräte", None)}


def test_the_undo_of_an_item_the_app_has_only_added_itself(client, monkeypatch, claude_key):
    """BUG-168: the app marks it with 1 until it has fetched the list; without a key nothing waits."""
    item = {"name": "Grillanzünder", "category": "Sonstiges", "category_pending": 1, "checked": 1, "manual": 1}
    assert client.post("/api/shopping/restore", json={"items": [item]}).status_code == 200
    since = datetime.fromisoformat(waiting(client)["Grillanzünder"][1])
    assert abs(datetime.now(UTC) - since) < timedelta(minutes=1)
    client.delete("/api/shopping")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    client.post("/api/shopping/restore", json={"items": [item]})
    assert waiting(client) == {"Grillanzünder": ("Sonstiges", None)}
    for odd in ("bald", "2026-12-31T10:00:00"):  # sorting in could not compare it
        r = client.post("/api/shopping/restore", json={"items": [{**item, "category_pending": odd}]})
        assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Artikel 1. Wartet auf Kategorie")


# --- Schema migration --------------------------------------------------------------

def test_init_db_adds_missing_columns(tmp_path, monkeypatch):
    old = tmp_path / "old.db"
    c = sqlite3.connect(old)
    c.execute("CREATE TABLE shopping(id INTEGER PRIMARY KEY, name TEXT, amount REAL, unit TEXT, category TEXT, "
              "checked INTEGER DEFAULT 0, manual INTEGER DEFAULT 0)")
    c.execute("INSERT INTO shopping(name) VALUES('alt')")
    c.commit()
    c.close()
    monkeypatch.setattr(db, "DB", str(old))
    schema.init_db()
    assert db.q("SELECT name, cleared FROM shopping") == [{"name": "alt", "cleared": 0}]


def test_init_db_adds_rating_to_old_recipes(tmp_path, monkeypatch):
    old = tmp_path / "old.db"
    c = sqlite3.connect(old)
    c.execute("CREATE TABLE recipes(id INTEGER PRIMARY KEY, title TEXT, servings INTEGER, collection TEXT, source_url TEXT, "
              "thumbnail TEXT, ingredients TEXT, steps TEXT)")
    c.execute("INSERT INTO recipes(title, servings, collection, ingredients, steps) VALUES('Alt', 2, 'Unsortiert', '[]', '[]')")
    c.commit()
    c.close()
    monkeypatch.setattr(db, "DB", str(old))
    schema.init_db()
    assert db.q("SELECT title, rating FROM recipes") == [{"title": "Alt", "rating": None}]


@pytest.mark.parametrize("path", ["/", "/index.html"])
def test_frontend_is_served(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "Essensplaner" in r.text


# --- Manual recipes and editing ---------------------------------------------------

MANUAL = {
    "title": "  Linsensuppe ", "servings": 4, "collection": "", "source_url": " ",
    "ingredients": [
        {"name": "Rote Linsen", "amount": 200, "unit": "g", "category": "Nudeln, Reis & Getreide", "note": ""},
        {"name": "Zwiebel", "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse", "note": "gewürfelt"},
        {"name": "Salz", "amount": None, "unit": None},
    ],
    "steps": ["Zwiebel anschwitzen.", "  ", "Linsen kochen. "],
}


def test_meta_lists_units_and_categories(client):
    m = client.get("/api/meta").json()
    assert m["units"] == importer.UNITS
    assert m["categories"] == importer.CATEGORIES


def test_create_manual_recipe_normalises_input(client):
    r = client.post("/api/recipes", json=MANUAL)
    assert r.status_code == 200
    rec = r.json()
    assert (rec["title"], rec["servings"], rec["collection"], rec["source_url"], rec["thumbnail"]) == \
        ("Linsensuppe", 4, "Unsortiert", None, None)
    assert rec["steps"] == ["Zwiebel anschwitzen.", "Linsen kochen."]
    assert rec["ingredients"][0]["note"] is None
    assert rec["ingredients"][2] == {"name": "Salz", "amount": None, "unit": None, "note": None, "prep": None,
                                     "category": "Sonstiges", "product": None}
    assert client.get(f"/api/recipes/{rec['id']}").json() == rec


def test_update_recipe_rebuilds_shopping_list(client, make_recipe):
    rid = make_recipe("Alt", 2, [ONION])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, rid, servings=2)})
    check(client, "Zwiebel")
    body = {**MANUAL, "title": "Neu", "servings": 2,
            "ingredients": [{"name": "Zwiebel", "amount": 3, "unit": "Stk.", "category": "Obst & Gemüse"}]}
    r = client.put(f"/api/recipes/{rid}", json=body)
    assert (r.json()["title"], r.json()["id"]) == ("Neu", rid)
    assert items(client) == {"Zwiebel": (3, "Stk.", 0)}  # more needed than checked -> unchecked again


def test_update_keeps_thumbnail(client, make_recipe):
    rid = make_recipe()
    db.q("UPDATE recipes SET thumbnail=? WHERE id=?", f"thumbs/{rid}.jpg", rid)
    assert client.put(f"/api/recipes/{rid}", json=MANUAL).json()["thumbnail"] == f"thumbs/{rid}.jpg"


def test_update_unknown_recipe(client):
    assert client.put("/api/recipes/999", json=MANUAL).status_code == 404


def test_a_source_without_scheme_is_saved_as_https_link(client):
    r = client.post("/api/recipes", json={**MANUAL, "source_url": " www.example.com/a "})
    assert r.status_code == 200 and r.json()["source_url"] == "https://www.example.com/a"
    rid = r.json()["id"]
    r = client.put(f"/api/recipes/{rid}", json={**MANUAL, "source_url": "www.example.com/b"})
    assert r.status_code == 200 and r.json()["source_url"] == "https://www.example.com/b"
    assert client.get(f"/api/recipes/{rid}").json()["source_url"] == "https://www.example.com/b"


@pytest.mark.parametrize("change,label", [
    ({"title": "   "}, "Titel"),
    ({"servings": 0}, "Portionen"),
    ({"source_url": "javascript:alert(1)"}, "Quelle"),
    ({"ingredients": [{"name": "X", "unit": "Tasse"}]}, "Zutaten 1. Einheit"),
    ({"ingredients": [{"name": "X", "category": "Süßes"}]}, "Zutaten 1. Kategorie"),
    ({"ingredients": [{"name": "X", "amount": -1}]}, "Zutaten 1. Menge"),
    ({"ingredients": [{"name": " "}]}, "Zutaten 1. Name"),
])
def test_recipe_validation_errors_are_german(client, change, label):
    r = client.post("/api/recipes", json={**MANUAL, **change})
    assert r.status_code == 422
    assert r.json()["detail"] == f"Ungültige Eingabe: {label}"


# --- Check-off by (name, unit): used by the offline queue ---------------------------

def test_check_by_key_is_case_insensitive_and_unit_exact(client, make_recipe):
    rid = make_recipe("A", 2, [("Äpfel", 3, "Stk.", "Obst & Gemüse"), ("Salz", 1, "TL", "Sonstiges"), ("Salz", None, None, "Sonstiges")])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, rid)})
    assert client.post("/api/shopping/check", json={"name": "äpfel ", "unit": "Stk.", "checked": True}).json() == {"updated": 1}
    assert client.post("/api/shopping/check", json={"name": "Salz", "unit": None, "checked": True}).json() == {"updated": 1}
    rows = {(i["name"], i["unit"]): i["checked"] for i in client.get("/api/shopping").json()["items"]}
    assert rows == {("Äpfel", "Stk."): 1, ("Salz", "TL"): 0, ("Salz", None): 1}


def test_check_by_key_for_manual_item_and_missing_item(client):
    client.post("/api/shopping", json={"name": "Kaffee"})
    assert client.post("/api/shopping/check", json={"name": "Kaffee", "checked": True}).json() == {"updated": 1}
    assert client.post("/api/shopping/check", json={"name": "Gibt es nicht", "checked": True}).json() == {"updated": 0}
    assert items(client) == {"Kaffee": (None, None, 1)}


def test_check_by_key_survives_a_rebuild(client, make_recipe):
    """The offline scenario: rebuild_list() reassigns ids (SQLite may even reuse an id for a
    different item), so a queued check must be addressed by (name, unit)."""
    a = make_recipe("A", 2, [ONION])
    client.post("/api/shopping/recipes", json={"plan_id": plan(client, a)})
    client.post("/api/shopping/recipes", json={"recipe_id": make_recipe("B", 2, [MILK])})  # rebuild
    client.post("/api/shopping/check", json={"name": "Zwiebel", "unit": "Stk.", "checked": True})
    assert items(client)["Zwiebel"] == (1, "Stk.", 1)


# --- Collections --------------------------------------------------------------------

def colls(client):
    return {c["name"]: c["count"] for c in client.get("/api/collections").json()}


def new_recipe(client, collection, title="R"):
    return client.post("/api/recipes", json={**MANUAL, "title": title, "collection": collection}).json()


def test_empty_default_collection_is_hidden(client):
    assert client.get("/api/collections").json() == []


def test_collections_count_recipes_default_first_then_creation_order(client):
    client.post("/api/collections", json={"name": "Mittag"})
    new_recipe(client, "Abends")
    new_recipe(client, "")
    new_recipe(client, "mittag")  # case-insensitive: lands in "Mittag"
    assert list(colls(client).items()) == [("Unsortiert", 1), ("Mittag", 1), ("Abends", 1)]
    assert new_recipe(client, "ABENDS")["collection"] == "Abends"


def test_collection_thumbnails_newest_first_max_three(client):
    ids = [new_recipe(client, "Mittag", f"R{n}")["id"] for n in range(4)]
    for rid in ids:
        db.q("UPDATE recipes SET thumbnail=? WHERE id=?", f"thumbs/{rid}.jpg", rid)
    mittag = next(c for c in client.get("/api/collections").json() if c["name"] == "Mittag")
    assert mittag["thumbs"] == [f"thumbs/{rid}.jpg" for rid in reversed(ids[1:])]


def test_create_empty_collection_and_duplicate(client):
    r = client.post("/api/collections", json={"name": "  Frühstück "})
    assert r.json()["name"] == "Frühstück"
    assert colls(client) == {"Frühstück": 0}
    dup = client.post("/api/collections", json={"name": "frühstück"})
    assert dup.status_code == 409
    assert dup.json()["detail"] == "Die Sammlung „Frühstück“ gibt es schon"
    assert client.post("/api/collections", json={"name": " "}).json()["detail"] == "Ungültige Eingabe: Name"


def test_rename_collection_moves_recipes(client):
    cid = client.post("/api/collections", json={"name": "Mitag"}).json()["id"]
    rid = new_recipe(client, "Mitag")["id"]
    assert client.put(f"/api/collections/{cid}", json={"name": "Mittag"}).status_code == 200
    assert colls(client) == {"Mittag": 1}
    assert client.get(f"/api/recipes/{rid}").json()["collection"] == "Mittag"
    assert client.put(f"/api/collections/{cid}", json={"name": "MITTAG"}).status_code == 200  # case-only rename
    other = client.post("/api/collections", json={"name": "Abends"}).json()["id"]
    assert client.put(f"/api/collections/{other}", json={"name": "mittag"}).status_code == 409


def test_delete_collection_moves_recipes_to_default(client):
    cid = client.post("/api/collections", json={"name": "Abends"}).json()["id"]
    new_recipe(client, "Abends")
    new_recipe(client, "Abends")
    assert client.delete(f"/api/collections/{cid}").json() == {"moved": 2}
    assert colls(client) == {"Unsortiert": 2}


def test_default_collection_is_protected(client):
    new_recipe(client, "")
    default = client.get("/api/collections").json()[0]
    assert client.put(f"/api/collections/{default['id']}", json={"name": "X"}).status_code == 400
    assert client.delete(f"/api/collections/{default['id']}").status_code == 400
    assert client.delete("/api/collections/999").status_code == 404


def test_import_registers_collection(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    client.post("/api/recipes/import", json={"caption": "x", "collection": "Neu"})
    assert colls(client) == {"Neu": 1}


def test_init_db_registers_existing_collection_names(client, make_recipe):
    for name in ("B", "A", "B"):
        db.q("INSERT INTO recipes(title,servings,collection,ingredients,steps) VALUES('t',2,?,'[]','[]')", name)
    schema.init_db()
    assert list(colls(client)) == ["B", "A"]


# --- Ingredients: list and merge ----------------------------------------------------

GARLIC = ("Knoblauch", 1, "Stk.", "Obst & Gemüse")


def ingredient_names(client, rid):
    return [(i["name"], i.get("note"), i["category"]) for i in client.get(f"/api/recipes/{rid}").json()["ingredients"]]


def test_ingredients_list_counts_recipes_case_insensitive(client, make_recipe):
    make_recipe("A", ings=[GARLIC, ONION])
    make_recipe("B", ings=[("knoblauch", 2, "Stk.", "Sonstiges"), ("Knoblauch", 1, "TL", "Obst & Gemüse")])
    make_recipe("C", ings=[("Knoblauchzehen", 2, "Stk.", "Obst & Gemüse")])
    rows = {r["name"]: (r["recipes"], r["category"]) for r in client.get("/api/ingredients").json()}
    assert rows == {"Knoblauch": (2, "Obst & Gemüse"), "Zwiebel": (1, "Obst & Gemüse"), "Knoblauchzehen": (1, "Obst & Gemüse")}


def test_ingredients_list_empty(client):
    assert client.get("/api/ingredients").json() == []


def test_merge_renames_in_all_recipes_and_adopts_category(client, make_recipe):
    a = make_recipe("A", ings=[GARLIC, ONION])
    b = make_recipe("B", ings=[("Knoblauchzehen", 2, "Stk.", "Sonstiges")])
    c = make_recipe("C", ings=[("knoblauchzehe", 1, "Stk.", "Obst & Gemüse"), ("Zwiebel", 1, "Stk.", "Obst & Gemüse")])
    r = client.post("/api/ingredients/merge", json={"names": ["Knoblauchzehen", "Knoblauchzehe"], "target": "Knoblauch"})
    assert r.json() == {"recipes": 3}
    assert ingredient_names(client, b) == [("Knoblauch", None, "Obst & Gemüse")]
    assert ingredient_names(client, c)[0] == ("Knoblauch", None, "Obst & Gemüse")
    assert ingredient_names(client, a)[0] == ("Knoblauch", None, "Obst & Gemüse")
    assert [i["name"] for i in client.get("/api/ingredients").json()] == ["Knoblauch", "Zwiebel"]


def test_merge_keeps_variant_as_note(client):
    rid = client.post("/api/recipes", json={"title": "Dip", "servings": 2, "steps": ["Rühren"], "ingredients": [
        {"name": "Schmelzkäse light", "amount": 100, "unit": "g", "category": "Milch, Käse & Eier", "note": "zimmerwarm"},
        {"name": "Schmelzkäse", "amount": 50, "unit": "g", "category": "Milch, Käse & Eier"}]}).json()["id"]
    client.post("/api/ingredients/merge", json={"names": ["Schmelzkäse light"], "target": "Schmelzkäse"})
    assert ingredient_names(client, rid) == [("Schmelzkäse", "light, zimmerwarm", "Milch, Käse & Eier"),
                                             ("Schmelzkäse", None, "Milch, Käse & Eier")]


def test_merge_to_new_name_renames(client, make_recipe):
    rid = make_recipe("A", ings=[("Lauchzwiebeln", 2, "Stk.", "Obst & Gemüse")])
    client.post("/api/ingredients/merge", json={"names": ["Lauchzwiebeln"], "target": " Frühlingszwiebel "})
    assert ingredient_names(client, rid) == [("Frühlingszwiebel", None, "Obst & Gemüse")]


def test_merge_updates_shopping_list(client, make_recipe):
    for title, name in [("A", "Knoblauch"), ("B", "Knoblauchzehen")]:
        rid = make_recipe(title, ings=[(name, 2, "Stk.", "Obst & Gemüse")])
        client.post("/api/shopping/recipes", json={"recipe_id": rid})
    assert set(items(client)) == {"Knoblauch", "Knoblauchzehen"}
    client.post("/api/ingredients/merge", json={"names": ["Knoblauchzehen"], "target": "Knoblauch"})
    assert items(client) == {"Knoblauch": (4, "Stk.", 0)}


def test_merge_unknown_name_is_404(client, make_recipe):
    make_recipe("A", ings=[GARLIC])
    r = client.post("/api/ingredients/merge", json={"names": ["Ingwer"], "target": "Knoblauch"})
    assert (r.status_code, r.json()["detail"]) == (404, "Zutat nicht gefunden")


@pytest.mark.parametrize("body,field", [
    ({"names": [], "target": "Knoblauch"}, "Zutaten"),
    ({"names": ["Knoblauch"], "target": "  "}, "Neuer Name"),
])
def test_merge_validation_is_german(client, body, field):
    r = client.post("/api/ingredients/merge", json=body)
    assert (r.status_code, r.json()["detail"]) == (422, f"Ungültige Eingabe: {field}")


# --- Rating -------------------------------------------------------------------------

def test_new_recipe_is_unrated(client, make_recipe):
    rid = make_recipe("A", ings=[ONION])
    assert client.get(f"/api/recipes/{rid}").json()["rating"] is None
    assert client.get("/api/recipes").json()[0]["rating"] is None


def test_rate_and_unrate_recipe(client, make_recipe):
    rid = make_recipe("A", ings=[ONION])
    assert client.put(f"/api/recipes/{rid}/rating", json={"rating": 4}).json() == {"id": rid, "rating": 4}
    assert client.get(f"/api/recipes/{rid}").json()["rating"] == 4
    assert client.get("/api/recipes").json()[0]["rating"] == 4
    client.put(f"/api/recipes/{rid}/rating", json={"rating": None})
    assert client.get(f"/api/recipes/{rid}").json()["rating"] is None


def test_editing_a_recipe_keeps_its_rating(client, make_recipe):
    rid = make_recipe("A", ings=[ONION])
    client.put(f"/api/recipes/{rid}/rating", json={"rating": 5})
    r = client.get(f"/api/recipes/{rid}").json()
    body = {**{k: r[k] for k in ("title", "servings", "ingredients", "steps")}, "collection": "Unsortiert"}
    assert client.put(f"/api/recipes/{rid}", json={**body, "title": "B"}).status_code == 200
    assert client.get(f"/api/recipes/{rid}").json()["rating"] == 5


@pytest.mark.parametrize("rating", [0, 6, "gut"])
def test_rating_out_of_range_is_rejected_in_german(client, make_recipe, rating):
    rid = make_recipe("A", ings=[ONION])
    r = client.put(f"/api/recipes/{rid}/rating", json={"rating": rating})
    assert (r.status_code, r.json()["detail"]) == (422, "Ungültige Eingabe: Bewertung")


def test_rating_unknown_recipe_is_404(client):
    assert client.put("/api/recipes/999/rating", json={"rating": 3}).status_code == 404


def test_list_servings_can_be_changed(client, make_recipe):
    rid = make_recipe("Suppe", 2, [("Kartoffeln", 500, "g", "Obst & Gemüse")])
    pid = plan(client, rid)
    lid = client.post("/api/shopping/recipes", json={"plan_id": pid}).json()["id"]
    check(client, "Kartoffeln")

    assert client.put(f"/api/shopping/recipes/{lid}", json={"servings": 1}).status_code == 200
    shopping = client.get("/api/shopping").json()
    assert shopping["recipes"][0]["servings"] == 1
    assert [(i["amount"], i["checked"]) for i in shopping["items"]] == [(250, 1)]  # less needed: stays checked

    client.put(f"/api/shopping/recipes/{lid}", json={"servings": 4})
    assert items(client) == {"Kartoffeln": (1000, "g", 0)}  # more needed: unchecked
    assert client.get("/api/plan", params={"start": TODAY.isoformat()}).json()[0]["servings"] == 2  # plan unchanged


def test_list_servings_validation(client):
    r = client.put("/api/shopping/recipes/1", json={"servings": 0})
    assert r.status_code == 422 and "Portionen" in r.json()["detail"]
    r = client.put("/api/shopping/recipes/999", json={"servings": 2})
    assert r.status_code == 404 and r.json()["detail"] == "Rezept ist nicht auf der Einkaufsliste"


def test_shopping_items_carry_ingredient_notes(client):
    rid = client.post("/api/recipes", json={"title": "Nudeln", "servings": 2, "collection": "Unsortiert", "steps": ["Kochen"],
                                            "ingredients": [{"name": "Schmelzkäse", "amount": 100, "unit": "g", "note": "light"}]}).json()["id"]
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    assert [(i["name"], i["note"]) for i in client.get("/api/shopping").json()["items"]] == [("Schmelzkäse", "light")]


def test_to_taste_survives_merging_ingredients(client, make_recipe):
    """One recipe wants 1 Bund, another "Glatte Petersilie" to taste: after merging the names the list row
    still says so (it used to show only "1 Bund")."""
    for title, ing in (("Tabouleh", ("Petersilie", 1, "Bund", "Obst & Gemüse")),
                       ("Suppe", ("Glatte Petersilie", None, "Bund", "Obst & Gemüse"))):
        client.post("/api/shopping/recipes", json={"recipe_id": make_recipe(title, ings=[ing])})
    client.post("/api/ingredients/merge", json={"names": ["Glatte Petersilie"], "target": "Petersilie"})
    items = client.get("/api/shopping").json()["items"]
    assert [(i["name"], i["amount"], i["unit"], i["to_taste"]) for i in items] == [("Petersilie", 1, "Bund", 1)]


JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100


def test_photo_upload_replace_and_remove(client, make_recipe):
    rid = make_recipe("Suppe")
    r = client.put(f"/api/recipes/{rid}/photo", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200
    url = r.json()["thumbnail"]
    assert url.startswith(f"thumbs/{rid}.jpg?v=")
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"] == url
    assert Path(config.THUMBS, f"{rid}.jpg").read_bytes() == JPEG  # served under /thumbs (tests use a temp dir)

    url2 = client.put(f"/api/recipes/{rid}/photo", content=JPEG + b"x", headers={"Content-Type": "image/jpeg"}).json()["thumbnail"]
    assert url2 != url  # new URL, so phones don't show the cached old picture

    assert client.delete(f"/api/recipes/{rid}/photo").json() == {"thumbnail": None}
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"] is None
    assert not os.path.exists(f"{config.THUMBS}/{rid}.jpg")


def test_photo_validation(client, make_recipe, monkeypatch):
    rid = make_recipe("Suppe")
    r = client.put(f"/api/recipes/{rid}/photo", content=b"<html>", headers={"Content-Type": "image/jpeg"})
    assert (r.status_code, r.json()["detail"]) == (415, "Das Foto muss ein JPEG-Bild sein.")
    monkeypatch.setattr(config, "PHOTO_MAX_BYTES", 10)
    r = client.put(f"/api/recipes/{rid}/photo", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert (r.status_code, r.json()["detail"]) == (413, "Das Foto ist zu groß (höchstens 5 MB).")
    assert client.put("/api/recipes/999/photo", content=JPEG).status_code == 404
    assert client.delete("/api/recipes/999/photo").status_code == 404


def test_a_photo_for_a_recipe_deleted_meanwhile_is_not_stored(client, make_recipe, monkeypatch):
    """BUG-148: deleted while its photo was uploaded: 404, and the picture doesn't stay behind for good."""
    rid, store = make_recipe("Suppe"), recipe_routes.store_photo

    def delete_first(*a):
        assert client.delete(f"/api/recipes/{rid}").json() == {"ok": True}
        return store(*a)
    monkeypatch.setattr(recipe_routes, "store_photo", delete_first)
    r = client.put(f"/api/recipes/{rid}/photo", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert (r.status_code, r.json().get("detail")) == (404, "Rezept nicht gefunden")
    assert not os.path.exists(f"{config.THUMBS}/{rid}.jpg")


def test_an_imported_recipe_deleted_while_its_picture_loads_leaves_none(client, monkeypatch, claude_key):
    """BUG-148: the same while an import downloads the picture; the import itself ends as usual."""
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {**FAKE_RECIPE, "thumbnail": "https://cdn.example/a.jpg"})

    def delete_meanwhile(url):
        [r] = client.get("/api/recipes").json()
        client.delete(f"/api/recipes/{r['id']}")
        return JPEG
    monkeypatch.setattr(importer, "fetch_image", delete_meanwhile)
    r = client.post("/api/recipes/import", json={"caption": "Text"})
    assert r.status_code == 200, r.text
    assert not os.path.exists(f"{config.THUMBS}/{r.json()['id']}.jpg")


def test_an_own_photo_saved_while_the_imports_picture_loads_stays(client, monkeypatch, claude_key):
    """BUG-164: the recipe is in the list while its picture loads; the import's replaced a photo saved meanwhile."""
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {**FAKE_RECIPE, "thumbnail": "https://cdn.example/a.jpg"})
    saved = []

    def photo_meanwhile(url):
        [r] = client.get("/api/recipes").json()
        saved.append(client.put(f"/api/recipes/{r['id']}/photo", content=JPEG + b"own").json()["thumbnail"])
        return JPEG
    monkeypatch.setattr(importer, "fetch_image", photo_meanwhile)
    rid = client.post("/api/recipes/import", json={"caption": "Text"}).json()["id"]
    assert Path(config.THUMBS, f"{rid}.jpg").read_bytes() == JPEG + b"own"
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"] == saved[0]


def test_removing_a_photo_keeps_one_saved_meanwhile(client, make_recipe, monkeypatch):
    """BUG-151: the file was removed after the row was free again, so a photo saved in between lost its file."""
    rid, remove = make_recipe("Suppe"), os.remove
    client.put(f"/api/recipes/{rid}/photo", content=JPEG)
    new = threading.Thread(target=lambda: client.put(f"/api/recipes/{rid}/photo", content=JPEG + b"new"))

    def save_first(path):
        monkeypatch.setattr(recipe_routes.os, "remove", remove)
        new.start()
        new.join(0.5)  # done by then, unless it has to wait for the removal
        remove(path)
    monkeypatch.setattr(recipe_routes.os, "remove", save_first)
    assert client.delete(f"/api/recipes/{rid}/photo").json() == {"thumbnail": None}
    new.join(10)
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"].startswith(f"thumbs/{rid}.jpg?v=")
    assert Path(config.THUMBS, f"{rid}.jpg").exists()
    assert Path(config.THUMBS, f"{rid}.jpg").read_bytes() == JPEG + b"new"


def test_a_photo_is_cut_off_at_the_limit_without_its_length(client, make_recipe, monkeypatch):
    """Sent in pieces without Content-Length: reading stops at the limit (review MP-7)."""
    rid = make_recipe("Suppe")
    monkeypatch.setattr(config, "PHOTO_MAX_BYTES", 10)
    r = client.put(f"/api/recipes/{rid}/photo", content=iter([JPEG, b"x" * 20, b"never read"]))
    assert r.status_code == 413
    monkeypatch.setattr(config, "PHOTO_MAX_BYTES", 5 * 1024 * 1024)
    assert client.put(f"/api/recipes/{rid}/photo", content=iter([JPEG[:4], JPEG[4:]])).status_code == 200


def test_editor_save_keeps_own_photo(client, make_recipe):
    rid = make_recipe("Suppe")
    url = client.put(f"/api/recipes/{rid}/photo", content=JPEG, headers={"Content-Type": "image/jpeg"}).json()["thumbnail"]
    client.put(f"/api/recipes/{rid}", json={"title": "Suppe 2", "servings": 2, "collection": "Unsortiert", "ingredients": [], "steps": []})
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"] == url


def test_recipes_carry_last_cooked_day(client, make_recipe):
    soup, salad, cake = make_recipe("Suppe"), make_recipe("Salat"), make_recipe("Kuchen")
    plan(client, soup, TODAY - timedelta(days=10))
    plan(client, soup, TODAY - timedelta(days=3))
    plan(client, soup, TODAY + timedelta(days=2))  # planned, not cooked yet
    plan(client, salad, TODAY)
    plan(client, cake, TODAY + timedelta(days=1))
    last = {r["title"]: r["last_cooked"] for r in client.get("/api/recipes").json()}
    assert last == {"Suppe": (TODAY - timedelta(days=3)).isoformat(), "Salat": TODAY.isoformat(), "Kuchen": None}


def test_ingredient_suggestions(client, make_recipe):
    make_recipe("A", 2, [("Zwiebel", 1, "Stk.", "Obst & Gemüse"), ("Salz", None, None, "Gewürze, Öle & Soßen")])
    make_recipe("B", 2, [("Zwiebeln", 2, "Stk.", "Obst & Gemüse"), ("zwiebel", 1, "Stk.", "Obst & Gemüse")])
    make_recipe("C", 2, [("Zwiebel", 1, "Stk.", "Obst & Gemüse")])
    assert client.get("/api/ingredients/suggestions").json() == [{"names": ["Zwiebel", "Zwiebeln"], "target": "Zwiebel"}]


# --- Background import, duplicates, warnings (decision 0026) ----------------------

def test_background_import_job(client, monkeypatch, claude_key):
    answered = threading.Event()

    def import_one(*a, **k):
        answered.wait(10)  # a quick import could be done before the answer reads the job (BUG-157)
        return {**FAKE_RECIPE, "warnings": ["Nur 2 Zutaten erkannt, bitte prüfen."]}
    monkeypatch.setattr(importer, "import_one", import_one)
    job = client.post("/api/imports", json={"url": "https://example.com/suppe", "collection": "Mittag"}).json()
    assert job["status"] == "running" and job["url"] == "https://example.com/suppe"
    answered.set()
    state.import_jobs.join()
    [done] = [j for j in client.get("/api/imports").json() if j["id"] == job["id"]]
    assert (done["status"], done["title"], done["warnings"]) == ("done", "Suppe", ["Nur 2 Zutaten erkannt, bitte prüfen."])
    assert client.get(f"/api/recipes/{done['recipe_id']}").json()["collection"] == "Mittag"
    client.delete(f"/api/imports/{job['id']}")
    assert all(j["id"] != job["id"] for j in client.get("/api/imports").json())


def test_failed_background_import_keeps_the_message(client, monkeypatch, claude_key):
    def fail(*a, **k):
        raise RuntimeError("Seite nicht abrufbar: 404")
    monkeypatch.setattr(importer, "import_one", fail)
    job = client.post("/api/imports", json={"url": "https://example.com/weg"}).json()
    state.import_jobs.join()
    [failed] = [j for j in client.get("/api/imports").json() if j["id"] == job["id"]]
    assert (failed["status"], failed["error"], failed["recipe_id"]) == ("failed", "Seite nicht abrufbar: 404", None)


def test_a_technical_import_error_is_shown_short_and_logged(client, monkeypatch, caplog, claude_key):
    """Review SEC-10: text that isn't the app's own German message (a library's, English, naming internals)
    stays in the log; the job and the synchronous import show a short German note."""
    def fail(*a, **k):
        raise KeyError("ingredients at /app/importer.py")
    monkeypatch.setattr(importer, "import_one", fail)
    job = client.post("/api/imports", json={"url": "https://example.com/kaputt"}).json()
    state.import_jobs.join()
    [failed] = [j for j in client.get("/api/imports").json() if j["id"] == job["id"]]
    assert failed["error"] == claude.UNEXPECTED
    r = client.post("/api/recipes/import", json={"caption": "Suppe"})
    assert (r.status_code, r.json()["detail"]) == (422, claude.UNEXPECTED)
    assert "/app/importer.py" in caplog.text


def test_import_needs_link_or_text(client):
    assert client.post("/api/imports", json={}).status_code == 400


def test_duplicate_link_is_reported(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda url, *a, **k: {**FAKE_RECIPE, "source_url": url})
    client.post("/api/recipes/import", json={"url": "https://www.instagram.com/reel/ABC123/?igsh=x"})
    for endpoint in ("/api/imports", "/api/recipes/import"):
        r = client.post(endpoint, json={"url": "https://instagram.com/p/ABC123/"})
        assert r.status_code == 409
        assert r.json()["detail"] == "Dieser Link ist schon als „Suppe“ gespeichert."
    assert client.post("/api/recipes/import", json={"url": "https://instagram.com/p/ABC123/", "force": True}).status_code == 200
    assert client.post("/api/recipes/import", json={"url": "https://instagram.com/p/OTHER/"}).status_code == 200


def test_import_returns_warnings_and_keeps_the_redirect_target(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {
        **FAKE_RECIPE, "source_url": "https://example.com/neu", "warnings": ["Der Link wurde weitergeleitet"]})
    r = client.post("/api/recipes/import", json={"url": "https://example.com/alt"}).json()
    assert r["warnings"] == ["Der Link wurde weitergeleitet"]
    assert client.get(f"/api/recipes/{r['id']}").json()["source_url"] == "https://example.com/neu"


# --- Preparation hints and tags ----------------------------------------------------

def manual(**extra):
    return {"title": "Salat", "servings": 2, "steps": ["Mischen"], "seasons": [],
            "ingredients": [{"name": "Gurke", "amount": 1, "unit": "Stk.", "note": "Bio", "prep": "gewürfelt", "category": "Obst & Gemüse"}],
            **extra}


def test_preparation_hint_is_stored_but_not_on_the_list(client):
    rid = client.post("/api/recipes", json=manual()).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["ingredients"][0]["prep"] == "gewürfelt"
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    [item] = client.get("/api/shopping").json()["items"]
    assert (item["name"], item["note"]) == ("Gurke", "Bio")


def test_tags(client):
    rid = client.post("/api/recipes", json=manual(tags=["schnell", " Vegetarisch ", "Schnell", ""])).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["tags"] == ["schnell", "Vegetarisch"]
    client.put(f"/api/recipes/{rid}", json=manual())  # without tags: kept
    assert client.get(f"/api/recipes/{rid}").json()["tags"] == ["schnell", "Vegetarisch"]
    client.put(f"/api/recipes/{rid}", json=manual(tags=["Sommer"]))
    assert client.get(f"/api/recipes/{rid}").json()["tags"] == ["Sommer"]
    assert client.get("/api/recipes").json()[0]["tags"] == ["Sommer"]


# --- Planning several days, meal prep, move, copy (decision 0028) ------------------

def plan_entries(client, start=TODAY, days=14):
    return client.get(f"/api/plan?start={start.isoformat()}&days={days}").json()


def test_plan_several_days(client, make_recipe):
    rid = make_recipe(servings=4, ings=[ONION])
    days = [TODAY + timedelta(days=d) for d in (2, 0)]
    r = client.post("/api/plan", json={"days": [d.isoformat() for d in days], "recipe_id": rid, "servings": 2}).json()
    assert len(r["ids"]) == 2 and r["id"] == r["ids"][0]
    entries = plan_entries(client)
    assert [(e["day"], e["servings"], e["leftover_of"]) for e in entries] == [
        (TODAY.isoformat(), 2, None), ((TODAY + timedelta(days=2)).isoformat(), 2, None)]
    assert client.post("/api/plan", json={"days": [], "recipe_id": rid}).status_code == 400


def test_meal_prep_cooks_once_and_shops_once(client, make_recipe):
    rid = make_recipe(servings=2, ings=[ONION])
    days = [(TODAY + timedelta(days=d)).isoformat() for d in range(3)]
    ids = client.post("/api/plan", json={"days": days, "recipe_id": rid, "servings": 6, "meal_prep": True}).json()["ids"]
    cook, *rest = plan_entries(client)
    assert (cook["id"], cook["servings"], cook["leftover_of"], cook["eats"]) == (ids[0], 6, None, 2)  # no household: even
    assert [(e["leftover_of"], e["leftover_day"], e["servings"], e["eats"]) for e in rest] == [(ids[0], days[0], 2, 2)] * 2

    assert client.post("/api/shopping/recipes/range", json={"start": days[0], "end": (TODAY + timedelta(days=7)).isoformat()}).json()["added"] == 1
    assert items(client) == {"Zwiebel": (3, "Stk.", 0)}  # 6 servings of a 2-servings recipe with 1 onion
    r = client.post("/api/shopping/recipes", json={"plan_id": ids[1]})
    assert r.status_code == 400 and "Reste" in r.json()["detail"]


def test_deleting_the_cook_day_turns_leftovers_into_meals(client, make_recipe):
    rid = make_recipe()
    days = [(TODAY + timedelta(days=d)).isoformat() for d in range(2)]
    ids = client.post("/api/plan", json={"days": days, "recipe_id": rid, "meal_prep": True}).json()["ids"]
    client.delete(f"/api/plan/{ids[0]}")
    [left] = plan_entries(client)
    assert (left["id"], left["leftover_of"]) == (ids[1], None)


def test_removing_a_planned_meal_answers_its_list_recipe_for_undo(client, make_recipe):
    """BUG-088: with the servings and the choice of the list; put back with the new plan id, the list is as before."""
    rid = make_recipe("Chili", 2, [ONION, FLOUR])
    pid, other = plan(client, rid, servings=2), plan(client, make_recipe("Brot", 2, [FLOUR]))
    lid = client.post("/api/shopping/recipes", json={"plan_id": pid, "excluded": ["Mehl"]}).json()["id"]
    client.put(f"/api/shopping/recipes/{lid}", json={"servings": 4})
    before = items(client)
    assert client.delete(f"/api/plan/{other}").json()["recipes"] == []  # it wasn't on the list
    [removed] = client.delete(f"/api/plan/{pid}").json()["recipes"]
    assert removed == {"plan_id": pid, "recipe_id": rid, "servings": 4, "excluded": ["mehl"]}
    assert items(client) == {}
    again = plan(client, rid, servings=2)
    client.post("/api/shopping/restore", json={"recipes": [{**removed, "plan_id": again}]})
    assert items(client) == before == {"Zwiebel": (2, "Stk.", 0)}


def ticked(client):
    """{name: (amount, ticked, hidden by "Erledigte entfernen")} of the derived items."""
    return {r["name"]: (r["amount"], r["checked"], r["cleared"])
            for r in db.q("SELECT name,amount,checked,cleared FROM shopping WHERE manual=0")}


def undo_removal(client, rid, removed):
    again = plan(client, rid)
    body = {"recipes": [{**r, "plan_id": again} for r in removed["recipes"]], "items": removed["items"]}
    assert client.post("/api/shopping/restore", json=body).status_code == 200


def chili_and_soup(client, make_recipe):
    """Chili (onions, flour, milk, planned) and a soup (onions, flour) on the list, onions, flour and milk ticked, the
    milk hidden; → (the chili's recipe id, its plan id)."""
    rid = make_recipe("Chili", 2, [ONION, FLOUR, MILK, ("Bohnen", 1, "Dose", "Konserven")])
    pid, soup = plan(client, rid), plan(client, make_recipe("Suppe", 2, [ONION, ("Brühe", 1, "l", "Sonstiges")]))
    for p in (pid, soup):
        client.post("/api/shopping/recipes", json={"plan_id": p})
    check(client, "Milch")
    client.delete("/api/shopping/checked")
    for name in ("Zwiebel", "Mehl", "Brühe"):
        check(client, name)
    return rid, pid


def test_undoing_the_removal_of_a_meal_brings_back_its_ticks(client, make_recipe):
    """BUG-171: gone with the meal (flour, the hidden milk), or still needed by the soup, but less of it (onions: more
    again after the undo). What the removal didn't touch isn't answered."""
    rid, pid = chili_and_soup(client, make_recipe)
    before = ticked(client)
    assert before == {"Zwiebel": (2, 1, 0), "Mehl": (500, 1, 0), "Milch": (1000, 1, 1), "Bohnen": (1, 0, 0), "Brühe": (1000, 1, 0)}
    removed = client.delete(f"/api/plan/{pid}").json()
    assert {(i["name"], i["checked"], i["cleared"]) for i in removed["items"]} == {("Zwiebel", 1, 0), ("Mehl", 1, 0), ("Milch", 1, 1)}
    assert ticked(client) == {"Zwiebel": (1, 1, 0), "Brühe": (1000, 1, 0)}
    undo_removal(client, rid, removed)
    assert ticked(client) == before


def test_undoing_the_removal_of_a_meal_keeps_ticks_changed_meanwhile(client, make_recipe):
    """BUG-171: another phone unticked the onions and the stock, and put on a recipe that needs more flour, before
    the undo: all three stay open. The milk nobody touched is ticked again."""
    rid, pid = chili_and_soup(client, make_recipe)
    removed = client.delete(f"/api/plan/{pid}").json()
    check(client, "Zwiebel", False)
    check(client, "Brühe", False)
    client.post("/api/shopping/recipes", json={"recipe_id": make_recipe("Brot", 2, [FLOUR])})
    undo_removal(client, rid, removed)
    assert ticked(client) == {"Zwiebel": (2, 0, 0), "Mehl": (1000, 0, 0), "Milch": (1000, 1, 1), "Bohnen": (1, 0, 0),
                              "Brühe": (1000, 0, 0)}


def test_undoing_the_removal_of_a_meal_keeps_bought_items_hidden(client, make_recipe):
    """BUG-171: another phone cleared the ticked onions away meanwhile: they were bought for both, and stay hidden."""
    rid, pid = chili_and_soup(client, make_recipe)
    removed = client.delete(f"/api/plan/{pid}").json()
    client.delete("/api/shopping/checked")
    undo_removal(client, rid, removed)
    assert ticked(client)["Zwiebel"] == (2, 1, 1)


def long_notes(client):
    """Two recipes whose „Tomaten“ have different notes of 125 characters each; → their ids."""
    return [client.post("/api/recipes", json={"title": title, "servings": 2, "ingredients": [
        {"name": "Tomaten", "amount": 200, "unit": "g", "note": title * 25}]}).json()["id"] for title in ("Chili", "Suppe")]


def test_undoing_the_removal_of_a_meal_with_long_notes(client):
    """BUG-171: the list joins the notes of both recipes (over 200 characters); the undo needs only the item's state."""
    chili, soup = long_notes(client)
    pid = plan(client, chili)
    for p in (pid, plan(client, soup)):
        client.post("/api/shopping/recipes", json={"plan_id": p})
    check(client, "Tomaten")
    removed = client.delete(f"/api/plan/{pid}").json()
    assert removed["items"] == [{"name": "Tomaten", "unit": "g", "checked": 1, "cleared": 0, "if_gone": True}]
    undo_removal(client, chili, removed)
    assert ticked(client) == {"Tomaten": (400, 1, 0)}


@pytest.mark.parametrize("undo", ["Liste leeren", "Von der Liste nehmen"])
def test_an_item_with_long_joined_notes_can_be_put_back(client, undo):
    """BUG-194: the app joins the notes of all recipes itself, so it takes them back however long they are."""
    lids = [client.post("/api/shopping/recipes", json={"recipe_id": rid}).json()["id"] for rid in long_notes(client)]
    check(client, "Tomaten")
    client.put("/api/shopping/item", json={"name": "Tomaten", "amount": 500, "unit": "g"})  # by hand now, with the notes
    before = client.get("/api/shopping").json()["items"]
    assert len(before[0]["note"]) > 200
    removed = client.delete("/api/shopping" if undo == "Liste leeren" else f"/api/shopping/recipes/{lids[0]}").json()
    r = client.post("/api/shopping/restore", json=removed)
    assert (r.status_code, r.json()) == (200, {"ok": True})
    after = client.get("/api/shopping").json()["items"]
    assert [{**i, "id": None} for i in after] == [{**i, "id": None} for i in before]
    assert ticked(client) == {"Tomaten": (400, 1, 1)}


def test_a_backup_with_long_texts_the_app_wrote_can_be_restored(client):
    """BUG-194: the joined notes; the estimate of an ingredient with a long name; a left-off name that gets longer
    as a key (ß becomes ss)."""
    rid = long_notes(client)[0]
    street = "Weißkohl " * 11  # 98 characters, 109 as a key
    long_name = "Tomaten " * 20
    other = client.post("/api/recipes", json={"title": "Eintopf", "servings": 2, "ingredients": [
        {"name": street, "amount": 1, "unit": "g"}, {"name": long_name, "amount": 1, "unit": "g"},
        {"name": "Tomaten", "amount": 1, "unit": "g", "note": "Eintopf" * 20}]}).json()["id"]
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    client.post("/api/shopping/recipes", json={"recipe_id": other, "excluded": [street]})
    nutrition.store_estimates([{"name": long_name.strip(), "units": ["g"]}], {})
    backup = client.get("/api/backup").json()
    before = shopping_state(client)
    for table in ("shopping", "shopping_recipes", "recipes", "ingredient_estimates"):
        db.q(f"DELETE FROM {table}")
    r = client.post("/api/backup", json=backup)
    assert (r.status_code, r.json()) == (200, {"added": 3, "skipped": 0, "planned": 0})
    assert shopping_state(client)[1] == before[1]
    assert [r["excluded"] for r in client.get("/api/shopping").json()["recipes"]] == [[], [street.strip().casefold()]]
    assert [e["name"] for e in db.q("SELECT name FROM ingredient_estimates")] == [long_name.strip()]


def test_a_meal_becomes_the_leftovers_of_a_cook_day_again(client, make_recipe):
    """BUG-004: the undo of removing a cook day links its former leftover days again, keeping their ids."""
    rid = make_recipe()
    day = [TODAY + timedelta(days=d) for d in range(3)]
    old_cook, left = client.post("/api/plan", json={"days": [d.isoformat() for d in day[1:3]], "recipe_id": rid,
                                                    "meal_prep": True}).json()["ids"]
    assert client.delete(f"/api/plan/{old_cook}").json()["leftovers"] == [left]
    cook = plan(client, rid, day=day[1])
    assert client.put(f"/api/plan/{left}", json={"leftover_of": cook}).status_code == 200
    entry = next(e for e in plan_entries(client) if e["id"] == left)
    assert (entry["leftover_of"], entry["leftover_day"]) == (cook, day[1].isoformat())

    early = plan(client, rid, day=day[0])
    r = client.put(f"/api/plan/{early}", json={"leftover_of": cook})
    assert (r.status_code, r.json()["detail"]) == (409, "Reste können nicht vor ihrem Kochtag liegen.")
    late = plan(client, rid, day=day[2])
    for pid, target in ((late, left), (late, 999), (late, late), (cook, late)):  # a leftover day, none, itself; a cook day stays one
        r = client.put(f"/api/plan/{pid}", json={"leftover_of": target})
        assert (r.status_code, r.json()["detail"]) == (400, "Kochtag für die Reste nicht gefunden")

    other = plan(client, make_recipe(title="Anderes"), day=day[0])  # another recipe's cook day, an entry without recipe
    pizza = client.post("/api/plan", json={"day": day[0].isoformat(), "title": "Pizza"}).json()["id"]
    for target in (other, pizza):
        r = client.put(f"/api/plan/{late}", json={"leftover_of": target})
        assert (r.status_code, r.json()["detail"]) == (400, "Kochtag für die Reste nicht gefunden")
        r = client.post("/api/plan", json={"day": day[2].isoformat(), "recipe_id": rid, "leftover_of": target})
        assert (r.status_code, r.json()["detail"]) == (400, "Kochtag für die Reste nicht gefunden")
    assert next(e for e in plan_entries(client) if e["id"] == late)["leftover_of"] is None


def test_a_listed_meal_that_becomes_leftovers_leaves_the_list(client, make_recipe):
    """BUG-004: leftovers aren't bought; a meal on the list that is linked to a cook day again comes off it."""
    rid = make_recipe(servings=2, ings=[ONION])
    cook, meal = plan(client, rid), plan(client, rid, day=TODAY + timedelta(days=1))
    client.post("/api/shopping/recipes/range", json={"start": TODAY.isoformat(), "end": (TODAY + timedelta(days=7)).isoformat()})
    assert len(client.get("/api/shopping").json()["recipes"]) == 2
    assert client.put(f"/api/plan/{meal}", json={"leftover_of": cook}).status_code == 200
    assert [r["plan_id"] for r in client.get("/api/shopping").json()["recipes"]] == [cook]
    assert next(e for e in plan_entries(client) if e["id"] == meal)["list_id"] is None


def test_move_plan_entry(client, make_recipe):
    pid = plan(client, make_recipe())
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    assert client.put(f"/api/plan/{pid}", json={"day": tomorrow, "servings": 5}).status_code == 200
    [e] = plan_entries(client)
    assert (e["day"], e["servings"]) == (tomorrow, 5)
    assert client.put("/api/plan/999", json={"day": tomorrow}).status_code == 404


def test_leftovers_stay_on_or_after_their_cook_day(client, make_recipe):
    """Review BE-7: neither a leftover day moved before its cook day nor the cook day moved after its leftovers."""
    rid = make_recipe()
    day = [(TODAY + timedelta(days=d)).isoformat() for d in range(4)]
    cook, left = client.post("/api/plan", json={"days": day[1:3], "recipe_id": rid, "meal_prep": True}).json()["ids"]
    r = client.put(f"/api/plan/{left}", json={"day": day[0]})
    assert (r.status_code, r.json()["detail"]) == (409, "Reste können nicht vor ihrem Kochtag liegen.")
    r = client.put(f"/api/plan/{cook}", json={"day": day[3]})
    assert r.status_code == 409 and "nach seinen Resten" in r.json()["detail"]
    assert [e["day"] for e in plan_entries(client)] == day[1:3]  # nothing moved
    assert client.put(f"/api/plan/{left}", json={"day": day[1]}).status_code == 200  # the same day: lunch, then dinner
    assert client.put(f"/api/plan/{cook}", json={"day": day[0]}).status_code == 200  # earlier is fine
    assert client.put(f"/api/plan/{left}", json={"day": day[3]}).status_code == 200  # later too
    r = client.post("/api/plan", json={"days": [day[0]], "recipe_id": rid, "leftover_of": left})
    assert r.status_code == 400  # a leftover day isn't a cook day
    r = client.post("/api/plan", json={"days": [(TODAY - timedelta(days=1)).isoformat()], "recipe_id": rid, "leftover_of": cook})
    assert (r.status_code, r.json()["detail"]) == (409, "Reste können nicht vor ihrem Kochtag liegen.")


def test_leftovers_planned_afterwards_link_to_the_cook_day_and_buy_nothing(client, make_recipe):
    """Feature 0009, AC-4, AC-6, AC-7: the request of "Reste einplanen": more than the cook day has left over is fine,
    its servings and the list stay, and removing the entry (undo) restores everything."""
    rid = make_recipe("Chili", servings=3, ings=[ONION])
    cook = plan(client, rid, servings=3)
    client.post("/api/shopping/recipes", json={"plan_id": cook})
    shopping, before = client.get("/api/shopping").json(), plan_entries(client)
    day = (TODAY + timedelta(days=1)).isoformat()
    new = client.post("/api/plan", json={"days": [day], "recipe_id": rid, "servings": 3, "meal": "Mittag", "leftover_of": cook}).json()["id"]
    first, left = plan_entries(client)
    assert (first["id"], first["servings"], first["eats"]) == (cook, 3, 0)
    assert (left["id"], left["day"], left["servings"], left["meal"], left["leftover_of"], left["leftover_day"], left["list_id"]) == (
        new, day, 3, "Mittag", cook, TODAY.isoformat(), None)
    assert client.get("/api/shopping").json() == shopping
    week = {"start": TODAY.isoformat(), "end": (TODAY + timedelta(days=7)).isoformat()}
    assert client.post("/api/shopping/recipes/range", json=week).json()["added"] == 0
    assert client.get("/api/shopping").json() == shopping
    assert client.delete(f"/api/plan/{new}").json()["leftovers"] == []
    assert plan_entries(client) == before
    assert client.get("/api/shopping").json() == shopping


def test_a_leftover_day_knows_whether_its_cook_day_is_on_the_list(client, make_recipe):
    """BUG-087: also when the cook day is before the range asked for; leftover_list_id is its shopping_recipes id."""
    rid, tomorrow = make_recipe(ings=[ONION]), TODAY + timedelta(days=1)
    cook = plan(client, rid, servings=4)
    left = client.post("/api/plan", json={"day": tomorrow.isoformat(), "recipe_id": rid, "servings": 1, "leftover_of": cook}).json()["id"]

    def week():
        return [(e["id"], e["list_id"], e["leftover_list_id"]) for e in plan_entries(client, tomorrow, 7)]
    assert week() == [(left, None, None)]
    lid = client.post("/api/shopping/recipes", json={"plan_id": cook}).json()["id"]
    assert week() == [(left, None, lid)]
    assert [(e["id"], e["list_id"], e["leftover_list_id"]) for e in plan_entries(client)] == [(cook, lid, None), (left, None, lid)]


def test_copy_week_keeps_meal_prep(client, make_recipe):
    a, b = make_recipe("A"), make_recipe("B")
    monday = TODAY - timedelta(days=TODAY.weekday())
    plan(client, a, monday)
    ids = client.post("/api/plan", json={"days": [(monday + timedelta(days=d)).isoformat() for d in (2, 3)],
                                          "recipe_id": b, "meal_prep": True}).json()["ids"]
    plan(client, a, monday + timedelta(days=7))  # next week isn't copied
    next_monday = monday + timedelta(days=7)
    copy = client.post("/api/plan/copy", json={"source": monday.isoformat(), "target": next_monday.isoformat()}).json()
    assert copy["added"] == 3 and len(copy["ids"]) == 3
    copied = [e for e in plan_entries(client, next_monday, 7)]
    assert [(e["title"], e["day"]) for e in copied] == [
        ("A", next_monday.isoformat()), ("A", next_monday.isoformat()),
        ("B", (next_monday + timedelta(days=2)).isoformat()), ("B", (next_monday + timedelta(days=3)).isoformat())]
    cook, left = copied[2], copied[3]
    assert left["leftover_of"] == cook["id"] and cook["id"] not in ids
    assert client.post("/api/plan/copy", json={"source": monday.isoformat(), "target": monday.isoformat()}).status_code == 400


def test_plan_suggestions(client, make_recipe):
    good, bad, planned, recent, fresh = (make_recipe(t) for t in ("Gut", "Schlecht", "Geplant", "Neulich", "Neu"))
    client.put(f"/api/recipes/{good}/rating", json={"rating": 5})
    client.put(f"/api/recipes/{bad}/rating", json={"rating": 1})
    plan(client, good, TODAY - timedelta(days=40))
    plan(client, planned, TODAY + timedelta(days=2))
    plan(client, recent, TODAY - timedelta(days=3))
    r = client.get(f"/api/plan/suggestions?start={TODAY.isoformat()}").json()
    assert [s["title"] for s in r] == ["Gut", "Neu", "Schlecht"]
    assert r[0]["last_cooked"] == (TODAY - timedelta(days=40)).isoformat() and r[1]["last_cooked"] is None
    assert len(client.get(f"/api/plan/suggestions?start={TODAY.isoformat()}&limit=1").json()) == 1


# --- Check dialog: left-off ingredients, pantry (decision 0027) --------------------

SALT = ("Salz", None, None, "Gewürze")


def test_excluded_ingredients_stay_off_the_list(client, make_recipe):
    rid = make_recipe(ings=[ONION, SALT, MILK])
    lid = client.post("/api/shopping/recipes", json={"recipe_id": rid, "excluded": ["salz", "Milch"]}).json()["id"]
    assert set(items(client)) == {"Zwiebel"}
    assert client.get("/api/shopping").json()["recipes"][0]["excluded"] == ["salz", "milch"]
    client.put(f"/api/shopping/recipes/{lid}", json={"excluded": ["Salz"]})
    assert set(items(client)) == {"Zwiebel", "Milch"}
    client.put(f"/api/shopping/recipes/{lid}", json={"servings": 4})  # servings only: exclusions kept
    assert items(client)["Zwiebel"] == (2, "Stk.", 0) and "Salz" not in items(client)


def test_pantry_staples_are_left_off_by_default(client, make_recipe):
    assert client.put("/api/pantry", json={"name": "Salz", "have": True}).json() == ["Salz"]
    client.put("/api/pantry", json={"name": "Olivenöl", "have": True})
    assert client.get("/api/pantry").json() == ["Olivenöl", "Salz"]
    rid = make_recipe(ings=[ONION, SALT])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    shop = client.get("/api/shopping").json()
    assert [i["name"] for i in shop["items"]] == ["Zwiebel"]
    assert shop["pantry"] == ["Salz"]  # reminder: check it at home

    client.post("/api/shopping/recipes", json={"recipe_id": rid, "excluded": []})  # ticked in the dialog
    assert set(items(client)) == {"Zwiebel", "Salz"}
    client.put("/api/pantry", json={"name": "salz", "have": False})
    assert client.get("/api/pantry").json() == ["Olivenöl"]


def test_week_to_list_leaves_pantry_staples_off(client, make_recipe):
    client.put("/api/pantry", json={"name": "Salz", "have": True})
    plan(client, make_recipe(ings=[ONION, SALT]))
    client.post("/api/shopping/recipes/range", json={"start": TODAY.isoformat(), "end": (TODAY + timedelta(days=1)).isoformat()})
    assert set(items(client)) == {"Zwiebel"}


# --- Backup file -------------------------------------------------------------------

def test_backup_round_trip(client, tmp_path):
    rid = client.post("/api/recipes", json=manual(tags=["Sommer"], source_url="https://example.com/salat")).json()["id"]
    client.put(f"/api/recipes/{rid}/rating", json={"rating": 4})
    client.put(f"/api/recipes/{rid}/photo", content=b"\xff\xd8\xff photo", headers={"Content-Type": "image/jpeg"})
    client.post("/api/collections", json={"name": "Leer"})
    client.put("/api/pantry", json={"name": "Salz", "have": True})
    r = client.get("/api/backup")
    assert r.headers["content-disposition"].startswith('attachment; filename="essensplaner-')
    backup = r.json()
    assert backup["format"] == "essensplaner" and backup["pantry"] == ["Salz"]
    [rec] = backup["recipes"]
    assert (rec["title"], rec["rating"], rec["tags"], rec["ingredients"][0]["prep"]) == ("Salat", 4, ["Sommer"], "gewürfelt")
    assert rec["photo"]

    assert client.post("/api/backup", json=backup).json() == {"added": 0, "skipped": 1, "planned": 0}  # already there

    db.q("DELETE FROM recipes")
    db.q("DELETE FROM pantry")
    assert client.post("/api/backup", json=backup).json() == {"added": 1, "skipped": 0, "planned": 0}
    [new] = client.get("/api/recipes").json()
    assert (new["title"], new["rating"], new["tags"], new["collection"]) == ("Salat", 4, ["Sommer"], "Unsortiert")
    assert new["thumbnail"].startswith(f"thumbs/{new['id']}.jpg")
    assert (tmp_path / f"{new['id']}.jpg").read_bytes() == b"\xff\xd8\xff photo"
    assert "Leer" in [c["name"] for c in client.get("/api/collections").json()]
    assert client.get("/api/pantry").json() == ["Salz"]


def test_backup_keeps_times_and_nutrition(client):
    facts = {"prep_minutes": 10, "cook_minutes": 5, "times_estimated": True, "nutrition": None, "nutrition_estimated": True}
    client.post("/api/recipes", json=manual(facts=facts))
    backup = client.get("/api/backup").json()
    assert backup["recipes"][0]["facts"] == facts
    db.q("DELETE FROM recipes")
    client.post("/api/backup", json=backup)
    assert client.get("/api/recipes").json()[0]["facts"] == facts


def fill_planner(client, make_recipe):
    """A plan with a recipe, a meal-prep series, an entry without recipe; a list with a checked item, an item
    by hand and its count; an estimate and a recipe whose servings were guessed."""
    soup = make_recipe("Suppe", ings=[ONION])
    curry = make_recipe("Curry", ings=[("Reis", 200, "g", "Nudeln, Reis & Getreide")])
    db.q("UPDATE recipes SET servings_guessed=1 WHERE id=?", curry)
    day = TODAY + timedelta(days=1)
    client.post("/api/plan", json={"day": TODAY.isoformat(), "recipe_id": soup, "meal": "Abend"})
    client.post("/api/plan", json={"days": [day.isoformat(), (day + timedelta(days=1)).isoformat()], "recipe_id": curry,
                                   "servings": 2, "meal_prep": True})
    client.post("/api/plan", json={"day": TODAY.isoformat(), "title": "Essen bei Oma", "meal": "Mittag"})
    pid = client.get(f"/api/plan?start={TODAY.isoformat()}&days=1").json()[0]["id"]
    client.put(f"/api/plan/{pid}", json={"thaw": ["Zwiebel"]})
    client.post("/api/shopping/recipes/range", json={"start": TODAY.isoformat(), "end": (day + timedelta(days=1)).isoformat()})
    check(client, "Reis")
    client.post("/api/shopping", json={"name": "Kaffee"})
    db.q("INSERT INTO ingredient_estimates(key,name,kcal,protein,carbs,fat,unit_grams) VALUES('lauch','Lauch',31,1.8,6,0.3,'{\"Stk.\": 300}')")


def planner_state(client):
    week = client.get(f"/api/plan?start={TODAY.isoformat()}&days=3").json()
    titles = {e["id"]: e["title"] for e in week}
    return {
        "plan": sorted((e["day"], e["title"], e["meal"], e["servings"], titles.get(e["leftover_of"]), e["thaw"], bool(e["list_id"]))
                       for e in week),
        "items": items(client),
        "manual": [(i["name"], i["manual"]) for i in client.get("/api/shopping").json()["items"] if i["manual"]],
        "estimates": [{**e, "unit_grams": json.loads(e["unit_grams"])}
                      for e in db.q("SELECT name,kcal,protein,carbs,fat,unit_grams FROM ingredient_estimates")],
        "counts": db.q("SELECT name,count FROM manual_history"),
        "guessed": db.q("SELECT title FROM recipes WHERE servings_guessed=1"),
    }


def test_backup_has_the_plan_list_estimates_and_counts(client, make_recipe):
    """Decision 0065: everything of the household's planning, not only the recipes."""
    fill_planner(client, make_recipe)
    before = planner_state(client)
    backup = client.get("/api/backup").json()
    assert backup["version"] == 2 and len(backup["plan"]) == 4 and backup["estimates"][0]["unit_grams"] == {"Stk.": 300}
    for table in ("shopping", "shopping_recipes", "plan", "recipes", "ingredient_estimates", "manual_history"):
        db.q(f"DELETE FROM {table}")

    assert client.post("/api/backup", json=backup).json() == {"added": 2, "skipped": 0, "planned": 4}
    assert planner_state(client) == before
    assert before["items"]["Reis"][2] and before["manual"] == [("Kaffee", 1)]


def test_restoring_twice_adds_nothing_and_keeps_what_is_here(client, make_recipe):
    fill_planner(client, make_recipe)
    backup = client.get("/api/backup").json()
    db.q("UPDATE manual_history SET count=5")
    db.q("UPDATE ingredient_estimates SET kcal=40")
    before = planner_state(client)
    assert client.post("/api/backup", json=backup).json() == {"added": 0, "skipped": 2, "planned": 0}
    assert planner_state(client) == before  # the larger count and the estimate here stay


def test_restoring_a_plan_next_to_another_one(client, make_recipe):
    """Into a planner with its own week: the file's entries are added, its recipes found by title and link."""
    fill_planner(client, make_recipe)
    backup = client.get("/api/backup").json()
    db.q("DELETE FROM plan")
    db.q("DELETE FROM shopping_recipes")
    db.q("DELETE FROM shopping")
    other = make_recipe("Salat")
    plan(client, other)
    assert client.post("/api/backup", json=backup).json()["planned"] == 4
    week = client.get(f"/api/plan?start={TODAY.isoformat()}&days=3").json()
    assert sorted(e["title"] for e in week) == ["Curry", "Curry", "Essen bei Oma", "Salat", "Suppe"]
    assert {"Zwiebel", "Reis", "Kaffee"} <= set(items(client))


@pytest.mark.parametrize("path", ["shopping/restore", "backup"])
@pytest.mark.parametrize("since, status", [
    ("0001-01-01T00:00:00+14:00", 422), ("9999-12-31T23:59:59-10:00", 422),  # no such time in UTC
    ("9999-12-31T23:59:59+00:00", 200), ("2026-12-31T10:00:00+14:00", 200)])
def test_an_odd_time_of_waiting_is_refused_or_sorted_in(client, monkeypatch, claude_key, path, since, status):
    """BUG-168: the first two ended in a server error, and an item waiting since a day to come was never sorted in."""
    items = {"items": [{"name": "Grillanzünder", "category": "Sonstiges", "category_pending": since, "manual": True}]}
    body = items if path == "shopping/restore" else {"format": "essensplaner", "version": 2, "recipes": [], "shopping": items}
    r = client.post(f"/api/{path}", json=body)
    assert r.status_code == status
    if status == 422:
        assert r.json()["detail"].startswith("Ungültige Eingabe: ") and r.json()["detail"].endswith("Artikel 1. Wartet auf Kategorie")
    else:
        stored = datetime.fromisoformat(waiting(client)["Grillanzünder"][1])
        assert stored.utcoffset() == timedelta(0) and stored <= datetime.now(UTC)
        assert sort_in(monkeypatch) == 1


def test_an_item_waiting_for_its_category_still_waits_after_restoring_a_backup(client, monkeypatch, claude_key):
    """BUG-168: the backup file goes the same way as the undo."""
    client.post("/api/shopping", json={"name": "Grillanzünder"})
    before = waiting(client)
    backup = client.get("/api/backup").json()
    db.q("DELETE FROM shopping")
    assert client.post("/api/backup", json=backup).status_code == 200
    assert waiting(client) == before and before["Grillanzünder"][1]
    db.q("DELETE FROM shopping")
    backup["shopping"]["items"][0].pop("category_pending")  # a file from before
    assert client.post("/api/backup", json=backup).status_code == 200
    assert waiting(client) == {"Grillanzünder": ("Sonstiges", None)}


def test_a_version_1_backup_still_restores(client):
    old = {"format": "essensplaner", "version": 1, "recipes": [manual()], "collections": [], "pantry": []}
    assert client.post("/api/backup", json=old).json() == {"added": 1, "skipped": 0, "planned": 0}


def test_plan_entries_whose_recipe_is_not_in_the_file_are_left_out(client):
    backup = {"format": "essensplaner", "version": 2, "recipes": [manual(id=7)], "plan": [
        {"id": 1, "day": TODAY.isoformat(), "recipe": 7}, {"id": 2, "day": TODAY.isoformat(), "recipe": 8},
        {"id": 3, "day": TODAY.isoformat(), "recipe": 7, "leftover_of": 9}, {"id": 4, "day": TODAY.isoformat()}]}
    assert client.post("/api/backup", json=backup).json()["planned"] == 1


def test_backup_rejects_other_files(client):
    r = client.post("/api/backup", json={"recipes": []})
    assert r.status_code == 422 and r.json()["detail"] == "Ungültige Eingabe: Format"


# --- Batch 2: images, persistent jobs, meal slots, suggestions, notes, frequent items (0030) ---

def test_import_from_images(client, monkeypatch, claude_key):
    seen = {}
    monkeypatch.setattr(importer, "import_one", lambda url, caption, cookies, cookie_note=None, known_names=(), images=():
                        seen.update(url=url, images=images) or dict(FAKE_RECIPE))
    assert client.post("/api/recipes/import", json={"images": ["QUJD"]}).status_code == 200
    assert seen == {"url": None, "images": ["QUJD"]}
    assert client.post("/api/recipes/import", json={"images": ["x"] * 5}).status_code == 422
    assert client.post("/api/recipes/import", json={}).json()["detail"] == "Link, Beschreibungstext oder Foto nötig"


def test_jobs_survive_a_restart(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    done = client.post("/api/imports", json={"caption": "Text"}).json()
    state.import_jobs.join()
    stuck = state.import_jobs.create("https://example.com/haengt")  # still running when the add-on stopped
    schema.init_db()  # next start
    jobs = {j["id"]: j for j in client.get("/api/imports").json()}
    assert jobs[done["id"]]["status"] == "done" and jobs[done["id"]]["title"] == "Suppe"
    assert jobs[stuck]["status"] == "failed" and "neu gestartet" in jobs[stuck]["error"]


def test_shared_links_run_as_jobs(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    assert state.import_jobs.run_shared("https://example.com/geteilt")["title"] == "Suppe"
    [job] = client.get("/api/imports").json()
    assert (job["source"], job["status"], job["url"]) == ("share", "done", "https://example.com/geteilt")

    def fail(*a, **k):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(importer, "import_one", fail)
    with pytest.raises(jobs.RecipeImportError, match="kaputt"):
        state.import_jobs.run_shared("https://example.com/x")


def test_a_shared_link_that_is_saved_already_is_not_imported_again(client, monkeypatch, claude_key):
    """Review MP-9: sharing the same reel twice gives one recipe."""
    calls = []
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: calls.append(1) or {**FAKE_RECIPE, "source_url": a[0]})
    first = state.import_jobs.run_shared("https://www.instagram.com/reel/abc/")
    again = state.import_jobs.run_shared("https://instagram.com/p/abc/")
    assert again == {"id": first["id"], "title": "Suppe", "duplicate": True}
    assert len(calls) == 1 and len(client.get("/api/recipes").json()) == 1


def test_only_running_import_threads_are_kept(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    for _ in range(3):
        client.post("/api/imports", json={"caption": "Text"})
        state.import_jobs.join()
    assert len(state.import_jobs.threads) == 1  # review MP-10: the finished ones are let go


def test_broken_options_are_logged(tmp_path, caplog):
    """Review MP-15: the add-on starts with the defaults and the log says why."""
    broken = tmp_path / "options.json"
    broken.write_text("{nicht json", encoding="utf-8")
    assert config.read_options(str(broken)) == {}
    assert "not readable" in caplog.text
    assert config.read_options(str(tmp_path / "missing.json")) == {}
    good = tmp_path / "good.json"
    good.write_text('{"model": "x"}', encoding="utf-8")
    assert config.read_options(str(good)) == {"model": "x"}


# --- Claude budget (decision 0050) -------------------------------------------------

def test_claude_actions_are_capped_per_person(client, monkeypatch, claude_key):
    calls = []
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: calls.append(1) or dict(FAKE_RECIPE))
    monkeypatch.setattr(importer, "read_barcode", lambda image: calls.append(1) or "4006040000006")
    monkeypatch.setattr(claude, "DAILY_LIMIT", 2)
    anna = {"x-remote-user-id": "anna"}
    assert client.post("/api/recipes/import", json={"caption": "Text"}, headers=anna).status_code == 200
    assert client.post("/api/products/barcode", json={"image": "eA=="}, headers=anna).status_code == 200
    for path, body in (("/api/recipes/import", {"caption": "Text"}), ("/api/imports", {"caption": "Text"}),
                       ("/api/products/barcode", {"image": "eA=="}), ("/api/products/read", {"images": ["eA=="]}),
                       ("/api/recipes/1/facts", None), ("/api/facts", None)):
        r = client.post(path, json=body, headers=anna)
        assert r.status_code == 429 and "aufgebraucht" in r.json()["detail"], path
    assert len(calls) == 2  # refused before Claude was asked
    assert client.post("/api/recipes/import", json={"caption": "Text"}, headers={"x-remote-user-id": "ben"}).status_code == 200
    assert claude.used_today("anna") == 2 and claude.used_today("ben") == 1


def test_claude_actions_per_minute(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    for _ in range(claude.PER_MINUTE):
        assert client.post("/api/recipes/import", json={"caption": "Text"}).status_code == 200
    r = client.post("/api/recipes/import", json={"caption": "Text"})
    assert r.status_code == 429 and "Minute" in r.json()["detail"]
    assert claude.used_today("local") == claude.PER_MINUTE  # without ingress header: one person "local"


def test_refused_claude_requests_dont_count(client, monkeypatch):
    """BUG-001, decision 0050: a request the add-on refuses itself (empty, already saved, invalid, unknown
    recipe) costs no action; the next real one still works."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(importer, "import_one", lambda url, *a, **k: {**FAKE_RECIPE, "source_url": url})
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    anna = {"x-remote-user-id": "anna"}
    client.post("/api/recipes/import", json={"url": "https://example.com/a"})  # saved by someone else
    for path, body, status in (
            ("/api/imports", {}, 400), ("/api/recipes/import", {}, 400),
            ("/api/imports", {"url": "https://example.com/a"}, 409),
            ("/api/recipes/import", {"url": "https://example.com/a"}, 409),
            ("/api/imports", {"url": "javascript:alert(1)"}, 422),
            ("/api/recipes/import", {"caption": "x" * (importer.CAPTION_LIMIT + 1)}, 422),
            ("/api/recipes/999/facts", None, 404),
            ("/api/recipes/tidy", {"ingredients": []}, 422),
            ("/api/products/read", {"images": []}, 422), ("/api/products/barcode", {}, 422)):
        assert client.post(path, json=body, headers=anna).status_code == status, (path, body)
    assert claude.used_today("anna") == 0
    assert client.post("/api/recipes/import", json={"caption": "Text"}, headers=anna).status_code == 200
    assert claude.used_today("anna") == 1


def test_bulk_runs_with_nothing_to_do_dont_count(client, monkeypatch, claude_key):
    """BUG-001: starting the tidy or the facts fill over no recipes asks Claude nothing, so it costs nothing."""
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    for path in ("/api/tidy", "/api/facts"):
        r = client.post(path)
        assert r.status_code == 200 and r.json()["missing"] == 0 and not r.json()["running"], path
    assert claude.used_today("local") == 0


def test_without_api_key_claude_requests_dont_count(client, monkeypatch):
    """BUG-001: without a key the add-on can't ask Claude; it says so and counts nothing."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    calls = []
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: calls.append(1) or dict(FAKE_RECIPE))
    rid = new_recipe(client, "Mittag")["id"]
    for path, body in (("/api/imports", {"caption": "Text"}), ("/api/recipes/import", {"caption": "Text"}),
                       (f"/api/recipes/{rid}/facts", None), ("/api/products/barcode", {"image": "eA=="})):
        r = client.post(path, json=body)
        assert (r.status_code, r.json()["detail"]) == (503, claude.NO_KEY), path
    assert calls == [] and claude.used_today("local") == 0


def test_shared_links_count_as_their_own_person(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    state.import_jobs.run_shared("https://example.com/a")
    with pytest.raises(jobs.RecipeImportError, match="aufgebraucht"):
        state.import_jobs.run_shared("https://example.com/b")
    failed = next(j for j in client.get("/api/imports").json() if j["url"] == "https://example.com/b")
    assert failed["status"] == "failed" and "aufgebraucht" in failed["error"]


def test_a_shared_link_without_api_key_counts_nothing(client, monkeypatch):
    """BUG-001: the share listener runs without a key too; the link fails with the key message (the HA
    notification shows it) and costs "share" no action."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    calls = []
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: calls.append(1) or dict(FAKE_RECIPE))
    with pytest.raises(jobs.RecipeImportError) as e:
        state.import_jobs.run_shared("https://example.com/geteilt")
    assert str(e.value) == claude.NO_KEY and calls == [] and claude.used_today("share") == 0
    [job] = client.get("/api/imports").json()
    assert (job["status"], job["error"]) == ("failed", claude.NO_KEY)
    assert claude.NO_KEY in share.result_message("https://example.com/geteilt", error=e.value)


def test_only_the_last_finished_jobs_are_kept(client, monkeypatch):
    monkeypatch.setattr(jobs.ImportJobs, "MAX_KEPT", 2)
    for n in range(4):
        jid = state.import_jobs.create(f"https://example.com/{n}")
        db.q("UPDATE import_jobs SET status='failed' WHERE id=?", jid)
    state.import_jobs.create("https://example.com/neu")
    assert [j["url"][-3:] for j in client.get("/api/imports").json()] == ["neu", "m/3", "m/2"]


def test_meal_slots_order_a_day(client, make_recipe):
    a, b, c = make_recipe("Abendessen"), make_recipe("Ohne"), make_recipe("Frühstück")
    day = TODAY.isoformat()
    client.post("/api/plan", json={"day": day, "recipe_id": a, "meal": "Abend"})
    pid = client.post("/api/plan", json={"day": day, "recipe_id": b}).json()["id"]
    client.post("/api/plan", json={"day": day, "recipe_id": c, "meal": "Frühstück"})
    assert [(e["title"], e["meal"]) for e in plan_entries(client)] == [
        ("Frühstück", "Frühstück"), ("Abendessen", "Abend"), ("Ohne", None)]
    client.put(f"/api/plan/{pid}", json={"meal": "Mittag"})
    assert [e["title"] for e in plan_entries(client)] == ["Frühstück", "Ohne", "Abendessen"]
    client.put(f"/api/plan/{pid}", json={"servings": 3})  # meal kept
    assert plan_entries(client)[1]["meal"] == "Mittag"
    client.put(f"/api/plan/{pid}", json={"meal": ""})
    assert plan_entries(client)[2]["meal"] is None
    assert client.post("/api/plan", json={"day": day, "recipe_id": a, "meal": "Mitternacht"}).status_code == 422


def test_suggestions_page_and_filter_by_tag(client):
    ids = [client.post("/api/recipes", json={**manual(title=f"R{n}"), "tags": ["schnell"] if n % 2 else []}).json()["id"]
           for n in range(5)]
    start = TODAY.isoformat()
    first = [r["title"] for r in client.get(f"/api/plan/suggestions?start={start}&limit=2").json()]
    second = [r["title"] for r in client.get(f"/api/plan/suggestions?start={start}&limit=2&offset=2").json()]
    assert first == ["R4", "R3"] and second == ["R2", "R1"]
    assert [r["title"] for r in client.get(f"/api/plan/suggestions?start={start}&tag=SCHNELL").json()] == ["R3", "R1"]
    assert len(ids) == 5


def test_recipe_notes(client, make_recipe):
    rid = make_recipe()
    assert client.put(f"/api/recipes/{rid}/notes", json={"notes": " Weniger Salz "}).json() == {"id": rid, "notes": "Weniger Salz"}
    assert client.get(f"/api/recipes/{rid}").json()["notes"] == "Weniger Salz"
    rec = client.get(f"/api/recipes/{rid}").json()
    client.put(f"/api/recipes/{rid}", json={k: rec[k] for k in ("title", "servings", "collection", "ingredients", "steps")})
    assert client.get(f"/api/recipes/{rid}").json()["notes"] == "Weniger Salz"  # the editor leaves them alone
    assert client.get("/api/backup").json()["recipes"][0]["notes"] == "Weniger Salz"
    client.put(f"/api/recipes/{rid}/notes", json={"notes": ""})
    assert client.get(f"/api/recipes/{rid}").json()["notes"] is None
    assert client.put("/api/recipes/999/notes", json={"notes": "x"}).status_code == 404


def test_frequent_manual_items(client):
    for name in ["Kaffee", "kaffee", "Milch", "Milch", "Milch", "Zahnpasta"]:
        client.post("/api/shopping", json={"name": name})
    client.delete("/api/shopping")
    assert client.get("/api/shopping").json()["frequent"] == ["Milch", "kaffee"]  # used twice or more, latest spelling
    client.post("/api/shopping", json={"name": "Milch"})
    assert client.get("/api/shopping").json()["frequent"] == ["kaffee"]  # already on the list


def test_missing_picture_files_are_forgotten(client, make_recipe, tmp_path):
    gone, kept = make_recipe("Weg"), make_recipe("Da")
    (tmp_path / f"{kept}.jpg").write_bytes(b"\xff\xd8\xff")
    db.q("UPDATE recipes SET thumbnail='thumbs/' || id || '.jpg?v=1'")
    schema.init_db()
    assert {r["title"]: r["thumbnail"] for r in client.get("/api/recipes").json()} == {"Weg": None, "Da": f"thumbs/{kept}.jpg?v=1"}
    assert gone


def test_startup_logs_the_instagram_login(monkeypatch, caplog):
    caplog.set_level("INFO")
    config.log_instagram_login()
    monkeypatch.setattr(config, "OPTS", {"instagram_cookies": "/nicht/da.txt"})
    config.log_instagram_login()
    assert "Instagram login: none" in caplog.text and "not usable: Cookie-Datei /nicht/da.txt nicht gefunden" in caplog.text


def test_a_cookie_file_in_the_add_on_config_folder_is_used(monkeypatch, tmp_path):
    """Review HA-7: without the instagram_cookies option, /config/instagram_cookies.txt (addon_config)."""
    assert config.instagram_login({}) == (None, None)
    cookies = tmp_path / "instagram_cookies.txt"
    cookies.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    monkeypatch.setattr(config, "ADDON_CONFIG_COOKIES", str(cookies))
    assert config.instagram_login({}) == (str(cookies), None)
    assert config.instagram_login({"instagram_cookies": "/nicht/da.txt"})[1] == "Cookie-Datei /nicht/da.txt nicht gefunden"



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


# --- Times and nutrition (decision 0033) ---------------------------------------------------------

FACTS = {"prep_minutes": 20, "cook_minutes": 25, "times_estimated": False,
         "nutrition": {"kcal": 480, "protein": 22, "carbs": 55, "fat": 14}, "nutrition_estimated": True}


def fake_estimates(items):
    """Stand-in for importer.estimate_ingredients: the same values for every name, 100 g per counted unit."""
    return {i["name"].casefold(): {"name": i["name"], "kcal": 50, "protein": 1, "carbs": 5, "fat": 1,
                                   "unit_grams": {u: 100 for u in i["units"]}} for i in items}


def test_import_stores_times_and_nutrition(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(
        FAKE_RECIPE, prep_minutes=20, cook_minutes=25, times_from_text=True,
        nutrition={"kcal": 480, "protein": 22, "carbs": 55, "fat": 14}, nutrition_from_text=False))
    rid = client.post("/api/recipes/import", json={"caption": "Suppe ..."}).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["facts"] == FACTS
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: dict(FAKE_RECIPE))  # nothing determined
    rid = client.post("/api/recipes/import", json={"caption": "Noch eine"}).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["facts"] is None


def test_editor_sets_keeps_and_clears_times_and_nutrition(client):
    rid = client.post("/api/recipes", json=manual(facts=FACTS)).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["facts"] == FACTS
    client.put(f"/api/recipes/{rid}", json=manual(title="Salat 2"))  # facts omitted: kept
    assert client.get(f"/api/recipes/{rid}").json()["facts"] == FACTS
    edited = dict(FACTS, prep_minutes=30, nutrition={"kcal": None, "protein": None, "carbs": None, "fat": None})
    client.put(f"/api/recipes/{rid}", json=manual(facts=edited))
    assert client.get(f"/api/recipes/{rid}").json()["facts"] == dict(edited, nutrition=None)
    client.put(f"/api/recipes/{rid}", json=manual(facts={}))  # nothing left: not determined
    assert client.get(f"/api/recipes/{rid}").json()["facts"] is None
    r = client.put(f"/api/recipes/{rid}", json=manual(facts={"prep_minutes": -1}))
    assert r.status_code == 422 and "Arbeitszeit" in r.json()["detail"]


def test_fill_facts_of_one_recipe_with_the_source_page(client, monkeypatch, claude_key):
    seen = {}
    monkeypatch.setattr(importer, "fetch_web", lambda url: seen.update(url=url) or {"method": "schema.org", "caption": "Arbeitszeit: 20 Min."})
    monkeypatch.setattr(importer, "estimate_facts", lambda r, page=None: seen.update(title=r["title"], page=page) or {
        "prep_minutes": 20, "cook_minutes": 25, "times_from_text": True,
        "nutrition": {"kcal": 480, "protein": 22, "carbs": 55, "fat": 14}})
    rid = client.post("/api/recipes", json=manual(source_url="https://example.com/salat")).json()["id"]
    assert client.post(f"/api/recipes/{rid}/facts").json() == {"id": rid, "facts": FACTS}
    assert seen == {"url": "https://example.com/salat", "title": "Salat", "page": "Arbeitszeit: 20 Min."}
    assert client.get(f"/api/recipes/{rid}").json()["facts"] == FACTS


def test_fill_facts_doesnt_fetch_instagram_and_reports_failures(client, monkeypatch, claude_key):
    pages = []
    monkeypatch.setattr(importer, "fetch_web", lambda url: pages.append(url))
    monkeypatch.setattr(importer, "estimate_facts", lambda r, page=None: {})
    rid = client.post("/api/recipes", json=manual(source_url="https://www.instagram.com/reel/abc/")).json()["id"]
    r = client.post(f"/api/recipes/{rid}/facts")
    assert r.status_code == 502 and r.json()["detail"].startswith("Zeiten und Nährwerte konnten nicht ermittelt werden")
    assert pages == []
    assert client.post("/api/recipes/999/facts").status_code == 404


NO_BATCH = {"batch": None, "batch_result": None}  # no run through the Batch API (decision 0069)


def test_fill_all_missing_facts_in_the_background(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "estimate_facts", lambda r, page=None: {"prep_minutes": len(r["title"]), "seasons": ["Winter"]})
    monkeypatch.setattr(importer, "estimate_ingredients", fake_estimates)
    ids = [client.post("/api/recipes", json=manual(title=t)).json()["id"] for t in ("A", "Bb")]
    client.put(f"/api/recipes/{ids[1]}", json=manual(title="Bb", seasons=None))  # to be determined again
    fertig = client.post("/api/recipes", json=manual(title="Fertig", facts=FACTS)).json()["id"]
    nutrition.fill_estimates([client.get(f"/api/recipes/{fertig}").json()])
    assert client.get("/api/facts").json() == {"missing": 2, "running": False, "done": 0, "failed": 0, "total": 0, "error": None, **NO_BATCH}
    assert client.post("/api/facts").json()["total"] == 2
    state.facts_filler.join()
    assert client.get("/api/facts").json() == {"missing": 0, "running": False, "done": 2, "failed": 0, "total": 2, "error": None, **NO_BATCH}
    got = [client.get(f"/api/recipes/{i}").json() for i in ids]
    assert [(r["facts"]["prep_minutes"], r["seasons"]) for r in got] == [(1, []), (2, ["Winter"])]  # chosen ones stay


def test_fill_all_stops_after_failures_in_a_row(client, monkeypatch, claude_key):
    calls = []

    def fail(r, page=None):
        calls.append(r["id"])
        raise RuntimeError("Kein API-Key")
    monkeypatch.setattr(importer, "estimate_facts", fail)
    for t in "ABCDE":
        client.post("/api/recipes", json=manual(title=t))
    client.post("/api/facts")
    state.facts_filler.join()
    status = client.get("/api/facts").json()
    assert len(calls) == jobs.FactsFiller.STOP_AFTER == 3
    assert (status["missing"], status["failed"], status["running"]) == (5, 3, False)
    assert "Kein API-Key" in status["error"]


def test_the_facts_poll_doesnt_scan_the_recipes_during_a_run(client, monkeypatch):
    """GET api/facts is polled every few seconds during a run (review MP-5)."""
    scans = []
    monkeypatch.setattr(jobs.FactsFiller, "incomplete", staticmethod(lambda: scans.append(1) or []))
    state.facts_filler.state = {"running": True, "done": 3, "failed": 1, "total": 10, "error": None}
    try:
        assert client.get("/api/facts").json()["missing"] == 7
        assert scans == []
    finally:
        state.facts_filler.state = {"running": False, "done": 0, "failed": 0, "total": 0, "error": None}


# --- Plan entries without recipe (decision 0035) ----------------------------------------------

def test_plan_entry_without_recipe(client, make_recipe):
    rid = make_recipe("Curry", ings=[ONION])
    r = client.post("/api/plan", json={"days": [TODAY.isoformat(), (TODAY + timedelta(days=1)).isoformat()],
                                       "title": "  Essen bei Oma ", "meal": "Mittag", "servings": 4, "meal_prep": True})
    assert len(r.json()["ids"]) == 2
    plan(client, rid)
    week = client.get(f"/api/plan?start={TODAY.isoformat()}&days=2").json()
    free = [p for p in week if p["recipe_id"] is None]
    assert [(p["title"], p["meal"], p["servings"], p["leftover_of"]) for p in free] == [("Essen bei Oma", "Mittag", None, None)] * 2
    assert [p["title"] for p in week if p["day"] == TODAY.isoformat()] == ["Essen bei Oma", "Curry"]  # Mittag first


@pytest.mark.parametrize("body,status", [
    ({}, 400), ({"recipe_id": 1, "title": "X"}, 400), ({"title": "   "}, 422), ({"title": "x" * 101}, 422),
])
def test_plan_entry_needs_recipe_or_text(client, make_recipe, body, status):
    make_recipe()
    assert client.post("/api/plan", json={"day": TODAY.isoformat(), **body}).status_code == status


def test_plan_entry_without_recipe_cannot_be_a_leftover(client, make_recipe):
    """A title with leftover_of is refused, not saved without the link (BUG-042)."""
    rid = make_recipe("Curry", ings=[ONION])
    days = [TODAY.isoformat(), (TODAY + timedelta(days=1)).isoformat()]
    cook = client.post("/api/plan", json={"days": days, "recipe_id": rid, "servings": 4, "meal_prep": True}).json()["ids"][0]
    r = client.post("/api/plan", json={"day": (TODAY + timedelta(days=2)).isoformat(), "title": "Reste", "leftover_of": cook})
    assert r.status_code == 400 and "ohne Rezept" in r.json()["detail"]
    assert [p["title"] for p in client.get(f"/api/plan?start={TODAY.isoformat()}&days=3").json()] == ["Curry", "Curry"]


def test_plan_entry_without_recipe_is_not_shopped(client, make_recipe):
    pid = client.post("/api/plan", json={"day": TODAY.isoformat(), "title": "Pizza bestellen"}).json()["id"]
    r = client.post("/api/shopping/recipes", json={"plan_id": pid})
    assert r.status_code == 400 and "ohne Rezept" in r.json()["detail"]
    plan(client, make_recipe("Curry", ings=[ONION]))
    end = (TODAY + timedelta(days=1)).isoformat()
    assert client.post("/api/shopping/recipes/range", json={"start": TODAY.isoformat(), "end": end}).json()["added"] == 1


def test_plan_entry_without_recipe_edit_copy_delete(client):
    pid = client.post("/api/plan", json={"day": TODAY.isoformat(), "title": "Grillen"}).json()["id"]
    client.put(f"/api/plan/{pid}", json={"title": "Grillen bei Tom", "servings": 5, "meal": "Abend"})
    [p] = client.get(f"/api/plan?start={TODAY.isoformat()}&days=1").json()
    assert (p["title"], p["servings"], p["meal"]) == ("Grillen bei Tom", None, "Abend")
    target = TODAY + timedelta(days=7)
    client.post("/api/plan/copy", json={"source": TODAY.isoformat(), "target": target.isoformat(), "days": 1})
    assert client.get(f"/api/plan?start={target.isoformat()}&days=1").json()[0]["title"] == "Grillen bei Tom"
    client.delete(f"/api/plan/{pid}")
    assert client.get(f"/api/plan?start={TODAY.isoformat()}&days=1").json() == []


def test_plan_entry_without_recipe_in_the_sensors(client):
    client.post("/api/plan", json={"day": TODAY.isoformat(), "title": "Essen bei Oma", "meal": "Mittag"})
    assert plan_of_day(TODAY) == [{"title": "Essen bei Oma", "meal": "Mittag", "servings": None, "leftover": False,
                                        "frozen": [], "meat_fish": [], "thaw": []}]


def test_the_sensors_read_the_ingredients_without_nutrition(client, make_recipe, monkeypatch):
    """One query for the day's recipes; no product or tracker lookups (review MP-6)."""
    rid = make_recipe("Gulasch", ings=[("Rindfleisch", 500, "g", "Fleisch & Fisch"), ("Erbsen", 200, "g", "Tiefkühl")])
    plan(client, rid)

    def no_lookup():
        raise AssertionError("plan_of_day looked up nutrition")
    monkeypatch.setattr(nutrition, "known_values", no_lookup)
    [meal] = plan_of_day(TODAY)
    assert (meal["title"], meal["meat_fish"], meal["frozen"]) == ("Gulasch", ["Rindfleisch"], ["Erbsen"])


class FakeSensors:
    def __init__(self):
        self.calls = 0

    def changed(self):
        self.calls += 1


def test_every_change_wakes_the_plan_sensors(client, make_recipe, monkeypatch):
    """Not only api/plan and api/recipes: merging names, a category on the list and a backup change what the
    sensors show too (BUG-005)."""
    rid = make_recipe("Hähnchenpfanne", ings=[("Hähnchen", 500, "g", "Fleisch & Fisch"), ("Knoblauchzehen", 2, "Stk.", "Obst & Gemüse")])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    backup = client.get("/api/backup").json()
    sensors = FakeSensors()
    monkeypatch.setattr(state, "sensors", sensors)
    for name, call in [
        ("merge", lambda: client.post("/api/ingredients/merge", json={"names": ["Knoblauchzehen"], "target": "Knoblauch"})),
        ("category", lambda: client.put("/api/shopping/item", json={"name": "Hähnchen", "category": "Sonstiges"})),
        ("backup", lambda: client.post("/api/backup", json=backup)),
    ]:
        before = sensors.calls
        assert call().status_code == 200, name
        assert sensors.calls > before, name
    before = sensors.calls
    assert client.get(f"/api/plan?start={TODAY.isoformat()}&days=1").status_code == 200
    assert client.put("/api/shopping/item", json={"name": "Gibtsnicht", "category": "Sonstiges"}).status_code == 404
    assert sensors.calls == before  # reading or a refused change: nothing to publish


# --- Ingredients in the freezer for one plan entry (decision 0036) -------------------------------

MINCE = ("Hackfleisch", 500, "g", "Fleisch & Fisch")


def test_mark_freezer_ingredients_of_a_plan_entry(client, make_recipe):
    rid = make_recipe("Bolognese", ings=[MINCE, ONION])
    pid = plan(client, rid)
    other = plan(client, rid, day=TODAY + timedelta(days=1))
    client.put(f"/api/plan/{pid}", json={"thaw": ["Hackfleisch", "hackfleisch"]})
    week = {p["id"]: p["thaw"] for p in client.get(f"/api/plan?start={TODAY.isoformat()}&days=2").json()}
    assert week == {pid: ["Hackfleisch"], other: []}  # only this entry, not the recipe
    client.put(f"/api/plan/{pid}", json={"day": TODAY.isoformat()})  # omitted: kept
    assert client.get(f"/api/plan?start={TODAY.isoformat()}&days=1").json()[0]["thaw"] == ["Hackfleisch"]
    client.put(f"/api/plan/{pid}", json={"thaw": []})
    assert client.get(f"/api/plan?start={TODAY.isoformat()}&days=1").json()[0]["thaw"] == []


def test_freezer_ingredients_stay_off_the_list(client, make_recipe):
    rid = make_recipe("Bolognese", ings=[MINCE, ONION])
    pid = plan(client, rid)
    client.put(f"/api/plan/{pid}", json={"thaw": ["Hackfleisch"]})
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    assert set(items(client)) == {"Zwiebel"}
    client.put(f"/api/plan/{pid}", json={"thaw": []})  # unmarked: needs buying again
    assert set(items(client)) == {"Zwiebel", "Hackfleisch"}
    client.put(f"/api/plan/{pid}", json={"thaw": ["Hackfleisch"]})  # marked while on the list
    assert set(items(client)) == {"Zwiebel"}


def test_freezer_ingredients_stay_off_when_the_week_goes_on_the_list(client, make_recipe):
    pid = plan(client, make_recipe("Bolognese", ings=[MINCE, ONION]))
    client.put(f"/api/plan/{pid}", json={"thaw": ["Hackfleisch"]})
    client.post("/api/shopping/recipes/range", json={"start": TODAY.isoformat(), "end": (TODAY + timedelta(days=1)).isoformat()})
    assert set(items(client)) == {"Zwiebel"}


def test_unmarking_keeps_a_pantry_staple_off(client, make_recipe):
    pid = plan(client, make_recipe("Bolognese", ings=[MINCE, ONION]))
    client.put("/api/pantry", json={"name": "Hackfleisch", "have": True})
    client.put(f"/api/plan/{pid}", json={"thaw": ["Hackfleisch"]})
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    client.put(f"/api/plan/{pid}", json={"thaw": []})
    assert set(items(client)) == {"Zwiebel"}


def test_no_freezer_marks_for_entries_without_recipe(client):
    pid = client.post("/api/plan", json={"day": TODAY.isoformat(), "title": "Grillen"}).json()["id"]
    client.put(f"/api/plan/{pid}", json={"thaw": ["Würstchen"]})
    assert client.get(f"/api/plan?start={TODAY.isoformat()}&days=1").json()[0]["thaw"] == []


def test_claude_usage_lists_the_calls(client):
    """KI-Nutzung (decision 0051): the logged calls with cost, totals per month and the models."""
    from types import SimpleNamespace
    claude.log_call("recipe", "claude-sonnet-5-5", SimpleNamespace(input_tokens=4000, output_tokens=2000), True)
    u = client.get("/api/claude/usage").json()
    assert [(c["purpose"], c["ok"]) for c in u["calls"]] == [("recipe", True)]
    assert u["calls"][0]["cost"] == pytest.approx(0.028)
    assert u["months"][0]["calls"] == 1
    assert u["models"] == claude.models()


def test_api_answers_carry_the_add_on_version(client, monkeypatch):
    """Review FE-10: an open page compares it with the version it was loaded with."""
    monkeypatch.setattr(config, "VERSION", "1.2.3")
    assert client.get("/api/health").headers["x-addon-version"] == "1.2.3"
    assert client.get("/api/does-not-exist").headers["x-addon-version"] == "1.2.3"
    assert "x-addon-version" not in client.get("/").headers


def test_the_old_check_by_id_is_gone(client):
    """Removed in 0.27.11 (decision 0063): the app checks by name and unit (api/shopping/check)."""
    assert client.patch("/api/shopping/1", json={"checked": True}).status_code == 405


def test_background_services_are_built_in_one_place(monkeypatch):
    """Decision 0084: state.build() makes them when the app is made, once; nothing is set on import."""
    from app import batches, jobs, tidy, tracker_bridge
    assert isinstance(state.import_jobs, jobs.ImportJobs) and isinstance(state.facts_filler, jobs.FactsFiller)
    assert isinstance(state.tidier, tidy.Tidier) and isinstance(state.batches, batches.Batches)
    assert isinstance(state.tracker_products, tracker_bridge.TrackerProducts)
    jobs_before = state.import_jobs
    state.build()
    assert state.import_jobs is jobs_before
    monkeypatch.setattr(state, "import_jobs", None)
    state.build()
    assert isinstance(state.import_jobs, jobs.ImportJobs) and state.import_jobs is not jobs_before

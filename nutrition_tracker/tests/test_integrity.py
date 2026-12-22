"""Data integrity (decision 0045): stale offline changes don't overwrite newer ones, "Gegessen?" once per
plan entry, ids never given twice, and requests at the same moment don't make doubles."""
import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db, main, schema, state
from conftest import ANNA
from test_planner import FakePlanner

TODAY = date.today().isoformat()
OTHER_DEVICE = "2020-01-01T10:00:00"  # an "updated" written by a change on another device


def at_once(fn, n=8):
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(lambda _: fn(), range(n)))


@pytest.fixture
def entry(client, make_product):
    oats = make_product()
    eid = str(uuid.uuid4())
    body = {"day": TODAY, "time": "08:00", "product_id": oats["id"], "amount": 50}
    return eid, body, client.put(f"/api/entries/{eid}", json=body).json()


# --- Changes made from an older state ---------------------------------------------------------------


def test_a_change_from_the_current_state_is_saved(client, entry):
    eid, body, e = entry
    r = client.put(f"/api/entries/{eid}", json={**body, "amount": 70, "base": e["updated"]})
    assert r.status_code == 200 and r.json()["grams"] == 70


def test_a_change_from_an_older_state_is_refused(client, entry):
    eid, body, e = entry
    db.q("UPDATE entries SET amount=60, grams=60, updated=? WHERE id=?", OTHER_DEVICE, eid)
    r = client.put(f"/api/entries/{eid}", json={**body, "amount": 70, "base": e["updated"]})
    assert r.status_code == 409 and r.json()["detail"] == "Der Eintrag wurde inzwischen auf einem anderen Gerät geändert."
    assert client.get(f"/api/diary?day={TODAY}").json()["entries"][0]["grams"] == 60  # the newer change stays


def test_an_entry_deleted_elsewhere_doesnt_come_back_from_an_old_change(client, entry):
    eid, body, e = entry
    client.delete(f"/api/entries/{eid}")
    r = client.put(f"/api/entries/{eid}", json={**body, "amount": 70, "base": e["updated"]})
    assert r.status_code == 409 and r.json()["detail"].endswith("gelöscht.")
    assert client.get(f"/api/diary?day={TODAY}").json()["entries"] == []
    assert client.put(f"/api/entries/{eid}", json=body).status_code == 200  # undo (no base) still brings it back


def test_a_change_sent_again_after_a_lost_answer_is_fine(client, entry):
    eid, body, e = entry
    changed = client.put(f"/api/entries/{eid}", json={**body, "amount": 70, "base": e["updated"]}).json()
    db.q("UPDATE entries SET updated=? WHERE id=?", OTHER_DEVICE, eid)  # whatever the server has now
    again = client.put(f"/api/entries/{eid}", json={**body, "amount": 70, "base": e["updated"]})
    assert again.status_code == 200 and again.json()["grams"] == changed["grams"] == 70


def test_restoring_returns_the_entries_with_their_new_state(client, entry):
    eid, body, e = entry
    client.post("/api/entries/bulk", json={"action": "delete", "ids": [eid]})
    back = client.post("/api/entries/bulk", json={"action": "restore", "ids": [eid]}).json()["entries"]
    assert [x["id"] for x in back] == [eid] and back[0]["deleted"] is False


# --- "Gegessen?" ------------------------------------------------------------------------------------


@pytest.fixture
def planner(monkeypatch):
    monkeypatch.setattr(state, "planner", FakePlanner())


def eaten():
    body = {"plan_id": 11, "recipe_id": 7, "day": TODAY, "meal": "Abend", "name": "Lasagne", "kcal": 650}
    return TestClient(main.app, headers=ANNA).post("/api/link/eaten", json=body)


def test_gegessen_at_the_same_moment_is_one_entry(client, planner):
    replies = at_once(eaten)
    assert {r.status_code for r in replies} == {200} and len({r.json()["id"] for r in replies}) == 1
    assert len(client.get(f"/api/diary?day={TODAY}").json()["entries"]) == 1


def test_a_deleted_meal_doesnt_come_back_when_it_was_recorded_again(client, planner):
    first = eaten().json()["id"]
    client.post("/api/entries/bulk", json={"action": "delete", "ids": [first]})
    second = eaten().json()["id"]
    assert second != first
    client.post("/api/entries/bulk", json={"action": "restore", "ids": [first]})  # undo, too late
    assert [e["id"] for e in client.get(f"/api/diary?day={TODAY}").json()["entries"]] == [second]


# --- Sensors -----------------------------------------------------------------------------------------


class Sensors:
    def key_for(self, person, taken=()):
        return "anna"

    def forget(self, key):
        pass

    def changed(self):
        pass


def test_switching_sensors_on_at_the_same_moment_is_one_row(client, monkeypatch):
    monkeypatch.setattr(state, "sensors", Sensors())
    replies = at_once(lambda: client.put("/api/sensors", json={"on": True}))
    assert {r.status_code for r in replies} == {200}
    assert db.q("SELECT person_id, key FROM ha_sensors") == [{"person_id": "u-anna", "key": "anna"}]


def test_two_persons_with_the_same_name_get_different_keys(client, ben, monkeypatch):
    monkeypatch.setattr(state, "sensors", Sensors())
    client.put("/api/sensors", json={"on": True})
    ben.put("/api/sensors", json={"on": True})
    assert sorted(r["key"] for r in db.q("SELECT key FROM ha_sensors")) == ["anna", "anna_2"]


# --- Migrations ---------------------------------------------------------------------------------------


def test_migrations_remove_doubles_and_keep_ids(tmp_path, monkeypatch):
    path = tmp_path / "v2.db"
    monkeypatch.setattr(db, "DB", str(path))
    c = sqlite3.connect(path, isolation_level=None)
    c.row_factory = sqlite3.Row
    for stmt in schema.SCHEMA:
        c.execute(stmt)
    for _, step in schema.MIGRATIONS[:2]:
        step(c)
    c.execute("PRAGMA user_version=2")  # as left by 0.6.1
    for eid, plan_id in (("e1", 11), ("e2", 11), ("e3", 12), ("e4", None), ("e5", None)):
        c.execute("INSERT INTO entries(id,person_id,day,time,slot,name,kcal,plan_id) VALUES(?,'u-anna',?,'19:00','evening','Lasagne',650,?)",
                  (eid, TODAY, plan_id))
    c.execute("INSERT INTO products(id,name,ean,kcal) VALUES(5,'Quark','4006381333931',67),(8,'Skyr',NULL,63)")
    c.execute("INSERT INTO recipes(id,owner_id,name,servings) VALUES(3,'u-anna','Shake',1)")
    c.close()
    schema.init_db()
    live = db.q("SELECT id FROM entries WHERE deleted=0 ORDER BY id")
    assert [e["id"] for e in live] == ["e1", "e3", "e4", "e5"]
    with pytest.raises(sqlite3.IntegrityError):
        db.q("UPDATE entries SET deleted=0 WHERE id='e2'")
    assert db.q("SELECT id, name, ean FROM products WHERE source IS NOT 'generic' ORDER BY id") == [
        {"id": 5, "name": "Quark", "ean": "4006381333931"}, {"id": 8, "name": "Skyr", "ean": None}]
    with pytest.raises(sqlite3.IntegrityError):  # the EAN stays unique
        db.q("INSERT INTO products(name,ean) VALUES('Quark 2','4006381333931')")
    db.q("DELETE FROM products WHERE id=8")
    new = db.q("INSERT INTO products(name) VALUES('Neu')")
    assert new > 8 and new == db.q("SELECT max(id) m FROM products")[0]["m"]  # 8 is not given again
    assert "AUTOINCREMENT" in db.q("SELECT sql FROM sqlite_master WHERE name='recipes'")[0]["sql"]


def test_the_id_of_a_deleted_product_is_not_given_again(client, make_product):
    make_product("Quark")
    newest = make_product("Skyr")["id"]
    client.delete(f"/api/products/{newest}")
    assert make_product("Joghurt")["id"] > newest  # the Essensplaner may still link `newest`

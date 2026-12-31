"""Sync with an HA to-do list (decision 0022): merge rules, HA calls, and full rounds against the DB."""
import asyncio
import itertools

import pytest

from app import config, ha_sensors, main, share, shopping, state, todo_sync
from app.todo_sync import COMPLETED, NEEDS_ACTION, fmt, order_moves, our_items, plan_sync, their_items


def ours(**items):
    """name=checked -> our_items()-shaped dict without description."""
    return {k.lower(): {"name": k, "description": "", "checked": v} for k, v in items.items()}


def theirs(**items):
    return {k.lower(): {"uid": f"u-{k}", "name": k, "description": "", "checked": v} for k, v in items.items()}


# --- Merge rules -------------------------------------------------------------------------------

def test_first_sync_adds_our_open_items_and_takes_new_ones_from_ha():
    ha_ops, our_ops, last = plan_sync(ours(Milch=False, Brot=True), theirs(Eier=False, Alt=True), {})
    assert ha_ops == [("add", "Milch", "")]  # done items aren't pushed
    assert our_ops == [("add", "Eier")]  # completed HA items that were never ours stay alone
    assert last == {"brot": True, "eier": False, "milch": False}


def test_check_in_ha_checks_here_and_the_other_way_round():
    last = {"milch": False, "brot": False}
    ha_ops, our_ops, new = plan_sync(ours(Milch=False, Brot=True), theirs(Milch=True, Brot=False), last)
    assert our_ops == [("check", "milch", True)]
    assert ha_ops == [("update", "u-Brot", {"status": COMPLETED})]
    assert new == {"brot": True, "milch": True}


def test_conflict_we_win():
    ha_ops, our_ops, new = plan_sync(ours(Milch=False), theirs(Milch=True), {"milch": True})
    assert our_ops == []
    assert ha_ops == [("update", "u-Milch", {"status": NEEDS_ACTION})]
    assert new == {"milch": False}


def test_removed_here_is_removed_in_ha():
    ha_ops, our_ops, new = plan_sync({}, theirs(Milch=True), {"milch": True})
    assert ha_ops == [("remove", "u-Milch")] and our_ops == [] and new == {}


def test_removed_in_ha_counts_as_done_here_and_is_not_added_again():
    ha_ops, our_ops, new = plan_sync(ours(Milch=False), {}, {"milch": False})
    assert our_ops == [("check", "milch", True)] and ha_ops == [] and new == {"milch": True}
    # next round: done here, still gone in HA: nothing happens
    assert plan_sync(ours(Milch=True), {}, new) == ([], [], {"milch": True})
    # needed again here (a recipe needs more): back to HA
    assert plan_sync(ours(Milch=False), {}, new) == ([("add", "Milch", "")], [], {"milch": False})


def test_description_follows_our_quantity():
    o = {"mehl": {"name": "Mehl", "description": "500 g", "checked": False}}
    ha_ops, _, _ = plan_sync(o, theirs(Mehl=False), {"mehl": False})
    assert ha_ops == [("update", "u-Mehl", {"description": "500 g"})]


def test_nothing_to_do_when_in_sync():
    assert plan_sync(ours(Milch=False), theirs(Milch=False), {"milch": False}) == ([], [], {"milch": False})


# --- Shaping both sides -----------------------------------------------------------------------

@pytest.mark.parametrize("amount, unit, text", [(None, None, "n.B."), (1500, "g", "1,5 kg"), (2, "EL", "2 EL"),
                                                (0.5, None, "0,5"), (250, "ml", "250 ml"), (1000, "ml", "1 l")])
def test_fmt_matches_frontend(amount, unit, text):
    assert fmt(amount, unit) == text


def test_our_items_group_by_name_with_quantity_and_notes():
    row = lambda name, amount, unit, note=None, checked=0, manual=0, category=None: dict(
        name=name, amount=amount, unit=unit, note=note, checked=checked, manual=manual, category=category)
    items = our_items([row("Butter", 50, "g", "weich", category="Milch, Käse & Eier"), row("butter", 2, "EL", checked=1),
                       row("Kaffee", None, None, manual=1), row("Salz", None, None, category="Gewürze, Öle & Soßen")])
    assert items == {  # the category in the description and in the rank (decision 0077)
        "butter": {"name": "Butter", "description": "50 g + 2 EL · weich · Milch, Käse & Eier", "checked": False,
                   "rank": (7, "butter")},
        "kaffee": {"name": "Kaffee", "description": "", "checked": False, "rank": (10, "kaffee")},
        "salz": {"name": "Salz", "description": "n.B. · Gewürze, Öle & Soßen", "checked": False, "rank": (4, "salz")},
    }


def test_our_items_mention_to_taste_next_to_the_amount():
    rows = [dict(name="Petersilie", amount=1, unit="Bund", note=None, to_taste=1, checked=0, manual=0),
            dict(name="petersilie", amount=None, unit=None, note=None, to_taste=0, checked=0, manual=0)]
    assert our_items(rows)["petersilie"]["description"] == "1 Bund + n.B."  # once, not twice


def test_their_items_ignore_duplicates_and_empty_names():
    items = their_items([{"uid": "1", "summary": "Milch", "status": "completed"},
                         {"uid": "2", "summary": " milch", "status": "needs_action"},
                         {"uid": "3", "summary": "  ", "status": "needs_action"}])
    assert items == {"milch": {"uid": "1", "name": "Milch", "description": "", "checked": True}}


# --- HA REST calls ------------------------------------------------------------------------------

class FakeResponse:
    def __init__(self, status, data):
        self.status_code, self.data, self.text = status, data, str(data)

    def json(self):
        return self.data


class FakeSession:
    def __init__(self, status=200, data=None):
        self.headers, self.calls, self.status, self.data = {}, [], status, data or {}

    def post(self, url, json, timeout):
        self.calls.append((url, json))
        return FakeResponse(self.status, self.data)


def test_ha_calls():
    session = FakeSession(data={"service_response": {"todo.einkauf": {"items": [{"uid": "1", "summary": "Milch"}]}}})
    ha = todo_sync.HaTodo("tok", "todo.einkauf", session=session)
    assert ha.items() == [{"uid": "1", "summary": "Milch"}]
    ha.apply(("add", "Mehl", "500 g"))
    ha.apply(("add", "Salz", ""))
    ha.apply(("update", "1", {"status": COMPLETED}))
    ha.apply(("remove", "1"))
    assert session.headers["Authorization"] == "Bearer tok"
    base = "http://supervisor/core/api/services/todo/"
    assert session.calls == [
        (base + "get_items?return_response", {"entity_id": "todo.einkauf"}),
        (base + "add_item", {"entity_id": "todo.einkauf", "item": "Mehl", "description": "500 g"}),
        (base + "add_item", {"entity_id": "todo.einkauf", "item": "Salz"}),
        (base + "update_item", {"entity_id": "todo.einkauf", "item": "1", "status": "completed"}),
        (base + "remove_item", {"entity_id": "todo.einkauf", "item": ["1"]}),
    ]


def test_ha_error_is_raised():
    ha = todo_sync.HaTodo("tok", "todo.fehlt", session=FakeSession(400, {"message": "not found"}))
    with pytest.raises(RuntimeError, match="todo.get_items: HTTP 400"):
        ha.items()


# --- Full rounds: real DB, fake HA list --------------------------------------------------------

class FakeHa:
    entity = "todo.einkauf"

    def __init__(self):
        self.list, self.uids = [], (str(i) for i in itertools.count(1))

    def items(self):
        return [dict(i) for i in self.list]

    def apply(self, op):
        if op[0] == "add":
            self.list.append({"uid": next(self.uids), "summary": op[1], "description": op[2], "status": NEEDS_ACTION})
        elif op[0] == "update":
            next(i for i in self.list if i["uid"] == op[1]).update(op[2])
        else:
            self.list = [i for i in self.list if i["uid"] != op[1]]

    def move(self, moves):
        for uid, previous in moves:
            item = next(i for i in self.list if i["uid"] == uid)
            self.list.remove(item)
            at = 0 if previous is None else next(n for n, i in enumerate(self.list) if i["uid"] == previous) + 1
            self.list.insert(at, item)

    def add(self, name):  # a user adds in HA
        self.apply(("add", name, ""))

    def set(self, name, status):
        next(i for i in self.list if i["summary"] == name)["status"] = status

    def view(self):
        return {i["summary"]: (i["status"] == COMPLETED, i["description"]) for i in self.list}


def view(client):
    return {i["name"]: bool(i["checked"]) for i in client.get("/api/shopping").json()["items"]}


def test_full_rounds(client, make_recipe):
    ha = FakeHa()
    sync = todo_sync.TodoSync(ha, shopping.TodoStore)
    rid = make_recipe("Suppe", 2, [("Kartoffeln", 500, "g", "Obst & Gemüse"), ("Äpfel", 2, "Stk.", "Obst & Gemüse")])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    client.post("/api/shopping", json={"name": "Kaffee"})

    sync.sync_once()
    assert ha.view() == {"Kaffee": (False, "Sonstiges"), "Kartoffeln": (False, "500 g · Obst & Gemüse"),
                         "Äpfel": (False, "2 Stk. · Obst & Gemüse")}
    assert [i["summary"] for i in ha.list] == ["Kartoffeln", "Äpfel", "Kaffee"]  # store order

    ha.set("Äpfel", COMPLETED)  # checked in HA (non-ASCII name)
    ha.add("Milch")  # via Assist
    sync.sync_once()
    assert view(client) == {"Kaffee": False, "Kartoffeln": False, "Milch": False, "Äpfel": True}

    client.post("/api/shopping/check", json={"name": "Kaffee", "unit": None, "checked": True})
    sync.sync_once()
    assert ha.view()["Kaffee"] == (True, "Sonstiges")

    client.post("/api/shopping/clear", json={"items": [{"name": "Kaffee"}]})  # clear a done item here: gone in HA too
    sync.sync_once()
    assert sorted(ha.view()) == ["Kartoffeln", "Milch", "Äpfel"]
    client.delete("/api/shopping/checked")  # all done items, as an app of the version before does
    sync.sync_once()
    assert sorted(ha.view()) == ["Kartoffeln", "Milch"]

    ha.list = [i for i in ha.list if i["summary"] != "Milch"]  # removed in HA: done here
    sync.sync_once()
    assert view(client)["Milch"] is True
    sync.sync_once()
    assert sorted(ha.view()) == ["Kartoffeln"]  # stable, not re-added


def test_failed_round_does_not_duplicate_items_from_ha(client):
    ha = FakeHa()
    ha.add("Milch")

    class Failing(FakeHa):
        def apply(self, op):
            raise RuntimeError("HA down")

    failing = Failing()
    failing.list = ha.list
    client.post("/api/shopping", json={"name": "Kaffee"})  # makes an HA op that fails
    with pytest.raises(RuntimeError):
        todo_sync.TodoSync(failing, shopping.TodoStore).sync_once()
    todo_sync.TodoSync(ha, shopping.TodoStore).sync_once()
    assert [i["name"] for i in client.get("/api/shopping").json()["items"]].count("Milch") == 1


def test_run_logs_failure_once_and_syncs_on_change(caplog):
    calls = []

    class Ha:
        entity = "todo.x"

        def items(self):
            calls.append(1)
            if len(calls) <= 2:
                raise RuntimeError("entity not found")
            return []

    class Store:
        read = staticmethod(lambda: [])
        last = staticmethod(lambda: {})
        save_last = staticmethod(lambda m: None)

    async def scenario():
        sync = todo_sync.TodoSync(Ha(), Store, interval=0.01)
        task = asyncio.create_task(sync.run())
        while len(calls) < 3:
            await asyncio.sleep(0.005)
        sync.interval = 60
        n = len(calls)
        await asyncio.sleep(0.02)
        sync.changed()  # a change in the app wakes it at once
        while len(calls) == n:
            await asyncio.sleep(0.005)
        task.cancel()

    caplog.set_level("INFO", "meal_planner.todo_sync")
    asyncio.run(scenario())
    messages = [r.getMessage() for r in caplog.records]
    assert messages == ["to-do sync with todo.x failed: entity not found", "to-do sync: working again"]


def test_a_change_during_a_sync_is_not_lost():
    """Review MP-11: a change while a sync runs wakes the next sync at once, not after the interval."""
    async def scenario():
        sync = todo_sync.TodoSync(None, None, interval=60)
        runs = []

        def sync_once():
            runs.append(1)
            if len(runs) == 1:
                sync.changed()  # the shopping list changed while this sync ran
        sync.sync_once = sync_once
        task = asyncio.create_task(sync.run())
        for _ in range(200):
            if len(runs) >= 2:
                break
            await asyncio.sleep(0.005)
        task.cancel()
        return len(runs)
    assert asyncio.run(scenario()) >= 2


def test_api_changes_wake_the_sync(client, monkeypatch):
    woken = []
    monkeypatch.setattr(state, "todo", type("T", (), {"changed": lambda self: woken.append(1)})())
    client.get("/api/shopping")
    client.post("/api/shopping", json={"name": "Kaffee"})
    client.post("/api/shopping", json={"name": " "})  # rejected: no sync
    assert woken == [1]


def test_sync_starts_only_with_todo_entity(monkeypatch):
    from fastapi.testclient import TestClient
    started = []

    class FakeListener:
        def __init__(self, *args):
            pass

        def run(self):
            return asyncio.sleep(3600)

    def fake_run(self):
        started.append(self.ha.entity)
        return asyncio.sleep(3600)

    monkeypatch.setattr(share, "ShareListener", FakeListener)
    monkeypatch.setattr(todo_sync.TodoSync, "run", fake_run)
    monkeypatch.setattr(ha_sensors.PlanSensors, "run", lambda self: asyncio.sleep(3600))  # no real HA
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    for opts in ({"update_ytdlp": False}, {"update_ytdlp": False, "todo_entity": "  "},
                 {"update_ytdlp": False, "todo_entity": "todo.einkauf"}):
        monkeypatch.setattr(config, "OPTS", opts)
        with TestClient(main.app):
            pass
    assert started == ["todo.einkauf"]
    assert state.todo is None  # reset when the app stops



# --- Store order (decision 0077) ---------------------------------------------------------------

def ha_list(*names, done=()):
    return [{"uid": n, "summary": n, "status": COMPLETED if n in done else NEEDS_ACTION} for n in names]


def ranked(**ranks):
    return {k.lower(): {"rank": (r, k.lower())} for k, r in ranks.items()}


def test_order_moves_put_open_items_in_store_order():
    ours = ranked(Milch=7, Apfel=0, Brot=1, Eis=8)
    assert order_moves(ha_list("Apfel", "Brot", "Milch", "Eis"), ours) == []  # in order: nothing to do
    assert order_moves(ha_list("Milch", "Apfel", "Brot"), ours) == [("Apfel", None), ("Brot", "Apfel")]
    # done items don't count, someone else's go last
    assert order_moves(ha_list("Fremd", "Eis", "Alt", "Apfel", done={"Alt"}), ours) == [("Apfel", None), ("Eis", "Apfel")]


class FakeWs:
    def __init__(self, answers):
        self.sent, self.answers = [], [{"type": "auth_required"}, {"type": "auth_ok"}, *answers]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def send(self, text):
        self.sent.append(__import__("json").loads(text))

    def recv(self):
        return __import__("json").dumps(self.answers.pop(0))


def test_moves_go_over_the_websocket_and_a_list_without_reordering_is_left_alone():
    ws = FakeWs([{"id": 1, "success": True}, {"id": 2, "success": True}])
    ha = todo_sync.HaTodo("tok", "todo.einkauf", ws="ws://x", connect=lambda url, open_timeout: ws)
    ha.move([("a", None), ("b", "a")])
    assert ws.sent == [{"type": "auth", "access_token": "tok"},
                       {"id": 1, "type": "todo/item/move", "entity_id": "todo.einkauf", "uid": "a"},
                       {"id": 2, "type": "todo/item/move", "entity_id": "todo.einkauf", "uid": "b", "previous_uid": "a"}]

    class Unsorted(FakeHa):
        moved = 0

        def move(self, moves):
            self.moved += 1
            ws = FakeWs([{"id": 1, "success": False, "error": {"code": "not_supported", "message": "no"}}])
            todo_sync.HaTodo("tok", self.entity, connect=lambda url, open_timeout: ws).move(moves)

    unsorted = Unsorted()
    unsorted.list = ha_list("Milch", "Apfel")
    sync = todo_sync.TodoSync(unsorted, FakeStore({"milch": ("Milch", "Milch, Käse & Eier"), "apfel": ("Apfel", "Obst & Gemüse")}))
    sync.sync_once()
    sync.sync_once()
    assert unsorted.moved == 1 and not sync.can_move  # tried once


class FakeStore:
    def __init__(self, items):
        self.items = items

    def read(self):
        return [dict(name=n, amount=None, unit=None, category=c, note=None, checked=0, manual=1) for n, c in self.items.values()]

    def last(self):
        return {k: False for k in self.items}

    def check(self, *a):
        pass

    def add(self, name):
        pass

    def save_last(self, mapping):
        pass

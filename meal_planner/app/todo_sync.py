"""Two-way sync of the shopping list with a Home Assistant to-do list (decision 0022).

With the option `todo_entity` (e.g. `todo.einkaufsliste`) the open items of the shopping list
appear in that HA to-do list: in the HA app, dashboards, widgets and for Assist ("Füge Milch zur
Einkaufsliste hinzu"). Changes on either side reach the other:

- checking off in HA checks off here, and the other way round;
- items added in HA become manual items here;
- items removed here (cleared, recipe taken off the list) are removed in HA;
- items removed in HA count as done here.

Each item's description holds its quantity, variant and category, and the open items are kept in the store
order of the app (decision 0077), so a phone widget of the to-do list reads like the shopping list. HA
reorders only over its WebSocket API (`todo/item/move`); a list that can't be reordered is left as it is.

Items are matched by name (case ignored), like the rows of the shopping list. To tell which side
changed, the last synced state per name is kept in the table `todo_sync` (name → checked):
without it a removed item would simply be copied back from the other side.
"""
import asyncio
import json
import logging

import requests
from app.importer import CATEGORIES
from app.names import name_key

log = logging.getLogger("meal_planner.todo_sync")

API = "http://supervisor/core/api"
WS = "ws://supervisor/core/websocket"
RANK = {c: n for n, c in enumerate(CATEGORIES)}
INTERVAL_S = 15
COMPLETED, NEEDS_ACTION = "completed", "needs_action"


# --- What the list looks like on both sides ----------------------------------------------

def fmt(amount, unit):
    """Same as the frontend's fmt(): 1500 g -> "1,5 kg", None -> "n.B."."""
    if amount is None:
        return "n.B."
    if unit in ("g", "ml") and amount >= 1000:
        amount, unit = amount / 1000, "kg" if unit == "g" else "l"
    text = f"{round(amount, 1):g}".replace(".", ",")
    return f"{text} {unit}" if unit else text


def our_items(rows):
    """Shopping rows (name, amount, unit, category, note, to_taste, checked, manual) -> {lname: {name, description,
    checked, rank}}, grouped by name like the list in the app: one row, all units, done when all are checked.
    rank: where it goes in store order (category, then name)."""
    groups = {}
    for r in rows:
        groups.setdefault(name_key(r["name"]), []).append(r)
    items = {}
    for key, members in groups.items():
        lead = next((m for m in members if not m["manual"]), members[0])
        parts = [fmt(m["amount"], m["unit"]) for m in members if not (m["manual"] and m["amount"] is None)]
        if any(m.get("to_taste") for m in members):
            parts.append(fmt(None, None))
        quantity = " + ".join(dict.fromkeys(parts))  # "n.B." once
        notes = list(dict.fromkeys(n for m in members for n in (m["note"] or "").split(", ") if n))
        category = lead.get("category")
        items[key] = {
            "name": lead["name"].strip(),
            "description": " · ".join(p for p in (quantity, ", ".join(notes), category) if p),
            "checked": all(m["checked"] for m in members),
            "rank": (RANK.get(category, len(RANK)), key),
        }
    return items


def their_items(ha_items):
    """HA to-do items -> {lname: {uid, name, description, checked}}; duplicates after the first are ignored."""
    items = {}
    for i in ha_items:
        key = name_key(i.get("summary"))
        if key and key not in items:
            items[key] = {"uid": i["uid"], "name": i["summary"].strip(), "description": i.get("description") or "",
                          "checked": i.get("status") == COMPLETED}
    return items


# --- Deciding what to do ----------------------------------------------------------------------

def plan_sync(ours, theirs, last):
    """Three-way merge. ours/theirs from our_items()/their_items(), last: {lname: checked} as of
    the previous sync. Returns (ha_ops, our_ops, new_last):
    ha_ops:  ("add", name, description) | ("update", uid, fields) | ("remove", uid)
    our_ops: ("check", lname, checked) | ("add", name)
    """
    ha_ops, our_ops, new_last = [], [], {}
    for key in sorted(set(ours) | set(theirs) | set(last)):
        o, t, was = ours.get(key), theirs.get(key), last.get(key)
        if o and t:
            if was is None or o["checked"] != was or o["checked"] == t["checked"]:
                checked = o["checked"]  # first sync, we changed (we win a conflict), or nothing to do
            else:
                checked = t["checked"]  # only HA changed
                our_ops.append(("check", key, checked))
            fields = {}
            if t["checked"] != checked:
                fields["status"] = COMPLETED if checked else NEEDS_ACTION
            if t["description"] != o["description"]:
                fields["description"] = o["description"]
            if fields:
                ha_ops.append(("update", t["uid"], fields))
            new_last[key] = checked
        elif o:
            if was is not None and o["checked"] == was:
                # Synced before, unchanged here, gone in HA: removed there, counts as done.
                if not o["checked"]:
                    our_ops.append(("check", key, True))
                new_last[key] = True
            elif not o["checked"]:
                ha_ops.append(("add", o["name"], o["description"]))
                new_last[key] = False
            else:
                new_last[key] = True  # done here and not in HA: nothing to show there
        elif t:
            if was is not None:
                ha_ops.append(("remove", t["uid"]))  # gone here: cleared or recipe taken off the list
            elif not t["checked"]:
                our_ops.append(("add", t["name"]))  # new in HA, e.g. via Assist
                new_last[key] = False
            # completed items that were never ours are left alone
    return ha_ops, our_ops, new_last


def order_moves(ha_items, ours):
    """HA's open items (in HA's order) -> [(uid, previous uid or None for the top)] that put them in store
    order. Items that aren't ours go last, in the order they have."""
    open_ = [i for i in ha_items if i.get("status") != COMPLETED]
    last = (len(RANK) + 1, "")
    want = sorted(open_, key=lambda i: ours[k]["rank"] if (k := name_key(i.get("summary"))) in ours else last)
    current, desired, moves = [i["uid"] for i in open_], [i["uid"] for i in want], []
    for n, uid in enumerate(desired):
        if current[n] != uid:
            current.remove(uid)
            current.insert(n, uid)
            moves.append((uid, desired[n - 1] if n else None))
    return moves


class CannotMove(Exception):
    """The to-do list doesn't support reordering (e.g. a list of another integration)."""


# --- Talking to HA ------------------------------------------------------------------------------

class HaTodo:
    """The to-do services of HA's REST API, reached through the Supervisor."""

    def __init__(self, token, entity, base=API, session=None, ws=WS, connect=None):
        self.entity, self.base, self.token, self.ws, self.connect = entity, base, token, ws, connect
        self.http = session or requests.Session()
        self.http.headers["Authorization"] = f"Bearer {token}"

    def call(self, service, data, response=False):
        url = f"{self.base}/services/todo/{service}" + ("?return_response" if response else "")
        r = self.http.post(url, json={"entity_id": self.entity, **data}, timeout=15)
        if r.status_code >= 400:
            raise RuntimeError(f"todo.{service}: HTTP {r.status_code} {r.text[:200]}")
        return r.json()

    def items(self):
        reply = self.call("get_items", {}, response=True)
        return reply["service_response"][self.entity]["items"]

    def apply(self, op):
        kind = op[0]
        if kind == "add":
            self.call("add_item", {"item": op[1], **({"description": op[2]} if op[2] else {})})
        elif kind == "update":
            self.call("update_item", {"item": op[1], **op[2]})
        elif kind == "remove":
            self.call("remove_item", {"item": [op[1]]})

    def move(self, moves):
        """Moves (uid, previous uid or None) over one WebSocket connection; CannotMove if HA says the list
        can't be reordered."""
        connect = self.connect
        if connect is None:
            from websockets.sync.client import connect
        with connect(self.ws, open_timeout=15) as ws:
            ws.recv()  # auth_required
            ws.send(json.dumps({"type": "auth", "access_token": self.token}))
            if json.loads(ws.recv()).get("type") != "auth_ok":
                raise RuntimeError("todo/item/move: authentication failed")
            for n, (uid, previous) in enumerate(moves, 1):
                ws.send(json.dumps({"id": n, "type": "todo/item/move", "entity_id": self.entity, "uid": uid,
                                    **({"previous_uid": previous} if previous else {})}))
                reply = json.loads(ws.recv())
                if not reply.get("success"):
                    error = reply.get("error") or {}
                    if error.get("code") == "not_supported":
                        raise CannotMove(error.get("message"))
                    raise RuntimeError(f"todo/item/move: {error.get('message') or reply}")


class TodoSync:
    """store: read() -> shopping rows, check(lname, checked), add(name),
    last() -> {lname: checked}, save_last(mapping). All blocking (SQLite)."""

    def __init__(self, ha, store, interval=INTERVAL_S):
        self.ha, self.store, self.interval = ha, store, interval
        self.wake = asyncio.Event()
        self.loop = None
        self.failing = False
        self.can_move = True

    def sync_once(self):
        ours = our_items(self.store.read())
        ha_items = self.ha.items()
        theirs = their_items(ha_items)
        ha_ops, our_ops, new_last = plan_sync(ours, theirs, self.store.last())
        for op in our_ops:
            if op[0] == "check":
                self.store.check(op[1], op[2])
            else:
                self.store.add(op[1])
        for op in ha_ops:
            self.ha.apply(op)
        self.store.save_last(new_last)
        if ha_ops or our_ops:
            log.info("to-do sync: %d change(s) to HA, %d from HA", len(ha_ops), len(our_ops))
        if self.can_move:
            self.sort(self.ha.items() if ha_ops else ha_items, our_items(self.store.read()) if our_ops else ours)

    def sort(self, ha_items, ours):
        """Open items in store order (decision 0077)."""
        if not (moves := order_moves(ha_items, ours)):
            return
        try:
            self.ha.move(moves)
        except CannotMove as e:
            self.can_move = False
            log.info("to-do sync: %s can't be reordered (%s); the items stay in the order they were added", self.ha.entity, e)

    def changed(self):
        """Called after the shopping list changed (from any thread): sync soon."""
        if self.loop:
            self.loop.call_soon_threadsafe(self.wake.set)

    async def run(self):
        self.loop = asyncio.get_running_loop()
        while True:
            self.wake.clear()  # before the sync: a change during it wakes the next one (review MP-11)
            try:
                await asyncio.to_thread(self.sync_once)
                if self.failing:
                    log.info("to-do sync: working again")
                self.failing = False
            except Exception as e:  # HA restarting, entity missing: log once, keep trying
                if not self.failing:
                    log.warning("to-do sync with %s failed: %s", self.ha.entity, e)
                self.failing = True
            try:
                await asyncio.wait_for(self.wake.wait(), self.interval)
            except TimeoutError:
                pass

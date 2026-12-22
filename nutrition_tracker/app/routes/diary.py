"""Diary (decision 0038): entries, bulk changes, a day, a range of days for the phone, the week."""
import sqlite3
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from app import products
from app.db import q, run, tx
from app.diary import ENTRY_COLUMNS, entry_out, entry_values, insert_entry, needs_planner, own_entry, stamp
from app.planner import planner_recipe
from app.models import SLOTS, BulkIn, EntryIn
from app.nutrition import totals
from app.persons import Person
from app.profiles import profile_of

router = APIRouter()

ENTRIES_MAX_DAYS = 92


@router.put("/api/entries/{eid}")
def put_entry(eid: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")], b: EntryIn, me: Person):
    """Create or change an entry; the id is made by the app. Sending the same entry again changes nothing.
    A deleted entry comes back (undo), unless the change was made from an older state (base): then it
    was changed or deleted on another device meanwhile, and the newer state wins (409)."""
    # A recipe of the Essensplaner is asked for before the write lock is taken: everyone else's changes would
    # wait for that call (review 2026-12-22 BE-3). The entry is read again inside the transaction.
    with tx() as c:
        before = own_entry(c, me, eid)
    planner = planner_recipe(b.planner_recipe_id) if needs_planner(b, before) else None
    with tx(immediate=True) as c:
        if run(c, "SELECT 1 FROM entries WHERE id=? AND person_id<>?", eid, me["id"]):
            raise HTTPException(409, "Diese Eintrags-ID ist schon vergeben.")
        old = own_entry(c, me, eid)
        v = entry_values(b, me, old, planner)
        if old and not old["deleted"] and all(v[k] == old[k] for k in ENTRY_COLUMNS):
            return entry_out(old)  # sent again (the answer got lost): nothing to do
        if old and b.base is not None and b.base != old["updated"]:
            raise HTTPException(409, "Der Eintrag wurde inzwischen auf einem anderen Gerät "
                                     + ("gelöscht." if old["deleted"] else "geändert."))
        now = stamp()
        try:
            run(c, f"INSERT INTO entries(id,{','.join(ENTRY_COLUMNS)},deleted,updated) VALUES(?,{','.join('?' * len(ENTRY_COLUMNS))},0,?) "
                   f"ON CONFLICT(id) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in ENTRY_COLUMNS)},deleted=0,updated=excluded.updated",
                eid, *(v[k] for k in ENTRY_COLUMNS), now)
        except sqlite3.IntegrityError:  # brought back while the plan entry was recorded again
            raise HTTPException(409, "Diese Mahlzeit ist schon als gegessen eingetragen.") from None
        return entry_out(own_entry(c, me, eid))


@router.delete("/api/entries/{eid}")
def delete_entry(eid: str, me: Person):
    """Marks the entry deleted (undo: bulk restore). Deleting twice is fine."""
    q("UPDATE entries SET deleted=1, updated=? WHERE id=? AND person_id=?", stamp(), eid, me["id"])
    return {"ok": True}


@router.post("/api/entries/bulk")
def bulk(b: BulkIn, me: Person):
    now = stamp()
    with tx(immediate=True) as c:
        rows = {e["id"]: e for e in run(c, f"SELECT * FROM entries WHERE person_id=? AND id IN ({','.join('?' * len(b.ids))})",
                                        me["id"], *b.ids)}
        if b.action in ("delete", "restore"):
            for eid in rows:  # a meal recorded with "Gegessen?" comes back only if it wasn't recorded again
                run(c, "UPDATE entries SET deleted=?, updated=? WHERE id=? AND NOT (?=0 AND plan_id IS NOT NULL AND EXISTS("
                       "SELECT 1 FROM entries x WHERE x.person_id=entries.person_id AND x.plan_id=entries.plan_id AND x.deleted=0))",
                    int(b.action == "delete"), now, eid, int(b.action == "delete"))
            back = run(c, f"SELECT * FROM entries WHERE deleted=0 AND updated=? AND id IN ({','.join('?' * len(rows))})",
                       now, *rows) if b.action == "restore" and rows else []
            return {"changed": len(rows), "entries": [entry_out(e) for e in back]}
        if b.action == "move":
            if not b.day and not b.slot:
                raise HTTPException(400, "Bitte einen Tag oder eine Mahlzeit wählen.")
            for e in rows.values():
                run(c, "UPDATE entries SET day=?, slot=?, updated=? WHERE id=?",
                    b.day.isoformat() if b.day else e["day"], b.slot or e["slot"], now, e["id"])
            changed = list(rows)
        else:
            if not b.day:
                raise HTTPException(400, "Bitte einen Tag wählen.")
            if not b.new_ids or len(b.new_ids) != len(b.ids) or len(set(b.new_ids)) != len(b.new_ids):
                raise HTTPException(400, "Für jede Kopie wird eine neue ID gebraucht.")
            changed = []
            for old_id, new_id in zip(b.ids, b.new_ids, strict=True):
                e = rows.get(old_id)
                taken = run(c, "SELECT person_id FROM entries WHERE id=?", new_id)
                if not e or e["deleted"] or taken:  # already copied (sent twice) or nothing to copy
                    if taken and taken[0]["person_id"] == me["id"]:
                        changed.append(new_id)
                    continue
                copy = {**e, "day": b.day.isoformat(), "slot": b.slot or e["slot"], "plan_id": None}
                insert_entry(c, new_id, copy, now)
                changed.append(new_id)
        entries = run(c, f"SELECT * FROM entries WHERE id IN ({','.join('?' * len(changed))})", *changed) if changed else []
    return {"changed": len(changed), "entries": [entry_out(e) for e in entries]}


@router.get("/api/diary")
def diary(day: date, me: Person):
    """One day of this person: entries by time, sums per slot and day, goals and slot times."""
    entries = [entry_out(e) for e in q("SELECT * FROM entries WHERE person_id=? AND day=? AND deleted=0 ORDER BY time, rowid",
                                       me["id"], day.isoformat())]
    profile = profile_of(me["id"])
    return {
        "day": day.isoformat(),
        "entries": entries,
        "slots": {s: totals([e for e in entries if e["slot"] == s]) for s in SLOTS},
        "totals": totals(entries),
        "goals": profile["goals"],
        "noon_from": profile["noon_from"],
        "evening_from": profile["evening_from"],
    }


@router.get("/api/entries")
def entries_between(me: Person, start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")]):
    """This person's entries (not deleted) from one day to another, for the copy on the phone (decision 0041)."""
    if end < start or (end - start).days >= ENTRIES_MAX_DAYS:
        raise HTTPException(400, f"Bitte höchstens {ENTRIES_MAX_DAYS} Tage auf einmal.")
    return [entry_out(e) for e in q("SELECT * FROM entries WHERE person_id=? AND day BETWEEN ? AND ? AND deleted=0 "
                                    "ORDER BY day, time, rowid", me["id"], start.isoformat(), end.isoformat())]


@router.get("/api/week")
def week(day: date, me: Person):
    """The week (Monday to Sunday) around day: sums per day and for the week, and the day goals."""
    start = day - timedelta(days=day.weekday())
    days = [(start + timedelta(days=n)).isoformat() for n in range(7)]
    entries = q("SELECT day, " + ",".join(products.NUTRIENTS) + " FROM entries WHERE person_id=? AND day BETWEEN ? AND ? "
                "AND deleted=0", me["id"], days[0], days[-1])
    per_day = [[e for e in entries if e["day"] == d] for d in days]
    return {
        "start": days[0],
        "days": [{"day": d, "count": len(es), **totals(es)} for d, es in zip(days, per_day, strict=True)],
        "totals": totals(entries),
        "goals": profile_of(me["id"])["goals"],
    }

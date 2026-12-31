"""Diary (decision 0038): entries, bulk changes, a day, a range of days for the phone, the week."""
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from app import diary, products
from app.db import q, tx
from app.diary import PlannerNeeded, entry_out, needs_planner, own_entry, stamp
from app.planner import planner_recipe
from app.models import SLOTS, BulkIn, EntryIn
from app.nutrition import totals
from app.persons import Person
from app.profiles import profile_of

router = APIRouter()

ENTRIES_MAX_DAYS = 92


def ask_planner(b: EntryIn):
    """The Essensplaner's recipe for diary.save_entry, or its 404 when the phone's values take its place."""
    try:
        return planner_recipe(b.planner_recipe_id)
    except HTTPException as e:  # deleted in the Essensplaner meanwhile: entry_values uses the phone's values (BUG-043)
        if e.status_code != 404 or b.fallback is None:
            raise
        return e


@router.put("/api/entries/{eid}")
def put_entry(eid: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")], b: EntryIn, me: Person):
    """Create or change an entry; the id is made by the app. Sending the same entry again changes nothing.
    A deleted entry comes back (undo), unless the change was made from an older state (base): then it
    was changed or deleted on another device meanwhile, and the newer state wins (409)."""
    # A recipe of the Essensplaner is asked for before the write lock is taken: everyone else's changes would
    # wait for that call (review 2026-12-22 BE-3). The entry is read again inside the transaction.
    with tx() as c:
        before = own_entry(c, me, eid)
    planner = ask_planner(b) if needs_planner(b, before) else None
    try:
        with tx(immediate=True) as c:
            return diary.save_entry(c, me, eid, b, planner)
    except PlannerNeeded:  # the entry became another item in between: ask now, without the lock, and try once more (BUG-147)
        planner = ask_planner(b)
    with tx(immediate=True) as c:
        return diary.save_entry(c, me, eid, b, planner)


@router.delete("/api/entries/{eid}")
def delete_entry(eid: str, me: Person):
    """Marks the entry deleted (undo: bulk restore). Deleting twice is fine."""
    q("UPDATE entries SET deleted=1, updated=? WHERE id=? AND person_id=?", stamp(), eid, me["id"])
    return {"ok": True}


@router.post("/api/entries/bulk")
def bulk(b: BulkIn, me: Person):
    with tx(immediate=True) as c:
        return diary.bulk_change(c, me, b)


@router.get("/api/diary")
def diary_day(day: date, me: Person):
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

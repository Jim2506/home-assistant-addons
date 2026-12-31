"""Body measurements and Bericht (decision 0040)."""
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app import products
from app.db import q, tx
from app.models import Kind, MeasurementIn
from app.nutrition import bmi
from app.persons import Person
from app.profiles import profile_of

router = APIRouter()

MEASURE_RANGE = {"weight": (20, 400), "hip": (30, 300), "waist": (30, 300)}  # kg, cm, cm
MEASURE_NAME = {"weight": "Gewicht", "hip": "Hüfte", "waist": "Taille"}


def check_day(day: date):
    if day > date.today():
        raise HTTPException(400, "Messungen in der Zukunft gehen nicht.")


@router.put("/api/measurements/{kind}/{day}")
def put_measurement(kind: Kind, day: date, b: MeasurementIn, me: Person):
    """Sets the value of a day (one per kind and day); sending it again changes nothing. With from_day the
    value is moved: that day's value is removed in the same transaction, so a refused move changes nothing.
    The answer has the day's value before the change (was, None if it had none), which an undo puts back
    (BUG-016): the phone doesn't know the values outside the period it shows. The phone sends its change id
    (change): the same change sent again (its answer was lost) answers the was of the first (BUG-045)."""
    check_day(day)
    low, high = MEASURE_RANGE[kind]
    if not low <= b.value <= high:
        unit = "kg" if kind == "weight" else "cm"
        raise HTTPException(400, f"{MEASURE_NAME[kind]} muss zwischen {low} und {high} {unit} liegen.")
    with tx(immediate=True):  # read, then written: someone else may write right now (BUG-120)
        old = q("SELECT value, change, was FROM measurements WHERE person_id=? AND kind=? AND day=?", me["id"], kind, day.isoformat())
        was = old[0]["value"] if old else None
        if old and b.change is not None and old[0]["change"] == b.change:
            was = old[0]["was"]  # sent again: what the day had before the first time
        if b.from_day is not None and b.from_day != day:
            q("DELETE FROM measurements WHERE person_id=? AND kind=? AND day=?", me["id"], kind, b.from_day.isoformat())
        q("INSERT INTO measurements(person_id, kind, day, value, updated, change, was) VALUES(?,?,?,?,?,?,?) "
          "ON CONFLICT(person_id, kind, day) DO UPDATE SET value=excluded.value, updated=excluded.updated, "
          "change=excluded.change, was=excluded.was",
          me["id"], kind, day.isoformat(), round(b.value, 2), datetime.now().isoformat(timespec="seconds"), b.change, was)
    return {"kind": kind, "day": day.isoformat(), "value": round(b.value, 2), "was": was}


@router.delete("/api/measurements/{kind}/{day}")
def delete_measurement(kind: Kind, day: date, me: Person):
    q("DELETE FROM measurements WHERE person_id=? AND kind=? AND day=?", me["id"], kind, day.isoformat())
    return {"ok": True}


@router.get("/api/report")
def report(me: Person, kind: Kind = "weight", days: Annotated[int, Query(ge=7, le=3660)] = 30):
    """The Bericht of one kind: values of the last `days` days (oldest first) with the change to the value
    before and, for weight, the BMI; the last value before them (before) and the latest value overall;
    for weight start, target and progress.
    start: the start weight of the profile, else the first weight entered."""
    rows = q("SELECT day, value FROM measurements WHERE person_id=? AND kind=? ORDER BY day", me["id"], kind)
    profile = profile_of(me["id"])
    since = (date.today() - timedelta(days=days)).isoformat()
    values, previous, before = [], None, None
    for r in rows:
        if r["day"] >= since:
            values.append({"day": r["day"], "value": r["value"],
                           "change": None if previous is None else round(r["value"] - previous["value"], 2),
                           "bmi": bmi(r["value"], profile["height_cm"]) if kind == "weight" else None})
        else:
            before = r
        previous = r
    latest = rows[-1] if rows else None
    out = {"kind": kind, "days": days, "since": since, "values": values, "before": before, "latest": latest,
           "first": rows[0] if rows else None, "height_cm": profile["height_cm"]}
    if kind == "weight":
        start = profile["start_weight"] or (rows[0]["value"] if rows else None)
        target = profile["target_weight"]
        current = latest["value"] if latest else None
        progress = None
        if start is not None and target is not None and current is not None and start != target:
            progress = products.whole(max(0.0, min(1.0, (start - current) / (start - target))) * 100)
        out |= {"start": start, "target": target, "bmi": bmi(current, profile["height_cm"]),
                "since_start": None if start is None or current is None else round(current - start, 2),
                "to_target": None if target is None or current is None else round(current - target, 2),
                "progress": progress}
    return out

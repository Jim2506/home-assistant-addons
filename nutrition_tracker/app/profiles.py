"""A person's profile: body data, day goals and slot times; whether their sensors are on."""
from app import config, ha_sensors, llm, products, state  # noqa: F401  (config before llm: it sets ANTHROPIC_MODEL)
from app.db import q, run, tx
from app.models import DEFAULT_SLOT_START

SLOT_TIME = {"morning": "08:00", "noon": "12:30", "evening": "19:00"}  # for days other than today


def profile_of(pid):
    rows = q("SELECT * FROM profiles WHERE person_id=?", pid)
    p = rows[0] if rows else {}
    return {
        "height_cm": p.get("height_cm"), "start_weight": p.get("start_weight"), "target_weight": p.get("target_weight"),
        "goals": {k: p.get(k) for k in products.MACROS},
        "noon_from": p.get("noon_from") or DEFAULT_SLOT_START["noon"],
        "evening_from": p.get("evening_from") or DEFAULT_SLOT_START["evening"],
    }


def sensors_of(pid):
    """available: inside HA; key: switched on, with these entity ids."""
    row = q("SELECT key FROM ha_sensors WHERE person_id=?", pid)
    key = row[0]["key"] if row else None
    return {"available": state.sensors is not None, "on": bool(key), "entities": ha_sensors.entity_ids(key) if key else []}


def profile_answer(me):
    """The profile as the app gets it: the person, what is available (model, Essensplaner, sensors) and the profile."""
    return {"person": me, "llm": llm.available(), "planner": state.planner.available(), "sensors": sensors_of(me["id"]),
            **profile_of(me["id"])}


def slot_at(clock, profile):
    """The meal slot a time of day falls into."""
    return "evening" if clock >= profile["evening_from"] else "noon" if clock >= profile["noon_from"] else "morning"


def default_time(slot, profile):
    """A time inside the slot, for entries on other days than today: the usual one if it lies in the slot, else
    half an hour after the slot's start, or the start itself if the slot is shorter (defaultTime in entry-form.js)."""
    if slot_at(SLOT_TIME[slot], profile) == slot:
        return SLOT_TIME[slot]
    start = {"morning": "00:00", "noon": profile["noon_from"], "evening": profile["evening_from"]}[slot]
    minutes = int(start[:2]) * 60 + int(start[3:]) + 30
    later = f"{minutes // 60:02}:{minutes % 60:02}"
    return later if minutes < 24 * 60 and slot_at(later, profile) == slot else start


def save_profile(me, b):
    """Writes the profile; when the slot times change, the person's entries that followed the old times move to
    the meal the new times give (decision 0096). An entry whose meal already differed from its time was put
    there on purpose (a meal's „+“, picked by hand, moved, „Gegessen?“) and stays. "updated" is kept: the meal
    follows from the rule, and an offline change made from the entry's state before must not be refused (0045).
    Returns the moved entries as [{id, day, from, to}]."""
    pid = me["id"]
    with tx(immediate=True) as c:
        old = profile_of(pid)
        run(c, "INSERT OR REPLACE INTO profiles(person_id,height_cm,start_weight,target_weight,kcal,protein,carbs,fat,"
               "noon_from,evening_from) VALUES(?,?,?,?,?,?,?,?,?,?)", pid, b.height_cm, b.start_weight, b.target_weight,
            *(getattr(b.goals, k) for k in products.MACROS), b.noon_from, b.evening_from)
        new = {"noon_from": b.noon_from, "evening_from": b.evening_from}
        if (old["noon_from"], old["evening_from"]) == (b.noon_from, b.evening_from):
            return []
        moved = []
        for e in q("SELECT id, day, time, slot FROM entries WHERE person_id=? AND deleted=0 ORDER BY day, time", pid):
            to = slot_at(e["time"], new)
            if e["slot"] == slot_at(e["time"], old) and to != e["slot"]:
                moved.append({"id": e["id"], "day": e["day"], "from": e["slot"], "to": to})
        c.executemany("UPDATE entries SET slot=? WHERE id=?", [(m["to"], m["id"]) for m in moved])
        return moved

"""A person's profile: body data, day goals and slot times; whether their sensors are on."""
from app import config, ha_sensors, llm, products, state  # noqa: F401  (config before llm: it sets ANTHROPIC_MODEL)
from app.db import q
from app.models import DEFAULT_SLOT_START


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
    return {"available": state.SENSORS is not None, "on": bool(key), "entities": ha_sensors.entity_ids(key) if key else []}


def profile_answer(me):
    """The profile as the app gets it: the person, what is available (model, Essensplaner, sensors) and the profile."""
    return {"person": me, "llm": llm.available(), "planner": state.PLANNER.available(), "sensors": sensors_of(me["id"]),
            **profile_of(me["id"])}


def slot_at(clock, profile):
    """The meal slot a time of day falls into."""
    return "evening" if clock >= profile["evening_from"] else "noon" if clock >= profile["noon_from"] else "morning"

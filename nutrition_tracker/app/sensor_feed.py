"""What the HA sensors show (decision 0043): who switched them on and their day (ha_sensors publishes it)."""
from datetime import date

from app import products
from app.db import q
from app.nutrition import bmi
from app.profiles import profile_of


def sensor_persons():
    return q("SELECT s.person_id id, s.key, coalesce(p.name, 'Unbekannt') name FROM ha_sensors s "
             "LEFT JOIN persons p ON p.id=s.person_id ORDER BY s.key")


def sensor_day(pid):
    """Today of a person for the sensors: sums of kcal and macros, goals, number of entries, latest weight."""
    day = date.today().isoformat()
    rows = q("SELECT kcal, protein, carbs, fat FROM entries WHERE person_id=? AND day=? AND deleted=0", pid, day)
    profile = profile_of(pid)
    w = q("SELECT day, value FROM measurements WHERE person_id=? AND kind='weight' ORDER BY day DESC LIMIT 1", pid)
    return {"day": day, "totals": {k: sum(r[k] or 0 for r in rows) for k in products.MACROS}, "goals": profile["goals"],
            "entries": len(rows),
            "weight": {"value": w[0]["value"], "day": w[0]["day"], "bmi": bmi(w[0]["value"], profile["height_cm"])} if w else None}

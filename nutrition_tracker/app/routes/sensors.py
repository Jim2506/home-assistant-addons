"""Sensors in Home Assistant (decision 0043): switching a person's sensors on and off."""
from fastapi import APIRouter, HTTPException

from app import ha_sensors, state
from app.db import q, run, tx
from app.models import SensorsIn
from app.persons import Person
from app.profiles import sensors_of

router = APIRouter()


@router.put("/api/sensors")
def set_sensors(b: SensorsIn, me: Person):
    """Show (or no longer show) this person's day as HA sensors; every HA user can read them."""
    if b.on:
        if state.SENSORS is None:
            raise HTTPException(400, "Sensoren gibt es nur, wenn das Add-on in Home Assistant läuft.")
        if not me["identified"]:
            raise HTTPException(400, "Ohne Home-Assistant-Benutzer gibt es keine Sensoren.")
        if not q("SELECT 1 FROM ha_sensors WHERE person_id=?", me["id"]):
            key = state.SENSORS.key_for(me, set())  # asks HA, so outside the transaction
            with tx(immediate=True) as c:  # two quick taps, or two persons with the same name at once
                taken = {r["key"] for r in run(c, "SELECT key FROM ha_sensors WHERE person_id<>?", me["id"])}
                key = ha_sensors.unique_key(key, taken)
                run(c, "INSERT INTO ha_sensors(person_id, key) VALUES(?,?) ON CONFLICT(person_id) DO NOTHING", me["id"], key)
    else:
        with tx(immediate=True) as c:
            row = run(c, "SELECT key FROM ha_sensors WHERE person_id=?", me["id"])
            run(c, "DELETE FROM ha_sensors WHERE person_id=?", me["id"])
        if row and state.SENSORS:
            state.SENSORS.forget(row[0]["key"])
    return sensors_of(me["id"])

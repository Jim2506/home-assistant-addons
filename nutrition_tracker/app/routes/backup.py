"""Backup: one person's diary as one JSON file (decision 0065).

The file holds what belongs to the person who downloads it (entries, profile, measurements, own recipes,
favourites) and all products, which everyone shares. Restoring adds to the person who restores it, so a
file moves to another installation or another HA user; nothing already here is overwritten.
"""
import json
from datetime import date

from fastapi import APIRouter
from fastapi.responses import Response

from app import backup, guard
from app.db import tx
from app.models import BackupIn
from app.persons import Person

router = APIRouter()


@router.get("/api/backup")
def export_backup(me: Person):
    """Download of the person's data and all products. Deleted entries, recent searches and the sensors stay out."""
    with tx() as c:
        data = backup.export_data(c, me)
    return Response(json.dumps(data, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="ernaehrungstagebuch-{date.today().isoformat()}.json"'})


@router.post("/api/backup", max_body_size=guard.RESTORE_MAX)
def import_backup(b: BackupIn, me: Person):
    """Add a backup file to this person. Products already here (same EAN, or name and brand) are used as they
    are; an own recipe of the same name stays; entries already here (same id) stay; a measurement of a day
    already here stays; the profile only comes in if this person has none yet."""
    photos = backup.recipe_photos(b)  # checked before anything is stored
    plan = backup.plan_entries_for(b.entries)  # outside the transaction: it asks the Essensplaner
    with tx(immediate=True) as c:
        return backup.restore(c, me, b, photos, plan)

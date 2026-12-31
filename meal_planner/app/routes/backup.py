"""Backup: the Essensplaner's data as one JSON file (decisions 0029, 0065); the rules are in app/backup.py."""
import json
from datetime import date

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app import backup, guard
from app.db import tx
from app.models import BackupIn
from app.tracker_bridge import in_tracker, setting

router = APIRouter()


@router.get("/api/backup")
def export_backup():
    """Download of all recipes (with ratings, tags and pictures), collections, pantry staples, products, the
    plan, the shopping list, the nutrition estimates and the items added by hand (decision 0065). What only
    belongs to this installation stays out: the to-do sync, import jobs, the Claude log, settings. After the move,
    424 while the Ernährungstagebuch is stopped: the products are there (BUG-152, decision 0104)."""
    return Response(json.dumps(backup.export_data(), ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="essensplaner-{date.today().isoformat()}.json"'})


@router.get("/api/backup/check")
def check_backup():
    """Would the download work now? The app asks first, since a browser can't show a refused download's message."""
    backup.check_export()
    return {"ok": True}


@router.post("/api/backup", max_body_size=guard.RESTORE_MAX)
def import_backup(b: BackupIn):
    """Add what a backup file has and this installation doesn't. A recipe already saved (same title and link)
    is skipped, so importing the same file twice changes nothing. Products go where they live now: here, or in
    the Ernährungstagebuch after the move (review MP-3); first, so a refusal there changes nothing here. After
    the move, a file with products is refused while the Ernährungstagebuch is stopped: here no one would read
    them (BUG-030, decision 0091)."""
    tracker_ids = backup.products_to_tracker(b.products) if b.products and in_tracker() else None
    if b.products and tracker_ids is None and setting("products_moved"):
        raise HTTPException(424, "Das Ernährungstagebuch läuft nicht. Die Produkte des Backups gehören dorthin: "
                                 "starte es und spiele das Backup dann noch einmal ein.")
    with tx(immediate=True) as c:
        return backup.restore(c, b, tracker_ids)

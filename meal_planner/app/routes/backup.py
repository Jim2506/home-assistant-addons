"""Backup: the Essensplaner's data as one JSON file (decisions 0029, 0065); the rules are in app/backup.py."""
import json
from datetime import date

from fastapi import APIRouter
from fastapi.responses import Response

from app import backup, guard
from app.db import tx
from app.models import BackupIn
from app.tracker_bridge import in_tracker

router = APIRouter()


@router.get("/api/backup")
def export_backup():
    """Download of all recipes (with ratings, tags and pictures), collections, pantry staples, products, the
    plan, the shopping list, the nutrition estimates and the items added by hand (decision 0065). What only
    belongs to this installation stays out: the to-do sync, import jobs, the Claude log, settings."""
    return Response(json.dumps(backup.export_data(), ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="essensplaner-{date.today().isoformat()}.json"'})


@router.post("/api/backup", max_body_size=guard.RESTORE_MAX)
def import_backup(b: BackupIn):
    """Add what a backup file has and this installation doesn't. A recipe already saved (same title and link)
    is skipped, so importing the same file twice changes nothing. Products go where they live now: here, or in
    the Ernährungstagebuch after the move (review MP-3); first, so a refusal there changes nothing here."""
    tracker_ids = backup.products_to_tracker(b.products) if b.products and in_tracker() else None
    with tx(immediate=True) as c:
        return backup.restore(c, b, tracker_ids)

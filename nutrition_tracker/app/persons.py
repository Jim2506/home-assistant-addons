"""Persons (decision 0038): the HA users that open the tracker, as a FastAPI dependency.

HA's ingress sends the logged-in user; the Supervisor sets these headers itself and drops ones the
browser sends. Inside HA only ingress requests get here (only_ingress), so they can be trusted. Without
them outside HA (local development, tests without headers) everything belongs to one local person; inside HA
such a request is refused, or every diary would merge into that one (review 2026-12-22 BE-4).
"""
import logging
import os
from datetime import date, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.db import q

LOCAL_PERSON = ("local", "Ich")
seen = {}  # person id -> (name, day) as last stored: the person is written when the name changes, once a day else
log = logging.getLogger("nutrition_tracker.persons")


def person(request: Request):
    uid = (request.headers.get("x-remote-user-id") or "").strip()
    name = (request.headers.get("x-remote-user-display-name") or request.headers.get("x-remote-user-name") or "").strip()
    identified = bool(uid)
    if not uid:
        # The Essensplaner's own calls (api/link/..., only from it) may come without a user: its background
        # fetch of the products, which reads no diary.
        if os.environ.get("SUPERVISOR_TOKEN") and not request.url.path.startswith("/api/link/"):
            log.warning("request without Home Assistant user headers refused: %s", request.url.path)
            raise HTTPException(403, "Ohne angemeldeten Home-Assistant-Benutzer gibt es kein Tagebuch. Bitte neu laden.")
        uid, name = LOCAL_PERSON
    name = name[:100] or "Unbekannt"
    today = date.today().isoformat()
    if seen.get(uid) != (name, today):
        now = datetime.now().isoformat(timespec="seconds")
        q("INSERT INTO persons(id,name,first_seen,last_seen) VALUES(?,?,?,?) "
          "ON CONFLICT(id) DO UPDATE SET name=excluded.name, last_seen=excluded.last_seen", uid, name, now, now)
        seen[uid] = (name, today)
    return {"id": uid, "name": name, "identified": identified}


Person = Annotated[dict, Depends(person)]


def other_persons(me):
    """The other persons of this installation (opened the tracker at least once), to share recipes with."""
    return q("SELECT id, name FROM persons WHERE id<>? ORDER BY name COLLATE NOCASE", me["id"])

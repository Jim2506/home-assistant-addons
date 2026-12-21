"""Persons (decision 0038): the HA users that open the tracker, as a FastAPI dependency.

HA's ingress sends the logged-in user; the Supervisor sets these headers itself and drops ones the
browser sends. Inside HA only ingress requests get here (only_ingress), so they can be trusted. Without
them (local development, tests without headers) everything belongs to one local person.
"""
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request

from app.db import q

LOCAL_PERSON = ("local", "Ich")
seen = {}  # person id -> name as last stored, so a request doesn't write the person every time


def person(request: Request):
    uid = (request.headers.get("x-remote-user-id") or "").strip()
    name = (request.headers.get("x-remote-user-display-name") or request.headers.get("x-remote-user-name") or "").strip()
    identified = bool(uid)
    if not uid:
        uid, name = LOCAL_PERSON
    name = name[:100] or "Unbekannt"
    if seen.get(uid) != name:
        now = datetime.now().isoformat(timespec="seconds")
        q("INSERT INTO persons(id,name,first_seen,last_seen) VALUES(?,?,?,?) "
          "ON CONFLICT(id) DO UPDATE SET name=excluded.name, last_seen=excluded.last_seen", uid, name, now, now)
        seen[uid] = name
    return {"id": uid, "name": name, "identified": identified}


Person = Annotated[dict, Depends(person)]


def other_persons(me):
    """The other persons of this installation (opened the tracker at least once), to share recipes with."""
    return q("SELECT id, name FROM persons WHERE id<>? ORDER BY name COLLATE NOCASE", me["id"])

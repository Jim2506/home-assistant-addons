"""Cooking timers on the server, so HA can notify a phone when one ends (review UX-5, decision 0062), and
every open page shows them (decision 0067)."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app import state, timers
from app.models import TimerIn

router = APIRouter()
Key = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{8,40}$")]


@router.get("/api/timers")
def list_timers():
    """The running timers of all devices: {key, label, recipe, seconds left}, the one ending first first;
    instance: changes when the add-on restarts without timers to take over (decision 0075)."""
    if state.cook_timers is None:
        return {"instance": None, "timers": []}
    return {"instance": state.cook_timers.instance, "timers": state.cook_timers.listing()}


@router.put("/api/timers/{key}")
def start_timer(key: Key, b: TimerIn, request: Request):
    """Start (or restart with a new duration) the browser's timer key. {notify}: False outside HA, where
    nobody hears the event."""
    if state.cook_timers is None:
        return {"notify": False, "instance": None}
    data = {"label": b.label, "recipe": b.recipe, "user_id": request.headers.get("x-remote-user-id", ""),
            "user_name": request.headers.get("x-remote-user-display-name", "")}
    try:
        state.cook_timers.start(key, b.seconds, data)
    except timers.TooMany:
        raise HTTPException(429, "Es laufen schon zu viele Timer.") from None
    return {"notify": state.cook_timers.fire is not None, "instance": state.cook_timers.instance}


@router.delete("/api/timers/{key}")
def stop_timer(key: Key):
    if state.cook_timers is not None:
        state.cook_timers.stop(key)
    return {"ok": True}

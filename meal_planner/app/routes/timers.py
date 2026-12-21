"""Cooking timers on the server, so HA can notify a phone when one ends (review UX-5, decision 0062)."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app import state, timers
from app.models import TimerIn

router = APIRouter()
Key = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{8,40}$")]


@router.put("/api/timers/{key}")
def start_timer(key: Key, b: TimerIn, request: Request):
    """Start (or restart with a new duration) the browser's timer key. {notify}: False outside HA, where
    nobody hears the event."""
    if state.cook_timers is None:
        return {"notify": False}
    data = {"label": b.label, "recipe": b.recipe, "user_id": request.headers.get("x-remote-user-id", ""),
            "user_name": request.headers.get("x-remote-user-display-name", "")}
    try:
        state.cook_timers.start(key, b.seconds, data)
    except timers.TooMany:
        raise HTTPException(429, "Es laufen schon zu viele Timer.") from None
    return {"notify": True}


@router.delete("/api/timers/{key}")
def stop_timer(key: Key):
    if state.cook_timers is not None:
        state.cook_timers.stop(key)
    return {"ok": True}

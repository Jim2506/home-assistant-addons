"""Profile and goals, and the health check."""
from fastapi import APIRouter, HTTPException

from app.db import q
from app.models import ProfileIn
from app.persons import Person
from app.profiles import profile_answer, save_profile

router = APIRouter()


@router.get("/api/health")
def health():
    """For the Supervisor's watchdog (config.yaml, decision 0046): the app answers and the database opens."""
    q("SELECT 1")
    return {"ok": True}


@router.get("/api/profile")
def get_profile(me: Person):
    return profile_answer(me)


@router.put("/api/profile")
def put_profile(b: ProfileIn, me: Person):
    if b.evening_from <= b.noon_from:
        raise HTTPException(400, "Abend muss später beginnen als Mittag.")
    moved = save_profile(me, b)  # entries that followed the old slot times follow the new ones (decision 0096)
    return {**profile_answer(me), "moved": moved}

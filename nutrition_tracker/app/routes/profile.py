"""Profile and goals, and the health check."""
from fastapi import APIRouter, HTTPException

from app import products
from app.db import q
from app.models import ProfileIn
from app.persons import Person
from app.profiles import profile_answer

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
        raise HTTPException(400, "Abends muss später beginnen als Mittags.")
    q("INSERT OR REPLACE INTO profiles(person_id,height_cm,start_weight,target_weight,kcal,protein,carbs,fat,noon_from,evening_from) "
      "VALUES(?,?,?,?,?,?,?,?,?,?)", me["id"], b.height_cm, b.start_weight, b.target_weight,
      *(getattr(b.goals, k) for k in products.MACROS), b.noon_from, b.evening_from)
    return profile_answer(me)

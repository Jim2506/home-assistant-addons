"""KI-Nutzung: the log of Claude calls with tokens and cost (decision 0051). For the whole add-on, not one
person: the API key and the bill belong to the installation, and a call holds no personal data.
The same file in both add-ons (tests/test_shared.py)."""
from fastapi import APIRouter

from app import claude, claude_calls, db

router = APIRouter()


@router.get("/api/claude/usage")
def usage():
    """{calls, months, models}: the latest calls with tokens and list-price cost, totals per month, the models."""
    with db.tx() as c:
        return claude_calls.summary(c) | {"models": claude.models()}

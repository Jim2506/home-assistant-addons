"""Older recipes with today's rules and possible duplicates (decision 0068). Included before the recipe
routes: GET api/recipes/duplicates would otherwise be taken for a recipe id."""
from fastapi import APIRouter, HTTPException, Request

from app import claude, duplicates, state, tidy
from app.models import BulkIn, NotDuplicateIn, TidyIn
from app.routes.imports import claude_action, person_of

router = APIRouter()


@router.post("/api/recipes/tidy")
def tidy_proposal(b: TidyIn, request: Request):
    """The editor's ingredients as the model tidies them; nothing is saved (the editor shows them to check)."""
    claude_action(request)
    try:
        ingredients, changed = tidy.propose([i.model_dump() for i in b.ingredients])
    except Exception as e:
        raise HTTPException(502, f"Die Zutaten konnten nicht aufgeräumt werden: {claude.error_text(e)}") from e
    return {"ingredients": ingredients, "changed": changed}


@router.get("/api/tidy")
def tidy_status():
    """{missing, running, done, failed, changed, total, error}: recipes not tidied yet and the bulk run."""
    return state.tidier.status()


@router.post("/api/tidy")
def tidy_all(request: Request, b: BulkIn | None = None):
    status = state.tidier.status()
    if not (status["running"] or status["batch"]) and status["missing"]:
        # one action for the whole run; it asked before (decision 0050); nothing to do costs nothing (BUG-001)
        claude.spend_or_429(person_of(request))
    state.tidier.start(batch=bool(b and b.batch))
    return state.tidier.status()


@router.get("/api/recipes/duplicates")
def duplicate_pairs():
    return duplicates.pairs()


@router.post("/api/recipes/duplicates/ignore")
def not_a_duplicate(b: NotDuplicateIn):
    if b.a == b.b or not duplicates.mark_not_duplicate(b.a, b.b):
        raise HTTPException(404, "Rezept nicht gefunden")
    return {"ok": True}

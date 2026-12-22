"""Imports (synchronous and as background jobs) and times and nutrition of saved recipes (decision 0033)."""
from fastapi import APIRouter, Depends, HTTPException, Request

from app import claude, state
from app.jobs import RecipeImportError, determine_facts, find_duplicate, import_and_store
from app.models import BulkIn, ImportIn
from app.recipes import get_recipe

router = APIRouter()


def claude_action(request: Request):
    """Counts one Claude action of the HA user (ingress header) before the route runs (decision 0050)."""
    claude.spend_or_429(person_of(request))


def person_of(request):
    return request.headers.get("x-remote-user-id") or "local"


def check_import(b: ImportIn):
    if not (b.url or b.caption or b.images):
        raise HTTPException(400, "Link, Beschreibungstext oder Foto nötig")
    if b.url and not b.force and (dup := find_duplicate(b.url)):
        raise HTTPException(409, f"Dieser Link ist schon als „{dup['title']}“ gespeichert.")


@router.get("/api/batches")
def batch_results():
    """What the latest batch of each kind brought, with the time it ended (decision 0075): each phone
    announces a result once, whichever page is open."""
    return {kind: state.batches.result(kind) for kind in ("facts", "tidy")}


@router.post("/api/recipes/import", dependencies=[Depends(claude_action)])
def import_recipe(b: ImportIn):
    """Synchronous import (waits for the result) for scripts and the tests; the UI uses the background
    jobs below (decisions 0026, 0063)."""
    check_import(b)
    try:
        return import_and_store(b.url, b.caption, b.collection, b.images)
    except RecipeImportError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/api/recipes/{rid}/facts", dependencies=[Depends(claude_action)])
def fill_recipe_facts(rid: int):
    """Determine (again) the times and nutrition of one recipe; takes a few seconds."""
    r = get_recipe(rid)
    try:
        return {"id": rid, "facts": determine_facts(r)}
    except Exception as e:
        raise HTTPException(502, f"Zeiten und Nährwerte konnten nicht ermittelt werden: {claude.error_text(e)}") from e


@router.get("/api/facts")
def facts_status():
    """{missing, running, done, failed, total, error}: recipes without times/nutrition and the fill run."""
    return state.facts_filler.status()


@router.post("/api/facts")
def fill_all_facts(request: Request, b: BulkIn | None = None):
    """Start the fill, now or (batch) through the Batch API at half the price (decision 0069)."""
    status = state.facts_filler.status()
    if not (status["running"] or status["batch"]):
        claude.spend_or_429(person_of(request))  # one action for the whole run; it asked before (decision 0050)
    state.facts_filler.start(batch=bool(b and b.batch))
    return state.facts_filler.status()


@router.post("/api/imports", dependencies=[Depends(claude_action)])
def start_import(b: ImportIn):
    check_import(b)
    return state.import_jobs.start(b)


@router.get("/api/imports")
def list_imports():
    return state.import_jobs.list()


@router.delete("/api/imports/{jid}")
def dismiss_import(jid: int):
    state.import_jobs.dismiss(jid)
    return {"ok": True}

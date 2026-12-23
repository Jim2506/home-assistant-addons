"""The FastAPI app: middlewares, routers, static files, and what runs while the add-on runs."""
import asyncio
import logging
import mimetypes
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app import batches, categories, config, guard, ha_sensors, importer, share, state, timers, todo_sync, tracker_bridge, updater
from app.db import q
from app.models import FIELD_LABELS
from app.plan import plan_of_day
from app.routes import backup, cleanup, collections, imports, link, plan, products, recipes, shopping, tracker, usage
from app.routes import timers as timer_routes
from app.schema import init_db
from app.shopping import TodoStore
from app.validation import german_validation_errors

config.setup_logging()
state.build()  # the background services (imports, batches, tidying, the tracker's products)

# Frontend ES modules must be served as JavaScript; some platforms (Windows registry) map .js to text/plain.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")


@asynccontextmanager
async def lifespan(_app):
    """Creates the thumbnail folder and opens (migrates) the database. Inside HA (Supervisor token present)
    also: import links shared to HA from the Companion app, keep yt-dlp current (unless switched off),
    publish the plan sensors (or remove them when switched off),
    sync with an HA to-do list (if configured) and move the own products to the Ernährungstagebuch."""
    os.makedirs(config.THUMBS, exist_ok=True)
    init_db()
    tasks = []
    config.log_instagram_login()
    if token := os.environ.get("SUPERVISOR_TOKEN"):
        from websockets.asyncio.client import connect
        tasks.append(asyncio.create_task(share.ShareListener(token, state.import_jobs.run_shared, connect).run()))
        threading.Thread(target=tracker_bridge.move_at_startup, daemon=True).start()
        if config.OPTS.get("plan_sensors", True):
            ha_sensors.switched_on()
            state.sensors = ha_sensors.PlanSensors(token, plan_of_day)
            tasks.append(asyncio.create_task(state.sensors.run()))
        else:  # no stale plan left in HA (BUG-003)
            threading.Thread(target=ha_sensors.remove_once, args=(token,), daemon=True).start()
        if config.OPTS.get("update_ytdlp", True):
            tasks.append(asyncio.create_task(updater.keep_ytdlp_current()))
        if entity := (config.OPTS.get("todo_entity") or "").strip():
            state.todo = todo_sync.TodoSync(todo_sync.HaTodo(token, entity), TodoStore)
            tasks.append(asyncio.create_task(state.todo.run()))
    state.cook_timers = timers.CookTimers(timers.ha_event(token) if token else None, timers.SettingsStore())  # event only inside HA
    state.cook_timers.restore()  # timers from before a restart run on (decision 0075)
    tasks.append(asyncio.create_task(check_batches()))
    tasks.append(asyncio.create_task(sort_in_list()))
    yield
    if state.cook_timers:
        state.cook_timers.shutdown()
    state.todo = state.sensors = state.cook_timers = None
    for t in tasks:
        t.cancel()


async def check_batches():
    """Every minute: store the answers of a batch that has ended (decision 0069); asks Anthropic only
    while one is waiting."""
    while True:
        await asyncio.sleep(batches.CHECK_S)
        try:
            await run_in_threadpool(state.batches.check)
        except Exception:
            logging.getLogger("meal_planner.batch").exception("checking the batches failed")


async def sort_in_list():
    """Every half minute: items added by hand get their category once the list is written (decision 0077);
    the HA to-do list follows at once."""
    while True:
        await asyncio.sleep(categories.CHECK_S)
        await sort_in_list_once()


async def sort_in_list_once():
    try:
        if await run_in_threadpool(categories.sort_in_list) and state.todo:
            state.todo.changed()
    except Exception:
        logging.getLogger("meal_planner.categories").exception("sorting in the shopping list failed")


app = FastAPI(lifespan=lifespan, max_body_size=guard.BODY_MAX)  # decision 0082


@app.middleware("http")
async def only_ingress(request: Request, call_next):
    """Inside HA only through ingress; api/link/... is for the Ernährungstagebuch's calls over the
    internal network, not for the browser (decisions 0042, 0044)."""
    path, caller = request.url.path, request.client.host if request.client else ""
    if not await run_in_threadpool(state.tracker.admits, path, caller):
        detail = "Nur das Ernährungstagebuch darf das." if path.startswith("/api/link/") else "Nur über Home Assistant erreichbar."
        return JSONResponse(status_code=403, content={"detail": detail})
    return await call_next(request)


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Frontend files and thumbnails: always revalidate (cheap 304s), so phones never mix
    cached modules of an old add-on version with new ones."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-cache")
        return response
    response.headers["X-Addon-Version"] = config.VERSION
    if request.method != "GET" and response.status_code < 400:
        if state.todo:
            state.todo.changed()  # any change may touch the shopping list: sync it to HA now, not in 15 s
        if state.sensors:
            state.sensors.changed()  # so may the plan sensors (backup, merged names, categories); wakes coalesce
    return response


german_validation_errors(app, FIELD_LABELS)


@app.get("/api/health")
def health():
    """For the Supervisor's watchdog (config.yaml, decision 0046): the app answers and the database opens."""
    q("SELECT 1")
    return {"ok": True}


@app.get("/api/meta")
def meta():
    """Allowed units and categories (store order) for the recipe editor."""
    return {"units": importer.UNITS, "categories": importer.CATEGORIES}


for area in (cleanup, imports, recipes, products, tracker, link, collections, plan, shopping, backup, usage, timer_routes):
    app.include_router(area.router)

# The thumbnail folder is created at startup (lifespan), hence no check here.
app.add_middleware(guard.SecurityHeaders)  # outermost: on every answer (decision 0082)

app.mount("/thumbs", StaticFiles(directory=config.THUMBS, check_dir=False), name="thumbs")
app.mount("/", StaticFiles(directory=config.STATIC, html=True), name="static")

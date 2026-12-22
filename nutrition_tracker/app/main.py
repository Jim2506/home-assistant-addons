"""Ernährungstagebuch: FastAPI app with SQLite (decisions 0037, 0038).

Persons are the HA users that open the tracker (ingress user headers). Diary, goals, favourites
and the recently searched products are private per person; products are shared.

This module only puts the app together: config (options, paths), schema (tables, migrations),
models (request bodies), persons (who asks), state (the Essensplaner, the sensors), the services
(catalog, diary, recipes, nutrition, profiles, planner, sensor_feed) and the routers in routes/.
"""
import asyncio
import mimetypes
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

# config first: it puts the add-on options in the environment before llm is imported (by the routes).
from app import config, guard, ha_sensors, sensor_feed, state
from app.models import FIELD_LABELS
from app.routes import backup, body, diary, favorites, link, planner, products, profile, recipes, sensors, usage
from app.schema import init_db

config.setup_logging()
mimetypes.add_type("text/javascript", ".js")  # some platforms (Windows registry) map .js to text/plain
mimetypes.add_type("text/css", ".css")


@asynccontextmanager
async def lifespan(_app):
    """Startup: the picture folder and the database (migrations, decision 0025). Inside HA (Supervisor
    token present): publish the sensors of the persons who switched them on."""
    os.makedirs(config.THUMBS, exist_ok=True)
    init_db()
    task = None
    if token := os.environ.get("SUPERVISOR_TOKEN"):
        state.SENSORS = ha_sensors.PersonSensors(ha_sensors.HaApi(token), sensor_feed.sensor_persons, sensor_feed.sensor_day)
        task = asyncio.create_task(state.SENSORS.run())
    yield
    state.SENSORS = None
    if task:
        task.cancel()


app = FastAPI(lifespan=lifespan, max_body_size=guard.BODY_MAX)  # decision 0082


@app.middleware("http")
async def only_ingress(request: Request, call_next):
    """Inside HA only through ingress; api/link/... is for the Essensplaner's calls over the internal
    network, not for the browser (decisions 0042, 0044)."""
    path, caller = request.url.path, request.client.host if request.client else ""
    if not await run_in_threadpool(state.PLANNER.admits, path, caller):
        detail = "Nur der Essensplaner darf das." if path.startswith("/api/link/") else "Nur über Home Assistant erreichbar."
        return JSONResponse(status_code=403, content={"detail": detail})
    return await call_next(request)


# Writes that change what the sensors show (a day's sums, the goals, the weight, who has sensors);
# product, recipe, favorite and search writes don't (diary entries keep copied values; decision 0063).
SENSOR_PATHS = ("/api/entries", "/api/measurements", "/api/profile", "/api/sensors", "/api/link/eaten", "/api/link/entries",
                "/api/backup")


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Frontend files and pictures: always revalidate, so phones never mix modules of two versions."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-cache")
        return response
    response.headers["X-Addon-Version"] = config.VERSION
    if request.method != "GET" and response.status_code < 400 and state.SENSORS and request.url.path.startswith(SENSOR_PATHS):
        state.SENSORS.changed()  # an entry, measurement or goal changed: publish the sensors now
    return response


@app.exception_handler(RequestValidationError)
async def german_validation_error(request: Request, exc: RequestValidationError):
    def where(loc):
        parts = [p for p in loc if p not in ("body", "query", "path")]
        return " ".join(f"{p + 1}." if isinstance(p, int) else FIELD_LABELS.get(p, str(p)) for p in parts) or "Anfrage"

    fields = dict.fromkeys(where(e["loc"]) for e in exc.errors())
    return JSONResponse(status_code=422, content={"detail": "Ungültige Eingabe: " + ", ".join(fields)})


for router in (profile.router, products.router, favorites.router, diary.router, recipes.router, planner.router, backup.router,
               link.router, sensors.router, body.router, usage.router):
    app.include_router(router)

# The picture folder is made at startup (lifespan), so it may not exist yet here.
app.add_middleware(guard.SecurityHeaders)  # outermost: on every answer (decision 0082)

app.mount("/thumbs", StaticFiles(directory=config.THUMBS, check_dir=False), name="thumbs")
app.mount("/", StaticFiles(directory=config.STATIC, html=True), name="static")

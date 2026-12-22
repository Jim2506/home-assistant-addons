"""The add-on's mutable singletons, all built here (decision 0084). Code reads them as state.X when it runs
(never `from app.state import X`), so the lifespan can set them and tests can replace them. One naming style
in both add-ons: lower case, the partner add-on by its role."""
import threading

from app import link

# The Ernährungstagebuch, if installed in the same Home Assistant (decision 0042).
tracker = link.Partner("meal_planner", "nutrition_tracker", 8100, "NUTRITION_TRACKER_URL")

# Set by main.lifespan while the add-on runs:
todo = None  # todo_sync.TodoSync while syncing with an HA to-do list
sensors = None  # ha_sensors.PlanSensors while publishing the plan to HA
cook_timers = None  # timers.CookTimers inside HA: reports cooking timers that end (decision 0062)

move_lock = threading.Lock()  # one move of the own products to the Ernährungstagebuch at a time
move_failed = {"at": None}  # time.monotonic() of the last failed move

# Built by build() (app.main calls it when the app is made; tests get fresh ones from services()):
tracker_products = None  # tracker_bridge.TrackerProducts: the Ernährungstagebuch's products, cached
import_jobs = None  # jobs.ImportJobs: imports running in the background
facts_filler = None  # jobs.FactsFiller: fills in times and nutrition of all recipes
tidier = None  # tidy.Tidier: tidies the ingredients of older recipes (decision 0068)
batches = None  # batches.Batches: the same runs through the Message Batches API (decision 0069)


def services():
    """New instances of the background services above: {name: instance}."""
    from app import batches as batch_runs, jobs, tidy, tracker_bridge  # they import this module
    return {"tracker_products": tracker_bridge.TrackerProducts(), "import_jobs": jobs.ImportJobs(),
            "facts_filler": jobs.FactsFiller(), "tidier": tidy.Tidier(), "batches": batch_runs.Batches()}


def build():
    """Builds the background services once."""
    if import_jobs is None:
        globals().update(services())

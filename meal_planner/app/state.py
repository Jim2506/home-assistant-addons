"""The add-on's mutable singletons. Code reads them as state.X when it runs (never `from app.state import X`),
so the lifespan can set them and tests can replace them."""
import threading

from app import link

# The Ernährungstagebuch, if installed in the same Home Assistant (decision 0042).
TRACKER = link.Partner("meal_planner", "nutrition_tracker", 8100, "NUTRITION_TRACKER_URL")

todo = None  # todo_sync.TodoSync while syncing with an HA to-do list
sensors = None  # ha_sensors.PlanSensors while publishing the plan to HA
cook_timers = None  # timers.CookTimers inside HA: reports cooking timers that end (decision 0062)

move_lock = threading.Lock()  # one move of the own products to the Ernährungstagebuch at a time
move_failed = {"at": None}  # time.monotonic() of the last failed move

# Set by the modules that define their classes, when they are imported (app.main imports them all):
tracker_products = None  # tracker_bridge.TrackerProducts: the Ernährungstagebuch's products, cached
import_jobs = None  # jobs.ImportJobs: imports running in the background
facts_filler = None  # jobs.FactsFiller: fills in times and nutrition of all recipes
tidier = None  # tidy.Tidier: tidies the ingredients of older recipes (decision 0068)
batches = None  # batches.Batches: the same runs through the Message Batches API (decision 0069)

"""The app's mutable singletons. Read them as state.X at call time (tests replace them)."""
from app import link

# The Essensplaner, if installed in the same Home Assistant (decision 0042).
PLANNER = link.Partner("nutrition_tracker", "meal_planner", 8099, "MEAL_PLANNER_URL")
SENSORS = None  # inside HA: the persons' sensors (decision 0043); set by main.lifespan

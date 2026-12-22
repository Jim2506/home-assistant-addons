"""The app's mutable singletons, all built here (decision 0084). Read them as state.X at call time (tests
replace them). One naming style in both add-ons: lower case, the partner add-on by its role."""
from app import link

# The Essensplaner, if installed in the same Home Assistant (decision 0042).
planner = link.Partner("nutrition_tracker", "meal_planner", 8099, "MEAL_PLANNER_URL")
sensors = None  # inside HA: the persons' sensors (decision 0043); set by main.lifespan

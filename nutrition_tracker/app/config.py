"""Add-on options and paths. The key and the model go into the environment, where
app/claude.py reads them. Nothing is created here; the app's startup makes the
picture folder and the database (main.lifespan).
"""
import json
import logging
import os

from app import claude, db


def read_options(path="/data/options.json"):
    """The add-on options; {} outside HA. A broken file starts the add-on with the defaults and says so
    in the log (review MP-15)."""
    try:
        with open(path, encoding="utf-8") as f:
            opts = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        logging.getLogger("config").warning("%s not readable, using the defaults: %s", path, e)
        return {}
    if not isinstance(opts, dict):
        logging.getLogger("config").warning("%s holds no options, using the defaults", path)
        return {}
    return opts


OPTS = read_options()
if OPTS.get("anthropic_api_key"):
    os.environ["ANTHROPIC_API_KEY"] = OPTS["anthropic_api_key"]
if OPTS.get("model"):
    os.environ["ANTHROPIC_MODEL"] = OPTS["model"]
if "model_simple" in OPTS:  # empty: the simple calls use the model above too (decision 0051)
    os.environ["ANTHROPIC_MODEL_SIMPLE"] = OPTS["model_simple"] or ""
claude.DAILY_LIMIT = int(OPTS.get("claude_daily_limit", claude.DAILY_LIMIT))

# NUTRITION_TRACKER_DATA overrides the data folder (tests, local dev); in HA it is /data.
BASE = os.environ.get("NUTRITION_TRACKER_DATA") or ("/data" if os.path.isdir("/data") else ".")
db.DB = f"{BASE}/nutrition_tracker.db"
THUMBS = f"{BASE}/thumbs"
STATIC = os.path.join(os.path.dirname(__file__), "static")
PHOTO_MAX_BYTES = 5 * 1024 * 1024

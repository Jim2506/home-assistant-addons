"""Add-on options and paths. Import this before llm: the options must be in the environment first (llm
reads ANTHROPIC_MODEL when it is imported). Nothing is created here; the app's startup makes the
picture folder and the database (main.lifespan).
"""
import json
import os

from app import db

# Add-on options must be in the environment before llm is imported (it reads ANTHROPIC_MODEL).
try:
    OPTS = json.load(open("/data/options.json"))
except Exception:
    OPTS = {}
if OPTS.get("anthropic_api_key"):
    os.environ["ANTHROPIC_API_KEY"] = OPTS["anthropic_api_key"]
if OPTS.get("model"):
    os.environ["ANTHROPIC_MODEL"] = OPTS["model"]

# NUTRITION_TRACKER_DATA overrides the data folder (tests, local dev); in HA it is /data.
BASE = os.environ.get("NUTRITION_TRACKER_DATA") or ("/data" if os.path.isdir("/data") else ".")
db.DB = f"{BASE}/nutrition_tracker.db"
THUMBS = f"{BASE}/thumbs"
STATIC = os.path.join(os.path.dirname(__file__), "static")
PHOTO_MAX_BYTES = 5 * 1024 * 1024

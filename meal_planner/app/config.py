"""Add-on options, paths and the Instagram login.

Imported first by app.main: the options go into the environment (ANTHROPIC_API_KEY, ANTHROPIC_MODEL), where
the importer and app/claude.py read them. Nothing here creates folders or opens the database; the
app's lifespan does that at startup.
"""
import json
import logging
import os

# The importer, also run alone as a CLI, takes the key and the model from the environment.
try:
    OPTS = json.load(open("/data/options.json"))
except Exception:
    OPTS = {}
if OPTS.get("anthropic_api_key"):
    os.environ["ANTHROPIC_API_KEY"] = OPTS["anthropic_api_key"]
if OPTS.get("model"):
    os.environ["ANTHROPIC_MODEL"] = OPTS["model"]
if "model_simple" in OPTS:  # empty: the simple calls use the model above too (decision 0051)
    os.environ["ANTHROPIC_MODEL_SIMPLE"] = OPTS["model_simple"] or ""
from app import claude, db, importer  # noqa: E402

claude.DAILY_LIMIT = int(OPTS.get("claude_daily_limit", claude.DAILY_LIMIT))

# MEAL_PLANNER_DATA overrides the data folder (tests, local dev); in HA it is /data.
BASE = os.environ.get("MEAL_PLANNER_DATA") or ("/data" if os.path.isdir("/data") else ".")
db.DB = f"{BASE}/meal_planner.db"
THUMBS = f"{BASE}/thumbs"
STATIC = os.path.join(os.path.dirname(__file__), "static")

SESSION_COOKIES = f"{BASE}/instagram_session.txt"  # generated from the instagram_sessionid option

PHOTO_MAX_BYTES = 5 * 1024 * 1024


def instagram_login(opts):
    """Cookie file for Instagram fetches, and a German note when the configured login can't be used.

    The session ID option wins over a cookies.txt path; it is written to SESSION_COOKIES for yt-dlp.
    """
    sid = (opts.get("instagram_sessionid") or "").strip()
    if sid:
        try:
            return importer.write_session_cookies(sid, SESSION_COOKIES), None
        except ValueError as e:
            return None, str(e)
    if os.path.exists(SESSION_COOKIES):  # option was cleared: don't keep the session around
        os.remove(SESSION_COOKIES)
    path = (opts.get("instagram_cookies") or "").strip()
    if not path:
        return None, None
    if os.path.isfile(path):
        return path, None
    return None, f"Cookie-Datei {path} nicht gefunden"


def log_instagram_login():
    """One line at startup, so the add-on log shows whether imports use a login."""
    cookies, note = instagram_login(OPTS)
    log = logging.getLogger("meal_planner.instagram")
    if note:
        log.warning("Instagram login not usable: %s", note)
    elif cookies:
        log.info("Instagram login: %s", "session ID" if cookies == SESSION_COOKIES else f"cookie file {cookies}")
    else:
        log.info("Instagram login: none (imports work without one until Instagram asks for a login)")

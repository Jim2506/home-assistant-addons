"""Add-on options, paths and the Instagram login.

Imported first by app.main: the options go into the environment (ANTHROPIC_API_KEY, ANTHROPIC_MODEL), where
the importer and app/claude.py read them. Nothing here creates folders or opens the database; the
app's lifespan does that at startup.
"""
import json
import logging
import os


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


# The importer, also run alone as a CLI, takes the key and the model from the environment.
OPTS = read_options()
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
# The add-on version (the Dockerfile has it from HA's build); "dev" outside an image. Every API answer
# carries it as X-Addon-Version, so a page left open notices an update (review FE-10).
VERSION = os.environ.get("ADDON_VERSION") or "dev"

SESSION_COOKIES = f"{BASE}/instagram_session.txt"  # generated from the instagram_sessionid option
# map: addon_config, /addon_configs/<slug>/ on the host; used without the instagram_cookies option.
ADDON_CONFIG_COOKIES = "/config/instagram_cookies.txt"

PHOTO_MAX_BYTES = 5 * 1024 * 1024


LOG_LEVELS = ("debug", "info", "warning", "error")


def setup_logging(opts=None):
    """The add-on option log_level (default info). Uvicorn's line per request only at debug: it fills the
    add-on log otherwise (review HA-6). Called when the app is imported, after uvicorn set up its loggers."""
    level = str((OPTS if opts is None else opts).get("log_level") or "info").lower()
    level = getattr(logging, (level if level in LOG_LEVELS else "info").upper())
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger().setLevel(level)
    logging.getLogger("uvicorn.access").setLevel(logging.DEBUG if level == logging.DEBUG else logging.WARNING)
    return level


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
    if not path:  # the add-on's own config folder, where DOCS.md suggests it (review HA-7)
        return (ADDON_CONFIG_COOKIES, None) if os.path.isfile(ADDON_CONFIG_COOKIES) else (None, None)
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

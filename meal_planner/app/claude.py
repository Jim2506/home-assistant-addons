"""Calls to Claude, and how much each person may use it (decisions 0002, 0044, 0050, 0051, 0052).

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).

- call_tool(): one request that should end in one call of a tool. One client for all calls; at most
  RUNNING calls at once (a slow API must not hold every worker thread), the others wait up to WAIT_S.
  The tool's name gives the purpose (PURPOSES), which picks the model (the simple ones go to the cheaper
  model_simple) and the effort, without thinking before the answer. Every answered call goes into the
  log of app/claude_calls.py.
- batch_request(), submit_batch(), batch_status(), batch_results(): the same requests through the Message
  Batches API, for runs over many recipes: half the price, the answers within 24 hours (decision 0069).
- spend(person) (spend_or_429 in a route): counts one action of a person (an import, reading photos, an estimate; it may make
  several calls) before it runs. At most PER_MINUTE a minute, and DAILY_LIMIT a day (0 = no limit),
  counted in the table claude_usage, which each add-on's SCHEMA creates (USAGE_TABLE).
  A route calls spend_or_429 in its handler after its own checks: a request it refuses (invalid, empty, already
  saved, unknown id, no API key) costs nothing (decision 0050, BUG-001).
"""
import base64
import binascii
import logging
import os
import threading
import time
from collections import defaultdict, deque
from datetime import date

from app import claude_calls, db

DEFAULT_MODEL = "claude-sonnet-5-5"  # the add-on option model sets ANTHROPIC_MODEL
# For the simple calls; the option model_simple sets ANTHROPIC_MODEL_SIMPLE, empty = the model above (0051).
DEFAULT_SIMPLE_MODEL = "claude-haiku-5-5"
# Options HA keeps per installation, so a new default in config.yaml never reaches existing ones (review
# DEP-6). An option that is empty or names a model that was once the add-on's default follows the
# defaults above, which move with each add-on update: add the old default here when changing one.
PAST_DEFAULTS = {"main": {"", "claude-sonnet-5-5"}, "simple": {"claude-haiku-5-5"}}
_retired = {}  # model the API doesn't know -> the default used instead (logged, shown on KI-Nutzung)
TIMEOUT_S = 180  # a hanging request must not hold a worker thread for the SDK's default of ten minutes
RUNNING = 4  # calls at once
WAIT_S = 60  # how long a call waits for a free place
PER_MINUTE = 10  # actions per person
DAILY_LIMIT = 50  # actions per person and day; the add-on option claude_daily_limit sets it, 0 = no limit
NO_KEY = "Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen"
USAGE_TABLE = "CREATE TABLE IF NOT EXISTS claude_usage(person TEXT NOT NULL, day TEXT NOT NULL, actions INTEGER NOT NULL, PRIMARY KEY(person, day))"

_running = threading.BoundedSemaphore(RUNNING)
_recent = defaultdict(deque)  # person -> time.monotonic() of their actions in the last minute
_recent_lock = threading.Lock()
_client, _client_key = None, None
_client_lock = threading.Lock()


# What each tool is for: the purpose in the call log, and with it the model and the effort (0051, 0052).
PURPOSES = {"save_recipe": "recipe", "save_product": "product", "save_facts": "facts", "save_values": "ingredients",
            "save_barcode": "barcode", "save_food": "food", "save_tidy": "tidy", "save_categories": "categories"}
SIMPLE = {"facts", "ingredients", "barcode", "food", "tidy", "categories"}  # typical values or a few digits: the cheaper model
# Reading a whole recipe or a nutrition table gets more care; every other purpose gets low.
EFFORT = {"recipe": "medium", "product": "medium"}
# The lowest thinking setting of each model: Sonnet 5.5 rejects "disabled" and has "between_tools" instead,
# which skips thinking before the first answer (these requests all end with it). A dated id matches by prefix.
# Other models get none of these settings: they may not accept them, and a refused value fails every call.
THINKING_OFF = {
    "claude-sonnet-5-5": {"type": "between_tools"},
    "claude-haiku-5-5": {"type": "disabled"},
}
# Without thinking, answers stay far below this (a short recipe: about 600 tokens); it limits what a runaway
# answer can cost. Models that may still think keep the max_tokens the caller asks for.
MAX_TOKENS_WITHOUT_THINKING = 8000


# The picture types Claude reads, by their first bytes (review NT-8); WebP is "RIFF....WEBP".
IMAGE_TYPES = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF87a", "image/gif"),
               (b"GIF89a", "image/gif"), (b"RIFF", "image/webp"))


def image_block(data):
    """A base64 picture as a content block, its type from its first bytes; a German RuntimeError for
    anything Claude can't read (the API would answer in English)."""
    try:
        head = base64.b64decode(data[:24], validate=True) if isinstance(data, str) else b""
    except (binascii.Error, ValueError):
        head = b""
    media = next((t for magic, t in IMAGE_TYPES if head.startswith(magic) and (t != "image/webp" or head[8:12] == b"WEBP")), None)
    if not media:
        raise RuntimeError("Das Bild ist kein JPEG, PNG, GIF oder WebP.")
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}}


def german_error(e):
    """A German message for an error of the Anthropic API (its own messages are English), or None."""
    import anthropic
    if not isinstance(e, getattr(anthropic, "APIError", ())):
        return None
    if isinstance(e, anthropic.AuthenticationError):
        return "Der Anthropic-API-Key wird nicht angenommen. Bitte in der Add-on-Konfiguration prüfen."
    if isinstance(e, anthropic.PermissionDeniedError):
        return "Der Anthropic-API-Key darf dieses Modell nicht nutzen. Bitte das Modell in der Add-on-Konfiguration prüfen."
    if isinstance(e, anthropic.NotFoundError):
        return "Das eingestellte Modell gibt es nicht. Bitte das Modell in der Add-on-Konfiguration prüfen."
    if isinstance(e, anthropic.RateLimitError):
        return "Das Kontingent bei Anthropic ist gerade erschöpft. Bitte später noch einmal versuchen."
    if isinstance(e, anthropic.BadRequestError):
        return "Claude hat die Anfrage abgelehnt, etwa ein Bild, das zu groß oder nicht lesbar ist."
    if isinstance(e, anthropic.APITimeoutError):
        return "Claude hat nicht rechtzeitig geantwortet. Bitte noch einmal versuchen."
    if isinstance(e, anthropic.APIConnectionError):
        return "Claude ist nicht erreichbar. Bitte die Internetverbindung prüfen."
    if isinstance(e, anthropic.APIStatusError):
        return f"Claude meldet einen Fehler (HTTP {e.status_code}). Bitte später noch einmal versuchen."
    return None


UNEXPECTED = "Unerwarteter Fehler. Die Einzelheiten stehen im Protokoll des Add-ons."


def error_text(e, log="claude"):
    """What a user sees of a failure (review SEC-10): the app's own messages (German RuntimeErrors) and the
    API's errors (in German) as they are; anything else, whose text is English or names internals, as a short
    German note, with the details in the add-on's log (logger log)."""
    if german := german_error(e):
        return german
    if isinstance(e, RuntimeError) and not isinstance(e, (NotImplementedError, RecursionError)):
        return str(e)
    logging.getLogger(log).warning("unexpected error: %s", e, exc_info=e)
    return UNEXPECTED


class LimitReached(RuntimeError):
    """A person used up their actions; the message is German and shown as it is."""


def available():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def spend(person):
    """Counts one action of person, or raises LimitReached (then nothing is counted). The lock guards only the
    per-minute window: the daily count is SQLite's (an immediate transaction), so one person's write doesn't
    hold up everyone's calls (review BE-6)."""
    now = time.monotonic()
    with _recent_lock:
        recent = _recent[person]
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= PER_MINUTE:
            raise LimitReached("Zu viele Anfragen an Claude in kurzer Zeit. Bitte eine Minute warten.")
        recent.append(now)  # taken now, so two calls at once can't both get the last one; given back below
    try:
        today = date.today().isoformat()
        with db.tx(immediate=True) as c:
            row = c.execute("SELECT actions FROM claude_usage WHERE person=? AND day=?", (person, today)).fetchone()
            used = row[0] if row else 0
            if DAILY_LIMIT and used >= DAILY_LIMIT:
                raise LimitReached(f"Für heute sind die {DAILY_LIMIT} Anfragen an Claude aufgebraucht (Grenze in der "
                                   "Add-on-Konfiguration). Morgen geht es weiter.")
            c.execute("INSERT INTO claude_usage(person, day, actions) VALUES(?,?,1) "
                      "ON CONFLICT(person, day) DO UPDATE SET actions=actions+1", (person, today))
            c.execute("DELETE FROM claude_usage WHERE day<?", (today,))  # only today counts
    except BaseException:
        with _recent_lock:
            if now in recent:
                recent.remove(now)
        raise


def spend_or_429(person):
    """spend() for a request: a used-up limit answers 429 with the German message. Without an API key nothing
    could be asked: 503 with the message, and nothing is counted."""
    from fastapi import HTTPException
    if not available():
        raise HTTPException(503, NO_KEY)
    try:
        spend(person)
    except LimitReached as e:
        raise HTTPException(429, str(e)) from None


def used_today(person):
    row = db.q("SELECT actions FROM claude_usage WHERE person=? AND day=?", person, date.today().isoformat())
    return row[0]["actions"] if row else 0


def client():
    """One Anthropic client for all calls (it keeps its connections); a new one when the key changes."""
    global _client, _client_key
    import anthropic
    key = (anthropic.Anthropic, os.environ.get("ANTHROPIC_API_KEY"))
    with _client_lock:
        if _client is None or _client_key != key:
            _client, _client_key = anthropic.Anthropic(timeout=TIMEOUT_S), key
        return _client


def models():
    """{main, simple, replaced}: the models in use, from the add-on options (past defaults follow the
    current ones), and {option: model used} for options the API answered "not found" to."""
    main = os.environ.get("ANTHROPIC_MODEL", "")
    main = DEFAULT_MODEL if main in PAST_DEFAULTS["main"] else main
    simple = os.environ.get("ANTHROPIC_MODEL_SIMPLE", DEFAULT_SIMPLE_MODEL)
    simple = DEFAULT_SIMPLE_MODEL if simple in PAST_DEFAULTS["simple"] else simple or main  # empty: as main (0051)
    replaced = {m: _retired[m] for m in (main, simple) if m in _retired}
    return {"main": _retired.get(main, main), "simple": _retired.get(simple, simple), "replaced": replaced}


def create(model, purpose, max_tokens, **request):
    """messages.create -> (model used, message). A model the API doesn't know (retired, mistyped) is replaced
    by the add-on's default for its kind, once per call, logged, and stays replaced until the add-on
    restarts; KI-Nutzung shows it (review DEP-6)."""
    import anthropic

    def send(m):
        return client().messages.create(model=m, **request, **request_options(m, purpose, max_tokens))
    try:
        return model, send(model)
    except getattr(anthropic, "NotFoundError", ()) as e:
        default = DEFAULT_SIMPLE_MODEL if purpose in SIMPLE else DEFAULT_MODEL
        if model == default:
            raise
        logging.getLogger("claude").warning("model %s not found (%s); using %s instead, please change the add-on option",
                                            model, e, default)
        _retired[model] = default
        return default, send(default)


def request_options(model, purpose, max_tokens):
    """The request's model-dependent part: thinking, effort and max_tokens (decision 0052)."""
    key = max((k for k in THINKING_OFF if model.startswith(k)), key=len, default=None)
    if key is None:
        return {"max_tokens": max_tokens}
    return {"max_tokens": min(max_tokens, MAX_TOKENS_WITHOUT_THINKING), "thinking": THINKING_OFF[key],
            "output_config": {"effort": EFFORT.get(purpose, "low")}}


def call_tool(system, tool, content, missing, max_tokens=8000):
    """One request that should end in one call of tool; returns its input. max_tokens: room for the answer,
    sized to the task (and to the thinking of models that still think first)."""
    if not available():
        raise RuntimeError(NO_KEY)
    purpose = PURPOSES.get(tool["name"], tool["name"])
    model = models()["simple" if purpose in SIMPLE else "main"]
    if not _running.acquire(timeout=WAIT_S):
        raise RuntimeError("Claude ist gerade ausgelastet. Bitte gleich noch einmal versuchen.")
    try:
        model, msg = create(
            model, purpose, max_tokens,
            system=system,
            tools=[tool],
            # Forcing the tool ({"type": "tool"}) is rejected by models that think; the prompt asks for the call instead.
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            messages=[{"role": "user", "content": content}],
        )
    except Exception as e:
        if not (german := german_error(e)):
            raise
        logging.getLogger("claude").warning("Claude call failed: %s", e)
        raise RuntimeError(german) from e
    finally:
        _running.release()
    return answer_of(msg, purpose, model, missing)


def answer_of(msg, purpose, model, missing):
    """The tool's input from an answer, logged either way: an answer without the tool call is paid for too."""
    ok = False
    try:
        if msg.stop_reason == "max_tokens":
            raise RuntimeError("Antwort des Modells abgeschnitten")
        block = next((b for b in msg.content if b.type == "tool_use"), None)
        if block is None:
            text = " ".join(getattr(b, "text", "") for b in msg.content if b.type == "text").strip()
            raise RuntimeError(missing + (f": {text[:200]}" if text else ""))
        ok = True
        return block.input
    finally:
        log_call(purpose, model, getattr(msg, "usage", None), ok)


# --- Message Batches API (decision 0069) --------------------------------------------------------------

def batch_id(tool, key):
    """The custom_id of a batch request: the tool's name and the caller's key, e.g. "save_facts-12"."""
    return f"{tool['name']}-{key}"


def batch_request(key, system, tool, content, max_tokens=8000):
    """One request of a batch, the same as call_tool sends; its custom_id is batch_id(tool, key)
    (key: letters, digits, - and _; at most 64 characters in all)."""
    purpose = PURPOSES.get(tool["name"], tool["name"])
    model = models()["simple" if purpose in SIMPLE else "main"]
    return {"custom_id": batch_id(tool, key), "params": {
        "model": model, "system": system, "tools": [tool],
        "tool_choice": {"type": "auto", "disable_parallel_tool_use": True},
        "messages": [{"role": "user", "content": content}], **request_options(model, purpose, max_tokens)}}


def batch_call(do):
    """do(client) for a batch call, with the API's errors in German."""
    if not available():
        raise RuntimeError(NO_KEY)
    try:
        return do(client())
    except Exception as e:
        if not (german := german_error(e)):
            raise
        logging.getLogger("claude").warning("Claude batch call failed: %s", e)
        raise RuntimeError(german) from e


def submit_batch(requests):
    """Send the requests as one batch; its id."""
    return batch_call(lambda c: c.messages.batches.create(requests=requests).id)


def batch_status(batch_id):
    """"in_progress", "canceling" or "ended"."""
    return batch_call(lambda c: c.messages.batches.retrieve(batch_id).processing_status)


def batch_results(batch_id, missing):
    """{custom_id: the tool's input, or a RuntimeError} of an ended batch. Every answer is logged, at the
    batch price (claude_calls.BATCH); requests that failed or expired cost nothing."""
    out = {}
    for entry in batch_call(lambda c: list(c.messages.batches.results(batch_id))):
        result = entry.result
        if result.type != "succeeded":
            error = getattr(getattr(getattr(result, "error", None), "error", None), "message", None)
            out[entry.custom_id] = RuntimeError("Claude hat diese Anfrage nicht beantwortet"
                                                + (f" ({error})" if error else f" ({result.type})"))
            continue
        msg = result.message
        tool_name = entry.custom_id.rpartition("-")[0]
        purpose = PURPOSES.get(tool_name, tool_name)
        try:
            out[entry.custom_id] = answer_of(msg, purpose, msg.model + claude_calls.BATCH, missing)
        except RuntimeError as e:
            out[entry.custom_id] = e
    return out


def log_call(purpose, model, usage, ok):
    """Store the call in claude_calls; a failing write must never cost the user the answer."""
    try:
        with db.tx() as c:
            claude_calls.record(c, purpose, model, usage, ok)
    except Exception:
        logging.getLogger("claude").exception("could not log the call")

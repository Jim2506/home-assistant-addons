"""Calls to Claude, and how much each person may use it (decisions 0002, 0044, 0050).

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).

- call_tool(): one request that should end in one call of a tool. One client for all calls; at most
  RUNNING calls at once (a slow API must not hold every worker thread), the others wait up to WAIT_S.
- spend(person) (spend_or_429 in a route): counts one action of a person (an import, reading photos, an estimate; it may make
  several calls) before it runs. At most PER_MINUTE a minute, and DAILY_LIMIT a day (0 = no limit),
  counted in the table claude_usage, which each add-on's SCHEMA creates (USAGE_TABLE).
"""
import os
import threading
import time
from collections import defaultdict, deque
from datetime import date

from app import db

DEFAULT_MODEL = "claude-sonnet-5-5"  # the add-on option model sets ANTHROPIC_MODEL
TIMEOUT_S = 180  # a hanging request must not hold a worker thread for the SDK's default of ten minutes
RUNNING = 4  # calls at once
WAIT_S = 60  # how long a call waits for a free place
PER_MINUTE = 10  # actions per person
DAILY_LIMIT = 50  # actions per person and day; the add-on option claude_daily_limit sets it, 0 = no limit
USAGE_TABLE = "CREATE TABLE IF NOT EXISTS claude_usage(person TEXT NOT NULL, day TEXT NOT NULL, actions INTEGER NOT NULL, PRIMARY KEY(person, day))"

_running = threading.BoundedSemaphore(RUNNING)
_recent = defaultdict(deque)  # person -> time.monotonic() of their actions in the last minute
_recent_lock = threading.Lock()
_client, _client_key = None, None
_client_lock = threading.Lock()


class LimitReached(RuntimeError):
    """A person used up their actions; the message is German and shown as it is."""


def available():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def spend(person):
    """Counts one action of person, or raises LimitReached (then nothing is counted)."""
    now = time.monotonic()
    with _recent_lock:
        recent = _recent[person]
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= PER_MINUTE:
            raise LimitReached("Zu viele Anfragen an Claude in kurzer Zeit. Bitte eine Minute warten.")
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
        recent.append(now)


def spend_or_429(person):
    """spend() for a request: a used-up limit answers 429 with the German message."""
    from fastapi import HTTPException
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


def call_tool(system, tool, content, missing, max_tokens=8000):
    """One request that should end in one call of tool; returns its input. max_tokens: room for the answer
    and the thinking newer models do by default, sized to the task."""
    if not available():
        raise RuntimeError("Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen")
    if not _running.acquire(timeout=WAIT_S):
        raise RuntimeError("Claude ist gerade ausgelastet. Bitte gleich noch einmal versuchen.")
    try:
        msg = client().messages.create(
            model=os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL,
            max_tokens=max_tokens,
            system=system,
            tools=[tool],
            # Forcing the tool ({"type": "tool"}) is rejected by models that think; the prompt asks for the call instead.
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            messages=[{"role": "user", "content": content}],
        )
    finally:
        _running.release()
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Antwort des Modells abgeschnitten")
    block = next((b for b in msg.content if b.type == "tool_use"), None)
    if block is None:
        text = " ".join(getattr(b, "text", "") for b in msg.content if b.type == "text").strip()
        raise RuntimeError(missing + (f": {text[:200]}" if text else ""))
    return block.input

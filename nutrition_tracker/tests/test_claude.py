"""The shared Claude module (app/claude.py, decision 0050): one client, calls at once, and each person's
budget of actions. The same file in both add-ons (tests/test_shared.py)."""
import sys
import threading
import types
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from app import claude, db


@pytest.fixture(autouse=True)
def usage(tmp_path, monkeypatch):
    """Its own database with only the usage table, and a fresh minute."""
    monkeypatch.setattr(db, "DB", str(tmp_path / "claude.db"))
    with db.tx() as c:
        c.execute(claude.USAGE_TABLE)
    monkeypatch.setattr(claude, "_recent", type(claude._recent)(claude._recent.default_factory))
    monkeypatch.setattr(claude, "PER_MINUTE", 100)
    monkeypatch.setattr(claude, "DAILY_LIMIT", 50)


def test_actions_per_minute_are_limited_per_person(monkeypatch):
    monkeypatch.setattr(claude, "PER_MINUTE", 2)
    now = [1000.0]
    monkeypatch.setattr(claude.time, "monotonic", lambda: now[0])
    claude.spend("anna")
    claude.spend("anna")
    with pytest.raises(claude.LimitReached, match="eine Minute warten"):
        claude.spend("anna")
    claude.spend("ben")  # someone else is not held up
    now[0] += 60
    claude.spend("anna")  # a minute later it goes on
    assert claude.used_today("anna") == 3  # the refused one is not counted


def test_actions_per_day_are_capped_in_the_database(monkeypatch):
    monkeypatch.setattr(claude, "DAILY_LIMIT", 3)
    for _ in range(3):
        claude.spend("anna")
    with pytest.raises(claude.LimitReached, match="die 3 Anfragen an Claude aufgebraucht"):
        claude.spend("anna")
    assert claude.used_today("anna") == 3
    claude.spend("ben")
    assert claude.used_today("ben") == 1


def test_no_daily_cap_with_zero(monkeypatch):
    monkeypatch.setattr(claude, "DAILY_LIMIT", 0)
    for _ in range(60):
        claude.spend("anna")
    assert claude.used_today("anna") == 60


def test_only_today_is_kept():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    db.q("INSERT INTO claude_usage(person, day, actions) VALUES('anna', ?, 50)", yesterday)
    claude.spend("anna")  # yesterday's actions don't count
    assert db.q("SELECT day, actions FROM claude_usage") == [{"day": date.today().isoformat(), "actions": 1}]


def test_a_route_answers_429(monkeypatch):
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    claude.spend_or_429("anna")
    with pytest.raises(HTTPException) as e:
        claude.spend_or_429("anna")
    assert e.value.status_code == 429 and "aufgebraucht" in e.value.detail


def fake_anthropic(monkeypatch, stop_reason="tool_use", blocks=None, create=None):
    """Installs a fake SDK; returns what it saw: constructor arguments and requests."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    seen = {"clients": [], "requests": []}
    msg = types.SimpleNamespace(stop_reason=stop_reason, content=blocks if blocks is not None else [
        types.SimpleNamespace(type="tool_use", input={"ok": True})])

    def make(**kw):
        seen["clients"].append(kw)
        return types.SimpleNamespace(messages=types.SimpleNamespace(
            create=create or (lambda **r: seen["requests"].append(r) or msg)))
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=make))
    return seen


TOOL = {"name": "save_it", "input_schema": {"type": "object"}}


def test_one_client_for_all_calls(monkeypatch):
    seen = fake_anthropic(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-test")
    assert claude.call_tool("system", TOOL, [], "nichts", max_tokens=1234) == {"ok": True}
    claude.call_tool("system", TOOL, [], "nichts")
    assert seen["clients"] == [{"timeout": claude.TIMEOUT_S}]  # made once; a hanging request gives up
    first, second = seen["requests"]
    assert (first["model"], first["max_tokens"], second["max_tokens"]) == ("claude-test", 1234, 8000)
    assert first["tool_choice"]["type"] == "auto"  # models that think reject a forced tool
    monkeypatch.setenv("ANTHROPIC_API_KEY", "other-key")
    claude.call_tool("system", TOOL, [], "nichts")
    assert len(seen["clients"]) == 2  # a new key, a new client


def test_without_key_nothing_is_called(monkeypatch):
    seen = fake_anthropic(monkeypatch)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(RuntimeError, match="API-Key"):
        claude.call_tool("system", TOOL, [], "nichts")
    assert seen["requests"] == []


def test_calls_at_once_are_limited(monkeypatch):
    fake_anthropic(monkeypatch)
    monkeypatch.setattr(claude, "_running", threading.BoundedSemaphore(1))
    monkeypatch.setattr(claude, "WAIT_S", 0.01)
    claude._running.acquire()  # one call is running
    with pytest.raises(RuntimeError, match="ausgelastet"):
        claude.call_tool("system", TOOL, [], "nichts")
    claude._running.release()
    assert claude.call_tool("system", TOOL, [], "nichts") == {"ok": True}


def test_a_failed_call_frees_its_place(monkeypatch):
    def fail(**r):
        raise TimeoutError("zu langsam")
    fake_anthropic(monkeypatch, create=fail)
    monkeypatch.setattr(claude, "_running", threading.BoundedSemaphore(1))
    for _ in range(2):
        with pytest.raises(TimeoutError):
            claude.call_tool("system", TOOL, [], "nichts")


def test_answers_without_a_tool_call_fail_clearly(monkeypatch):
    fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="text", text="Kann ich nicht.")])
    with pytest.raises(RuntimeError, match="nichts geliefert: Kann ich nicht."):
        claude.call_tool("system", TOOL, [], "nichts geliefert")
    fake_anthropic(monkeypatch, stop_reason="max_tokens")
    with pytest.raises(RuntimeError, match="abgeschnitten"):
        claude.call_tool("system", TOOL, [], "nichts")

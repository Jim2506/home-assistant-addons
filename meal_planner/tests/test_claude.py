"""The shared Claude module (app/claude.py, decisions 0050, 0051, 0052): one client, calls at once, each
person's budget of actions, the model and settings per purpose, and the call log. The same file in both
add-ons (tests/test_shared.py)."""
import base64
import sys
import threading
import types
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from app import claude, claude_calls, db


@pytest.fixture(autouse=True)
def usage(tmp_path, monkeypatch):
    """Its own database with only the usage and call tables, a fresh minute, and the default models."""
    monkeypatch.setattr(db, "DB", str(tmp_path / "claude.db"))
    with db.tx() as c:
        c.execute(claude.USAGE_TABLE)
        c.execute(claude_calls.TABLE)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL_SIMPLE", raising=False)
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
        types.SimpleNamespace(type="tool_use", input={"ok": True})],
        usage=types.SimpleNamespace(input_tokens=4000, output_tokens=600))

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


# --- Model, thinking and effort per purpose (decisions 0051, 0052) ----------------------------------------

def tool(name):
    return {"name": name, "input_schema": {"type": "object"}}


def test_the_tool_picks_model_and_settings(monkeypatch):
    seen = fake_anthropic(monkeypatch)
    claude.call_tool("system", tool("save_recipe"), [], "nichts", max_tokens=16000)
    claude.call_tool("system", tool("save_values"), [], "nichts", max_tokens=16000)
    claude.call_tool("system", tool("save_barcode"), [], "nichts")
    recipe, values, barcode = seen["requests"]
    assert (recipe["model"], recipe["thinking"], recipe["output_config"], recipe["max_tokens"]) == (
        "claude-sonnet-5-5", {"type": "between_tools"}, {"effort": "medium"}, 8000)  # no thinking: a lower cap
    assert (values["model"], values["thinking"], values["output_config"]) == (
        "claude-haiku-5-5", {"type": "disabled"}, {"effort": "low"})
    assert barcode["model"] == "claude-haiku-5-5"


def test_model_simple_empty_means_the_main_model(monkeypatch):
    seen = fake_anthropic(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_MODEL_SIMPLE", "")
    claude.call_tool("system", tool("save_food"), [], "nichts")
    assert seen["requests"][0]["model"] == "claude-sonnet-5-5"
    assert claude.models() == {"main": "claude-sonnet-5-5", "simple": "claude-sonnet-5-5"}


def test_other_models_get_no_thinking_or_effort_settings(monkeypatch):
    seen = fake_anthropic(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    claude.call_tool("system", tool("save_recipe"), [], "nichts", max_tokens=16000)
    request = seen["requests"][0]
    assert "thinking" not in request and "output_config" not in request
    assert request["max_tokens"] == 16000  # may still think first
    assert claude.request_options("claude-haiku-5-5-20261001", "food", 8000)["thinking"] == {"type": "disabled"}


def test_every_purpose_is_known():
    assert set(claude.PURPOSES.values()) >= claude.SIMPLE | set(claude.EFFORT)
    assert set(claude.EFFORT.values()) <= {"low", "medium", "high"}  # between_tools refuses xhigh and max


# --- The call log (decision 0051) --------------------------------------------------------------------------

def test_every_answered_call_is_logged(monkeypatch):
    fake_anthropic(monkeypatch)
    claude.call_tool("system", tool("save_recipe"), [], "nichts")
    fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="text", text="Kein Rezept.")])
    with pytest.raises(RuntimeError):
        claude.call_tool("system", tool("save_facts"), [], "nichts")  # paid for all the same
    with db.tx() as c:
        calls = claude_calls.summary(c)["calls"]
    assert [(x["purpose"], x["model"], x["input_tokens"], x["output_tokens"], x["ok"]) for x in calls] == [
        ("facts", "claude-haiku-5-5", 4000, 600, False), ("recipe", "claude-sonnet-5-5", 4000, 600, True)]


def test_a_call_that_never_got_an_answer_is_not_logged(monkeypatch):
    def fail(**r):
        raise TimeoutError("zu langsam")
    fake_anthropic(monkeypatch, create=fail)
    with pytest.raises(TimeoutError):
        claude.call_tool("system", TOOL, [], "nichts")
    assert db.q("SELECT count(*) AS n FROM claude_calls")[0]["n"] == 0


def test_a_failing_log_does_not_cost_the_answer(monkeypatch):
    fake_anthropic(monkeypatch)

    def broken(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(claude_calls, "record", broken)
    assert claude.call_tool("system", TOOL, [], "nichts") == {"ok": True}


# --- Pictures and API errors (review NT-8) ---------------------------------------------------

def b64(raw):
    return base64.b64encode(raw).decode()


@pytest.mark.parametrize("raw, media", [
    (b"\xff\xd8\xff\xe0" + b"0" * 40, "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n" + b"0" * 40, "image/png"),
    (b"GIF89a" + b"0" * 40, "image/gif"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 40, "image/webp"),
])
def test_the_picture_type_comes_from_its_first_bytes(raw, media):
    block = claude.image_block(b64(raw))
    assert block["source"] == {"type": "base64", "media_type": media, "data": b64(raw)}


@pytest.mark.parametrize("data", [b64(b"%PDF-1.7" + b"0" * 40), b64(b"RIFF\x00\x00\x00\x00WAVEfmt " + b"0" * 40),
                                  "kein base64!", "", None, 42])
def test_other_pictures_are_refused_in_german(data):
    with pytest.raises(RuntimeError, match="kein JPEG, PNG, GIF oder WebP"):
        claude.image_block(data)


def api_errors():
    import anthropic
    import httpx
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def status(cls, code):
        return cls("English text", response=httpx.Response(code, request=request), body=None)
    return [
        (status(anthropic.AuthenticationError, 401), "API-Key wird nicht angenommen"),
        (status(anthropic.PermissionDeniedError, 403), "darf dieses Modell nicht"),
        (status(anthropic.NotFoundError, 404), "Modell gibt es nicht"),
        (status(anthropic.RateLimitError, 429), "Kontingent"),
        (status(anthropic.BadRequestError, 400), "abgelehnt"),
        (status(anthropic.InternalServerError, 529), "HTTP 529"),
        (anthropic.APITimeoutError(request=request), "nicht rechtzeitig"),
        (anthropic.APIConnectionError(request=request), "nicht erreichbar"),
    ]


@pytest.mark.parametrize("error, german", api_errors())
def test_api_errors_reach_the_ui_in_german(monkeypatch, error, german):
    import anthropic
    seen = fake_anthropic(monkeypatch)

    def fail(**r):
        raise error
    monkeypatch.setitem(sys.modules, "anthropic", anthropic)
    monkeypatch.setattr(claude, "client", lambda: types.SimpleNamespace(messages=types.SimpleNamespace(create=fail)))
    with pytest.raises(RuntimeError, match=german) as e:
        claude.call_tool("system", TOOL, [], "nichts")
    assert "English" not in str(e.value) and seen["requests"] == []

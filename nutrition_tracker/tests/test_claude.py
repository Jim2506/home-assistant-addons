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
    monkeypatch.setattr(claude, "_retired", {})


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


def test_the_daily_count_is_written_without_the_minute_lock(monkeypatch):
    """Review BE-6: the lock guards only the per-minute window; the SQLite write (up to the busy timeout)
    must not hold up everyone else's calls."""
    real_tx, held = db.tx, []

    def tx(*a, **k):
        held.append(claude._recent_lock.locked())
        return real_tx(*a, **k)
    monkeypatch.setattr(db, "tx", tx)
    claude.spend("anna")
    assert held == [False] and claude.used_today("anna") == 1


def test_a_refused_day_gives_its_minute_slot_back(monkeypatch):
    monkeypatch.setattr(claude, "PER_MINUTE", 1)
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    db.q("INSERT INTO claude_usage(person, day, actions) VALUES('anna', ?, 1)", date.today().isoformat())
    with pytest.raises(claude.LimitReached, match="aufgebraucht"):
        claude.spend("anna")
    assert list(claude._recent["anna"]) == []
    monkeypatch.setattr(claude, "DAILY_LIMIT", 0)
    claude.spend("anna")  # the refused call didn't use up the minute


def test_errors_reach_the_user_short_and_german(caplog, monkeypatch):
    """Review SEC-10: own German messages as they are; anything else as a short note, the details in the log."""
    monkeypatch.setattr(claude, "german_error", lambda e: "Claude ist nicht erreichbar." if isinstance(e, ConnectionError) else None)
    assert claude.error_text(ConnectionError("api.anthropic.com: [Errno 111]")) == "Claude ist nicht erreichbar."
    assert claude.error_text(RuntimeError("Modell hat kein Rezept geliefert")) == "Modell hat kein Rezept geliefert"
    assert claude.error_text(claude.LimitReached("Bitte eine Minute warten.")) == "Bitte eine Minute warten."
    assert claude.error_text(KeyError("ingredients")) == claude.UNEXPECTED
    assert claude.error_text(NotImplementedError("x")) == claude.UNEXPECTED
    assert "ingredients" in caplog.text


def test_a_route_answers_429(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    claude.spend_or_429("anna")
    with pytest.raises(HTTPException) as e:
        claude.spend_or_429("anna")
    assert e.value.status_code == 429 and "aufgebraucht" in e.value.detail


def test_a_route_without_key_is_refused_before_counting(monkeypatch):
    """BUG-001: without a key nothing can be asked, so nothing is counted (decision 0050: a refused one isn't)."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(HTTPException) as e:
        claude.spend_or_429("anna")
    assert e.value.status_code == 503 and e.value.detail == "Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen"
    assert claude.used_today("anna") == 0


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
    assert claude.models() == {"main": "claude-sonnet-5-5", "simple": "claude-sonnet-5-5", "replaced": {}}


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


# --- Models that move on or go away (review DEP-6) -------------------------------------------

@pytest.mark.parametrize("option", [None, "", "claude-sonnet-5-5"])
def test_an_empty_or_past_default_option_follows_the_current_default(monkeypatch, option):
    if option is not None:
        monkeypatch.setenv("ANTHROPIC_MODEL", option)
    monkeypatch.setenv("ANTHROPIC_MODEL_SIMPLE", "claude-haiku-5-5")
    monkeypatch.setattr(claude, "DEFAULT_MODEL", "claude-sonnet-6")  # a later add-on update
    monkeypatch.setattr(claude, "DEFAULT_SIMPLE_MODEL", "claude-haiku-6")
    assert claude.models() == {"main": "claude-sonnet-6", "simple": "claude-haiku-6", "replaced": {}}


def test_a_model_chosen_on_purpose_stays(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-opus-5-5")
    monkeypatch.setattr(claude, "DEFAULT_MODEL", "claude-sonnet-6")
    assert claude.models()["main"] == "claude-opus-5-5"


def test_a_model_the_api_doesnt_know_is_replaced_by_the_default(monkeypatch, caplog):
    import anthropic
    import httpx
    seen = fake_anthropic(monkeypatch)
    sent = []

    def create(**r):
        sent.append(r["model"])
        if r["model"] == "claude-sonnet-4-0":
            response = httpx.Response(404, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
            raise anthropic.NotFoundError("model: claude-sonnet-4-0", response=response, body=None)
        return types.SimpleNamespace(stop_reason="tool_use", content=[types.SimpleNamespace(type="tool_use", input={"ok": True})],
                                     usage=types.SimpleNamespace(input_tokens=10, output_tokens=5))
    monkeypatch.setitem(sys.modules, "anthropic", anthropic)
    monkeypatch.setattr(claude, "client", lambda: types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-4-0")  # retired
    assert claude.call_tool("system", tool("save_recipe"), [], "nichts") == {"ok": True}
    assert claude.call_tool("system", tool("save_recipe"), [], "nichts") == {"ok": True}
    assert sent == ["claude-sonnet-4-0", "claude-sonnet-5-5", "claude-sonnet-5-5"]  # asked once, then the default
    assert "please change the add-on option" in caplog.text
    assert claude.models() == {"main": "claude-sonnet-5-5", "simple": "claude-haiku-5-5",
                               "replaced": {"claude-sonnet-4-0": "claude-sonnet-5-5"}}
    with db.tx() as c:
        assert [x["model"] for x in claude_calls.summary(c)["calls"]] == ["claude-sonnet-5-5"] * 2
    assert seen["requests"] == []


def test_the_default_model_unknown_is_a_german_error(monkeypatch):
    import anthropic
    import httpx

    def create(**r):
        response = httpx.Response(404, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
        raise anthropic.NotFoundError("not found", response=response, body=None)
    fake_anthropic(monkeypatch)
    monkeypatch.setitem(sys.modules, "anthropic", anthropic)
    monkeypatch.setattr(claude, "client", lambda: types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    with pytest.raises(RuntimeError, match="Modell gibt es nicht"):
        claude.call_tool("system", tool("save_recipe"), [], "nichts")


# --- The real SDK against recorded answers (review DEP-4) --------------------------------------------------
# The tests above fake the SDK; these send through anthropic.Anthropic with a transport that answers like the
# API, so a new SDK version that builds the request differently, parses the answer differently or raises
# other errors fails here and not in the add-on.

ANSWER = {  # a Messages API answer with a tool call, as the API sends it
    "id": "msg_01XFDUDYJgAACzvnptvVoYEL", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
    "content": [{"type": "text", "text": "Ich speichere das Rezept."},
                {"type": "tool_use", "id": "toolu_01A09q90qw90lq917835lq9", "name": "save_recipe",
                 "input": {"title": "Linsensuppe", "servings": 4}}],
    "stop_reason": "tool_use", "stop_sequence": None,
    "usage": {"input_tokens": 1520, "output_tokens": 310, "cache_creation_input_tokens": 100,
              "cache_read_input_tokens": 0, "service_tier": "standard"},
}


def api_error(kind, message):
    return {"type": "error", "error": {"type": kind, "message": message}, "request_id": "req_011CSHoEeqs5C35K2UUqR7Fy"}


def real_sdk(monkeypatch, *answers):
    """The real client with a transport that gives the answers in turn ((status, body) or an exception);
    returns the requests it got as (headers, body)."""
    import anthropic
    import httpx2
    import json
    sent, answers = [], list(answers)

    def answer(request):
        sent.append((request.headers, json.loads(request.content)))
        status, body = answers.pop(0)
        if isinstance(body, Exception):
            raise body
        return httpx2.Response(status, json=body, headers={"request-id": "req_011CSHoEeqs5C35K2UUqR7Fy"})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    sdk = anthropic.Anthropic(api_key="test-key", max_retries=0,
                              http_client=httpx2.Client(transport=httpx2.MockTransport(answer)))
    monkeypatch.setattr(claude, "_client", sdk)
    monkeypatch.setattr(claude, "_client_key", (anthropic.Anthropic, "test-key"))
    return sent


def test_a_tool_call_through_the_real_sdk(monkeypatch):
    sent = real_sdk(monkeypatch, (200, ANSWER))
    picture = claude.image_block(b64(b"\x89PNG\r\n\x1a\n" + b"0" * 40))
    content = [picture, {"type": "text", "text": "Lies das Rezept."}]
    assert claude.call_tool("Du liest Rezepte.", tool("save_recipe"), content, "Kein Rezept") == {
        "title": "Linsensuppe", "servings": 4}
    (headers, body), = sent
    assert "test-key" in headers.get("x-api-key", "") + headers.get("authorization", "")  # 2.x: a bearer token
    assert headers["anthropic-version"]
    assert body["model"] == "claude-sonnet-5-5" and body["system"] == "Du liest Rezepte."
    assert body["tools"] == [tool("save_recipe")]
    assert body["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    assert (body["thinking"], body["output_config"], body["max_tokens"]) == (
        {"type": "between_tools"}, {"effort": "medium"}, 8000)
    assert body["messages"] == [{"role": "user", "content": content}]
    with db.tx() as c:
        call, = claude_calls.summary(c)["calls"]
    assert (call["purpose"], call["input_tokens"], call["output_tokens"], call["ok"]) == ("recipe", 1620, 310, True)


def test_an_answer_cut_off_through_the_real_sdk(monkeypatch):
    real_sdk(monkeypatch, (200, ANSWER | {"stop_reason": "max_tokens", "content": [{"type": "text", "text": "Zutaten:"}]}))
    with pytest.raises(RuntimeError, match="abgeschnitten"):
        claude.call_tool("system", tool("save_recipe"), [], "Kein Rezept")


def test_a_retired_model_through_the_real_sdk(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-4-0")
    sent = real_sdk(monkeypatch, (404, api_error("not_found_error", "model: claude-sonnet-4-0")), (200, ANSWER))
    assert claude.call_tool("system", tool("save_recipe"), [], "Kein Rezept")["title"] == "Linsensuppe"
    assert [body["model"] for _, body in sent] == ["claude-sonnet-4-0", claude.DEFAULT_MODEL]
    assert claude.models()["replaced"] == {"claude-sonnet-4-0": claude.DEFAULT_MODEL}


@pytest.mark.parametrize("status, body, german", [
    (401, api_error("authentication_error", "invalid x-api-key"), "API-Key wird nicht angenommen"),
    (403, api_error("permission_error", "not allowed"), "darf dieses Modell nicht nutzen"),
    (400, api_error("invalid_request_error", "image exceeds 5 MB maximum"), "Claude hat die Anfrage abgelehnt"),
    (429, api_error("rate_limit_error", "rate limited"), "Kontingent bei Anthropic"),
    (529, api_error("overloaded_error", "Overloaded"), "HTTP 529"),
    (None, "timeout", "nicht rechtzeitig geantwortet"),
    (None, "connect", "nicht erreichbar"),
])
def test_api_errors_through_the_real_sdk_reach_the_ui_in_german(monkeypatch, status, body, german):
    import httpx2
    if body == "timeout":
        body = httpx2.ReadTimeout("timed out")
    elif body == "connect":
        body = httpx2.ConnectError("Name or service not known")
    real_sdk(monkeypatch, (status, body))
    with pytest.raises(RuntimeError, match=german):
        claude.call_tool("system", tool("save_recipe"), [], "Kein Rezept")


# --- Message Batches API (decision 0069) --------------------------------------------------------------

FACTS_TOOL = {"name": "save_facts", "input_schema": {"type": "object"}}


def fake_batches(monkeypatch, entries=(), status="ended"):
    """A fake SDK with messages.batches; returns what it saw."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    seen = {"created": [], "asked": []}
    batches = types.SimpleNamespace(
        create=lambda requests: seen["created"].append(requests) or types.SimpleNamespace(id="msgbatch_1"),
        retrieve=lambda bid: seen["asked"].append(bid) or types.SimpleNamespace(processing_status=status),
        results=lambda bid: seen["asked"].append(bid) or iter(entries))
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(
        Anthropic=lambda **kw: types.SimpleNamespace(messages=types.SimpleNamespace(batches=batches))))
    return seen


def answer(custom_id, blocks, model="claude-haiku-5-5"):
    msg = types.SimpleNamespace(stop_reason="tool_use", model=model, content=blocks,
                                usage=types.SimpleNamespace(input_tokens=1000, output_tokens=200))
    return types.SimpleNamespace(custom_id=custom_id, result=types.SimpleNamespace(type="succeeded", message=msg))


def test_a_batch_request_is_what_call_tool_sends(monkeypatch):
    seen = fake_batches(monkeypatch)
    request = claude.batch_request(12, "system", FACTS_TOOL, [{"type": "text", "text": "Rezept"}], max_tokens=1234)
    assert request["custom_id"] == "save_facts-12" == claude.batch_id(FACTS_TOOL, 12)
    params = request["params"]
    assert (params["model"], params["max_tokens"], params["tools"]) == ("claude-haiku-5-5", 1234, [FACTS_TOOL])  # simple
    assert params["thinking"] == {"type": "disabled"} and params["tool_choice"]["type"] == "auto"
    assert claude.submit_batch([request]) == "msgbatch_1"
    assert seen["created"] == [[request]]
    assert claude.batch_status("msgbatch_1") == "ended"


def test_batch_results_are_read_and_logged_at_half_price(monkeypatch):
    tool_use = types.SimpleNamespace(type="tool_use", input={"prep_minutes": 10})
    text = types.SimpleNamespace(type="text", text="Keine Ahnung")
    failed = types.SimpleNamespace(custom_id="save_facts-3", result=types.SimpleNamespace(
        type="errored", error=types.SimpleNamespace(error=types.SimpleNamespace(message="overloaded"))))
    expired = types.SimpleNamespace(custom_id="save_facts-4", result=types.SimpleNamespace(type="expired"))
    fake_batches(monkeypatch, [answer("save_facts-1", [tool_use]), answer("save_facts-2", [text]), failed, expired])
    out = claude.batch_results("msgbatch_1", "Modell hat keine Werte geliefert")
    assert out["save_facts-1"] == {"prep_minutes": 10}
    assert str(out["save_facts-2"]) == "Modell hat keine Werte geliefert: Keine Ahnung"
    assert str(out["save_facts-3"]) == "Claude hat diese Anfrage nicht beantwortet (overloaded)"
    assert str(out["save_facts-4"]) == "Claude hat diese Anfrage nicht beantwortet (expired)"
    calls = db.q("SELECT purpose, model, ok FROM claude_calls ORDER BY id")
    assert calls == [{"purpose": "facts", "model": "claude-haiku-5-5 (Batch)", "ok": 1},
                     {"purpose": "facts", "model": "claude-haiku-5-5 (Batch)", "ok": 0}]  # the failed ones cost nothing


def test_batches_need_a_key(monkeypatch):
    fake_batches(monkeypatch)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(RuntimeError, match="API-Key"):
        claude.submit_batch([])

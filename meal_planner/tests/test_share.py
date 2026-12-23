"""Share listener tests: mobile_app.share events → import → HA notification, with a fake WebSocket."""
import asyncio
import json
import time
from contextlib import asynccontextmanager

import pytest

from app import config, db, ha_sensors, importer, jobs, main, share, state, updater


@pytest.mark.parametrize("data,url", [
    ({"url": "https://www.instagram.com/reel/abc/", "caller": "android-app://com.instagram.android"},
     "https://www.instagram.com/reel/abc/"),
    ({"text": "Schau mal: https://www.instagram.com/p/xyz/?igsh=1."}, "https://www.instagram.com/p/xyz/?igsh=1"),
    ({"subject": "Rezept", "text": "https://www.chefkoch.de/rezepte/1/x.html"}, "https://www.chefkoch.de/rezepte/1/x.html"),
    ({"entered": "", "url": None, "text": "(https://example.org/kuchen)"}, "https://example.org/kuchen"),
    ({"text": "nur Text"}, None),
    ({"text": "ftp://example.org/x"}, None),
    ({}, None),
])
def test_shared_url(data, url):
    assert share.shared_url(data) == url


def test_result_messages_are_german():
    assert share.result_message("u", title="Linsensuppe") == "Rezept „Linsensuppe“ importiert."
    failed = share.result_message("https://x/", error=RuntimeError("kein Rezept im Text: ?"))
    assert failed.startswith("Import fehlgeschlagen: kein Rezept im Text: ?\n\nhttps://x/")
    assert "Beschreibungstext" in failed


class FakeWS:
    """Plays the server side: replies queued in `incoming`, client messages collected in `sent`."""

    def __init__(self, *incoming):
        self.incoming = [json.dumps(m) for m in incoming]
        self.sent = []

    async def recv(self):
        return self.incoming.pop(0)

    async def send(self, raw):
        self.sent.append(json.loads(raw))

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.incoming:
            raise StopAsyncIteration
        return self.incoming.pop(0)


AUTH = [{"type": "auth_required"}, {"type": "auth_ok"}]


def share_event(**data):
    return {"type": "event", "event": {"event_type": "mobile_app.share", "data": data}}


def run_session(listener, ws):
    async def go():
        await listener.session(ws)
        await asyncio.gather(*list(listener.tasks))
    asyncio.run(go())


def notifications(ws):
    return [m["service_data"]["message"] for m in ws.sent if m.get("type") == "call_service"]


def test_session_authenticates_and_subscribes():
    ws = FakeWS(*AUTH)
    run_session(share.ShareListener("tok", lambda url: None, connect=None), ws)
    assert ws.sent == [{"type": "auth", "access_token": "tok"},
                       {"id": 1, "type": "subscribe_events", "event_type": "mobile_app.share"}]


def test_shared_link_is_imported_and_notified():
    imported = []
    ws = FakeWS(*AUTH, {"id": 1, "type": "result", "success": True},
                share_event(url="https://www.instagram.com/reel/abc/"))
    listener = share.ShareListener("tok", lambda url: imported.append(url) or {"id": 7, "title": "Linsensuppe"}, None)
    run_session(listener, ws)
    assert imported == ["https://www.instagram.com/reel/abc/"]
    note = ws.sent[-1]
    assert (note["type"], note["domain"], note["service"]) == ("call_service", "persistent_notification", "create")
    assert note["service_data"]["title"] == "Essensplaner"
    assert note["service_data"]["message"] == "Rezept „Linsensuppe“ importiert."
    assert note["service_data"]["notification_id"] == f"meal_planner_share_{note['id']}"


def test_failed_import_is_notified_with_the_error():
    def fail(url):
        raise RuntimeError("Instagram-Login abgelaufen")
    ws = FakeWS(*AUTH, share_event(text="https://www.instagram.com/p/x/"))
    run_session(share.ShareListener("tok", fail, None), ws)
    assert notifications(ws)[0].startswith("Import fehlgeschlagen: Instagram-Login abgelaufen")


def test_shares_without_link_and_other_events_are_ignored():
    called = []
    ws = FakeWS(*AUTH, share_event(text="Einkaufsliste: Milch"),
                {"type": "event", "event": {"event_type": "other", "data": {"url": "https://x.org/"}}},
                {"id": 1, "type": "result", "success": True})
    run_session(share.ShareListener("tok", called.append, None), ws)
    assert called == []
    assert notifications(ws) == []


def test_each_notification_has_its_own_id():
    ws = FakeWS(*AUTH, share_event(url="https://a.org/1"), share_event(url="https://a.org/2"))
    run_session(share.ShareListener("tok", lambda url: {"title": url[-1]}, None), ws)
    ids = [m["service_data"]["notification_id"] for m in ws.sent if m.get("type") == "call_service"]
    assert len(set(ids)) == 2


def test_a_link_saved_already_is_notified_as_such():
    ws = FakeWS(*AUTH, share_event(url="https://a.org/1"))
    run_session(share.ShareListener("tok", lambda url: {"id": 3, "title": "Suppe", "duplicate": True}, None), ws)
    assert notifications(ws) == ["Rezept „Suppe“ ist schon gespeichert."]


class ClosedWS(FakeWS):
    async def send(self, raw):
        raise ConnectionError("closed")


def test_a_notification_outlasts_a_reconnect():
    """Review MP-9: an import can take minutes; if HA reconnected meanwhile, the message goes on the new
    connection, or waits for the next one."""
    listener = share.ShareListener("tok", lambda url: {"title": "Suppe"}, None)
    old = ClosedWS()
    asyncio.run(listener.handle(old, {"url": "https://a.org/1"}))  # no connection open, the old one closed
    assert listener.pending == ["Rezept „Suppe“ importiert."]
    new = FakeWS(*AUTH)
    run_session(listener, new)
    assert notifications(new) == ["Rezept „Suppe“ importiert."] and listener.pending == []

    current = FakeWS(*AUTH)
    listener.ws = current  # a newer session is open: the message goes there
    asyncio.run(listener.handle(ClosedWS(), {"url": "https://a.org/2"}))
    assert notifications(current) == ["Rezept „Suppe“ importiert."]


def test_auth_failure_raises():
    ws = FakeWS({"type": "auth_required"}, {"type": "auth_invalid", "message": "Invalid access token"})
    with pytest.raises(RuntimeError, match="Invalid access token"):
        asyncio.run(share.ShareListener("bad", None, None).session(ws))


def test_run_reconnects_after_errors():
    attempts = []

    @asynccontextmanager
    async def connect(url):
        attempts.append(url)
        if len(attempts) < 3:
            raise OSError("supervisor not reachable")
        yield FakeWS(*AUTH)

    async def go():
        task = asyncio.create_task(share.ShareListener("tok", None, connect, retry_s=0).run())
        while len(attempts) < 4:
            await asyncio.sleep(0)
        task.cancel()
    asyncio.run(go())
    assert attempts[:4] == [share.SUPERVISOR_WS] * 4  # two failures, a session that ended, and on


# --- Wiring into the add-on ------------------------------------------------------------

def test_shared_link_is_stored_in_default_collection(monkeypatch):
    monkeypatch.setattr(importer, "import_one", lambda url, caption, cookies, cookie_note=None, known_names=(): {
        "recipe_found": True, "title": "Linsensuppe", "servings": None, "steps": ["Kochen"], "thumbnail": None,
        "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "ABC"]})
    ws = FakeWS(*AUTH, share_event(url="https://www.instagram.com/reel/abc/"))
    run_session(share.ShareListener("tok", jobs.import_and_store, None), ws)
    assert db.q("SELECT title, collection, source_url FROM recipes") == [
        {"title": "Linsensuppe", "collection": "Unsortiert", "source_url": "https://www.instagram.com/reel/abc/"}]
    assert notifications(ws) == ["Rezept „Linsensuppe“ importiert."]


def test_import_errors_reach_the_notification_in_german(monkeypatch):
    def fail(*a, **k):
        raise RuntimeError("kein Rezept im Text: Rezept in den Kommentaren")
    monkeypatch.setattr(importer, "import_one", fail)
    ws = FakeWS(*AUTH, share_event(url="https://www.instagram.com/reel/abc/"))
    run_session(share.ShareListener("tok", jobs.import_and_store, None), ws)
    assert notifications(ws)[0].startswith("Import fehlgeschlagen: kein Rezept im Text: Rezept in den Kommentaren")
    assert db.q("SELECT COUNT(*) n FROM recipes") == [{"n": 0}]


def test_listener_starts_only_inside_ha(monkeypatch):
    from fastapi.testclient import TestClient
    started = []

    class FakeListener:
        def __init__(self, token, import_fn, connect):
            started.append((token, import_fn))

        async def run(self):
            await asyncio.sleep(3600)

    def fake_update():  # records when the task is created, not when it first runs
        started.append("update")
        return asyncio.sleep(3600)

    class FakeSensors:
        def __init__(self, token, read_day):
            started.append("sensors")

        async def run(self):
            await asyncio.sleep(3600)

    monkeypatch.setattr(share, "ShareListener", FakeListener)
    monkeypatch.setattr(ha_sensors, "PlanSensors", FakeSensors)
    monkeypatch.setattr(ha_sensors, "remove_once", lambda token: started.append(("removed", token)))
    monkeypatch.setattr(ha_sensors, "switched_on", lambda: started.append("switched on"))
    monkeypatch.setattr(updater, "keep_ytdlp_current", fake_update)
    monkeypatch.setattr(config, "OPTS", {})
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    with TestClient(main.app):
        pass
    assert started == []
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    with TestClient(main.app):
        pass
    assert started == [("tok", state.import_jobs.run_shared), "switched on", "sensors", "update"]  # off later removes again

    started.clear()
    monkeypatch.setattr(config, "OPTS", {"update_ytdlp": False, "plan_sensors": False})
    with TestClient(main.app):
        pass
    for _ in range(100):  # removed in a thread
        if len(started) == 2:
            break
        time.sleep(0.01)
    assert started == [("tok", state.import_jobs.run_shared), ("removed", "tok")]  # BUG-003: no stale sensors

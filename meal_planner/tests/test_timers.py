"""Cooking timers on the server (review UX-5, decision 0062): the end of a timer becomes an HA event."""
import threading
import types

import pytest

from app import state, timers

KEY = "4f1c2a9e-0b7d-4c3e-9a61-2f8e5d7c1b30"


class Fired:
    """fire(data) that records and lets a test wait for it."""

    def __init__(self):
        self.data, self.event = [], threading.Event()

    def __call__(self, data):
        self.data.append(data)
        self.event.set()


@pytest.fixture
def fired(monkeypatch):
    f = Fired()
    cook_timers = timers.CookTimers(f)
    monkeypatch.setattr(state, "cook_timers", cook_timers)
    yield f
    cook_timers.stop_all()


def test_a_timer_that_ends_fires_the_event(client, fired, monkeypatch):
    monkeypatch.setattr(timers.threading, "Timer", lambda seconds, fn, args: FakeTimer(fn, args))
    r = client.put(f"/api/timers/{KEY}", json={"seconds": 600, "label": "10 Min.", "recipe": "Linsensuppe"},
                   headers={"X-Remote-User-Id": "u1", "X-Remote-User-Display-Name": "Jona"})
    assert r.json() == {"notify": True}
    assert state.cook_timers.running() == [KEY]
    FakeTimer.last.run()
    assert fired.data == [{"label": "10 Min.", "recipe": "Linsensuppe", "user_id": "u1", "user_name": "Jona"}]
    assert state.cook_timers.running() == []


def test_a_stopped_or_restarted_timer_does_not_fire(fired):
    state.cook_timers.start(KEY, 0.05, {"label": "erst"})
    state.cook_timers.stop(KEY)
    state.cook_timers.start("other-timer", 0.05, {"label": "neu"})
    state.cook_timers.start("other-timer", 0.1, {"label": "länger"})  # −1/+1/+5 Min. restart it
    assert fired.event.wait(2)
    threading.Event().wait(0.15)
    assert fired.data == [{"label": "länger"}]


def test_too_many_timers_answer_429(client, fired, monkeypatch):
    monkeypatch.setattr(timers, "MAX_TIMERS", 2)
    for n in range(2):
        assert client.put(f"/api/timers/timer-{n:04d}", json={"seconds": 600, "label": "10 Min."}).status_code == 200
    assert client.put("/api/timers/timer-0000", json={"seconds": 300, "label": "5 Min."}).status_code == 200  # a restart
    r = client.put("/api/timers/timer-0002", json={"seconds": 600, "label": "10 Min."})
    assert r.status_code == 429 and "zu viele Timer" in r.json()["detail"]
    assert client.delete("/api/timers/timer-0000").json() == {"ok": True}
    assert state.cook_timers.running() == ["timer-0001"]


def test_outside_ha_nobody_is_notified(client, monkeypatch):
    monkeypatch.setattr(state, "cook_timers", None)
    assert client.put(f"/api/timers/{KEY}", json={"seconds": 60, "label": "1 Min."}).json() == {"notify": False}
    assert client.delete(f"/api/timers/{KEY}").json() == {"ok": True}


@pytest.mark.parametrize("key, body", [
    ("kurz", {"seconds": 60, "label": "1 Min."}),
    ("../../etc", {"seconds": 60, "label": "1 Min."}),
    (KEY, {"seconds": 0, "label": "x"}),
    (KEY, {"seconds": 90000, "label": "x"}),
    (KEY, {"seconds": 60, "label": ""}),
    (KEY, {"seconds": 60, "label": "x" * 41}),
])
def test_odd_timers_are_refused(client, fired, key, body):
    assert client.put(f"/api/timers/{key}", json=body).status_code in (404, 405, 422)  # ../ leaves the route
    assert state.cook_timers.running() == []


def test_a_failing_report_is_logged_not_raised(caplog):
    def broken(data):
        raise OSError("HA nicht erreichbar")
    cook_timers = timers.CookTimers(broken)
    cook_timers.start(KEY, 0, {})
    for _ in range(100):
        if "could not report" in caplog.text:
            break
        threading.Event().wait(0.02)
    assert "could not report the end of timer" in caplog.text


def test_the_event_goes_to_ha(monkeypatch):
    sent = {}

    def post(url, **k):
        sent.update(url=url, **k)
        return types.SimpleNamespace(raise_for_status=lambda: None)
    monkeypatch.setattr(timers.requests, "post", post)
    timers.ha_event("tok")({"label": "10 Min."})
    assert sent["url"] == "http://supervisor/core/api/events/essensplaner_timer_finished"
    assert sent["json"] == {"label": "10 Min."} and sent["headers"] == {"Authorization": "Bearer tok"}


class FakeTimer(threading.Thread):
    """A threading.Timer that runs only when the test says so (run() in the test's thread)."""
    last = None

    def __init__(self, fn, args):
        super().__init__(daemon=True)
        self.fn, self.args = fn, args
        FakeTimer.last = self

    def start(self):
        pass

    def cancel(self):
        pass

    def run(self):
        original = threading.current_thread
        threading.current_thread = lambda: self
        try:
            self.fn(*self.args)
        finally:
            threading.current_thread = original

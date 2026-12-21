"""Cooking timers on the server (review UX-5, decision 0062): the end of a timer becomes an HA event."""
import threading
import time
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
    assert r.json() == {"notify": True, "instance": state.cook_timers.instance}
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


def test_outside_ha_nobody_is_notified_but_the_pages_see_the_timer(client, monkeypatch):
    """state.cook_timers without fire (conftest): the timer is kept for the other pages, no event at its end."""
    monkeypatch.setattr(timers.threading, "Timer", lambda seconds, fn, args: FakeTimer(fn, args))
    assert client.put(f"/api/timers/{KEY}", json={"seconds": 60, "label": "1 Min."}).json()["notify"] is False
    assert [t["key"] for t in client.get("/api/timers").json()["timers"]] == [KEY]
    FakeTimer.last.run()  # ends: nothing to fire, gone from the list
    assert client.get("/api/timers").json()["timers"] == []


def test_every_page_gets_the_running_timers(client, fired, monkeypatch):
    """Decision 0067: started on one device, shown on the others with the seconds left, the one ending first first."""
    now = [1000.0]
    monkeypatch.setattr(timers.time, "time", lambda: now[0])
    client.put(f"/api/timers/{KEY}", json={"seconds": 600, "label": "10 Min.", "recipe": "Linsensuppe"})
    client.put("/api/timers/other-timer", json={"seconds": 120, "label": "2 Min."})
    now[0] += 30.25
    assert client.get("/api/timers").json()["timers"] == [
        {"key": "other-timer", "label": "2 Min.", "recipe": "", "seconds": 89.8},
        {"key": KEY, "label": "10 Min.", "recipe": "Linsensuppe", "seconds": 569.8}]
    client.put(f"/api/timers/{KEY}", json={"seconds": 60, "label": "10 Min.", "recipe": "Linsensuppe"})  # shortened elsewhere
    client.delete("/api/timers/other-timer")  # stopped elsewhere
    assert client.get("/api/timers").json()["timers"] == [{"key": KEY, "label": "10 Min.", "recipe": "Linsensuppe", "seconds": 60}]


def test_without_timers_the_list_is_empty(client, monkeypatch):
    monkeypatch.setattr(state, "cook_timers", None)  # tests without the lifespan
    assert client.get("/api/timers").json() == {"instance": None, "timers": []}
    assert client.put(f"/api/timers/{KEY}", json={"seconds": 60, "label": "1 Min."}).json() == {"notify": False, "instance": None}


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


def test_every_start_of_the_add_on_is_another_instance():
    """A page that had a timer on the server sends it again after a restart (decision 0067)."""
    assert timers.CookTimers().instance != timers.CookTimers().instance


class MemoryStore:
    def __init__(self, value=None):
        self.value = value

    def load(self):
        return self.value

    def save(self, value):
        self.value = value


def test_timers_run_on_after_a_restart():
    """Decision 0075: the running timers are kept; the next start of the add-on takes them over."""
    store = MemoryStore()
    before = timers.CookTimers(store=store)
    before.start(KEY, 600, {"label": "10 Min.", "recipe": "Linsensuppe"})
    before.shutdown()  # the add-on stops: the kept timer stays
    assert list(store.value["timers"]) == [KEY]

    after = timers.CookTimers(store=store)
    after.restore()
    try:
        [t] = after.listing()
        assert (t["key"], t["label"], t["recipe"]) == (KEY, "10 Min.", "Linsensuppe") and 590 < t["seconds"] <= 600
        assert after.instance == before.instance  # the pages keep their timer as shared
        after.stop(KEY)
        assert store.value["timers"] == {}
    finally:
        after.shutdown()


def test_a_timer_that_ended_during_a_restart_is_still_reported_if_not_too_late():
    now = time.time()
    store = MemoryStore({"instance": "abc", "timers": {
        "a" * 12: {"end": now - 60, "data": {"label": "eben", "recipe": ""}},
        "b" * 12: {"end": now - timers.LATE_S - 60, "data": {"label": "lange her", "recipe": ""}}}})
    fired = Fired()
    cook_timers = timers.CookTimers(fired, store)
    cook_timers.restore(now)
    assert fired.event.wait(5)
    assert [d["label"] for d in fired.data] == ["eben"]
    assert cook_timers.listing() == [] and store.value["timers"] == {}
    assert cook_timers.instance != "abc"  # nothing taken over: a new instance


def test_the_timers_are_kept_in_the_settings(client):
    timers.SettingsStore.save({"instance": "x", "timers": {}})
    assert timers.SettingsStore.load() == {"instance": "x", "timers": {}}

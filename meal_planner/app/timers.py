"""Cooking timers on the server (review UX-5, decision 0062). The browser rings a timer only while the page
is shown; it also tells the server about each timer it starts, changes or stops, and when one ends the server
fires the HA event essensplaner_timer_finished (inside HA). The blueprint "Essensplaner: Timer abgelaufen"
turns it into a notification on a phone. Every open page takes the running timers from the server too, so
a timer started on the phone also runs on the kitchen tablet (decision 0067). The running timers are also
kept in settings: after a restart of the add-on they run on, and one that ended meanwhile still fires its
event if it ended at most LATE_S ago (decision 0075)."""
import json
import logging
import threading
import time
import uuid

import requests

from app import ha_states
from app.db import q

EVENT = "essensplaner_timer_finished"
MAX_TIMERS = 20  # at once, for the whole add-on
LATE_S = 15 * 60  # a timer that ended while the add-on was down is still reported up to this late
STORE_KEY = "cook_timers"
log = logging.getLogger("timers")


class TooMany(Exception):
    pass


class SettingsStore:
    """Where CookTimers keeps its timers across restarts: the settings table."""

    @staticmethod
    def load():
        rows = q("SELECT value FROM settings WHERE key=?", STORE_KEY)
        return json.loads(rows[0]["value"]) if rows else None

    @staticmethod
    def save(value):
        q("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", STORE_KEY, json.dumps(value, ensure_ascii=False))


class CookTimers:
    """{key: threading.Timer}; fire(data) runs in the timer's thread when one ends (None: outside HA, no event).
    shown: {key: {label, recipe, end, data}} for the other devices and the store (None: memory only)."""

    def __init__(self, fire=None, store=None):
        self.fire, self.store = fire, store
        self.timers, self.shown = {}, {}
        self.lock = threading.Lock()
        # New with every start of the add-on that had no timers to restore: a page whose timer the server
        # doesn't know sends it again instead of taking it as stopped on another device.
        self.instance = uuid.uuid4().hex[:12]

    def restore(self, now=None):
        """Take over the timers kept before a restart (and its instance, so the pages keep theirs as shared)."""
        saved = self.store.load() if self.store else None
        if not saved:
            return
        now = now or time.time()
        late = []
        for key, t in saved.get("timers", {}).items():
            if (left := t["end"] - now) > 0:
                self._run(key, left, t["data"])
            elif -left <= LATE_S:
                late.append(t["data"])
        if self.shown:
            self.instance = saved.get("instance") or self.instance
        self._save()
        for data in late:  # ended while the add-on was down
            threading.Thread(target=self._fire, args=(data, 'late'), daemon=True).start()

    def _run(self, key, seconds, data):
        timer = threading.Timer(seconds, self._ended, (key, data))
        timer.daemon = True
        with self.lock:
            if old := self.timers.pop(key, None):
                old.cancel()
            if len(self.timers) >= MAX_TIMERS:
                self.shown.pop(key, None)
                raise TooMany
            self.timers[key] = timer
            self.shown[key] = {"label": data.get("label", ""), "recipe": data.get("recipe", ""),
                               "end": time.time() + seconds, "data": data}
        timer.start()

    def _save(self):
        if self.store is None:
            return
        with self.lock:
            value = {"instance": self.instance, "timers": {k: {"end": v["end"], "data": v["data"]} for k, v in self.shown.items()}}
        try:
            self.store.save(value)
        except Exception:  # deliberately broad: keeping timers across restarts must not break one
            log.exception("could not keep the timers")

    def start(self, key, seconds, data):
        """Start the timer key, or restart it with a new duration (the browser's −1/+1/+5 Min.)."""
        try:
            self._run(key, seconds, data)
        finally:
            self._save()

    def stop(self, key):
        with self.lock:
            timer = self.timers.pop(key, None)
            self.shown.pop(key, None)
        if timer:
            timer.cancel()
        self._save()

    def stop_all(self):
        with self.lock:
            timers, self.timers, self.shown = list(self.timers.values()), {}, {}
        for timer in timers:
            timer.cancel()
        self._save()

    def shutdown(self):
        """The add-on stops: the threads end, the kept timers stay for the next start."""
        with self.lock:
            timers, self.timers = list(self.timers.values()), {}
        for timer in timers:
            timer.cancel()

    def running(self):
        with self.lock:
            return sorted(self.timers)

    def listing(self):
        """The running timers for a page: seconds left instead of the end, since the devices' clocks differ."""
        now = time.time()
        with self.lock:
            return [{"key": k, "label": v["label"], "recipe": v["recipe"], "seconds": max(0, round(v["end"] - now, 1))}
                    for k, v in sorted(self.shown.items(), key=lambda kv: kv[1]["end"])]

    def _ended(self, key, data):
        with self.lock:
            if self.timers.get(key) is not threading.current_thread():
                return  # stopped or restarted meanwhile
            del self.timers[key]
            self.shown.pop(key, None)
        self._save()
        self._fire(data, key)

    def _fire(self, data, key=''):
        if self.fire is None:
            return
        try:
            self.fire(data)
        except Exception:  # deliberately broad: a timer thread must not die with a traceback only
            log.exception("could not report the end of timer %s", key)


def ha_event(token):
    """fire(data) for CookTimers: the event through the Supervisor's proxy to HA's REST API."""
    def fire(data):
        r = requests.post(f"{ha_states.API}/events/{EVENT}", json=data,
                          headers={"Authorization": f"Bearer {token}"}, timeout=15)
        r.raise_for_status()
    return fire

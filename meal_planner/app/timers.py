"""Cooking timers on the server (review UX-5, decision 0062). The browser rings a timer only while the page
is shown; it also tells the server about each timer it starts, changes or stops, and when one ends the server
fires the HA event essensplaner_timer_finished (inside HA). The blueprint "Essensplaner: Timer abgelaufen"
turns it into a notification on a phone. Every open page takes the running timers from the server too, so
a timer started on the phone also runs on the kitchen tablet (decision 0067). Timers live in memory: an
add-on restart drops them (the pages that have them still ring)."""
import logging
import threading
import time
import uuid

import requests

from app import ha_states

EVENT = "essensplaner_timer_finished"
MAX_TIMERS = 20  # at once, for the whole add-on
log = logging.getLogger("timers")


class TooMany(Exception):
    pass


class CookTimers:
    """{key: threading.Timer}; fire(data) runs in the timer's thread when one ends (None: outside HA, no event).
    shown: {key: {label, recipe, end}} for the other devices."""

    def __init__(self, fire=None):
        self.fire = fire
        self.timers, self.shown = {}, {}
        self.lock = threading.Lock()
        # New with every start of the add-on: a page whose timer the server had before a restart sends it again
        # instead of taking it as stopped on another device.
        self.instance = uuid.uuid4().hex[:12]

    def start(self, key, seconds, data):
        """Start the timer key, or restart it with a new duration (the browser's −1/+1/+5 Min.)."""
        timer = threading.Timer(seconds, self._ended, (key, data))
        timer.daemon = True
        with self.lock:
            if old := self.timers.pop(key, None):
                old.cancel()
            if len(self.timers) >= MAX_TIMERS:
                self.shown.pop(key, None)
                raise TooMany
            self.timers[key] = timer
            self.shown[key] = {"label": data.get("label", ""), "recipe": data.get("recipe", ""), "end": time.time() + seconds}
        timer.start()

    def stop(self, key):
        with self.lock:
            timer = self.timers.pop(key, None)
            self.shown.pop(key, None)
        if timer:
            timer.cancel()

    def stop_all(self):
        with self.lock:
            timers, self.timers, self.shown = list(self.timers.values()), {}, {}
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

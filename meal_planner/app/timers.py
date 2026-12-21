"""Cooking timers on the server (review UX-5, decision 0062). The browser rings a timer only while the page
is shown; it also tells the server about each timer it starts, changes or stops, and when one ends the server
fires the HA event essensplaner_timer_finished. The blueprint "Essensplaner: Timer abgelaufen" turns it
into a notification on a phone. Timers live in memory: an add-on restart drops them (the page still rings)."""
import logging
import threading

import requests

from app import ha_states

EVENT = "essensplaner_timer_finished"
MAX_TIMERS = 20  # at once, for the whole add-on
log = logging.getLogger("timers")


class TooMany(Exception):
    pass


class CookTimers:
    """{key: threading.Timer}; fire(data) runs in the timer's thread when one ends."""

    def __init__(self, fire):
        self.fire = fire
        self.timers = {}
        self.lock = threading.Lock()

    def start(self, key, seconds, data):
        """Start the timer key, or restart it with a new duration (the browser's −1/+1/+5 Min.)."""
        timer = threading.Timer(seconds, self._ended, (key, data))
        timer.daemon = True
        with self.lock:
            if old := self.timers.pop(key, None):
                old.cancel()
            if len(self.timers) >= MAX_TIMERS:
                raise TooMany
            self.timers[key] = timer
        timer.start()

    def stop(self, key):
        with self.lock:
            timer = self.timers.pop(key, None)
        if timer:
            timer.cancel()

    def stop_all(self):
        with self.lock:
            timers, self.timers = list(self.timers.values()), {}
        for timer in timers:
            timer.cancel()

    def running(self):
        with self.lock:
            return sorted(self.timers)

    def _ended(self, key, data):
        with self.lock:
            if self.timers.get(key) is not threading.current_thread():
                return  # stopped or restarted meanwhile
            del self.timers[key]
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

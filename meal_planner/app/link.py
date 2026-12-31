"""The other add-on of this repository, found through the Supervisor (decision 0042).

Both add-ons come from the same repository, so their full slugs share a prefix (the repository's hash,
or "local_" for a local copy): "<prefix>meal_planner" and "<prefix>nutrition_tracker". With hassio_api
and the default role, an add-on may read /addons/self/info and /addons/<slug>/info of any add-on, which
give the other's state, IP address and port. Calls then go straight to that address on the internal
network, outside ingress; the callee accepts them only from the caller's IP (Partner.calls_from).

Outside HA, an environment variable gives the other's URL (local development, tests); calls are then
accepted from anywhere.

Inside HA, every other request must come through ingress, i.e. from the Supervisor (Partner.admits,
decision 0044): other containers on the internal network could otherwise send made-up user headers.
"""
import logging
import os
import threading
import time

import requests

SUPERVISOR = "http://supervisor"
FOUND_TTL = 60  # seconds an address is trusted; a failed call or an unknown caller asks again sooner
MISSING_TTL = 30
RECHECK_S = 5  # an unknown caller makes us ask the Supervisor again at most this often
INGRESS_IP = "172.30.32.2"  # the Supervisor, which forwards ingress requests
PARTNER_PATHS = ("/api/link/", "/thumbs/")  # what the other add-on calls
PICTURE_NAME = r"^[pr]?\d{1,12}\.jpg$"  # the other's thumbs/<name>: 12.jpg, p7.jpg, r3.jpg (decision 0082)
JPEG = b"\xff\xd8\xff"
HEALTH_PATH = "/api/health"  # config.yaml watchdog (decision 0046)
USER_HEADERS = ("x-remote-user-id", "x-remote-user-name", "x-remote-user-display-name")  # forwarded to the other

log = logging.getLogger("link")


class Unavailable(Exception):
    """The other add-on is not installed, not started or doesn't answer."""


class Partner:
    def __init__(self, own, other, port, env):
        self.own, self.other, self.port, self.env = own, other, port, env
        self.lock = threading.Lock()  # guards found and checked; never held during a request
        self.asking = threading.Lock()  # one question to the Supervisor at a time
        self.found = None  # {"url", "ip"} or None
        self.not_installed = False  # the last answer clearly said so (absent)
        self.checked = 0.0
        self.answered = False  # the Supervisor answered once (until then, everyone waits for it)

    def _ask_supervisor(self, token):
        """(the other's address or None, True if it clearly isn't installed). The Supervisor also answers for an
        add-on it only has in its store, with installed: false; one it doesn't know at all is a 404 (decision 0104)."""
        def info(slug):
            r = requests.get(f"{SUPERVISOR}/addons/{slug}/info", headers={"Authorization": f"Bearer {token}"}, timeout=5)
            if r.status_code == 404:
                return {"installed": False} if r.json().get("result") == "error" else None
            return r.json().get("data") if r.ok else None

        me = info("self")
        if not me or not me.get("slug", "").endswith(self.own):
            return None, False
        other = info(me["slug"].removesuffix(self.own) + self.other)
        if not other or other.get("state") != "started" or not other.get("ip_address"):
            return None, bool(other) and other.get("installed") is False
        return {"url": f"http://{other['ip_address']}:{other.get('ingress_port') or self.port}", "ip": other["ip_address"]}, False

    def address(self, fresh=False):
        """{"url", "ip"} of the other add-on, or None if it isn't there. ip None: outside HA, any caller.

        When the last answer is old, one caller asks the Supervisor again; the others meanwhile get the last
        answer instead of waiting (review MP-5). fresh: wait for an answer newer than this call."""
        if override := os.environ.get(self.env):
            return {"url": override.rstrip("/"), "ip": None}
        token = os.environ.get("SUPERVISOR_TOKEN")
        if not token:
            return None
        asked_at = time.monotonic()
        with self.lock:
            ttl = FOUND_TTL if self.found else MISSING_TTL
            if not fresh and asked_at - self.checked <= ttl:
                return self.found
            wait = fresh or not self.answered
        if not self.asking.acquire(blocking=wait):
            return self.found  # someone else is asking right now
        try:
            with self.lock:
                if self.checked > asked_at:  # answered while this call waited
                    return self.found
            try:
                found, not_installed = self._ask_supervisor(token)
            except (requests.RequestException, ValueError) as e:
                log.warning("Supervisor not reachable: %s", e)
                found, not_installed = None, False
            with self.lock:
                if bool(found) != bool(self.found):
                    log.info("%s %s", self.other, f"found at {found['url']}" if found else "not found")
                self.found, self.not_installed = found, not_installed
                self.checked, self.answered = time.monotonic(), True
                return found
        finally:
            self.asking.release()

    def available(self):
        return self.address() is not None

    def absent(self):
        """True only if the other add-on is clearly not installed (or this runs outside HA without it). Stopped, or
        no clear answer from the Supervisor: False. Asks the Supervisor each time, so not for read paths."""
        if self.address(fresh=True):
            return False
        with self.lock:
            return self.not_installed or not os.environ.get("SUPERVISOR_TOKEN")

    def calls_from(self, ip):
        """True if a request from this IP comes from the other add-on (asks again once if not: its IP
        changes when it restarts)."""
        a = self.address()
        if a and (a["ip"] is None or a["ip"] == ip):
            return True
        with self.lock:
            recent = time.monotonic() - self.checked < RECHECK_S
        if recent:  # don't let a probing caller keep the Supervisor busy
            return False
        a = self.address(fresh=True)
        return bool(a) and (a["ip"] is None or a["ip"] == ip)

    def admits(self, path, ip):
        """May a request for this path come from this IP? api/link/... only from the other add-on; inside
        HA everything else only through ingress, and pictures also from the other add-on."""
        if path.startswith("/api/link/"):
            return self.calls_from(ip)
        if path == HEALTH_PATH:  # the Supervisor's watchdog; says nothing about anyone's data
            return True
        if not os.environ.get("SUPERVISOR_TOKEN") or ip == INGRESS_IP:
            return True
        return path.startswith(PARTNER_PATHS) and self.calls_from(ip)

    def call(self, method, path, *, request=None, timeout=10, **kwargs):
        """A request to the other add-on; request: the incoming one, whose HA user is forwarded.
        Raises Unavailable if it isn't there or doesn't answer; HTTP errors are the caller's."""
        a = self.address()
        if not a:
            raise Unavailable(self.other)
        headers = {h: request.headers[h] for h in USER_HEADERS if request is not None and h in request.headers}
        try:
            return requests.request(method, a["url"] + path, headers=headers, timeout=timeout, **kwargs)
        except requests.RequestException as e:
            with self.lock:
                self.checked = 0.0  # ask the Supervisor again next time
            raise Unavailable(self.other) from e

    def picture(self, name):
        """The other add-on's picture thumbs/<name> as JPEG bytes, or None (not there, or not a JPEG).
        The callers answer image/jpeg whatever the other said: a page from it must never reach the
        browser as HTML under HA's origin."""
        try:
            r = self.call("GET", f"/thumbs/{name}")
        except Unavailable:
            return None
        return r.content if r.ok and r.content.startswith(JPEG) else None

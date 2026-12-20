"""Import recipes shared to Home Assistant from the Companion app (decision 0018).

Sharing a link to "Home Assistant" in any app's share sheet makes the Companion app fire a
`mobile_app.share` event. With `homeassistant_api: true` the add-on can reach HA's WebSocket
API through the Supervisor; this listener subscribes to that event, imports the shared link
and reports the result as a persistent notification in HA (German, it is shown to the user).
The event doesn't reliably say which phone sent it, so there is no push to the phone.
"""
import asyncio
import itertools
import json
import logging
import re

SUPERVISOR_WS = "ws://supervisor/core/websocket"
EVENT = "mobile_app.share"
URL_RE = re.compile(r"https?://[^\s<>\"]+")
# Android sends url/text/subject, iOS url/text/entered; a URL may sit inside the text.
FIELDS = ("url", "text", "subject", "entered")

log = logging.getLogger("meal_planner.share")


def shared_url(data):
    """First http(s) link in the event data, or None (other shares are none of our business)."""
    for field in FIELDS:
        m = URL_RE.search(str(data.get(field) or ""))
        if m:
            return m.group(0).rstrip(".,;:!?)]")
    return None


def result_message(url, title=None, error=None, duplicate=False):
    if duplicate:
        return f"Rezept „{title}“ ist schon gespeichert."
    if error is None:
        return f"Rezept „{title}“ importiert."
    return (f"Import fehlgeschlagen: {error}\n\n{url}\n\n"
            "Im Essensplaner kannst du stattdessen den Beschreibungstext einfügen.")


class ShareListener:
    """import_fn(url) -> {"id", "title"} (blocking, raises with a German message on failure).
    connect(url) -> async context manager yielding a websocket with send/recv/async iteration."""

    def __init__(self, token, import_fn, connect, url=SUPERVISOR_WS, retry_s=30):
        self.token, self.import_fn, self.connect, self.url, self.retry_s = token, import_fn, connect, url, retry_s
        self.ids = itertools.count(1)
        self.tasks = set()
        self.ws = None  # the current connection; an import can outlast the one it came on (review MP-9)
        self.pending = []  # notifications that found no connection, sent after the next login

    async def run(self):
        """Stay subscribed for the add-on's lifetime; reconnect after errors (HA restarts etc.)."""
        while True:
            try:
                async with self.connect(self.url) as ws:
                    await self.session(ws)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # connection lost, auth failed, HA restarting
                log.warning("share listener: %s; retrying in %s s", e, self.retry_s)
            await asyncio.sleep(self.retry_s)

    async def session(self, ws):
        await ws.recv()  # auth_required
        await ws.send(json.dumps({"type": "auth", "access_token": self.token}))
        reply = json.loads(await ws.recv())
        if reply.get("type") != "auth_ok":
            raise RuntimeError(f"auth failed: {reply.get('message') or reply.get('type')}")
        await ws.send(json.dumps({"id": next(self.ids), "type": "subscribe_events", "event_type": EVENT}))
        log.info("share listener: subscribed to %s", EVENT)
        self.ws = ws
        try:
            pending, self.pending = self.pending, []
            for message in pending:
                await self.notify(ws, message)
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "event" and msg.get("event", {}).get("event_type") == EVENT:
                    task = asyncio.create_task(self.handle(ws, msg["event"].get("data") or {}))
                    self.tasks.add(task)  # keep a reference until done
                    task.add_done_callback(self.tasks.discard)
        finally:
            if self.ws is ws:
                self.ws = None

    async def handle(self, ws, data):
        url = shared_url(data)
        if not url:
            return
        log.info("share listener: importing %s", url)
        try:
            recipe = await asyncio.to_thread(self.import_fn, url)
            message = result_message(url, title=recipe["title"], duplicate=recipe.get("duplicate", False))
        except Exception as e:  # shown to the user, like the import dialog's errors
            message = result_message(url, error=e)
        await self.notify(ws, message)

    async def notify(self, ws, message):
        """Sends on the current connection (ws: the one the share came on, if none is open now); without
        one, the message waits for the next login."""
        try:
            await self.send_notification(self.ws or ws, message)
        except Exception as e:  # connection closed while importing
            log.warning("share listener: notification kept for the next connection: %s", e)
            self.pending.append(message)

    async def send_notification(self, ws, message):
        msg_id = next(self.ids)
        await ws.send(json.dumps({
            "id": msg_id, "type": "call_service", "domain": "persistent_notification", "service": "create",
            "service_data": {"title": "Essensplaner", "message": message, "notification_id": f"meal_planner_share_{msg_id}"},
        }))

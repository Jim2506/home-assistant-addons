"""Sensor states in Home Assistant (decision 0055): MQTT entities when the Mosquitto add-on is there,
else plain states through HA's REST API, as before.

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).

States(token, node) picks the way and asks the Supervisor again every BROKER_TTL seconds. All ways have
post(entity_id, body), delete(entity_id), exists(entity_id) and batch() (one connection for many posts).
body: {"state", "attributes"} as for the REST API, plus for MQTT "name" (the entity's name on its device)
and "device" ({"identifiers", "name"}).

Through MQTT discovery the sensors get a unique ID (HA can rename them, put them in an area, hide them),
a device, and stay across HA's restarts: config, state and attributes are retained on the broker. The
entity id stays the one the REST API used (default_entity_id), so automations and blueprints keep working.

Publisher is the loop both add-ons' sensors run in (decision 0084).
"""
import asyncio
import contextlib
import json
import logging
import time
from datetime import date

import requests

SUPERVISOR = "http://supervisor"
API = f"{SUPERVISOR}/core/api"
DISCOVERY = "homeassistant"  # HA's discovery prefix
BROKER_TTL = 300  # seconds before the Supervisor is asked again whether there is a broker
CONFIG_KEYS = ("unit_of_measurement", "icon", "state_class", "device_class")  # attributes that are entity config
log = logging.getLogger("ha_states")


def _not_after_disconnect(record):
    """paho's publish.multiple ends its loop with an error line after its own clean disconnect; failures
    to connect or publish still raise (they are logged by the sensor loops)."""
    return not record.getMessage().startswith("Client is not connected")


logging.getLogger("paho.mqtt.client").addFilter(_not_after_disconnect)


class RestStates:
    """Plain states (POST /api/states): no unique ID, gone after HA's restart until posted again."""

    def __init__(self, token):
        self.headers = {"Authorization": f"Bearer {token}"}

    def post(self, entity_id, body):
        r = requests.post(f"{API}/states/{entity_id}", json={"state": body["state"], "attributes": body["attributes"]},
                          headers=self.headers, timeout=15)
        if r.status_code >= 400:
            raise RuntimeError(f"{entity_id}: HTTP {r.status_code} {r.text[:200]}")

    def delete(self, entity_id):
        r = requests.delete(f"{API}/states/{entity_id}", headers=self.headers, timeout=15)
        if r.status_code >= 400 and r.status_code != 404:
            raise RuntimeError(f"{entity_id}: HTTP {r.status_code}")

    def exists(self, entity_id):
        r = requests.get(f"{API}/states/{entity_id}", headers=self.headers, timeout=15)
        if r.status_code == 404:
            return False
        r.raise_for_status()
        return True

    def batch(self):
        return contextlib.nullcontext()


def broker(token):
    """The Mosquitto add-on's connection ({host, port, username, password, ssl}), or None without one
    (config.yaml: services: mqtt:want; the Supervisor answers 400). Any other error answer (e.g. 503 while
    it starts) raises requests.HTTPError: it says nothing about a broker (BUG-050)."""
    r = requests.get(f"{SUPERVISOR}/services/mqtt", headers={"Authorization": f"Bearer {token}"}, timeout=10)
    if r.status_code == 400:
        return None
    if r.status_code >= 400:
        raise requests.HTTPError(f"services/mqtt: HTTP {r.status_code}")
    data = r.json().get("data") or {}
    return data if data.get("host") else None


def send_messages(messages, info):
    """messages: [(topic, payload, retain)]; one connection, QoS 1 (each acknowledged before it ends)."""
    import paho.mqtt.publish as publish
    auth = {"username": info["username"], "password": info.get("password")} if info.get("username") else None
    publish.multiple([{"topic": t, "payload": p, "retain": r, "qos": 1} for t, p, r in messages],
                     hostname=info["host"], port=int(info.get("port") or 1883), auth=auth,
                     tls={} if info.get("ssl") else None)


class MqttStates:
    """Entities through MQTT discovery. node: the add-on's part of the topics. rest: the REST states, whose
    old state of an entity is deleted first, so HA gives the MQTT entity the same id. send(messages, info)
    publishes (tests replace it)."""

    def __init__(self, info, node, rest, send=None):
        self.info, self.node, self.rest = info, node, rest
        self.send = send or send_messages
        self.configs = {}  # entity id -> the config last sent
        self.pending = None  # messages collected in batch()

    def topics(self, entity_id):
        obj = entity_id.split(".", 1)[1]
        return f"{DISCOVERY}/sensor/{self.node}/{obj}/config", f"{self.node}/{obj}/state", f"{self.node}/{obj}/attributes"

    def config(self, entity_id, body):
        _, state_topic, attributes_topic = self.topics(entity_id)
        a = body["attributes"]
        c = {"name": body.get("name") or a.get("friendly_name"), "unique_id": entity_id.split(".", 1)[1],
             "default_entity_id": entity_id, "state_topic": state_topic, "value_template": "{{ value_json.state }}",
             "json_attributes_topic": attributes_topic, **{k: a[k] for k in CONFIG_KEYS if a.get(k) is not None}}
        if body.get("device"):
            c["device"] = body["device"]
        if a.get("last_reset"):
            c["last_reset_value_template"] = "{{ value_json.last_reset }}"
        return c

    def post(self, entity_id, body):
        config_topic, state_topic, attributes_topic = self.topics(entity_id)
        config, messages = self.config(entity_id, body), []
        if self.configs.get(entity_id) != config:
            if entity_id not in self.configs:
                self.rest.delete(entity_id)  # a plain state of before would make HA pick another id
            messages.append((config_topic, json.dumps(config, ensure_ascii=False), True))
        a = body["attributes"]
        state = None if body["state"] in (None, "unknown") else body["state"]  # None: HA shows unknown
        messages.append((state_topic, json.dumps({"state": state, "last_reset": a.get("last_reset")}), True))
        extra = {k: v for k, v in a.items() if k not in CONFIG_KEYS and k not in ("friendly_name", "last_reset")}
        messages.append((attributes_topic, json.dumps(extra, ensure_ascii=False), True))
        self.out(messages)
        self.configs[entity_id] = config

    def delete(self, entity_id):
        """An empty retained config removes the entity from HA; the empty state and attributes clear the broker."""
        self.out([(topic, "", True) for topic in self.topics(entity_id)])
        self.configs.pop(entity_id, None)

    def exists(self, entity_id):
        return True  # retained on the broker: HA has them again right after its restart

    def out(self, messages):
        if self.pending is not None:
            self.pending += messages
        else:
            self.send(messages, self.info)

    @contextlib.contextmanager
    def batch(self):
        self.pending = []
        try:
            yield
            if self.pending:
                self.send(self.pending, self.info)
        except Exception:
            self.configs.clear()  # not sent: send the configs again next time
            raise
        finally:
            self.pending = None


class States:
    """MQTT when the Supervisor names a broker, else REST. find_broker(token) and send: tests replace them.
    answered: whether the Supervisor answered the last ask (else the way of before is kept, which may be wrong)."""

    def __init__(self, token, node, find_broker=None, send=None, rest=None):
        self.token, self.node, self.send = token, node, send
        self.find_broker = find_broker or broker
        self.rest = rest or RestStates(token)
        self.mqtt, self.checked, self.answered = None, None, False

    def current(self):
        if self.checked is None or time.monotonic() - self.checked > BROKER_TTL:
            try:
                info, self.answered = self.find_broker(self.token), True
            except (requests.RequestException, ValueError) as e:
                log.warning("Supervisor not reachable for the MQTT broker: %s", e)
                info, self.answered = self.mqtt and self.mqtt.info, False  # keep the way of before
            self.checked = time.monotonic()
            if info and (self.mqtt is None or self.mqtt.info != info):
                self.mqtt = MqttStates(info, self.node, self.rest, self.send)
                log.info("sensors as MQTT entities (broker %s:%s)", info["host"], info.get("port"))
            elif not info and self.mqtt is not None:
                self.mqtt = None
                log.info("sensors through the REST API (no MQTT broker)")
        return self.mqtt or self.rest

    def post(self, entity_id, body):
        self.current().post(entity_id, body)

    def delete(self, entity_id):
        self.current().delete(entity_id)

    def exists(self, entity_id):
        return self.current().exists(entity_id)

    def batch(self):
        return self.current().batch()


PUBLISH_S = 600  # sensors are published again at least this often
CHECK_S = 60  # how often HA is asked whether the sensors are still there (gone after its restart)
SETTLE_S = 2  # at least this long between two publishes after changes: a burst of changes becomes one more publish


class Publisher:
    """Publishes sensors while the add-on runs (decisions 0031, 0043, 0046): after a change (changed(); at most
    once per settle_s, so a burst of changes becomes one more publish),
    when the day changes, every interval_s, and when HA lost the states (REST states are gone after HA's
    restart; due() asks every check_s). A failed publish is tried again at the next check.

    Subclasses implement publish() and extend due(published) with their own reasons."""

    what = "sensors"  # for the log
    settle_s = SETTLE_S

    def __init__(self, interval_s=PUBLISH_S, check_s=CHECK_S, today=date.today, logger=log):
        self.interval_s, self.check_s, self.today, self.log = interval_s, check_s, today, logger
        self.wake = asyncio.Event()
        self.loop = None

    def changed(self):
        """Called after a change in the app (also from worker threads): publish soon."""
        if self.loop:
            self.loop.call_soon_threadsafe(self.wake.set)  # asyncio.Event isn't thread-safe
        else:
            self.wake.set()

    def due(self, published):
        """published: (monotonic time, day) of the last publish, or None. True if there was none, the day
        changed or the last one is interval_s ago."""
        return published is None or time.monotonic() - published[0] >= self.interval_s or published[1] != self.today()

    def publish(self):
        raise NotImplementedError

    async def run(self):
        self.loop = asyncio.get_running_loop()
        published, woken, last = None, False, None
        while True:
            if woken and last is not None and (rest := self.settle_s - (time.monotonic() - last)) > 0:
                await asyncio.sleep(rest)  # changes meanwhile are published together after it
            self.wake.clear()  # before publishing: a change meanwhile wakes the next round
            try:
                if woken or await asyncio.to_thread(self.due, published):
                    last = time.monotonic()
                    await asyncio.to_thread(self.publish)
                    published = (time.monotonic(), self.today())
            except Exception as e:  # HA restarting: try again at the next check
                self.log.warning("publishing %s failed: %s", self.what, e)
                published = None
            try:
                await asyncio.wait_for(self.wake.wait(), self.check_s)
                woken = True
            except TimeoutError:
                woken = self.wake.is_set()  # a change that came as the check ran out (BUG-215)

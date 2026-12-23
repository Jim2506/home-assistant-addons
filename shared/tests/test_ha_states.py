"""Sensors as MQTT entities or plain states (app/ha_states.py, decision 0055). The same file in both
add-ons (tests/test_shared.py)."""
import asyncio
import json
import threading
import time
from datetime import date, timedelta

import pytest

from app import ha_states

BROKER = {"host": "core-mosquitto", "port": 1883, "ssl": False, "username": "addons", "password": "geheim"}
DEVICE = {"identifiers": ["test_jona"], "name": "Test Jona"}
KCAL = {"state": 1234, "name": "kcal heute", "device": DEVICE, "attributes": {
    "friendly_name": "Test Jona kcal heute", "unit_of_measurement": "kcal", "icon": "mdi:fire", "state_class": "total",
    "last_reset": "2026-12-21T00:00:00+01:00", "goal": 2000, "date": "2026-12-21"}}


class Rest:
    def __init__(self):
        self.posted, self.deleted = {}, []

    def post(self, entity_id, body):
        self.posted[entity_id] = body

    def delete(self, entity_id):
        self.deleted.append(entity_id)

    def exists(self, entity_id):
        return entity_id in self.posted

    def batch(self):
        return ha_states.RestStates.batch(self)


def mqtt(sent, rest=None):
    return ha_states.MqttStates(BROKER, "test", rest or Rest(), send=lambda messages, info: sent.append(messages))


def by_topic(messages):
    return {t: (json.loads(p) if p else p, retain) for t, p, retain in messages}


def test_an_entity_with_unique_id_device_and_its_old_entity_id():
    sent, rest = [], Rest()
    states = mqtt(sent, rest)
    states.post("sensor.test_jona_kcal_heute", KCAL)
    assert rest.deleted == ["sensor.test_jona_kcal_heute"]  # the plain state of before frees the entity id
    m = by_topic(sent[0])
    config, retain = m["homeassistant/sensor/test/test_jona_kcal_heute/config"]
    assert retain and config == {
        "name": "kcal heute", "unique_id": "test_jona_kcal_heute", "default_entity_id": "sensor.test_jona_kcal_heute",
        "state_topic": "test/test_jona_kcal_heute/state", "value_template": "{{ value_json.state }}",
        "json_attributes_topic": "test/test_jona_kcal_heute/attributes", "unit_of_measurement": "kcal", "icon": "mdi:fire",
        "state_class": "total", "device": DEVICE, "last_reset_value_template": "{{ value_json.last_reset }}"}
    assert m["test/test_jona_kcal_heute/state"] == ({"state": 1234, "last_reset": "2026-12-21T00:00:00+01:00"}, True)
    assert m["test/test_jona_kcal_heute/attributes"] == ({"goal": 2000, "date": "2026-12-21"}, True)
    assert states.exists("sensor.test_jona_kcal_heute")  # retained: HA has it again after its restart


def test_the_config_is_sent_again_only_when_it_changes():
    sent, rest = [], Rest()
    states = mqtt(sent, rest)
    states.post("sensor.test_jona_kcal_heute", KCAL)
    states.post("sensor.test_jona_kcal_heute", {**KCAL, "state": "unknown"})
    second = by_topic(sent[1])
    assert "homeassistant/sensor/test/test_jona_kcal_heute/config" not in second
    assert second["test/test_jona_kcal_heute/state"][0]["state"] is None  # HA shows unknown
    states.post("sensor.test_jona_kcal_heute", {**KCAL, "name": "Kalorien heute"})
    assert "homeassistant/sensor/test/test_jona_kcal_heute/config" in by_topic(sent[2])
    assert rest.deleted == ["sensor.test_jona_kcal_heute"]  # only before the first config


def test_a_batch_is_one_connection_and_is_sent_whole_again_after_a_failure():
    sent = []
    states = mqtt(sent)
    with states.batch():
        states.post("sensor.test_a", KCAL)
        states.post("sensor.test_b", KCAL)
    assert len(sent) == 1 and len(sent[0]) == 6

    def fail(messages, info):
        raise OSError("broker down")
    states.send = fail
    with pytest.raises(OSError), states.batch():
        states.post("sensor.test_a", KCAL)
    states.send = lambda messages, info: sent.append(messages)
    states.post("sensor.test_a", KCAL)
    assert "homeassistant/sensor/test/test_a/config" in by_topic(sent[-1])  # the config again, to be sure


def test_deleting_removes_the_entity_and_clears_the_broker():
    sent = []
    states = mqtt(sent)
    states.post("sensor.test_a", KCAL)
    states.delete("sensor.test_a")
    assert sent[-1] == [("homeassistant/sensor/test/test_a/config", "", True), ("test/test_a/state", "", True),
                        ("test/test_a/attributes", "", True)]


def test_mqtt_when_the_supervisor_names_a_broker_else_rest(monkeypatch):
    answers, sent, rest = [None], [], Rest()
    states = ha_states.States("tok", "test", find_broker=lambda token: answers[-1], rest=rest,
                              send=lambda messages, info: sent.append(messages))
    states.post("sensor.test_a", KCAL)
    assert "sensor.test_a" in rest.posted and sent == []  # no Mosquitto: plain states as before
    answers.append(BROKER)
    states.post("sensor.test_a", KCAL)
    assert sent == []  # asked again only after BROKER_TTL
    states.checked -= ha_states.BROKER_TTL + 1
    states.post("sensor.test_a", KCAL)
    assert len(sent) == 1 and rest.deleted == ["sensor.test_a"]

    def unreachable(token):
        raise ha_states.requests.ConnectionError("supervisor")
    states.find_broker = unreachable
    states.checked -= ha_states.BROKER_TTL + 1
    states.post("sensor.test_a", KCAL)
    assert len(sent) == 2  # the Supervisor not answering keeps MQTT


def test_the_broker_comes_from_the_supervisor(monkeypatch):
    class Reply:
        def __init__(self, status, data=None):
            self.status_code, self._data = status, data

        def json(self):
            return {"result": "ok", "data": self._data}
    asked = []
    monkeypatch.setattr(ha_states.requests, "get", lambda url, headers=None, timeout=None: asked.append((url, headers)) or Reply(200, BROKER))
    assert ha_states.broker("tok") == BROKER
    assert asked == [("http://supervisor/services/mqtt", {"Authorization": "Bearer tok"})]
    monkeypatch.setattr(ha_states.requests, "get", lambda *a, **k: Reply(400))  # no Mosquitto add-on
    assert ha_states.broker("tok") is None
    monkeypatch.setattr(ha_states.requests, "get", lambda *a, **k: Reply(503))  # BUG-050: not "no broker"
    with pytest.raises(ha_states.requests.HTTPError):
        ha_states.broker("tok")


def test_messages_go_out_with_qos_1_and_the_brokers_login(monkeypatch):
    import paho.mqtt.publish as publish
    calls = []
    monkeypatch.setattr(publish, "multiple", lambda msgs, **kw: calls.append((msgs, kw)))
    ha_states.send_messages([("a/b", "x", True)], BROKER)
    [(msgs, kw)] = calls
    assert msgs == [{"topic": "a/b", "payload": "x", "retain": True, "qos": 1}]
    assert kw == {"hostname": "core-mosquitto", "port": 1883, "auth": {"username": "addons", "password": "geheim"}, "tls": None}


def test_plain_states_send_only_state_and_attributes(monkeypatch):
    posted = []

    class Reply:
        status_code, text = 200, ""
    monkeypatch.setattr(ha_states.requests, "post", lambda url, json=None, headers=None, timeout=None: posted.append((url, json)) or Reply())
    ha_states.RestStates("tok").post("sensor.test_a", KCAL)
    assert posted == [("http://supervisor/core/api/states/sensor.test_a", {"state": 1234, "attributes": KCAL["attributes"]})]


# --- Publisher: the sensor loop of both add-ons (decision 0084) -----------------------------------

class Counting(ha_states.Publisher):
    def __init__(self, fail=0, **kw):
        super().__init__(**kw)
        self.rounds, self.fail = 0, fail

    def publish(self):
        self.rounds += 1
        if self.rounds <= self.fail:
            raise RuntimeError("HA down")


def test_publisher_is_due_first_after_the_interval_and_on_a_new_day():
    days = [date(2026, 12, 22)]
    p = Counting(interval_s=600, today=lambda: days[0])
    assert p.due(None)
    assert not p.due((time.monotonic(), days[0]))
    assert p.due((time.monotonic() - 600, days[0]))
    days[0] += timedelta(days=1)
    assert p.due((time.monotonic(), days[0] - timedelta(days=1)))


def test_publisher_wakes_on_a_change_from_any_thread_and_retries_failures(caplog):
    async def scenario():
        p = Counting(fail=1, interval_s=3600, check_s=0.1)
        p.settle_s = 0  # changes right after a publish: no settle time here
        task = asyncio.create_task(p.run())
        await asyncio.sleep(0.05)
        assert p.rounds == 1  # failed: tried again at the next check, not after the interval
        await asyncio.sleep(0.1)
        assert p.rounds == 2
        await asyncio.sleep(0.12)
        assert p.rounds == 2  # published: nothing due until a change
        thread = threading.Thread(target=p.changed)
        thread.start()
        thread.join()
        await asyncio.sleep(0.05)
        task.cancel()
        return p.rounds
    assert asyncio.run(scenario()) == 3
    assert "publishing sensors failed: HA down" in caplog.text


def test_publisher_turns_a_burst_of_changes_into_one_more_publish():
    async def scenario():
        p = Counting(interval_s=3600, check_s=10)
        p.settle_s = 0.2
        task = asyncio.create_task(p.run())
        await asyncio.sleep(0.3)
        assert p.rounds == 1  # at the start
        for _ in range(10):  # ten taps in quick succession
            p.changed()
            await asyncio.sleep(0.01)
        assert p.rounds == 2  # the first change after a quiet time publishes at once
        await asyncio.sleep(0.25)
        assert p.rounds == 3  # the other nine together, settle_s after the last publish
        await asyncio.sleep(0.3)
        task.cancel()
        return p.rounds
    assert asyncio.run(scenario()) == 3

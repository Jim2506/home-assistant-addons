"""The automation blueprints in blueprints/ (decision 0032): valid YAML, inputs defined, sensors that exist."""
import re
from pathlib import Path

import pytest
import yaml

from app import ha_sensors, timers

BLUEPRINTS = sorted((Path(__file__).parents[2] / "blueprints" / "automation" / "essensplaner").glob("*.yaml"))  # the tracker tests its own
REPO = "https://github.com/Jim2506/home-assistant-addons/blob/main/"


class Input(str):
    """!input name"""


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor("!input", lambda loader, node: Input(loader.construct_scalar(node)))


def inputs_used(node):
    if isinstance(node, Input):
        yield str(node)
    elif isinstance(node, dict):
        for v in node.values():
            yield from inputs_used(v)
    elif isinstance(node, list):
        for v in node:
            yield from inputs_used(v)


def test_there_are_blueprints():
    assert {p.name for p in BLUEPRINTS} == {"heute.yaml", "auftauen.yaml", "timer.yaml"}


@pytest.mark.parametrize("path", BLUEPRINTS, ids=lambda p: p.name)
def test_blueprint_is_complete(path):
    doc = yaml.load(path.read_text(encoding="utf-8"), Loader=Loader)
    meta = doc["blueprint"]
    assert meta["domain"] == "automation"
    assert meta["name"].startswith("Essensplaner: ")
    assert meta["source_url"] == REPO + path.relative_to(path.parents[3]).as_posix()  # where HA imports it from
    assert set(inputs_used({k: v for k, v in doc.items() if k != "blueprint"})) == set(meta["input"])
    assert doc["triggers"] and doc["actions"]
    for selector in (i["selector"] for i in meta["input"].values()):
        if "device" in selector:
            assert selector["device"]["filter"] == [{"integration": "mobile_app"}]


@pytest.mark.parametrize("path", [p for p in BLUEPRINTS if p.name != "timer.yaml"], ids=lambda p: p.name)
def test_blueprint_uses_the_add_ons_sensors(path):
    text = path.read_text(encoding="utf-8")
    sensors = {f"sensor.essensplaner_{key}" for key, _ in ha_sensors.DAYS}
    used = set(re.findall(r"sensor\.essensplaner_\w+", text))
    assert used and used <= sensors
    attributes = set(re.findall(r"state_attr\('sensor\.essensplaner_\w+', '(\w+)'\)", text))
    assert attributes <= {"meals", "count", "frozen", "meat_fish", "thaw", "date"}


def test_the_timer_blueprint_listens_to_the_add_ons_event():
    doc = yaml.load((BLUEPRINTS[0].parent / "timer.yaml").read_text(encoding="utf-8"), Loader=Loader)
    assert doc["triggers"] == [{"trigger": "event", "event_type": timers.EVENT}]
    message = doc["actions"][0]["message"]
    assert set(re.findall(r"trigger\.event\.data\.(\w+)", message)) <= {"label", "recipe", "user_id", "user_name"}

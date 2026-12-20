"""The tracker's automation blueprint in blueprints/automation/ernaehrungstagebuch/ (decision 0043): valid
YAML, inputs defined, the sensor of ha_sensors. The Essensplaner tests its own blueprints."""
from pathlib import Path

import yaml

from app import ha_sensors

PATH = Path(__file__).parents[2] / "blueprints" / "automation" / "ernaehrungstagebuch" / "eintragen.yaml"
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


def test_there_is_only_this_blueprint():
    assert [p.name for p in PATH.parent.glob("*.yaml")] == ["eintragen.yaml"]


def test_blueprint_is_complete():
    doc = yaml.load(PATH.read_text(encoding="utf-8"), Loader=Loader)
    meta = doc["blueprint"]
    assert meta["domain"] == "automation" and meta["name"].startswith("Ernährungstagebuch: ")
    assert meta["source_url"] == REPO + PATH.relative_to(PATH.parents[3]).as_posix()  # where HA imports it from
    assert set(inputs_used({k: v for k, v in doc.items() if k != "blueprint"})) == set(meta["input"])
    assert meta["input"]["notify_device"]["selector"]["device"]["filter"] == [{"integration": "mobile_app"}]
    assert doc["conditions"][0] == {"condition": "numeric_state", "entity_id": "kcal_sensor", "below": "below"}


def test_blueprint_names_the_sensor_the_add_on_makes():
    doc = yaml.load(PATH.read_text(encoding="utf-8"), Loader=Loader)
    example = doc["blueprint"]["input"]["kcal_sensor"]["description"]
    assert ha_sensors.entity_ids("jona")[0] in example
    assert ha_sensors.entity_ids("jona")[0].endswith("_kcal_heute")

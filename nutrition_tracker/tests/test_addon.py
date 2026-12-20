"""Checks of the add-on packaging (no app code)."""
import re
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]


def test_changelog_has_entry_for_current_version():
    version = re.search(r'^version: "([^"]+)"', (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)[1]
    headings = re.findall(r"^## (\S+)", (ADDON / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert headings and headings[0] == version, f"CHANGELOG.md must start with ## {version}"
    assert len(headings) == len(set(headings)), "duplicate version in CHANGELOG.md"


def test_slug_and_port_differ_from_the_essensplaner():
    """Both add-ons live in one repository; HA ties the data folder to the slug."""
    ours = (ADDON / "config.yaml").read_text(encoding="utf-8")
    theirs = (ADDON.parent / "meal_planner" / "config.yaml").read_text(encoding="utf-8")
    assert re.search(r"^slug: nutrition_tracker$", ours, re.M)
    port = re.compile(r"^ingress_port: (\d+)$", re.M)
    assert port.search(ours)[1] != port.search(theirs)[1]
    assert port.search(ours)[1] in (ADDON / "Dockerfile").read_text(encoding="utf-8")

def test_panel_is_visible_to_every_user():
    """HA shows add-on panels to administrators only unless panel_admin is false."""
    assert re.search(r"^panel_admin: false\b", (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)


def test_supervisor_api_to_find_the_other_add_on():
    """hassio_api (default role) lets the add-on read /addons/<slug>/info of the other add-on (decision 0042)."""
    config = (ADDON / "config.yaml").read_text(encoding="utf-8")
    assert re.search(r"^hassio_api: true\b", config, re.M)
    assert not re.search(r"^hassio_role:", config, re.M)  # the default role is enough

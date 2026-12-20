"""Checks of the add-on packaging (no app code)."""
import re
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]


def test_changelog_has_entry_for_current_version():
    version = re.search(r'^version: "([^"]+)"', (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)[1]
    headings = re.findall(r"^## (\S+)", (ADDON / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert headings and headings[0] == version, f"CHANGELOG.md must start with ## {version}"
    assert len(headings) == len(set(headings)), "duplicate version in CHANGELOG.md"

def test_panel_is_visible_to_every_user():
    """HA shows add-on panels to administrators only unless panel_admin is false."""
    assert re.search(r"^panel_admin: false\b", (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)


def test_supervisor_api_to_find_the_other_add_on():
    """hassio_api (default role) lets the add-on read /addons/<slug>/info of the other add-on (decision 0042)."""
    config = (ADDON / "config.yaml").read_text(encoding="utf-8")
    assert re.search(r"^hassio_api: true\b", config, re.M)
    assert not re.search(r"^hassio_role:", config, re.M)  # the default role is enough


def test_fits_home_assistant():
    """Watchdog on the health check, cold backup of the SQLite file, the image's own init, English option
    labels and icons (decision 0046)."""
    config = (ADDON / "config.yaml").read_text(encoding="utf-8")
    port = re.search(r"^ingress_port: (\d+)$", config, re.M)[1]
    assert re.search(rf'^watchdog: "http://\[HOST\]:\[PORT:{port}\]/api/health"( +#.*)?$', config, re.M)
    assert re.search(r"^backup: cold\b", config, re.M)
    assert not re.search(r"^init:", config, re.M)  # default true: the Supervisor's tini reaps and forwards signals
    assert re.search(r"^url: https://github\.com/", config, re.M)
    de = (ADDON / "translations" / "de.yaml").read_text(encoding="utf-8")
    en = (ADDON / "translations" / "en.yaml").read_text(encoding="utf-8")
    option = re.compile(r"^  (\w+):$", re.M)
    assert option.findall(en) == option.findall(de)
    for name in ("icon.png", "logo.png"):
        assert (ADDON / name).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_slug_never_changes():
    """HA ties /data (the database) to the slug: a new slug loses everything."""
    assert re.search(r"^slug: meal_planner$", (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)

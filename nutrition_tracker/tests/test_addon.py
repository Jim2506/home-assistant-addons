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


def pins(name):
    """{package: version} of the `package==version` lines of a requirements file (hashes, comments skipped)."""
    found = {}
    for line in (ADDON / name).read_text(encoding="utf-8").splitlines():
        if m := re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", line):
            found[re.sub(r"[-_.]+", "-", m[1]).lower()] = m[2]
    return found


def test_lock_files_match_their_inputs():
    """requirements.txt and requirements-dev.txt are generated from the *.in files (decision 0047);
    after changing a pin there, run tools/lock-requirements.sh."""
    image, dev = pins("requirements.txt"), pins("requirements-dev.txt")
    for source, locked, target in (("requirements.in", image, "requirements.txt"),
                                   ("requirements-dev.in", dev, "requirements-dev.txt")):
        stale = {p: v for p, v in pins(source).items() if locked.get(p) != v}
        assert not stale, f"{target} doesn't match {source} for {stale}: run tools/lock-requirements.sh"
    differ = {p: (v, dev.get(p)) for p, v in image.items() if dev.get(p) != v}
    assert not differ, f"tests would run other versions than the image: {differ}"


def test_image_installs_only_hashed_packages():
    text = (ADDON / "requirements.txt").read_text(encoding="utf-8")
    entries = re.findall(r"^([A-Za-z0-9][^\n]*==[^\n]*)\n((?:    [^\n]*\n)*)", text, re.M)
    assert entries and all("--hash=sha256:" in hashes for _, hashes in entries)
    assert "--require-hashes -r requirements.txt" in (ADDON / "Dockerfile").read_text(encoding="utf-8")

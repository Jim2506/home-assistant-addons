"""Checks of the add-on packaging (no app code)."""
import re
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]


def test_changelog_has_entry_for_current_version():
    version = re.search(r'^version: "([^"]+)"', (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)[1]
    headings = re.findall(r"^## (\S+)", (ADDON / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert headings and headings[0] == version, f"CHANGELOG.md must start with ## {version}"
    assert len(headings) == len(set(headings)), "duplicate version in CHANGELOG.md"


PORT = 8100


def test_one_repository_address_everywhere():
    """repository.yaml, config.yaml, the README's "add repository" button and the blueprints' source_url
    name the same GitHub repository; rename the remote and all of them must follow (review REPO-7)."""
    from urllib.parse import quote
    repo = re.search(r"^url: (\S+)$", (ADDON.parent / "repository.yaml").read_text(encoding="utf-8"), re.M)[1]
    assert re.search(r"^url: (\S+)$", (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)[1] == repo
    assert f"repository_url={quote(repo, safe='')}" in (ADDON.parent / "README.md").read_text(encoding="utf-8")
    for blueprint in (ADDON.parent / "blueprints").rglob("*.yaml"):
        assert f"source_url: {repo}/blob/main/" in blueprint.read_text(encoding="utf-8"), blueprint


def test_slug_and_port_differ_from_the_essensplaner():
    """Both add-ons live in one repository; HA ties the data folder to the slug."""
    ours = (ADDON / "config.yaml").read_text(encoding="utf-8")
    theirs = (ADDON.parent / "meal_planner" / "config.yaml").read_text(encoding="utf-8")
    assert re.search(r"^slug: nutrition_tracker$", ours, re.M)
    port = re.compile(r"^ingress_port: (\d+)$", re.M)
    assert not port.search(theirs)  # the Essensplaner uses HA's default, 8099 (decision 0059)
    assert port.search(ours)[1] == str(PORT) != "8099"
    assert f'"--port", "{PORT}"' in (ADDON / "Dockerfile").read_text(encoding="utf-8")

def test_panel_is_visible_to_every_user():
    """HA shows add-on panels to administrators only unless panel_admin is false."""
    assert re.search(r"^panel_admin: false\b", (ADDON / "config.yaml").read_text(encoding="utf-8"), re.M)


def test_supervisor_api_to_find_the_other_add_on():
    """hassio_api (default role) lets the add-on read /addons/<slug>/info of the other add-on (decision 0042)."""
    config = (ADDON / "config.yaml").read_text(encoding="utf-8")
    assert re.search(r"^hassio_api: true\b", config, re.M)
    assert not re.search(r"^hassio_role:", config, re.M)  # the default role is enough


def test_fits_home_assistant():
    """A Docker health check on api/health (the store's linter refuses config.yaml's watchdog), cold backup
    of the SQLite file, s6-overlay as init, English option labels and icons (decisions 0046, 0056, 0059)."""
    config = (ADDON / "config.yaml").read_text(encoding="utf-8")
    assert not re.search(r"^watchdog:", config, re.M)
    assert "HEALTHCHECK" in (ADDON / "Dockerfile").read_text(encoding="utf-8")
    assert f"127.0.0.1:{PORT}/api/health" in (ADDON / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^backup: cold\b", config, re.M)
    assert re.search(r"^init: false\b", config, re.M)  # s6-overlay of the base image is PID 1 (decision 0056)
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
    """requirements.txt, requirements-dev.txt and requirements-ui.txt are generated from the *.in files
    (decisions 0047, 0061); after changing a pin there, run tools/lock-requirements.sh."""
    image, dev, ui = pins("requirements.txt"), pins("requirements-dev.txt"), pins("requirements-ui.txt")
    for source, locked, target in (("requirements.in", image, "requirements.txt"),
                                   ("requirements-dev.in", dev, "requirements-dev.txt"),
                                   ("requirements-ui.in", ui, "requirements-ui.txt")):
        stale = {p: v for p, v in pins(source).items() if locked.get(p) != v}
        assert not stale, f"{target} doesn't match {source} for {stale}: run tools/lock-requirements.sh"
    differ = {p: (v, dev.get(p)) for p, v in image.items() if dev.get(p) != v}
    assert not differ, f"tests would run other versions than the image: {differ}"
    differ = {p: (v, ui.get(p)) for p, v in dev.items() if ui.get(p) != v}
    assert not differ, f"browser tests would run other versions than the offline tests: {differ}"
    assert "playwright" not in dev  # the offline tests don't need it (review REPO-6)


def test_image_installs_only_hashed_packages():
    text = (ADDON / "requirements.txt").read_text(encoding="utf-8")
    entries = re.findall(r"^([A-Za-z0-9][^\n]*==[^\n]*)\n((?:    [^\n]*\n)*)", text, re.M)
    assert entries and all("--hash=sha256:" in hashes for _, hashes in entries)
    assert "--require-hashes -r requirements.txt" in (ADDON / "Dockerfile").read_text(encoding="utf-8")


def test_built_on_home_assistants_base_image():
    """Decision 0056: build.yaml names HA's Python base image for every architecture of config.yaml; the
    Dockerfile's default (CI, local builds) and the lock script use the same one; AppArmor has a profile."""
    config = (ADDON / "config.yaml").read_text(encoding="utf-8")
    slug = re.search(r"^slug: (\w+)$", config, re.M)[1]
    arches = re.search(r"^arch: \[(.*)\]", config, re.M)[1].split(", ")
    build = dict(re.findall(r"^  (\w+): (\S+)$", (ADDON / "build.yaml").read_text(encoding="utf-8"), re.M))
    assert sorted(build) == sorted(arches)
    tag = build["amd64"].removeprefix("ghcr.io/home-assistant/amd64-base-python:")
    assert all(image == f"ghcr.io/home-assistant/{arch}-base-python:{tag}" for arch, image in build.items())
    # A dated release, not the tag HA moves with every release (decision 0061); both add-ons on the same one.
    assert re.fullmatch(r"\d+\.\d+-alpine\d+\.\d+-\d{4}\.\d+\.\d+", tag), tag
    other = "nutrition_tracker" if slug == "meal_planner" else "meal_planner"
    assert build["amd64"] in (ADDON.parent / other / "build.yaml").read_text(encoding="utf-8")
    dockerfile = (ADDON / "Dockerfile").read_text(encoding="utf-8")
    assert f"ARG BUILD_FROM={build['amd64']}\n" in dockerfile and 'LABEL io.hass.type="addon"' in dockerfile
    assert build["amd64"] in (ADDON.parent / "tools" / "lock-requirements.sh").read_text(encoding="utf-8")
    python = tag.split("-")[0]
    assert f"autogenerated by pip-compile with Python {python}" in (ADDON / "requirements.txt").read_text(encoding="utf-8")
    assert f"profile {slug} flags=(attach_disconnected,mediate_deleted)" in (ADDON / "apparmor.txt").read_text(encoding="utf-8")



def test_image_gets_alpine_fixes_and_drops_tempio():
    """Decision 0069: Alpine's fixes since the pinned base image come in at build time, before anything is
    installed; tempio (unused, outdated Go libraries) is removed."""
    dockerfile = (ADDON / "Dockerfile").read_text(encoding="utf-8")
    assert "RUN apk upgrade --no-cache && rm -f /usr/bin/tempio\n" in dockerfile
    assert dockerfile.index("apk upgrade") < dockerfile.index("pip install")

"""Is there a newer release of the add-ons' base image (decision 0061)?

build.yaml pins HA's Python base image to a dated release (3.14-alpine3.24-2026.11.1), which Dependabot
can't follow. This lists the image's tags on ghcr.io and
- fails (exit 1) when a newer release of the same Python and Alpine line exists: update the tag in both
  build.yaml files, both Dockerfiles and tools/lock-requirements.sh (tests/test_addon.py checks they agree);
- warns when a newer Python or Alpine line exists: a bigger step, taken by hand.
Usage: python tools/check_base_image.py   (stdlib only; the weekly audit workflow runs it)
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = "home-assistant/amd64-base-python"
TAG = re.compile(r"(\d+)\.(\d+)-alpine(\d+)\.(\d+)-(\d{4})\.(\d+)\.(\d+)")


def current():
    build = (Path(__file__).resolve().parent.parent / "meal_planner" / "build.yaml").read_text(encoding="utf-8")
    return re.search(r"amd64: ghcr\.io/" + re.escape(REPO) + r":(\S+)", build)[1]


def tags():
    with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{REPO}:pull", timeout=30) as r:
        token = json.load(r)["token"]
    request = urllib.request.Request(f"https://ghcr.io/v2/{REPO}/tags/list?n=10000",
                                     headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=30) as r:
        return json.load(r)["tags"]


def main():
    now = current()
    pinned = TAG.fullmatch(now)
    if not pinned:
        print(f"::error::build.yaml names {now}, not a dated release")
        return 1
    mine = tuple(map(int, pinned.groups()))
    releases = sorted((tuple(map(int, m.groups())), t) for t in tags() if (m := TAG.fullmatch(t)))
    same_line = [t for v, t in releases if v[:4] == mine[:4] and v[4:] > mine[4:]]
    newer_line = sorted({f"{v[0]}.{v[1]}-alpine{v[2]}.{v[3]}" for v, _ in releases if v[:4] > mine[:4]})
    if newer_line:
        print(f"::warning::newer Python or Alpine for the base image: {', '.join(newer_line)} (now {now})")
    if same_line:
        print(f"::error::newer release of the base image: {same_line[-1]} (now {now}); "
              "update build.yaml, the Dockerfiles and tools/lock-requirements.sh")
        return 1
    print(f"{now} is the newest release of its line")
    return 0


if __name__ == "__main__":
    sys.exit(main())

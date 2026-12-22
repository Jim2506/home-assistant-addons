"""Files kept identical in both add-ons (decisions 0049, 0087): each add-on is built from its own folder, so
shared code is copied. The one source is the repository's shared/ folder, whose paths mirror the add-on
folders; edit there and run `python tools/sync_shared.py`. This test fails when a copy in either add-on
differs from shared/. It is itself one of the shared files."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT / "shared"
ADDONS = ("meal_planner", "nutrition_tracker")


def shared_files():
    if not SHARED.is_dir():
        return []
    return sorted(
        p.relative_to(SHARED).as_posix() for p in SHARED.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )


def normal(data):
    return data.replace(b"\r\n", b"\n")  # checkouts on Windows may convert line ends


def test_the_shared_folder_lists_the_files():
    names = shared_files()
    assert "tests/test_shared.py" in names, f"{SHARED} is missing or doesn't hold this test"


@pytest.mark.parametrize("name", shared_files())
def test_shared_file_is_the_same_in_both_add_ons(name):
    source = normal((SHARED / name).read_bytes())
    for addon in ADDONS:
        copy = ROOT / addon / name
        assert copy.is_file(), f"{addon}/{name} is missing: run python tools/sync_shared.py"
        assert normal(copy.read_bytes()) == source, f"{addon}/{name} differs from shared/{name}: edit shared/ and run python tools/sync_shared.py"

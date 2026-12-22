"""Files kept identical in both add-ons (decision 0049): each add-on is built from its own folder, so
shared code is copied, and this test fails when a copy changes alone. The same file in both add-ons.
Change a shared file in one add-on, then copy it to the other."""
from pathlib import Path

import pytest

ADDON = Path(__file__).resolve().parents[1]
OTHER = ADDON.parent / ("nutrition_tracker" if ADDON.name == "meal_planner" else "meal_planner")
SHARED = (
    "app/claude.py",
    "app/claude_calls.py",
    "app/db.py",
    "app/guard.py",
    "app/ha_states.py",
    "app/link.py",
    "app/off.py",
    "app/product_data.py",
    "app/routes/usage.py",
    "app/static/css/base.css",
    "app/static/js/api.js",
    "app/static/js/format.js",
    "app/static/js/icons.js",
    "app/static/js/photos.js",
    "app/static/js/product-form.js",
    "app/static/js/recipe-form.js",
    "app/static/js/theme.js",
    "app/static/js/ui.js",
    "app/validation.py",
    "app/static/js/views/usage.js",
    "tests/test_claude.py",
    "tests/test_claude_calls.py",
    "tests/test_db.py",
    "tests/test_guard.py",
    "tests/test_ha_states.py",
    "tests/test_link.py",
    "tests/test_off.py",
    "tests/test_product_data.py",
    "tests/test_shared.py",
)


@pytest.mark.parametrize("name", SHARED)
def test_shared_file_is_the_same_in_both_add_ons(name):
    ours, theirs = (ADDON / name).read_bytes(), (OTHER / name).read_bytes()
    normal = lambda b: b.replace(b"\r\n", b"\n")  # checkouts on Windows may convert line ends
    assert normal(ours) == normal(theirs), f"{name} differs from {OTHER.name}/{name}: copy the changed one over"

"""README screenshots (opt-in: pytest -m screenshots).

Each test builds German sample data through the API as the local person (the browser without ingress
headers), opens the app on a phone-sized page and saves one PNG to ../screenshots/ (the repository's
README shows them). Needs what the browser tests need (see test_ui.py). Dates are relative to today.
"""
import os
import re
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from app import config, main
from test_ui import PHONE, base_url, expect, local, playwright_api  # noqa: F401 (fixtures used by the tests)

pytestmark = pytest.mark.screenshots
SHOTS = Path(__file__).resolve().parents[2] / "screenshots"
TODAY = date.today()

# name, brand, kcal, protein, carbs, fat per 100 g, portions
PRODUCTS = [
    ("Haferflocken", "Kölln", 370, 13.5, 58.7, 7, []),
    ("Vollmilch 3,5 %", "Weihenstephan", 64, 3.4, 4.8, 3.5, []),
    ("Vollkornbrot", None, 220, 7.5, 39, 1.6, [{"name": "Scheibe", "grams": 45}]),
    ("Skyr natur", "Arla", 63, 11, 4, 0.2, [{"name": "Becher", "grams": 150}]),
    ("Proteinpulver Vanille", "ESN", 380, 80, 6, 5, [{"name": "Messlöffel", "grams": 30}]),
    ("Lachsfilet", None, 200, 20, 0, 13, []),
    ("Basmatireis", None, 350, 8, 77, 1, []),
    ("Brokkoli", None, 34, 2.8, 2.7, 0.4, []),
]

# product, time, amount, unit, portion: today's diary
TODAYS_ENTRIES = [
    ("Haferflocken", "07:40", 60, "g", None), ("Vollmilch 3,5 %", "07:40", 200, "ml", None),
    ("Vollkornbrot", "12:15", 2, "portion", "Scheibe"), ("Skyr natur", "12:15", 1, "portion", "Becher"),
    ("Lachsfilet", "18:45", 125, "g", None), ("Basmatireis", "18:45", 75, "g", None),
    ("Brokkoli", "18:45", 200, "g", None),
]

# days ago, kg: a month of weighing, falling
WEIGHTS = [(29, 88.9), (25, 88.6), (21, 88.7), (18, 88.1), (14, 87.8), (11, 87.9), (8, 87.3), (5, 87.0), (1, 86.6)]


@pytest.fixture(scope="module")
def browser():
    """As in test_ui, but in German: the browser's own language decides how a time field shows its value
    (24 hours, not 11:44 AM); the context's locale doesn't."""
    channel = os.environ.get("UI_BROWSER_CHANNEL", "msedge") or None
    with playwright_api.sync_playwright() as p:
        b = p.chromium.launch(channel=channel, args=["--lang=de-DE"])
        yield b
        b.close()


@pytest.fixture
def phone(browser, base_url, monkeypatch):  # noqa: F811
    """phone() -> a page of the app on a 390 px phone at 2x, German, without animations, with the sample
    data. The test fails on JavaScript errors, like the browser tests."""
    # conftest points config.THUMBS at the test's temp folder, but the app serves thumbs/ from the folder
    # it was started with: store the pictures there (each test overwrites the files of its recipe ids).
    served = next(r.app.directory for r in main.app.routes if getattr(r, "name", "") == "thumbs")
    os.makedirs(served, exist_ok=True)
    monkeypatch.setattr(config, "THUMBS", str(served))
    errors, contexts = [], []

    def make():
        context = browser.new_context(viewport=PHONE, device_scale_factor=2, locale="de-DE", reduced_motion="reduce")
        contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base_url)
        expect(page.locator("nav .on")).to_have_text("Tagebuch")
        return page

    yield make
    for c in contexts:
        c.close()
    assert errors == [], f"JavaScript errors: {errors}"


def enter(api, product, day, time_, amount, unit="g", portion=None):
    api.put(f"/api/entries/{uuid.uuid4()}", json={"day": day.isoformat(), "time": time_, "product_id": product["id"],
                                                  "amount": amount, "unit": unit, "portion": portion})


GRADIENT_JPEG = """([center, edge]) => {
  const c = document.createElement('canvas');
  c.width = 640; c.height = 480;
  const g = c.getContext('2d');
  const fill = g.createRadialGradient(220, 170, 0, 220, 170, 560);
  fill.addColorStop(0, center);
  fill.addColorStop(1, edge);
  g.fillStyle = fill;
  g.fillRect(0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', 0.9).split(',')[1];
}"""


def seed(api, photo=None):
    """Goals, body values, products, today's meals and the earlier days of this week; returns the products by
    name. photo: the recipe's picture (base64 JPEG), a colored gradient drawn in the browser."""
    api.put("/api/profile", json={"height_cm": 178, "start_weight": 92, "target_weight": 82,
                                  "goals": {"kcal": 2100, "fat": 70, "carbs": 230, "protein": 130}})
    products = {}
    for name, brand, kcal, protein, carbs, fat, portions in PRODUCTS:
        products[name] = api.post("/api/products", json={"name": name, "brand": brand, "kcal": kcal, "protein": protein,
                                                         "carbs": carbs, "fat": fat, "portions": portions}).json()
    for days_ago in range(TODAY.weekday(), 0, -1):  # earlier days of this week, for the rings of the week strip
        day = TODAY - timedelta(days=days_ago)
        enter(api, products["Haferflocken"], day, "07:30", 60)
        enter(api, products["Vollmilch 3,5 %"], day, "07:30", 200, "ml")
        enter(api, products["Vollkornbrot"], day, "12:30", 3, "portion", "Scheibe")
        enter(api, products["Basmatireis"], day, "19:00", 80 + 30 * (days_ago % 3))
        enter(api, products["Lachsfilet"], day, "19:00", 125)
        if days_ago % 3:  # these days keep the goal (green, decision 0101)
            enter(api, products["Haferflocken"], day, "16:00", 120)
    for name, time_, amount, unit, portion in TODAYS_ENTRIES:
        enter(api, products[name], TODAY, time_, amount, unit, portion)
    for days_ago, kg in WEIGHTS:
        api.put(f"/api/measurements/weight/{(TODAY - timedelta(days=days_ago)).isoformat()}", json={"value": kg})
    api.post("/api/recipes", json={"name": "Milch mit Proteinpulver", "servings": 1, "items": [
        {"product_id": products["Vollmilch 3,5 %"]["id"], "amount": 300, "unit": "ml"},
        {"product_id": products["Proteinpulver Vanille"]["id"], "amount": 1, "unit": "portion", "portion": "Messlöffel"},
        {"quick": {"name": "Honig (1 TL)", "kcal": 20, "carbs": 5}, "amount": 1}], "photo": photo})
    return products


def save(page, name):
    page.screenshot(path=SHOTS / f"{name}.png")


def test_tracker_diary(phone, local):  # noqa: F811
    seed(local)
    page = phone()
    expect(page.locator(".slot", has_text="Mittag").locator(".row.entry")).to_have_count(2)
    expect(page.locator(".summary")).to_contain_text("von 2.100")
    save(page, "tracker-diary")


def test_tracker_add(phone, local):  # noqa: F811
    seed(local)
    page = phone()
    page.get_by_role("button", name="Frühstück eintragen").click()
    expect(page.locator("#ar")).to_contain_text("Kürzlich eingetragen · Frühstück")
    save(page, "tracker-add")


def test_tracker_amount(phone, local):  # noqa: F811
    seed(local)
    page = phone()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("skyr")
    page.locator("#ar").get_by_role("button", name="Skyr natur").click()
    expect(page.locator("#fu")).to_have_value("portion:Becher")
    expect(page.locator("#fv")).to_contain_text("95 kcal")
    save(page, "tracker-amount")


def test_tracker_overview(phone, local):  # noqa: F811
    seed(local)
    page = phone()
    page.get_by_role("button", name="Übersicht").click()
    expect(page.locator(".gauge-left")).to_contain_text("noch")
    save(page, "tracker-overview")


def test_tracker_recipe(phone, local):  # noqa: F811
    page = phone()
    seed(local, photo=page.evaluate(GRADIENT_JPEG, ["#f5e6c8", "#c9a36b"]))
    page.reload()
    page.get_by_role("button", name="Rezepte").click()
    page.locator("#rl").get_by_role("button", name=re.compile("Milch mit Proteinpulver")).click()
    expect(page.locator("#dlg .values")).to_contain_text("326 kcal")
    page.wait_for_function("() => [...document.images].every((i) => i.complete && i.naturalWidth > 0)")
    save(page, "tracker-recipe")


def test_tracker_report(phone, local):  # noqa: F811
    seed(local)
    page = phone()
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".big-value")).to_contain_text("86,6 kg")
    expect(page.locator(".bmi")).to_contain_text("27,3")
    expect(page.locator(".line-chart circle")).to_have_count(len(WEIGHTS))
    save(page, "tracker-report")

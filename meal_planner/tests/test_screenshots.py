"""README screenshots (opt-in: pytest -m screenshots).

Each test builds German sample data through the API, opens the app on a phone-sized page and saves one
PNG to ../screenshots/ (the repository's README shows them). Needs what the browser tests need (see
test_ui.py). Recipe pictures are colored gradients drawn in the browser; some recipes have none on
purpose (the app shows a letter tile). Dates are relative to today, like the app's "Diese Woche".
"""
import base64
import os
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from app import config, main
from test_ui import PHONE, base_url, browser, expect, row  # noqa: F401 (session fixtures used by the tests)

pytestmark = pytest.mark.screenshots
SHOTS = Path(__file__).resolve().parents[2] / "screenshots"
TODAY = date.today()
MONDAY = TODAY - timedelta(days=TODAY.weekday())

VEG, PASTA, CANS, OIL, MEAT, DAIRY = ("Obst & Gemüse", "Nudeln, Reis & Getreide", "Konserven & Vorräte",
                                      "Gewürze, Öle & Soßen", "Fleisch & Fisch", "Milch, Käse & Eier")


def ing(amount, unit, name, category, note=None):
    return {"amount": amount, "unit": unit, "name": name, "category": category, "note": note}


# In creation order: a collection tile shows the pictures of its newest recipes first.
# picture: (center, edge) of the gradient; None: no picture.
RECIPES = [
    {"title": "Cremige Tomaten-Pasta mit Burrata", "collection": "Pasta", "servings": 2, "rating": 4,
     "tags": ["schnell", "vegetarisch"], "source_url": "https://www.instagram.com/reel/DEMO1234/",
     "notes": "Burrata erst ganz am Ende drauf, sonst zerläuft sie.", "picture": ("#e67e22", "#c0392b"),
     "ingredients": [ing(250, "g", "Spaghetti", PASTA), ing(400, "g", "Kirschtomaten", VEG),
                     ing(1, "Stk.", "Burrata", DAIRY), ing(2, "Stk.", "Knoblauch", VEG),
                     ing(3, "EL", "Olivenöl", OIL), ing(1, "Bund", "Basilikum", VEG)],
     "steps": ["Spaghetti in reichlich Salzwasser bissfest kochen.",
               "Kirschtomaten halbieren, Knoblauch in feine Scheiben schneiden.",
               "Alles in der Pfanne 10–12 Minuten anbraten und mit Gewürzen abschmecken.",
               "Spaghetti unterheben, Burrata und Basilikum darauf verteilen."]},
    {"title": "One-Pot Linsen-Curry", "collection": "Mittag", "servings": 4, "picture": ("#f1c40f", "#27ae60"),
     "ingredients": [ing(400, "g", "Rote Linsen", PASTA), ing(400, "ml", "Kokosmilch", CANS),
                     ing(1, "Dose", "Gehackte Tomaten", CANS), ing(2, "Stk.", "Zwiebel", VEG),
                     ing(2, "Stk.", "Ingwer", VEG, "daumengroß"), ing(2, "EL", "Currypaste", OIL)],
     "steps": ["Zwiebel und Ingwer würfeln und anschwitzen.", "Linsen, Tomaten und Kokosmilch dazugeben.",
               "20 Minuten köcheln lassen."]},
    {"title": "Hähnchen-Gyros-Bowl", "collection": "Mittag", "servings": 2, "picture": ("#e84393", "#8e44ad"),
     "ingredients": [ing(400, "g", "Hähnchenbrust", MEAT), ing(150, "g", "Reis", PASTA),
                     ing(1, "Stk.", "Gurke", VEG), ing(1, "Stk.", "Paprika", VEG), ing(1, "Stk.", "Zwiebel", VEG),
                     ing(150, "g", "Joghurt", DAIRY)],
     "steps": ["Reis kochen.", "Hähnchen in Streifen schneiden und mit Gyrosgewürz anbraten.",
               "Gemüse schneiden und alles in Schalen anrichten."]},
    {"title": "Lachs mit Ofengemüse", "collection": "Abends", "servings": 2, "rating": 5, "picture": None,
     "ingredients": [ing(2, "Stk.", "Lachsfilet", MEAT), ing(500, "g", "Kartoffeln", VEG),
                     ing(1, "Stk.", "Zucchini", VEG)],
     "steps": ["Gemüse schneiden und 20 Minuten backen.", "Lachs dazulegen und 15 Minuten mitbacken."]},
    {"title": "Gnocchi-Pfanne mit Spinat", "collection": "Pasta", "servings": 2, "rating": 4,
     "tags": ["schnell", "vegetarisch"], "picture": None,
     "ingredients": [ing(500, "g", "Gnocchi", PASTA), ing(200, "g", "Blattspinat", VEG),
                     ing(100, "g", "Feta", DAIRY), ing(1, "Stk.", "Knoblauch", VEG)],
     "steps": ["Gnocchi goldbraun anbraten.", "Spinat und Knoblauch dazugeben, Feta darüberbröseln."]},
    {"title": "Flammkuchen mit Speck", "collection": "Abends", "servings": 2, "picture": ("#f39c12", "#d35400"),
     "ingredients": [ing(1, "Packung", "Flammkuchenteig", DAIRY), ing(200, "g", "Schmand", DAIRY),
                     ing(125, "g", "Speck", MEAT), ing(1, "Stk.", "Zwiebel", VEG)],
     "steps": ["Teig mit Schmand bestreichen.", "Speck und Zwiebelringe verteilen.", "12 Minuten backen."]},
    {"title": "Shakshuka", "collection": "Frühstück", "servings": 2, "rating": 3, "picture": ("#2ecc71", "#16a085"),
     "ingredients": [ing(4, "Stk.", "Eier", DAIRY), ing(1, "Dose", "Gehackte Tomaten", CANS),
                     ing(1, "Stk.", "Paprika", VEG)],
     "steps": ["Paprika anbraten, Tomaten dazugeben.", "Eier hineinschlagen und 8 Minuten stocken lassen."]},
    {"title": "Overnight Oats", "collection": "Frühstück", "servings": 1, "picture": ("#3498db", "#2c3e50"),
     "ingredients": [ing(50, "g", "Haferflocken", PASTA), ing(150, "ml", "Milch", DAIRY),
                     ing(1, "Stk.", "Apfel", VEG)],
     "steps": ["Alles verrühren und über Nacht in den Kühlschrank stellen."]},
]

# Working and total minutes, kcal, protein, carbs and fat per serving, as a recipe page would state them.
FACTS = {
    "Cremige Tomaten-Pasta mit Burrata": (15, 15, 720, 26, 88, 30), "One-Pot Linsen-Curry": (10, 25, 480, 21, 52, 20),
    "Hähnchen-Gyros-Bowl": (20, 15, 610, 48, 62, 16), "Lachs mit Ofengemüse": (15, 35, 560, 34, 38, 28),
    "Gnocchi-Pfanne mit Spinat": (5, 15, 590, 19, 80, 20), "Flammkuchen mit Speck": (10, 12, 690, 22, 58, 40),
    "Shakshuka": (10, 15, 290, 18, 14, 18), "Overnight Oats": (5, 0, 380, 14, 58, 9),
}


def facts(title):
    prep, cook, kcal, protein, carbs, fat = FACTS[title]
    return {"prep_minutes": prep, "cook_minutes": cook,
            "nutrition": {"kcal": kcal, "protein": protein, "carbs": carbs, "fat": fat}}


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


@pytest.fixture
def phone(browser, base_url, monkeypatch):  # noqa: F811
    """phone(dark=False) -> a page of the app on a 390 px phone at 2x, German, without animations.
    The test fails on JavaScript errors, like the browser tests."""
    # conftest points config.THUMBS at the test's temp folder, but the app serves thumbs/ from the folder
    # it was started with: store the pictures there (each test overwrites the files of its recipe ids).
    served = next(r.app.directory for r in main.app.routes if getattr(r, "name", "") == "thumbs")
    os.makedirs(served, exist_ok=True)
    monkeypatch.setattr(config, "THUMBS", str(served))
    errors, contexts = [], []

    def make(dark=False):
        context = browser.new_context(viewport=PHONE, device_scale_factor=2, locale="de-DE",
                                      color_scheme="dark" if dark else "light", reduced_motion="reduce")
        contexts.append(context)
        # As if the hint to fill in times and nutrition by Claude had been closed: the sample recipes have
        # values, but not for each ingredient.
        context.add_init_script("localStorage.setItem('factsBannerHidden', '99'); localStorage.setItem('duplicatesSeen', '99')")
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        return page

    yield make
    for c in contexts:
        c.close()
    assert errors == [], f"JavaScript errors: {errors}"


def seed(client, page):
    """The sample kitchen: eight recipes in four collections, this week planned and on the shopping list.
    page draws the recipe pictures (it may still be blank); returns the recipe ids by title."""
    for name in ("Pasta", "Mittag", "Abends", "Frühstück"):  # the tiles keep this order
        client.post("/api/collections", json={"name": name})
    ids = {}
    for r in RECIPES:
        body = {k: r[k] for k in ("title", "collection", "servings", "ingredients", "steps", "source_url") if k in r}
        rid = ids[r["title"]] = client.post("/api/recipes", json={**body, "tags": r.get("tags", []), "facts": facts(r["title"])}).json()["id"]
        if r.get("rating"):
            client.put(f"/api/recipes/{rid}/rating", json={"rating": r["rating"]})
        if r.get("notes"):
            client.put(f"/api/recipes/{rid}/notes", json={"notes": r["notes"]})
        if r["picture"]:
            jpeg = base64.b64decode(page.evaluate(GRADIENT_JPEG, list(r["picture"])))
            assert client.put(f"/api/recipes/{rid}/photo", content=jpeg,
                              headers={"content-type": "image/jpeg"}).status_code == 200

    # Regular items added by hand on earlier shopping trips: offered as chips under the list.
    for _ in range(2):
        for name in ("Brot", "Klopapier", "Spülmittel"):
            client.post("/api/shopping", json={"name": name})
        client.delete("/api/shopping")

    # Cooked last week: "Was kochen wir?" leaves these out for now.
    for title, day in (("One-Pot Linsen-Curry", -6), ("Hähnchen-Gyros-Bowl", -5), ("Flammkuchen mit Speck", -3)):
        client.post("/api/plan", json={"day": (MONDAY + timedelta(days=day)).isoformat(), "recipe_id": ids[title]})
    week = [("Cremige Tomaten-Pasta mit Burrata", 0, 2, "Abend"), ("One-Pot Linsen-Curry", 1, 4, "Abend"),
            ("Hähnchen-Gyros-Bowl", 2, 2, "Abend"), ("Flammkuchen mit Speck", 3, 2, None),
            ("Cremige Tomaten-Pasta mit Burrata", 5, 2, "Abend")]
    for title, day, servings, meal in week:
        client.post("/api/plan", json={"day": (MONDAY + timedelta(days=day)).isoformat(), "recipe_id": ids[title],
                                       "servings": servings, "meal": meal})

    # Olive oil is always at home: left off the list, with a reminder to check it.
    client.put("/api/pantry", json={"name": "Olivenöl", "have": True})
    client.post("/api/shopping/recipes/range",
                json={"start": MONDAY.isoformat(), "end": (MONDAY + timedelta(days=7)).isoformat()})
    client.post("/api/shopping", json={"name": "Kaffee"})
    for name in ("Gurke", "Ingwer"):  # already in the basket
        client.post("/api/shopping/check", json={"name": name, "unit": "Stk.", "checked": True})
    return ids


def open_app(phone, client, base_url, dark=False):  # noqa: F811
    page = phone(dark)
    seed(client, page)
    page.goto(base_url)
    expect(page.locator("nav .on")).to_have_text("Sammlungen")
    return page


def pictures_loaded(page):
    page.wait_for_function("() => [...document.images].every((i) => i.complete && i.naturalWidth > 0)")


def save(page, name):
    pictures_loaded(page)
    page.screenshot(path=SHOTS / f"{name}.png")


def open_pasta_recipe(page):
    page.locator(".tile", has_text="Pasta").click()
    page.locator(".card", has_text="Cremige Tomaten-Pasta").click()
    expect(page.locator("dialog h3")).to_have_text("Cremige Tomaten-Pasta mit Burrata")


def test_collections(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    expect(page.locator(".tile", has_text="Alle Rezepte")).to_contain_text("8 Rezepte")
    expect(page.locator(".tile", has_text="Frühstück")).to_contain_text("2 Rezepte")
    save(page, "collections")


def test_planner(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    page.click("nav >> text=Planer")
    expect(page.locator(".period-pick b")).to_have_text("Diese Woche")
    expect(page.locator(".cart.on")).to_have_count(5)
    save(page, "planner")


def test_shopping_list(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    page.click("nav >> text=Einkaufsliste")
    expect(page.locator("details summary")).to_have_text("Für 5 Rezepte")
    expect(page.locator(".notice")).to_have_text("Vorrat prüfen: Olivenöl")
    expect(row(page, "Kirschtomaten").locator(".q")).to_have_text("800 g")
    save(page, "shopping-list")


def test_shopping_list_end(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    page.click("nav >> text=Einkaufsliste")
    expect(page.locator(".frequent .chip")).to_have_text(["Brot", "Klopapier", "Spülmittel"])
    expect(row(page, "Ingwer")).to_contain_text("daumengroß")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_function("() => window.scrollY > 0")
    save(page, "shopping-list-end")


def test_import(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    page.locator(".tile", has_text="Pasta").click()
    expect(page.locator(".card")).to_have_count(2)
    page.click("[aria-label='Rezept hinzufügen']")
    expect(page.locator("#u")).to_be_visible()
    expect(page.locator("#k")).to_have_value("Pasta")
    save(page, "import")


def test_recipe(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    open_pasta_recipe(page)
    expect(page.locator("dialog .notes")).to_contain_text("Burrata erst ganz am Ende drauf")
    save(page, "recipe")


def test_cooking_mode(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url, dark=True)
    open_pasta_recipe(page)
    page.click("dialog >> text=Kochmodus")
    for _ in range(2):
        page.click("dialog >> text=Weiter")
    expect(page.locator(".cook-hd")).to_contain_text("Schritt 3 von 4")
    page.locator("dialog .chips .chip").first.click()  # the timer of the step
    expect(page.locator("#timerctl .timer-row b")).to_have_text(re.compile(r"^9:5\d$"))  # running
    save(page, "cooking-mode")


def test_plan_recipe(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    open_pasta_recipe(page)
    page.click("dialog >> text=Einplanen")
    expect(page.locator("#pd input:checked")).to_have_count(1)  # today
    for days in (2, 3):
        page.check(f"#pd input[value='{(TODAY + timedelta(days=days)).isoformat()}']")
    page.select_option("#pml", "Abend")
    expect(page.locator("#ps")).to_have_value("2")
    save(page, "plan-recipe")


def test_suggestions(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    page.click("nav >> text=Planer")
    for _ in range(2):
        page.click("[aria-label='Nächste Woche']")
    expect(page.locator(".card.meal")).to_have_count(0)
    page.click("text=Was kochen wir?")
    expect(page.locator("dialog .card b")).to_have_text(
        [re.compile(f"^{t}") for t in ("Lachs mit Ofengemüse", "Gnocchi-Pfanne mit Spinat", "Overnight Oats", "Shakshuka")])
    save(page, "suggestions")


def test_check_ingredients(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    open_pasta_recipe(page)
    page.click("dialog button >> text=Einkaufsliste")
    expect(page.locator("#cl .ck")).to_have_count(6)
    expect(page.locator("#cl .row", has_text="Olivenöl").locator(".ck")).not_to_be_checked()  # pantry staple
    save(page, "check-ingredients")


def test_fill_week(phone, client, base_url):  # noqa: F811
    page = open_app(phone, client, base_url)
    client.put("/api/household", json={"persons": 3})
    page.reload()
    page.click("nav >> text=Planer")
    for _ in range(2):
        page.click("[aria-label='Nächste Woche']")
    expect(page.locator(".card.meal")).to_have_count(0)
    page.click("text=Woche füllen")
    expect(page.locator("#fwp")).to_have_value("")  # the recipes' servings (0078)
    page.click("#fwc >> text=Mittag")
    page.select_option("#fwm", "Mittag")
    save(page, "fill-week")

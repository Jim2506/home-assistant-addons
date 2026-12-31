"""Browser tests (opt-in: pytest -m ui).

Needs `pip install -r requirements-ui.txt` and a browser: by default the installed Microsoft Edge
(UI_BROWSER_CHANNEL=msedge); set UI_BROWSER_CHANNEL="" to use Playwright's Chromium
(`playwright install chromium`). The app runs in a background thread against the same
per-test temporary database as the API tests; every test fails on JavaScript errors.
"""
import os
import re
import socket
import sys
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pytest

from app import config, db, main, state

pytestmark = pytest.mark.ui
playwright_api = pytest.importorskip("playwright.sync_api")
expect = playwright_api.expect
PHONE = {"width": 390, "height": 820}


@pytest.fixture(scope="session")
def base_url():
    import anthropic  # noqa: F401 (claude.error_text loads it on first use, which can take longer than a test waits; BUG-082)
    import uvicorn
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join(5)


@pytest.fixture(scope="session")
def browser():
    channel = os.environ.get("UI_BROWSER_CHANNEL", "msedge") or None
    with playwright_api.sync_playwright() as p:
        b = p.chromium.launch(channel=channel)
        yield b
        b.close()


@pytest.fixture
def open_page(browser, base_url):
    """open_page(context=None) -> page on the app; collects JS errors and auto-accepts dialogs."""
    errors, contexts = [], []

    def make(context=None):
        if context is None:
            context = browser.new_context(viewport=PHONE)
            contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: "Content Security Policy" in m.text and errors.append(m.text))  # decision 0082
        page.on("dialog", lambda d: (page.dialogs.append(d.message), d.accept()))
        page.dialogs = []
        page.goto(base_url)
        return page

    make.new_context = lambda: contexts.append(browser.new_context(viewport=PHONE)) or contexts[-1]
    yield make
    for c in contexts:
        c.close()
    assert errors == [], f"JavaScript errors: {errors}"


def seed_recipe(client, title="Suppe", collection="", ingredients=None, servings=2):
    ingredients = ingredients or [
        {"name": "Kartoffeln", "amount": 500, "unit": "g", "category": "Obst & Gemüse"},
        {"name": "Salz", "amount": None, "unit": None},
        {"name": "Sahne", "amount": 200, "unit": "ml", "category": "Milch, Käse & Eier"},
    ]
    return client.post("/api/recipes", json={"title": title, "servings": servings, "collection": collection,
                                             "ingredients": ingredients, "steps": ["Kochen"]}).json()["id"]


def more(page, item):
    """Opens an entry of the start page's ⋮ menu (decision 0072)."""
    page.click("[aria-label=Mehr]")
    page.click(f"#dlg .menu >> text={item}")


def row(page, name):
    return page.locator("label.row", has_text=name)


def test_the_sdk_is_loaded_before_the_first_page(base_url):
    """Loading the Anthropic SDK can take longer than a toast is waited for; the first failed import of a
    test process must not wait for it (BUG-082)."""
    assert "anthropic" in sys.modules


# --- Recipes ---------------------------------------------------------------------------

def test_manual_recipe_create_edit_and_validation(open_page):
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.click("dialog >> text=Manuell eingeben")
    pg.fill("#et", "Testsuppe")
    pg.fill("#es", "3")
    pg.fill("#ecn", "Abends")
    first = pg.locator("#ei .row.ingredient").nth(0)
    first.locator(".ia").fill("1,5")
    first.locator(".iu").select_option("kg")
    first.locator(".in").fill("Kartoffeln")
    first.locator(".ing-more summary").click()
    first.locator(".ic").select_option("Obst & Gemüse")
    expect(first.locator(".note")).to_have_text("Obst & Gemüse")
    pg.click("[data-act=addIngredient]")
    second = pg.locator("#ei .row.ingredient").nth(1)
    expect(second.locator(".in")).to_be_focused()
    second.locator(".in").fill("Salz")
    second.locator(".ing-more summary").click()
    second.locator(".io").fill("nach Geschmack")
    pg.click("[data-act=addIngredient]")  # empty row is ignored
    pg.fill("#ez", "Schälen\n\nKochen")
    pg.click("#dlg .actions >> text=Speichern")

    expect(pg.locator("dialog h3")).to_have_text("Testsuppe")
    expect(pg.locator("dialog ul li")).to_have_text(["1,5 kg Kartoffeln", "Salz nach Geschmack"])
    expect(pg.locator("dialog ol li")).to_have_text(["Schälen", "Kochen"])

    pg.click("dialog [aria-label=Bearbeiten]")
    expect(pg.locator("#ei .row.ingredient .ia").first).to_have_value("1,5")
    pg.fill("#et", "")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#em")).to_have_text("Bitte einen Titel eingeben.")
    pg.fill("#et", "Testsuppe 2")
    pg.locator("#ei .row.ingredient .ia").first.fill("abc")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#em")).to_have_text("Menge bei „Kartoffeln“ ist keine Zahl.")
    pg.locator("#ei .row.ingredient .ia").first.fill("1/2")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("dialog ul li").first).to_have_text("0,5 kg Kartoffeln")
    pg.click("dialog [aria-label=Schließen]")
    expect(pg.locator(".tile", has_text="Abends")).to_contain_text("1 Rezept")


def test_import_runs_in_the_background(open_page, monkeypatch, claude_key):
    """Imports take longer than the 8 s timeout of ordinary requests (yt-dlp, thinking model):
    the dialog closes at once and a snackbar reports the result."""
    from app import importer

    def slow_import(url, caption, cookies, cookie_note=None, known_names=()):
        time.sleep(9)
        return {"recipe_found": True, "title": "Langsame Suppe", "servings": 2, "steps": ["Kochen"], "thumbnail": None,
                "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "ABC"]}
    monkeypatch.setattr(importer, "import_one", slow_import)
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.fill("#u", "https://www.instagram.com/p/abc/")
    pg.click("#ib")
    expect(pg.locator("#dlg")).not_to_be_visible()
    expect(pg.locator("#imports")).to_contain_text("Ein Rezept wird importiert")
    expect(pg.locator("#toast")).to_contain_text("„Langsame Suppe“ importiert.", timeout=20000)
    expect(pg.locator("#imports")).to_be_empty()
    expect(pg.locator(".tile", has_text="Unsortiert")).to_contain_text("1 Rezept")
    pg.click("#toast >> text=Ansehen")
    expect(pg.locator("dialog h3")).to_have_text("Langsame Suppe")


def test_a_pasted_text_cut_at_the_limit_says_so(open_page):
    """The text field stops at the server's limit; a longer paste is cut by the browser, and the
    dialog says so instead of importing the cut text silently (BUG-048)."""
    from app import importer
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.fill("#c", "Zwiebel schneiden. " * 10)
    expect(pg.locator("#m")).to_be_empty()
    pg.fill("#c", "x" * (importer.CAPTION_LIMIT + 1))
    assert pg.eval_on_selector("#c", "el => el.value.length") == importer.CAPTION_LIMIT
    expect(pg.locator("#m")).to_have_text("Der Text ist zu lang und wurde nach 50.000 Zeichen abgeschnitten.")
    pg.fill("#c", "Zwiebel schneiden.")
    expect(pg.locator("#m")).to_be_empty()


def test_import_of_a_saved_link_asks_first(open_page, client, monkeypatch, claude_key):
    from app import importer
    seen = []
    monkeypatch.setattr(importer, "import_one", lambda url, *a, **k: seen.append(url) or {
        "recipe_found": True, "title": "Neu", "servings": 2, "steps": [], "thumbnail": None, "source_url": url,
        "warnings": ["Nur 2 Zutaten erkannt, bitte prüfen."],
        "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "AB"]})
    client.post("/api/recipes", json={"title": "Suppe", "servings": 2, "source_url": "https://www.instagram.com/p/abc/"})
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.fill("#u", "https://instagram.com/reel/abc")
    pg.click("#ib")
    expect(pg.locator("#ask")).to_contain_text("Dieser Link ist schon als „Suppe“ gespeichert.")
    pg.click("#ask button >> text=Abbrechen")
    expect(pg.locator("#u")).to_be_visible()  # the dialog stays
    assert seen == []
    pg.click("#ib")
    pg.click("#ask button >> text=Importieren")
    expect(pg.locator("#toast")).to_contain_text("„Neu“ importiert. Nur 2 Zutaten erkannt, bitte prüfen.", timeout=10000)
    assert seen == ["https://instagram.com/reel/abc"]


def test_failed_import_offers_the_dialog_again(open_page, monkeypatch, claude_key):
    from app import importer

    def fail(*a, **k):
        raise RuntimeError("Instagram verlangt eine Anmeldung")
    monkeypatch.setattr(importer, "import_one", fail)
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.fill("#u", "https://www.instagram.com/p/xyz/")
    pg.click("#ib")
    expect(pg.locator("#toast")).to_contain_text("Import fehlgeschlagen: Instagram verlangt eine Anmeldung", timeout=10000)
    pg.click("#toast >> text=Nochmal")
    expect(pg.locator("#u")).to_have_value("https://www.instagram.com/p/xyz/")
    expect(pg.locator("#c")).to_be_focused()


def test_latest_tab_wins_when_renders_overlap(open_page, base_url):
    """A slow collections render must not overwrite the tab tapped in the meantime."""
    pg = open_page()
    expect(pg.locator("h2")).to_have_text("Sammlungen")
    pg.route("**/api/recipes", lambda route: (pg.wait_for_timeout(1500), route.continue_()))
    pg.click("nav >> text=Sammlungen")  # slow render
    pg.click("nav >> text=Planer")      # fast render
    pg.wait_for_timeout(2500)
    expect(pg.locator("h2")).to_have_text("Planer")


def test_app_starts_on_collections(open_page):
    pg = open_page()
    expect(pg.locator("nav button")).to_have_text(["Sammlungen", "Planer", "Einkaufsliste"])
    expect(pg.locator("nav .on")).to_have_text("Sammlungen")
    expect(pg.locator("h2")).to_have_text("Sammlungen")


def test_plan_recipe_from_collection(open_page, client):
    seed_recipe(client, title="Linsensuppe", servings=4)
    tomorrow = date.today() + timedelta(days=1)
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card", has_text="Linsensuppe").click()
    pg.click("dialog >> text=Einplanen")
    expect(pg.locator("#pd label").first).to_contain_text("Heute")
    expect(pg.locator("#pd input:checked")).to_have_count(1)  # today
    expect(pg.locator("#ps")).to_have_value("4")
    pg.locator("#pd input").first.uncheck()
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator("#pe")).to_have_text("Bitte mindestens einen Tag auswählen.")
    pg.check(f"#pd input[value='{tomorrow.isoformat()}']")
    expect(pg.locator("#pm-row")).to_be_hidden()  # meal prep needs two days
    pg.fill("#ps", "2")
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator("dialog p:not([id])")).to_contain_text("Eingeplant für")
    assert [(p["day"], p["servings"]) for p in client.get(f"/api/plan?start={tomorrow.isoformat()}").json()] \
        == [(tomorrow.isoformat(), 2)]

    pg.click("dialog >> text=Zum Planer")
    expect(pg.locator("nav .on")).to_have_text("Planer")
    expect(pg.locator(".card", has_text="Linsensuppe")).to_contain_text("2 Portionen")


def test_collection_dropdowns_offer_all_collections(open_page, client, monkeypatch, claude_key):
    from app import importer
    for title, coll in [("Suppe", "Mittag"), ("Flammkuchen", "Abends")]:
        seed_recipe(client, title, coll)
    seen = {}
    monkeypatch.setattr(importer, "import_one", lambda url, caption, cookies, cookie_note=None, known_names=(): seen.update(url=url) or {
        "recipe_found": True, "title": "Salat", "servings": 2, "steps": [], "thumbnail": None,
        "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "ABC"]})
    pg = open_page()
    pg.locator(".tile", has_text="Mittag").click()
    pg.click("[aria-label='Rezept hinzufügen']")
    expect(pg.locator("#k option")).to_have_text(["Unsortiert", "Mittag", "Abends", "+ Neue Sammlung …"])
    expect(pg.locator("#k")).to_have_value("Mittag")  # the open collection
    expect(pg.locator("#k-new")).to_be_hidden()
    pg.select_option("#k", label="+ Neue Sammlung …")
    expect(pg.locator("#k-new")).to_be_focused()
    pg.fill("#u", "https://www.instagram.com/p/abc/")
    pg.click("#ib")
    expect(pg.locator("#m")).to_have_text("Bitte einen Namen für die neue Sammlung eingeben.")
    assert seen == {}
    pg.fill("#k-new", "Salate")
    pg.click("#ib")
    expect(pg.locator("#dlg")).not_to_be_visible()
    expect(pg.locator("#toast")).to_contain_text("importiert", timeout=10000)
    assert [r["collection"] for r in client.get("/api/recipes").json() if r["title"] == "Salat"] == ["Salate"]

    # Editor: move an existing recipe to another existing collection.
    pg.click("[aria-label=Zurück]")
    pg.locator(".tile", has_text="Abends").click()
    pg.locator(".card", has_text="Flammkuchen").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    expect(pg.locator("#ecs label:has(input:checked)")).to_have_text(["Abends"])
    pg.locator("#ecs label", has_text="Abends").click()
    pg.locator("#ecs label", has_text="Mittag").click()
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("dialog h3")).to_have_text("Flammkuchen")
    assert [r["collection"] for r in client.get("/api/recipes").json() if r["title"] == "Flammkuchen"] == ["Mittag"]


# --- Planner and shopping list -----------------------------------------------------------

def test_plan_cart_toggle_and_shopping_list(open_page, client):
    seed_recipe(client)
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.locator("[data-act=planDialog]").first.click()
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator(".cart.on")).to_have_count(0)
    pg.locator(".cart").first.click()
    expect(pg.locator("#cl .row")).to_have_count(3)  # check dialog: all ingredients ticked
    pg.click("dialog button >> text=Auf die Liste")
    expect(pg.locator(".cart.on")).to_have_count(1)

    pg.click("nav >> text=Einkaufsliste")
    expect(pg.locator("details summary")).to_have_text("Für 1 Rezept")
    expect(row(pg, "Kartoffeln")).to_contain_text("500 g")
    row(pg, "Kartoffeln").locator("input").check()
    expect(row(pg, "Kartoffeln")).to_have_class(re.compile(r"\bdone\b"))
    pg.fill("#n", "Kaffee")
    pg.press("#n", "Enter")
    expect(row(pg, "Kaffee")).to_have_count(1)

    pg.locator("details summary").click()
    pg.locator("details [data-act=unlistRecipe]").click()
    expect(pg.locator("details")).to_have_count(0)
    expect(pg.locator("label.row span:not(.q)")).to_have_text(["Kaffee"])


def test_remove_planned_meal_and_undo(open_page, client):
    rid = seed_recipe(client, "Linsensuppe", servings=2)
    pid = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid, "servings": 3}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    expect(pg.locator(".day.today em")).to_have_text("Heute")
    expect(pg.locator(".cart.on")).to_have_text("Auf der Liste")

    pg.click("[aria-label='Linsensuppe ändern oder entfernen']")
    pg.click("dialog >> text=Entfernen")
    expect(pg.locator(".card.meal")).to_have_count(0)
    expect(pg.locator("#toast")).to_contain_text("„Linsensuppe“ entfernt")
    assert client.get("/api/shopping").json()["recipes"] == []

    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_contain_text("3 Portionen")
    expect(pg.locator(".cart.on")).to_have_count(1)  # back on the shopping list too
    [entry] = client.get("/api/shopping").json()["recipes"]
    assert (entry["title"], entry["servings"]) == ("Linsensuppe", 3)


def test_week_navigation_back_to_this_week(open_page):
    pg = open_page()
    pg.click("nav >> text=Planer")
    expect(pg.locator(".period-pick b")).to_have_text("Diese Woche")
    pg.click("[aria-label='Nächste Woche']")
    expect(pg.locator(".day.today")).to_have_count(0)
    pg.click("text=Zu dieser Woche")
    expect(pg.locator(".day.today")).to_have_count(1)


def test_change_servings_on_list_and_see_notes(open_page, client):
    seed_recipe(client, "Nudeln", ingredients=[
        {"name": "Schmelzkäse", "amount": 100, "unit": "g", "note": "light", "category": "Milch, Käse & Eier"}])
    rid = client.get("/api/recipes").json()[0]["id"]
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    expect(row(pg, "Schmelzkäse").locator(".note")).to_have_text("light")
    expect(row(pg, "Schmelzkäse").locator(".q")).to_have_text("100 g")
    pg.locator("details summary").click()
    pg.click("[aria-label='Mehr Portionen']")
    expect(pg.locator(".stepper b")).to_have_text("3")
    expect(row(pg, "Schmelzkäse").locator(".q")).to_have_text("150 g")
    pg.click("[aria-label='Weniger Portionen']")
    pg.click("[aria-label='Weniger Portionen']")
    expect(pg.locator(".stepper b")).to_have_text("1")
    expect(pg.locator("[aria-label='Weniger Portionen']")).to_be_disabled()
    expect(row(pg, "Schmelzkäse").locator(".q")).to_have_text("50 g")


def test_list_servings_changed_offline_show_the_saved_count_again(open_page, client):
    """BUG-038: offline the stepper went back neither to the saved count nor did the status line say offline."""
    seed_recipe(client, "Nudeln", servings=4, ingredients=[
        {"name": "Schmelzkäse", "amount": 100, "unit": "g", "category": "Milch, Käse & Eier"}])
    rid = client.get("/api/recipes").json()[0]["id"]
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    ctx = open_page.new_context()
    pg = open_page(ctx)
    pg.click("nav >> text=Einkaufsliste")
    pg.locator("details summary").click()
    expect(pg.locator(".stepper b")).to_have_text("4")
    expect(pg.locator(".off")).to_have_count(0)
    ctx.set_offline(True)
    pg.click("[aria-label='Mehr Portionen']")
    expect(pg.locator("#toast")).to_have_text("Dafür ist eine Verbindung zu Home Assistant nötig.")
    # at once, not only when the next poll (every 5 s) notices the lost connection
    expect(pg.locator(".off")).to_contain_text("Offline", timeout=1500)
    expect(pg.locator(".stepper b")).to_have_text("4", timeout=1500)
    # already shown offline, the poll doesn't redraw: the stepper must go back by itself
    pg.click("[aria-label='Mehr Portionen']")
    pg.click("[aria-label='Mehr Portionen']")
    expect(pg.locator("#toast")).to_have_text("Dafür ist eine Verbindung zu Home Assistant nötig.")
    expect(pg.locator(".stepper b")).to_have_text("4")
    expect(pg.locator("[aria-label='Mehr Portionen']")).to_be_enabled()
    expect(row(pg, "Schmelzkäse").locator(".q")).to_have_text("100 g")
    ctx.set_offline(False)
    assert client.get("/api/shopping").json()["recipes"][0]["servings"] == 4


@pytest.mark.parametrize("answer", ["saved", "offline"])
def test_typing_a_new_item_survives_a_slow_list_request(open_page, client, answer):
    """BUG-054: the redraw after a server-only action (here the servings) emptied „Artikel hinzufügen“."""
    rid = seed_recipe(client, "Nudeln", servings=4, ingredients=[
        {"name": "Schmelzkäse", "amount": 100, "unit": "g", "category": "Milch, Käse & Eier"}])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    pg = open_page()
    held = []
    pg.route("**/api/shopping/recipes/*", lambda route: held.append(route) if route.request.method == "PUT" else route.fallback())
    pg.click("nav >> text=Einkaufsliste")
    pg.locator("details summary").click()
    pg.click("[aria-label='Mehr Portionen']")
    for _ in range(50):  # the held request arrives (handlers run while Playwright waits)
        if held:
            break
        pg.wait_for_timeout(100)
    assert held
    pg.click("#n")
    pg.keyboard.type("Milch")
    pg.keyboard.press("ArrowLeft")
    if answer == "saved":
        held[0].fallback()
        expect(row(pg, "Schmelzkäse").locator(".q")).to_have_text("125 g")
    else:
        held[0].abort("internetdisconnected")
        expect(pg.locator("#toast")).to_have_text("Dafür ist eine Verbindung zu Home Assistant nötig.")
        expect(pg.locator(".stepper b")).to_have_text("4")  # drawn again
    expect(pg.locator("#n")).to_have_value("Milch")
    expect(pg.locator("#n")).to_be_focused()
    pg.keyboard.type("x")  # the caret stayed where it was
    expect(pg.locator("#n")).to_have_value("Milcxh")


def test_typing_a_new_item_keeps_focus_when_a_check_off_is_sent(open_page, client):
    """BUG-060: the delayed check-off redrew the list and took the focus out of „Artikel hinzufügen“."""
    client.post("/api/shopping", json={"name": "Brot"})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    row(pg, "Brot").locator("input[type=checkbox]").check()
    pg.click("#n")
    pg.keyboard.type("Milch")
    pg.keyboard.press("ArrowLeft")
    expect(pg.locator("#toast")).to_contain_text("„Brot“ abgehakt")  # the tick was sent and the list drawn again
    expect(pg.locator("#n")).to_have_value("Milch")
    expect(pg.locator("#n")).to_be_focused()
    pg.keyboard.type("x")  # the caret stayed where it was
    expect(pg.locator("#n")).to_have_value("Milcxh")


def test_same_name_different_units_is_one_row(open_page, client):
    butter = lambda amount, unit: {"name": "Butter", "amount": amount, "unit": unit, "category": "Milch, Käse & Eier"}
    for title, ing in [("Kuchen", butter(50, "g")), ("Pfannkuchen", butter(2, "EL"))]:
        rid = seed_recipe(client, title, ingredients=[ing, {"name": "Mehl", "amount": 100, "unit": "g"}])
        client.post("/api/shopping/recipes", json={"recipe_id": rid})
    server = lambda: sorted((i["unit"], i["checked"]) for i in client.get("/api/shopping").json()["items"] if i["name"] == "Butter")
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    expect(row(pg, "Butter")).to_have_count(1)
    expect(row(pg, "Butter").locator(".q")).to_have_text("80 g")  # 2 EL butter folded into grams (units.js)
    expect(row(pg, "Mehl").locator(".q")).to_have_text("200 g")

    row(pg, "Butter").locator("input").check()
    expect(pg.locator("h4", has_text="Erledigt")).to_have_count(1)
    expect(row(pg, "Butter")).to_have_class(re.compile("done"))
    pg.wait_for_timeout(500)
    assert server() == [("EL", 1), ("g", 1)]

    row(pg, "Butter").locator("input").uncheck()
    expect(row(pg, "Butter")).not_to_have_class(re.compile("done"))
    pg.wait_for_timeout(500)
    assert server() == [("EL", 0), ("g", 0)]


def test_week_button_adds_planned_meals(open_page, client):
    rid = seed_recipe(client)
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("text=Woche auf die Einkaufsliste")
    expect(pg.locator("nav .on")).to_have_text("Einkaufsliste")
    expect(pg.locator("details summary")).to_have_text("Für 1 Rezept")



def test_a_checked_item_stays_in_place_for_a_moment(open_page, client):
    """Rows don't move under the thumb during fast check-offs; ticking again in time takes it back (UX-13)."""
    client.post("/api/shopping", json={"name": "Brot"})
    client.post("/api/shopping", json={"name": "Milch"})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    row(pg, "Brot").locator("input").check()
    expect(row(pg, "Brot")).to_have_class(re.compile(r"\bchecking\b"))
    expect(row(pg, "Brot")).not_to_have_class(re.compile(r"\bdone\b"))
    expect(row(pg, "Brot")).to_have_class(re.compile(r"\bdone\b"))  # then it moves to Erledigt
    row(pg, "Milch").locator("input").check()
    row(pg, "Milch").locator("input").uncheck()  # changed its mind in time
    pg.wait_for_timeout(900)
    expect(row(pg, "Milch")).not_to_have_class(re.compile(r"\bdone\b"))
    checked = {i["name"]: i["checked"] for i in client.get("/api/shopping").json()["items"]}
    assert checked == {"Brot": 1, "Milch": 0}


def test_a_tick_can_be_taken_back_from_the_toast(open_page, client):
    """Decision 0067: also a mistap noticed after the moment the row stays in place."""
    client.post("/api/shopping", json={"name": "Brot"})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    row(pg, "Brot").locator("input").check()
    expect(pg.locator("#toast")).to_contain_text("„Brot“ abgehakt")
    expect(row(pg, "Brot")).to_have_class(re.compile(r"\bdone\b"))
    pg.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(row(pg, "Brot")).not_to_have_class(re.compile(r"\bdone\b"))
    for _ in range(50):
        if client.get("/api/shopping").json()["items"][0]["checked"] == 0:
            break
        pg.wait_for_timeout(100)
    assert client.get("/api/shopping").json()["items"][0]["checked"] == 0

def test_offline_changes_are_queued_and_synced(open_page, client):
    rid = seed_recipe(client)
    pid = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    server = lambda: {i["name"]: i["checked"] for i in client.get("/api/shopping").json()["items"]}

    ctx_a = open_page.new_context()
    a, b = open_page(ctx_a), open_page()
    for pg in (a, b):
        pg.click("nav >> text=Einkaufsliste")
        expect(row(pg, "Kartoffeln")).to_have_count(1)

    ctx_a.set_offline(True)
    row(a, "Kartoffeln").locator("input").check()
    a.fill("#n", "Brot")
    a.press("#n", "Enter")
    expect(a.locator(".off")).to_contain_text("2 Änderungen")
    expect(row(a, "Brot").locator(".pending")).to_have_count(1)
    assert server() == {"Kartoffeln": 0, "Sahne": 0, "Salz": 0}

    row(b, "Salz").locator("input").check()  # second phone, online
    expect(row(b, "Salz")).to_have_class(re.compile(r"\bdone\b"))  # sent after a moment in place (UX-13)
    a.click("nav >> text=Planer")
    expect(a.locator("#app h2")).to_have_text("Keine Verbindung")
    a.locator("#app").get_by_role("button", name="Zur Einkaufsliste").click()  # the way out (review UX-11)
    expect(a.locator("nav .on")).to_have_text("Einkaufsliste")
    a.locator("details summary").click()
    a.locator("details [data-act=unlistRecipe]").click()
    expect(a.locator("#toast")).to_have_text("Dafür ist eine Verbindung zu Home Assistant nötig.")
    a.close()  # closed while offline: the queue must survive

    ctx_a.set_offline(False)
    a2 = open_page(ctx_a)
    a2.click("nav >> text=Einkaufsliste")
    expect(row(a2, "Brot")).to_have_count(1)  # else the next two pass on the page before (BUG-055)
    expect(row(a2, "Brot").locator(".pending")).to_have_count(0)
    expect(a2.locator(".off")).to_have_count(0)
    assert server() == {"Kartoffeln": 1, "Sahne": 0, "Salz": 1, "Brot": 0}
    expect(row(b, "Brot")).to_have_count(1, timeout=8000)  # picked up by polling


def test_a_check_off_answered_with_a_server_error_is_kept_and_sent_again(open_page, client):
    """Review 2026-12-22 FE-1: a 500 (a locked database) is not a refusal: the check-off waits for the next try."""
    rid = seed_recipe(client)
    pid = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    page = open_page()
    failed = []
    def once_500(route):
        if not failed:
            failed.append(1)
            return route.fulfill(status=500, body="Internal Server Error")
        return route.fallback()
    page.route("**/api/shopping/check", once_500)
    page.click("nav >> text=Einkaufsliste")
    row(page, "Kartoffeln").locator("input").check()
    expect(row(page, "Kartoffeln")).to_have_class(re.compile(r"\bdone\b"))
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('meal_planner.queue') || '[]').length", timeout=10000)
    assert failed and {i["name"]: i["checked"] for i in client.get("/api/shopping").json()["items"]}["Kartoffeln"] == 1
    expect(page.locator("#toast")).not_to_contain_text("Nicht gespeichert")


# --- The phone's storage is full (BUG-130) -----------------------------------------------------------

STORAGE_FULL = "Der Speicher auf dem Handy ist voll"
ONLY_HERE = f"{STORAGE_FULL}: Die Änderung bleibt nur erhalten, bis die App geschlossen wird."
# As browsers do it: a value that is no longer than the one before always fits; without spare nothing does.
FILL_STORAGE = """(spare) => {
  const set = window.setItem ||= Storage.prototype.setItem;
  const size = () => Object.values(localStorage).reduce((n, v) => n + v.length, 0);
  const most = spare == null ? -1 : size() + spare;
  Storage.prototype.setItem = function (k, v) {
    const before = this.getItem(k)?.length ?? 0;
    if (most < 0 || (v.length > before && size() - before + v.length > most)) throw new DOMException('full', 'QuotaExceededError');
    set.call(this, k, v);
  };
}"""


def fill_storage(page, spare=None):
    """From now on nothing can be written to the page's storage; with spare, only so many characters more."""
    page.evaluate(FILL_STORAGE, spare)


def open_list(open_page, client, context=None, items=("Milch",)):
    """The app on the shopping list with these items."""
    have = {i["name"] for i in client.get("/api/shopping").json()["items"]}
    for name in items:
        if name not in have:
            client.post("/api/shopping", json={"name": name})
    page = open_page(context)
    page.click("nav >> text=Einkaufsliste")
    for name in items:
        expect(row(page, name)).to_have_count(1)
    page.wait_for_load_state("networkidle")
    return page


def no_connection(page):
    page.route("**/api/**", lambda route: route.abort())


def connection_back(page):
    page.unroute("**/api/**")
    page.evaluate("window.dispatchEvent(new Event('online'))")


def sent_changes(page):
    """What the page sends from now on and gets an answer for: (path, name, checked)."""
    out = []

    def note(r):
        if "/api/shopping" in r.url and r.method != "GET":
            body = r.post_data_json or {}
            out.append((r.url.split("/api/")[1], body.get("name"), body.get("checked")))
    page.on("requestfinished", note)
    return out


def stored_queue(page):
    return page.evaluate("JSON.parse(localStorage['meal_planner.queue'] || '[]')")


def waiting_names(page):
    return page.evaluate("async () => (await import('./js/shopping-store.js')).queue().map((op) => op.name)")


def wait_for_waiting(page, names):
    """Until the page knows of these waiting changes, in this order."""
    deadline = time.monotonic() + 10
    while (got := waiting_names(page)) != names:
        assert time.monotonic() < deadline, f"waiting: {got}, expected {names}"
        page.wait_for_timeout(20)


def add_to_list(page, name):
    page.fill("#n", name)
    page.press("#n", "Enter")


def tick(page, name):
    row(page, name).locator("input").check()


def on_server(client):
    return sorted((i["name"], i["checked"]) for i in client.get("/api/shopping").json()["items"])


def wait_for_server(page, client, want):
    deadline = time.monotonic() + 30  # a request still on its way when a test gives up would reach the next one's database
    while (got := on_server(client)) != want:
        assert time.monotonic() < deadline, f"on the server: {got}, expected {want}"
        page.wait_for_timeout(50)


def test_with_a_full_storage_an_added_item_and_a_tick_are_sent(open_page, client):
    """With a connection both reach the server, once, and nothing speaks of the storage. The list goes on in
    the page: what another phone adds shows with the poll."""
    page = open_list(open_page, client)
    fill_storage(page)
    sent = sent_changes(page)
    add_to_list(page, "Brot")
    wait_for_server(page, client, [("Brot", 0), ("Milch", 0)])
    expect(page.locator("#toast")).not_to_be_visible()
    tick(page, "Milch")
    expect(page.locator("#toast")).to_contain_text("„Milch“ abgehakt")
    wait_for_server(page, client, [("Brot", 0), ("Milch", 1)])
    expect(page.locator("#toast")).not_to_contain_text(STORAGE_FULL)
    client.post("/api/shopping", json={"name": "Eier"})
    expect(row(page, "Eier")).to_have_count(1, timeout=8000)
    expect(row(page, "Brot").locator(".pending")).to_have_count(0)
    expect(page.locator(".off")).to_have_count(0)
    assert sent == [("shopping", "Brot", None), ("shopping/check", "Milch", True)]


def test_a_full_storage_without_connection_says_so_and_sends_later(open_page, client):
    """Without a connection the changes wait in the page: the toasts and the status line say how long. The page's
    redraws keep them, „Rückgängig“ works, and back online everything goes out once, in order."""
    page = open_list(open_page, client, items=("Milch", "Eier"))
    no_connection(page)
    fill_storage(page)
    add_to_list(page, "Brot")
    expect(page.locator("#toast")).to_have_text(f"„Brot“ hinzugefügt. {ONLY_HERE}")
    page.locator("#n").blur()
    tick(page, "Milch")
    expect(page.locator("#toast")).to_contain_text(f"„Milch“ abgehakt. {ONLY_HERE}")
    expect(page.locator(".off")).to_contain_text(f"{STORAGE_FULL}: Neue Änderungen bleiben nur, bis die App geschlossen wird.")
    expect(page.locator(".off")).to_contain_text("2 Änderungen warten")
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(row(page, "Milch")).not_to_have_class(re.compile(r"\bdone\b"))
    tick(page, "Eier")
    expect(row(page, "Eier")).to_have_class(re.compile(r"\bdone\b"))
    page.click("nav >> text=Sammlungen")
    page.click("nav >> text=Einkaufsliste")
    expect(row(page, "Brot").locator(".pending")).to_have_count(1)
    expect(row(page, "Eier")).to_have_class(re.compile(r"\bdone\b"))
    sent = sent_changes(page)
    connection_back(page)
    expect(page.locator(".off")).to_have_count(0)
    wait_for_server(page, client, [("Brot", 0), ("Eier", 1), ("Milch", 0)])
    page.wait_for_timeout(500)
    assert sent == [("shopping", "Brot", None), ("shopping/check", "Milch", True), ("shopping/check", "Milch", False),
                    ("shopping/check", "Eier", True)]


def test_cleared_items_and_their_undo_with_a_full_storage(open_page, client):
    page = open_list(open_page, client)
    tick(page, "Milch")
    wait_for_server(page, client, [("Milch", 1)])
    expect(row(page, "Milch")).to_have_class(re.compile(r"\bdone\b"))
    no_connection(page)
    fill_storage(page)
    page.click("[aria-label='Erledigte entfernen']")
    expect(page.locator("#toast")).to_contain_text(f"1 Artikel entfernt. {ONLY_HERE}")
    expect(row(page, "Milch")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(row(page, "Milch")).to_have_count(1)
    connection_back(page)
    expect(page.locator(".off")).to_have_count(0)
    wait_for_server(page, client, [("Milch", 1)])


def test_the_cached_list_makes_room_for_a_change(open_page, client):
    """The server has the list, so it leaves the storage first: the change is on the phone also after the app was
    closed, and nothing speaks of the storage. The open page goes on with its list."""
    context = open_page.new_context()
    page = open_list(open_page, client, context, items=("Milch", "Eier"))
    no_connection(page)
    fill_storage(page, 0)
    add_to_list(page, "Brot")
    page.locator("#n").blur()
    expect(page.locator(".off")).to_contain_text("Änderungen werden auf dem Handy gespeichert.")
    expect(page.locator("#toast")).not_to_be_visible()
    expect(row(page, "Eier")).to_have_count(1)
    assert [op["name"] for op in stored_queue(page)] == ["Brot"]
    page.close()
    page = open_page(context)
    wait_for_server(page, client, [("Brot", 0), ("Eier", 0), ("Milch", 0)])


def test_the_storage_has_room_again(open_page, client):
    """What was only in the page is stored with the next try to send, and the status line stops warning."""
    page = open_list(open_page, client)
    no_connection(page)
    fill_storage(page)
    tick(page, "Milch")
    expect(page.locator(".off")).to_contain_text(STORAGE_FULL)
    assert stored_queue(page) == []
    page.evaluate("() => { Storage.prototype.setItem = window.setItem; }")
    expect(page.locator(".off")).to_contain_text("Änderungen werden auf dem Handy gespeichert.", timeout=8000)
    assert [op["name"] for op in stored_queue(page)] == ["Milch"]


def test_a_stored_change_is_sent_once_when_the_storage_takes_nothing_any_more(open_page, client):
    """A sent change that can't be taken off the stored queue isn't sent again, not even after a reload."""
    page = open_list(open_page, client)
    no_connection(page)
    add_to_list(page, "Brot")
    add_to_list(page, "Käse")
    page.locator("#n").blur()
    expect(page.locator(".off")).to_contain_text("2 Änderungen warten")
    fill_storage(page)
    sent = sent_changes(page)
    connection_back(page)
    expect(page.locator(".off")).to_have_count(0)
    page.reload()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert sent == [("shopping", "Brot", None), ("shopping", "Käse", None)]
    assert on_server(client) == [("Brot", 0), ("Käse", 0), ("Milch", 0)]


def test_a_refused_change_with_a_full_storage_says_so(open_page, client):
    """„Nicht gespeichert“ stays; the success toast that waited for the answer doesn't cover it."""
    page = open_list(open_page, client)
    fill_storage(page)
    page.route("**/api/shopping/check", lambda route: route.fulfill(status=400, json={"detail": "Abgelehnt."}))
    tick(page, "Milch")
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert („Milch“): Abgelehnt.")
    page.wait_for_timeout(300)
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert („Milch“): Abgelehnt.")
    expect(row(page, "Milch")).not_to_have_class(re.compile(r"\bdone\b"))


def test_a_failing_change_is_given_up_with_a_full_storage(open_page, client):
    """The tries are counted although they can't be stored."""
    page = open_list(open_page, client)
    fill_storage(page)
    page.route("**/api/shopping/check", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    sent = sent_changes(page)
    tick(page, "Milch")
    expect(page.locator("#toast")).to_contain_text(ONLY_HERE)
    for _ in range(4):
        with page.expect_response("**/api/shopping/check"):
            page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_timeout(100)
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert")
    page.evaluate("window.dispatchEvent(new Event('online'))")
    page.wait_for_timeout(500)
    assert len(sent) == 5


def two_tabs_without_connection(open_page, client):
    context = open_page.new_context()
    tabs = [open_list(open_page, client, context) for _ in range(2)]
    for pg in tabs:
        no_connection(pg)
    return tabs


@pytest.mark.parametrize("full", ["first", "both"])
@pytest.mark.parametrize("sender", ["first", "second"])
def test_two_tabs_send_a_change_only_one_page_has_in_order(open_page, client, full, sender):
    """The first tab's tick is only in its page, the second one takes it back later: whichever tab sends, the
    tick goes out before, once, and the later change counts."""
    one, two = two_tabs_without_connection(open_page, client)
    fill_storage(one)
    if full == "both":
        fill_storage(two)
    tick(one, "Milch")
    expect(one.locator("#toast")).to_contain_text(ONLY_HERE)
    wait_for_waiting(two, ["Milch"])
    two.evaluate("window.dispatchEvent(new Event('online'))")  # a try to send: the tab draws what it knows
    expect(row(two, "Milch")).to_have_class(re.compile(r"\bdone\b"), timeout=8000)
    row(two, "Milch").locator("input").uncheck()
    wait_for_waiting(one, ["Milch", "Milch"])
    sent = [sent_changes(one), sent_changes(two)]
    first, second = (one, two) if sender == "first" else (two, one)
    connection_back(first)
    wait_for_waiting(first, [])
    wait_for_waiting(second, [])
    connection_back(second)
    second.wait_for_timeout(500)
    assert sent[first is two] == [("shopping/check", "Milch", True), ("shopping/check", "Milch", False)]
    assert sent[second is two] == []
    assert on_server(client) == [("Milch", 0)]


def test_two_tabs_back_online_at_once_send_each_change_once(open_page, client):
    one, two = two_tabs_without_connection(open_page, client)
    for pg in (one, two):
        fill_storage(pg)
    add_to_list(one, "Brot")
    wait_for_waiting(two, ["Brot"])
    add_to_list(two, "Käse")
    wait_for_waiting(one, ["Brot", "Käse"])
    sent_one, sent_two = sent_changes(one), sent_changes(two)
    for pg in (one, two):
        pg.unroute("**/api/**")
    for pg in (one, two):
        pg.evaluate("window.dispatchEvent(new Event('online'))")
    for pg in (one, two):
        wait_for_waiting(pg, [])
    one.wait_for_timeout(500)
    assert sorted(sent_one + sent_two) == [("shopping", "Brot", None), ("shopping", "Käse", None)]
    assert on_server(client) == [("Brot", 0), ("Käse", 0), ("Milch", 0)]


def times_added(name):
    return db.q("SELECT count FROM manual_history WHERE name=?", name)[0]["count"]


def test_two_tabs_over_http_add_a_waiting_item_once(open_page, client):
    """BUG-135: without Web Locks both send the queue at once."""
    context = open_page.new_context()
    context.add_init_script("Object.defineProperty(navigator, 'locks', { value: undefined })")
    tabs = [open_list(open_page, client, context) for _ in range(2)]
    held = []
    for pg in tabs:
        pg.route("**/api/shopping", lambda route: held.append(route) if route.request.method == "POST" else route.fallback())
        no_connection(pg)
    add_to_list(tabs[0], "Brot")
    for pg in tabs:
        wait_for_waiting(pg, ["Brot"])
        connection_back(pg)
    while len(held) < 2:
        tabs[0].wait_for_timeout(20)
    for route in held:
        route.continue_()
    for pg in tabs:
        wait_for_waiting(pg, [])
        expect(row(pg, "Brot")).to_have_count(1)
    assert on_server(client) == [("Brot", 0), ("Milch", 0)]
    assert times_added("Brot") == 1


def test_a_tab_opened_later_learns_of_a_change_only_the_other_page_has(open_page, client):
    """It would send its own later change first, and it still sends the first tab's when that one is closed."""
    context = open_page.new_context()
    one = open_list(open_page, client, context)
    no_connection(one)
    fill_storage(one)
    tick(one, "Milch")
    expect(one.locator("#toast")).to_contain_text(ONLY_HERE)
    two = open_page(context)
    wait_for_server(two, client, [("Milch", 0)])
    sent = sent_changes(two)
    wait_for_waiting(two, ["Milch"])
    one.close()
    two.click("nav >> text=Einkaufsliste")
    wait_for_server(two, client, [("Milch", 1)])
    wait_for_waiting(two, [])
    assert sent == [("shopping/check", "Milch", True)]


def test_the_other_tab_keeps_its_list_when_it_makes_room_for_a_change(open_page, client):
    """The cached list leaves the storage both tabs share, not the page of the other one."""
    one, two = two_tabs_without_connection(open_page, client)
    fill_storage(one)
    add_to_list(one, "Brot")
    wait_for_waiting(two, ["Brot"])
    assert two.evaluate("localStorage['meal_planner.shop']") is None
    two.evaluate("window.dispatchEvent(new Event('online'))")
    expect(row(two, "Brot")).to_have_count(1, timeout=8000)
    expect(row(two, "Milch")).to_have_count(1)


def test_changes_queued_by_the_version_before_are_sent_in_order(open_page, client):
    """They have no id and no time yet; the storage may be full then, too."""
    page = open_list(open_page, client)
    no_connection(page)
    page.evaluate("""localStorage['meal_planner.queue'] = JSON.stringify([
      {k: 'check', name: 'Milch', unit: null, checked: true}, {k: 'check', name: 'Milch', unit: null, checked: false},
      {k: 'check', name: 'Milch', unit: null, checked: true}])""")
    fill_storage(page)
    sent = sent_changes(page)
    connection_back(page)
    wait_for_waiting(page, [])
    assert [checked for *_, checked in sent] == [True, False, True]
    assert on_server(client) == [("Milch", 1)]


def list_in_an_iframe(open_page, client, base_url):
    """The shopping list as Home Assistant shows it: in an iframe that is removed when the add-on is left."""
    for name in ("Milch", "Eier"):
        client.post("/api/shopping", json={"name": name})
    page = open_page()
    page.goto(base_url + "api/health")  # not a routed page: a request Playwright intercepts dies with the page
    page.evaluate("""() => new Promise((loaded) => {
      const app = Object.assign(document.createElement('iframe'), { src: '../', style: 'width:380px; height:780px', onload: loaded });
      document.body.replaceChildren(app);
    })""")
    app = page.frames[1]
    app.click("nav >> text=Einkaufsliste")
    expect(row(app, "Milch")).to_have_count(1)
    page.wait_for_load_state("networkidle")
    return page, app


def leave(page, how):
    if how == "iframe":
        page.evaluate("document.querySelector('iframe').remove()")
    else:
        page.goto("about:blank")


@pytest.mark.parametrize("how", ["iframe", "navigate"])
def test_ticks_only_the_page_has_are_sent_when_it_is_left(open_page, client, base_url, how):
    """BUG-130: with a full storage a tick made right before (it still stays in place) would be lost with the page."""
    page, app = list_in_an_iframe(open_page, client, base_url)
    app.evaluate("localStorage.removeItem('meal_planner.shop')")
    fill_storage(app)
    tick(app, "Milch")
    tick(app, "Eier")
    leave(page, how)
    wait_for_server(page, client, [("Eier", 1), ("Milch", 1)])


@pytest.mark.parametrize("locks", [True, False], ids=["locks", "no locks"])
@pytest.mark.parametrize("storage", ["normal", "full"])
def test_a_tick_right_before_the_tab_is_closed_is_sent(open_page, client, storage, locks):
    """BUG-130: the tick still stays in place; it doesn't wait for the app to be opened again. With a full storage an
    item just added goes out, too."""
    context = open_page.new_context()
    if not locks:  # as over plain HTTP
        context.add_init_script("Object.defineProperty(navigator, 'locks', { value: undefined })")
    page = open_list(open_page, client, context, items=("Milch", "Eier"))
    context.new_page()  # the browser goes on
    if storage == "full":
        page.evaluate("localStorage.removeItem('meal_planner.shop')")
        fill_storage(page)
        page.evaluate("""async () => {  // only made, not on its way yet
          (await import('./js/shopping-store.js')).enqueue({ k: 'add', name: 'Brot' });
        }""")
    tick(page, "Milch")
    assert ("Milch", 1) not in on_server(client)
    page.close()
    wait_for_server(context.pages[0], client, [("Brot", 0)] * (storage == "full") + [("Eier", 0), ("Milch", 1)])
    context.pages[0].wait_for_timeout(500)  # nothing goes out twice
    assert on_server(client) == [("Brot", 0)] * (storage == "full") + [("Eier", 0), ("Milch", 1)]


def hold_the_queue(app):
    """The app's changes wait from now on, as for the lock another page has."""
    app.evaluate("() => { navigator.locks.request('meal_planner.flush', () => new Promise(() => {})); }")


def test_changes_only_the_page_has_dont_wait_when_it_is_left(open_page, client, base_url):
    """BUG-130: with a full storage those that wait for their turn go out, once."""
    page, app = list_in_an_iframe(open_page, client, base_url)
    hold_the_queue(app)
    fill_storage(app)
    add_to_list(app, "Brot")
    tick(app, "Milch")
    wait_for_waiting(app, ["Brot", "Milch"])
    page.wait_for_timeout(300)
    assert on_server(client) == [("Eier", 0), ("Milch", 0)]
    leave(page, "iframe")
    wait_for_server(page, client, [("Brot", 0), ("Eier", 0), ("Milch", 1)])
    page.goto(base_url)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    assert on_server(client) == [("Brot", 0), ("Eier", 0), ("Milch", 1)]


def tick_and_clear(app):
    tick(app, "Milch")
    wait_for_waiting(app, ["Milch"])
    app.click("[aria-label='Erledigte entfernen']")
    wait_for_waiting(app, ["Milch", None])


def clear_then_tick(app):
    tick_and_clear(app)
    tick(app, "Eier")


def clear_and_undo(app):
    tick_and_clear(app)
    app.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_waiting(app, ["Milch", None, None])


def tick_and_untick(app):
    tick(app, "Milch")
    wait_for_waiting(app, ["Milch"])
    row(app, "Milch").locator("input").uncheck()


def add_and_tick(app):
    add_to_list(app, "Brot")
    tick(app, "Brot")


LEFT_WITH = {  # what is done before the page is left, the list after the app was opened again
    "cleared, then a tick": (clear_then_tick, [("Eier", 1)]),
    "cleared and undone": (clear_and_undo, [("Eier", 0), ("Milch", 1)]),
    "ticked and unticked": (tick_and_untick, [("Eier", 0), ("Milch", 0)]),
    "added and ticked": (add_and_tick, [("Brot", 1), ("Eier", 0), ("Milch", 0)]),
}


@pytest.mark.parametrize("last", LEFT_WITH)
def test_stored_changes_keep_their_order_when_the_page_is_left(open_page, client, base_url, last):
    """BUG-130: they aren't lost, so none is sent ahead of the others; all go out when the app is opened again."""
    page, app = list_in_an_iframe(open_page, client, base_url)
    hold_the_queue(app)
    steps, then = LEFT_WITH[last]
    steps(app)
    leave(page, "iframe")
    page.wait_for_timeout(500)
    assert on_server(client) == [("Eier", 0), ("Milch", 0)]
    page.goto(base_url)
    wait_for_server(page, client, then)
    page.wait_for_function("() => !JSON.parse(localStorage['meal_planner.queue'] || '[]').length")
    assert on_server(client) == then


@pytest.mark.parametrize("held", [False, True], ids=["free", "waiting"])
@pytest.mark.parametrize("how", ["iframe", "navigate"])
def test_ticks_made_right_before_the_page_is_left_arrive_at_once(open_page, client, base_url, how, held):
    """BUG-138: not only when the app is opened again. held: the usual sending doesn't get its turn before."""
    page, app = list_in_an_iframe(open_page, client, base_url)
    if held:
        hold_the_queue(app)
    tick(app, "Milch")
    tick(app, "Eier")
    leave(page, how)
    wait_for_server(page, client, [("Eier", 1), ("Milch", 1)])
    page.goto(base_url)  # there they go out again, as the page didn't see the answer
    page.wait_for_function("() => !JSON.parse(localStorage['meal_planner.queue'] || '[]').length")
    assert on_server(client) == [("Eier", 1), ("Milch", 1)]


@pytest.mark.parametrize("other", ["unticks", "clears and adds again"])
def test_a_tick_sent_on_leaving_does_not_come_back(open_page, client, base_url, other):
    """BUG-138: the page is gone before the answer, so the tick is sent again at the next opening. What another phone
    did in between stays."""
    page, app = list_in_an_iframe(open_page, client, base_url)
    hold_the_queue(app)
    tick(app, "Milch")
    leave(page, "iframe")
    wait_for_server(page, client, [("Eier", 0), ("Milch", 1)])
    assert [op["name"] for op in stored_queue(page)] == ["Milch"]
    if other == "unticks":
        client.post("/api/shopping/check", json={"name": "Milch", "unit": None, "checked": False})
    else:
        client.post("/api/shopping/clear", json={"items": [{"name": "Milch"}]})
        client.post("/api/shopping", json={"name": "Milch"})
    page.goto(base_url)
    page.wait_for_function("() => !JSON.parse(localStorage['meal_planner.queue'] || '[]').length")
    assert on_server(client) == [("Eier", 0), ("Milch", 0)]
    page.click("nav >> text=Einkaufsliste")
    expect(row(page, "Milch")).to_have_count(1)
    expect(row(page, "Milch")).not_to_have_class(re.compile(r"\bdone\b"))


def page_hidden(page):
    """The page is left (pagehide), but goes on here, so what it does then can be seen: the names of what it sends
    with keepalive."""
    return page.evaluate("""() => {
      const sent = [], send = window.fetch;
      window.fetch = (path, options) => {
        if (options?.keepalive) sent.push(JSON.parse(options.body).name);
        return send(path, options);
      };
      window.dispatchEvent(new PageTransitionEvent('pagehide', { persisted: true }));
      window.fetch = send;
      return sent;
    }""")


@pytest.mark.parametrize("answer", ["arrives", "is lost"])
def test_a_tick_sent_on_leaving_waits_until_its_answer_is_known(open_page, client, answer):
    page = paused_list(open_page, client, ("Eier", "Milch"))
    hold_the_queue(page)
    held = []
    page.route("**/api/shopping/check", held.append)
    tick(page, "Milch")
    assert page_hidden(page) == ["Milch"]
    while not held:
        page.wait_for_load_state()
        page.evaluate("0")
    assert [op["name"] for op in stored_queue(page)] == ["Milch"]
    if answer == "arrives":
        held[0].continue_()
        wait_for_waiting(page, [])
    else:
        with page.expect_event("requestfailed"):
            held[0].abort()
        assert waiting_names(page) == ["Milch"]
        page.unroute("**/api/shopping/check")
        page.reload()
        wait_for_waiting(page, [])
    assert on_server(client) == [("Eier", 0), ("Milch", 1)]


@pytest.mark.parametrize("storage", ["normal", "full"])
def test_an_item_whose_answer_the_page_never_saw_is_added_once(open_page, client, storage):
    """BUG-135: the page is left in between. Stored, the item goes out again with the next opening; with a full storage
    at once, as it would be lost with the page."""
    page = open_list(open_page, client)
    if storage == "full":
        fill_storage(page)
    arrived = []

    def without_answer(route):
        if route.request.method != "POST":
            return route.fallback()
        return arrived.append(route.fetch())  # the server has it, the page doesn't know
    page.route("**/api/shopping", without_answer)
    add_to_list(page, "Brot")
    while not arrived:
        page.wait_for_timeout(20)
    page.unroute("**/api/shopping")
    if storage == "full":
        assert page_hidden(page) == ["Brot"]
    else:
        assert [op["name"] for op in stored_queue(page)] == ["Brot"]
        page.reload()
    wait_for_waiting(page, [])
    assert on_server(client) == [("Brot", 0), ("Milch", 0)]
    assert times_added("Brot") == 1


def test_a_tick_behind_an_added_item_stays_queued_on_leaving(open_page, client):
    """BUG-138: a tick isn't sent ahead of another change, and an added item that is on its way isn't sent again."""
    page = paused_list(open_page, client, ("Eier", "Milch"))
    sent = sent_changes(page)
    held = []
    page.route("**/api/shopping", lambda route: held.append(route) if route.request.method == "POST" else route.fallback())
    with page.expect_request(lambda r: r.method == "POST"):
        add_to_list(page, "Brot")
    tick(page, "Milch")
    assert page_hidden(page) == []
    assert [op["name"] for op in stored_queue(page)] == ["Brot", "Milch"]
    held[0].continue_()
    wait_for_waiting(page, [])
    assert sent == [("shopping", "Brot", None), ("shopping/check", "Milch", True)]
    assert on_server(client) == [("Brot", 0), ("Eier", 0), ("Milch", 1)]


def test_a_tick_behind_another_one_of_the_item_stays_queued_on_leaving(open_page, client):
    """BUG-138: sent ahead, the older one would follow and count."""
    page = paused_list(open_page, client, ("Eier", "Milch"))
    hold_the_queue(page)
    tick(page, "Milch")
    page.clock.run_for(600)
    wait_for_waiting(page, ["Milch"])
    row(page, "Milch").locator("input").uncheck()
    wait_for_waiting(page, ["Milch", "Milch"])
    tick(page, "Eier")
    assert page_hidden(page) == ["Eier"]
    page.reload()
    wait_for_waiting(page, [])
    assert on_server(client) == [("Eier", 1), ("Milch", 0)]


@pytest.mark.parametrize("storage", ["normal", "full"])
def test_the_app_goes_on_when_the_page_comes_back(open_page, client, storage):
    """BUG-130: from the browser's back/forward cache: what waits goes out in its order, nothing twice."""
    page = open_list(open_page, client, items=("Milch", "Eier"))
    if storage == "full":
        fill_storage(page)
    sent = sent_changes(page)
    tick(page, "Milch")
    page.evaluate("""() => { for (const type of ['pagehide', 'pageshow'])
      window.dispatchEvent(new PageTransitionEvent(type, { persisted: true })); }""")
    wait_for_server(page, client, [("Eier", 0), ("Milch", 1)])
    tick(page, "Eier")
    wait_for_server(page, client, [("Eier", 1), ("Milch", 1)])
    page.wait_for_timeout(500)
    assert sent == [("shopping/check", "Milch", True), ("shopping/check", "Eier", True)]


@pytest.mark.parametrize("channel", ["undefined", "class { constructor() { throw new DOMException('no', 'SecurityError'); } }"],
                         ids=["missing", "throws"])
def test_the_app_works_without_a_broadcast_channel(open_page, client, channel):
    """BUG-130: the page then can't tell other tabs, but starts and sends, also with a full storage."""
    context = open_page.new_context()
    context.add_init_script(f"window.BroadcastChannel = {channel};")
    page = open_list(open_page, client, context)
    fill_storage(page)
    tick(page, "Milch")
    wait_for_server(page, client, [("Milch", 1)])
    expect(page.locator(".off")).to_have_count(0)


# --- Collections -------------------------------------------------------------------------

def test_collections_grid_search_rename_delete(open_page, client):
    for title, coll, ing in [("Linsensuppe", "Mittag", "Rote Linsen"), ("Caesar Salad", "Mittag", "Hähnchen"),
                             ("Flammkuchen", "Abends", "Speck"), ("Shakshuka", "", "Eier")]:
        seed_recipe(client, title, coll, [{"name": ing, "amount": 1, "unit": "Stk."}])
    pg = open_page()  # starts on the collections
    expect(pg.locator(".tile b")).to_have_text(["Alle Rezepte", "Unsortiert", "Mittag", "Abends"])
    expect(pg.locator(".tile", has_text="Mittag")).to_contain_text("2 Rezepte")

    pg.fill("#q", "hähnchen")
    expect(pg.locator("#rv .card b")).to_have_count(1)
    expect(pg.locator("#rv .card b")).to_contain_text("Caesar Salad")
    assert pg.evaluate("document.activeElement.id") == "q"
    pg.fill("#q", "xyz")
    expect(pg.locator("#rv")).to_have_text("Keine Rezepte gefunden.")
    pg.fill("#q", "")

    pg.locator(".tile", has_text="Mittag").click()
    expect(pg.locator("#app h2")).to_have_text("Mittag")
    expect(pg.locator(".card")).to_have_count(2)
    pg.click("[aria-label='Sammlung bearbeiten']")
    pg.click("dialog >> text=Umbenennen")
    pg.fill("#cn", "Mittagessen")
    pg.press("#cn", "Enter")
    expect(pg.locator("#app h2")).to_have_text("Mittagessen")

    pg.click("[aria-label=Zurück]")
    pg.click("text=Sammlung erstellen")
    pg.fill("#cn", "abends")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#cm")).to_have_text("Die Sammlung „Abends“ gibt es schon")
    pg.fill("#cn", "Frühstück")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#app h2")).to_have_text("Frühstück")
    pg.click("[aria-label='Rezept hinzufügen']")
    expect(pg.locator("#k")).to_have_value("Frühstück")
    pg.click("dialog >> text=Abbrechen")

    pg.click("[aria-label=Zurück]")
    pg.locator(".tile", has_text="Abends").click()
    pg.click("[aria-label='Sammlung bearbeiten']")
    pg.click("#dlg >> text=Löschen")
    expect(pg.locator("#ask p")).to_have_text("Sammlung „Abends“ löschen? 1 Rezept wird nach „Unsortiert“ verschoben.")
    pg.click("#ask >> text=Abbrechen")
    expect(pg.locator(".tile b")).to_have_count(0)  # still in the collection view
    pg.click("#dlg >> text=Löschen")
    pg.click("#ask button >> text=Löschen")
    expect(pg.locator(".tile b")).to_have_text(["Alle Rezepte", "Unsortiert", "Mittagessen", "Frühstück"])
    expect(pg.locator("#toast")).to_have_text("Sammlung gelöscht")


# --- Ingredients page ----------------------------------------------------------------------

def test_merge_and_rename_ingredients(open_page, client):
    ing = lambda name: {"name": name, "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"}
    seed_recipe(client, "Pasta", ingredients=[ing("Knoblauch"), ing("Lauchzwiebeln")])
    seed_recipe(client, "Curry", ingredients=[ing("Knoblauch"), ing("Ingwer")])
    seed_recipe(client, "Suppe", ingredients=[ing("Knoblauchzehen")])
    names = lambda: sorted(i["name"] for i in client.get("/api/ingredients").json())

    pg = open_page()
    more(pg, "Zutaten und Vorrat")
    expect(pg.locator("#app h2")).to_have_text("Zutaten")
    expect(pg.locator("nav .on")).to_have_text("Sammlungen")
    expect(pg.locator("#il .row span")).to_have_text(
        ["Ingwer · in 1 Rezept", "Knoblauch · in 2 Rezepten", "Knoblauchzehen · in 1 Rezept", "Lauchzwiebeln · in 1 Rezept"])
    expect(pg.locator("#ia button")).to_have_count(0)

    pg.fill("#iq", "knob")
    expect(pg.locator("#il .row")).to_have_count(2)
    assert pg.evaluate("document.activeElement.id") == "iq"
    for name in ("Knoblauch", "Knoblauchzehen"):
        pg.locator("#il .row", has_text=name).first.locator("input").check()
    expect(pg.locator("#ia button").last).to_have_text("2 zusammenführen")
    pg.click("#ia >> text=2 zusammenführen")
    expect(pg.locator("#mt")).to_have_value("Knoblauch")  # most used is the default
    pg.click("dialog button >> text=Zusammenführen")
    expect(pg.locator("#dlg")).to_contain_text("„Knoblauch“ in 3 Rezepten angepasst.")
    pg.click("dialog >> text=OK")
    assert names() == ["Ingwer", "Knoblauch", "Lauchzwiebeln"]
    expect(pg.locator("#iq")).to_have_value("")

    pg.locator("#il .row", has_text="Lauchzwiebeln").locator("input").check()
    pg.click("#ia >> text=Umbenennen")
    expect(pg.locator("#mt-new")).to_have_value("Lauchzwiebeln")
    pg.fill("#mt-new", "")
    pg.click("dialog button >> text=Umbenennen")
    expect(pg.locator("#me")).to_have_text("Bitte einen Namen eingeben.")
    pg.fill("#mt-new", "Frühlingszwiebel")
    pg.click("dialog button >> text=Umbenennen")
    expect(pg.locator("#dlg")).to_contain_text("„Frühlingszwiebel“ in 1 Rezept angepasst.")
    pg.click("dialog >> text=OK")
    assert names() == ["Frühlingszwiebel", "Ingwer", "Knoblauch"]

    pg.click("[aria-label=Zurück]")
    expect(pg.locator("#app h2")).to_have_text("Sammlungen")


def test_merge_into_a_different_name(open_page, client):
    ing = lambda name: {"name": name, "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"}
    seed_recipe(client, "Salat", ingredients=[ing("Lauchzwiebel"), ing("Lauchzwiebeln"), ing("Gurke")])
    pg = open_page()
    more(pg, "Zutaten und Vorrat")
    for name in ("Lauchzwiebel", "Lauchzwiebeln"):
        pg.locator("#il .row", has_text=name).first.locator("input").check()
    pg.click("#ia >> text=2 zusammenführen")
    expect(pg.locator("#mt-new")).to_be_hidden()
    pg.select_option("#mt", label="Anderer Name …")
    expect(pg.locator("#mt-new")).to_be_focused()
    pg.fill("#mt-new", "Frühlingszwiebel")
    pg.click("dialog button >> text=Zusammenführen")
    expect(pg.locator("#dlg")).to_contain_text("„Frühlingszwiebel“ in 1 Rezept angepasst.")
    assert sorted(i["name"] for i in client.get("/api/ingredients").json()) == ["Frühlingszwiebel", "Gurke"]


# --- Rating --------------------------------------------------------------------------------

def test_rate_recipe_in_detail_and_see_it_on_the_card(open_page, client):
    rid = seed_recipe(client, "Linsensuppe")
    rating = lambda: client.get(f"/api/recipes/{rid}").json()["rating"]
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    expect(pg.locator(".card .rating")).to_have_count(0)
    pg.locator(".card", has_text="Linsensuppe").click()
    expect(pg.locator(".stars button.on")).to_have_count(0)

    pg.locator(".stars button").nth(3).click()
    expect(pg.locator(".stars button.on")).to_have_count(4)
    assert rating() == 4
    expect(pg.locator(".card .rating")).to_have_attribute("aria-label", "4 von 5 Sternen")
    expect(pg.locator(".card .rating svg")).to_have_count(4)

    pg.locator(".stars button").nth(1).click()
    expect(pg.locator(".stars button.on")).to_have_count(2)
    pg.locator(".stars button").nth(1).click()  # same rating again removes it
    expect(pg.locator(".stars button.on")).to_have_count(0)
    assert rating() is None
    pg.click("dialog [aria-label=Schließen]")
    expect(pg.locator(".card .rating")).to_have_count(0)


def test_rate_recipe_from_the_planner(open_page, client):
    rid = seed_recipe(client, "Linsensuppe", servings=2)
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid, "servings": 4})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.locator(".card", has_text="Linsensuppe").click()
    pg.locator(".stars button").nth(4).click()
    expect(pg.locator(".stars button.on")).to_have_count(5)
    expect(pg.locator("dialog .chips")).to_contain_text("4 Portionen")  # still the planned servings
    assert client.get(f"/api/recipes/{rid}").json()["rating"] == 5


# --- Home Assistant theme (decision 0019) ---------------------------------------------------

HA_PAGE = """<!doctype html><html style="--primary-color: rgb(255, 87, 34); --primary-background-color: #111111;
  --card-background-color: #1c1c1c; --primary-text-color: #e1e1e1">
<body><iframe src="./" style="width:390px;height:700px"></iframe></body></html>"""


def test_follows_home_assistant_theme(open_page, base_url):
    """Inside HA's ingress iframe the app copies HA's theme variables and follows later changes."""
    pg = open_page()
    pg.route(base_url + "ha-frame", lambda route: route.fulfill(content_type="text/html", body=HA_PAGE))
    pg.goto(base_url + "ha-frame")
    app = pg.frame_locator("iframe")
    expect(app.locator("nav button.on")).to_have_text("Sammlungen")
    html = app.locator("html")
    expect(html).to_have_attribute("data-theme", "dark")
    expect(app.locator("nav button.on")).to_have_css("color", "rgb(255, 87, 34)")
    expect(app.locator("body")).to_have_css("background-color", "rgb(17, 17, 17)")

    # HA switches to a light theme with another primary color.
    pg.evaluate("""() => {
      const s = document.documentElement.style;
      s.setProperty('--primary-color', 'rgb(0, 150, 136)');
      s.setProperty('--primary-background-color', '#fafafa');
    }""")
    expect(html).to_have_attribute("data-theme", "light")
    expect(app.locator("nav button.on")).to_have_css("color", "rgb(0, 150, 136)")
    expect(app.locator("body")).to_have_css("background-color", "rgb(250, 250, 250)")


HA_APP_PAGE = """<!doctype html><html style="--primary-color: #03a9f4; --safe-area-inset-top: 20px; --safe-area-inset-bottom: 34px">
<body style="margin: 0"><iframe src="./" style="position: fixed; left: 0; right: 0; bottom: 0; top: 56px;
  width: 100%; height: calc(100% - 56px); border: 0"></iframe></body></html>"""


def test_nav_keeps_clear_of_the_home_indicator_inside_home_assistant(open_page, base_url):
    """env() is 0 inside the ingress iframe: the app takes the safe areas from HA's page, as far as
    the frame overlaps them (here the bottom inset, but not the top one, which HA's toolbar covers)."""
    pg = open_page()
    pg.route(base_url + "ha-app", lambda route: route.fulfill(content_type="text/html", body=HA_APP_PAGE))
    pg.goto(base_url + "ha-app")
    app = pg.frame_locator("iframe")
    expect(app.locator("nav")).to_have_css("padding-bottom", "34px")
    html = app.locator("html")
    assert html.evaluate("el => getComputedStyle(el).getPropertyValue('--safe-top')").strip() == "0px"


def test_default_theme_outside_home_assistant(open_page):
    pg = open_page()
    expect(pg.locator("nav button.on")).to_have_css("color", "rgb(3, 169, 244)")  # HA's default primary
    expect(pg.locator("html")).not_to_have_attribute("data-theme", re.compile("."))


def test_delete_recipe_from_editor(open_page, client):
    seed_recipe(client, "Linsensuppe", collection="Mittag")
    pg = open_page()
    pg.locator(".tile", has_text="Mittag").click()
    expect(pg.locator(".card .ph")).to_have_text("L")  # no picture: first letter
    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.click("#dlg .actions >> text=Löschen")
    expect(pg.locator("#ask p")).to_contain_text("„Linsensuppe“ löschen?")
    pg.click("#ask button >> text=Abbrechen")
    pg.click("dialog >> text=Abbrechen")  # editor back to the recipe
    expect(pg.locator("dialog h3")).to_have_text("Linsensuppe")
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.click("#dlg .actions >> text=Löschen")
    pg.click("#ask button >> text=Löschen")
    expect(pg.locator("#toast")).to_have_text("Rezept gelöscht")
    expect(pg.locator("#dlg")).not_to_be_visible()
    assert client.get("/api/recipes").json() == []


def test_put_recipe_on_list_from_detail(open_page, client):
    seed_recipe(client, "Linsensuppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Einkaufsliste")
    pg.click("dialog button >> text=Auf die Liste")
    expect(pg.locator("#toast")).to_contain_text("Auf der Einkaufsliste")
    pg.click("#toast >> text=Ansehen")
    expect(pg.locator("details summary")).to_have_text("Für 1 Rezept")


def png(width=40, height=30):
    """A small red PNG, built by hand (no image library needed)."""
    import struct
    import zlib
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def test_own_photo_for_a_recipe(open_page, client):
    rid = seed_recipe(client, "Linsensuppe", collection="Mittag")
    pg = open_page()
    pg.locator(".tile", has_text="Mittag").click()
    pg.locator(".card").click()
    expect(pg.locator(".hero .ph")).to_have_text("L")
    pg.click("dialog [aria-label=Bearbeiten]")
    remove = pg.locator("dialog .photo button", has_text="Entfernen")
    expect(pg.locator(".photo-preview")).to_have_count(0)  # no stand-in picture
    expect(remove).to_have_count(0)
    pg.set_input_files("dialog .photo input[type=file]", files=[{"name": "suppe.png", "mimeType": "image/png", "buffer": png()}])
    expect(pg.locator(".photo-preview")).to_have_attribute("src", re.compile("^blob:"))
    expect(remove).to_be_visible()
    pg.click("#dlg .actions >> text=Speichern")

    expect(pg.locator(".hero img")).to_have_attribute("src", re.compile(rf"^thumbs/{rid}\.jpg\?v=\d+$"))
    with open(f"{config.THUMBS}/{rid}.jpg", "rb") as f:
        assert f.read(3) == b"\xff\xd8\xff"  # converted to JPEG in the browser
    pg.click("dialog [aria-label=Schließen]")
    expect(pg.locator(".card img")).to_have_count(1)

    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.click("dialog .photo >> text=Entfernen")
    expect(pg.locator(".photo-preview")).to_have_count(0)
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator(".hero .ph")).to_have_text("L")
    assert client.get(f"/api/recipes/{rid}").json()["thumbnail"] is None


def test_sort_and_filter_a_collection(open_page, client):
    ids = {t: seed_recipe(client, t, collection="Mittag") for t in ["Curry", "Auflauf", "Bowl"]}
    client.put(f"/api/recipes/{ids['Curry']}/rating", json={"rating": 3})
    client.put(f"/api/recipes/{ids['Bowl']}/rating", json={"rating": 5})
    for title, days in [("Curry", 2), ("Auflauf", 20)]:
        client.post("/api/plan", json={"day": (date.today() - timedelta(days=days)).isoformat(), "recipe_id": ids[title]})
    pg = open_page()
    pg.locator(".tile", has_text="Mittag").click()
    titles = pg.locator(".card b")
    expect(titles).to_have_text([re.compile("^Bowl"), re.compile("^Auflauf"), re.compile("^Curry")])  # newest first

    pg.select_option("[aria-label=Sortierung]", "az")
    expect(titles).to_have_text([re.compile("^Auflauf"), re.compile("^Bowl"), re.compile("^Curry")])
    pg.select_option("[aria-label=Sortierung]", "rating")
    expect(titles).to_have_text([re.compile("^Bowl"), re.compile("^Curry"), re.compile("^Auflauf")])
    pg.select_option("[aria-label=Sortierung]", "long")
    expect(titles).to_have_text([re.compile("^Auflauf"), re.compile("^Curry"), re.compile("^Bowl")])
    expect(pg.locator(".card small")).to_have_text(["vor 3 Wochen gekocht", re.compile("vor 2 Tagen gekocht"), re.compile("noch nie gekocht")])
    pg.select_option("[aria-label=Sortierung]", "cooked")
    expect(titles).to_have_text([re.compile("^Curry"), re.compile("^Auflauf"), re.compile("^Bowl")])

    pg.click("text=Ab 4 Sternen")
    expect(titles).to_have_text([re.compile("^Bowl")])
    pg.reload()  # remembered on this device
    pg.locator(".tile", has_text="Mittag").click()
    expect(pg.locator("[aria-label=Sortierung]")).to_have_value("cooked")
    expect(titles).to_have_count(1)


def test_guessed_servings_are_flagged_until_checked(open_page, client):
    rid = seed_recipe(client, "Linsensuppe", collection="Mittag")
    db.q("UPDATE recipes SET servings_guessed=1 WHERE id=?", rid)  # as after an import without servings
    pg = open_page()
    pg.locator(".tile", has_text="Mittag").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Portionen geschätzt")  # opens the editor
    expect(pg.locator("dialog .hint")).to_have_text("Nicht im Rezept angegeben, bitte prüfen.")
    pg.fill("#es", "4")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#ecs")).to_have_count(0)  # back on the recipe
    expect(pg.locator("dialog .chips")).to_contain_text("4 Portionen")
    expect(pg.locator("dialog .chip.warn")).to_have_count(0)


def test_ingredient_suggestions(open_page, client):
    ing = lambda name: {"name": name, "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"}
    seed_recipe(client, "Pasta", ingredients=[ing("Zwiebel"), ing("Knoblauch")])
    seed_recipe(client, "Curry", ingredients=[ing("Zwiebel"), ing("Knoblauchzehen")])
    seed_recipe(client, "Suppe", ingredients=[ing("Zwiebeln"), ing("Knoblauch")])
    pg = open_page()
    more(pg, "Zutaten und Vorrat")
    suggestion = pg.locator(".suggestion")
    expect(suggestion).to_have_count(2)
    expect(suggestion.first).to_contain_text("Knoblauch, Knoblauchzehen")

    pg.locator(".suggestion", has_text="Zwiebeln").locator("text=Zusammenführen").click()
    expect(pg.locator("#mt")).to_have_value("Zwiebel")
    pg.click("dialog button >> text=Zusammenführen")
    pg.click("dialog >> text=OK")
    expect(suggestion).to_have_count(1)
    assert "Zwiebeln" not in [i["name"] for i in client.get("/api/ingredients").json()]

    pg.click("[aria-label='Vorschlag ausblenden']")
    expect(suggestion).to_have_count(0)
    pg.reload()
    more(pg, "Zutaten und Vorrat")
    expect(pg.locator("#il .row").first).to_be_visible()
    expect(suggestion).to_have_count(0)  # dismissed stays dismissed on this device


def test_scale_servings_in_recipe_view(open_page, client):
    seed_recipe(client, "Linsensuppe", collection="Mittag", servings=2)  # 500 g Kartoffeln, 200 ml Sahne
    pg = open_page()
    pg.locator(".tile", has_text="Mittag").click()
    pg.locator(".card").click()
    amounts = pg.locator("#ri .amt")
    expect(amounts).to_have_text(["500 g", "", "200 ml"])
    pg.click("dialog [aria-label='Mehr Portionen']")
    pg.click("dialog [aria-label='Mehr Portionen']")
    expect(pg.locator("#rs")).to_have_text("4 Portionen")
    expect(amounts).to_have_text(["1 kg", "", "400 ml"])

    pg.click("dialog >> text=Einplanen")
    expect(pg.locator("#ps")).to_have_value("4")
    pg.click("dialog >> text=Zurück")
    expect(pg.locator("#rs")).to_have_text("4 Portionen")  # kept

    pg.click("dialog button >> text=Einkaufsliste")
    expect(pg.locator("#cl .q")).to_have_text(["1 kg", "", "400 ml"])  # check dialog scaled too
    pg.click("dialog button >> text=Auf die Liste")
    expect(pg.locator("#toast")).to_contain_text("Auf der Einkaufsliste")
    assert client.get("/api/shopping").json()["recipes"][0]["servings"] == 4

    pg.locator(".stars button").nth(2).click()  # re-render after rating keeps the scaled view
    expect(pg.locator("#rs")).to_have_text("4 Portionen")


# --- Check dialog and pantry (decision 0027) ------------------------------------------------

def test_one_serving_reads_1_portion(open_page, client):
    """Recipe list, recipe page and check dialog: "1 Portion", not "1 Portionen"."""
    seed_recipe(client, "Linsensuppe", servings=1)
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    expect(pg.locator(".card small").first).to_contain_text("1 Portion · 3 Zutaten")
    pg.locator(".card").click()
    expect(pg.locator("#rs")).to_have_text("1 Portion")
    pg.click("dialog [aria-label='Mehr Portionen']")
    expect(pg.locator("#rs")).to_have_text("2 Portionen")
    pg.click("dialog [aria-label='Weniger Portionen']")
    expect(pg.locator("#rs")).to_have_text("1 Portion")
    pg.click("dialog button >> text=Einkaufsliste")
    expect(pg.locator("dialog p.mut").first).to_have_text(
        "Linsensuppe · 1 Portion. Was du noch da hast, abwählen: das wird nicht eingekauft.")


def test_one_ingredient_reads_1_zutat(open_page, client):
    """BUG-040: a recipe card with one ingredient read „1 Zutaten“."""
    seed_recipe(client, "Reis", ingredients=[{"name": "Reis", "amount": 200, "unit": "g"}])
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    expect(pg.locator(".card small").first).to_contain_text("2 Portionen · 1 Zutat")
    expect(pg.locator(".card small").first).not_to_contain_text("Zutaten")


def test_untick_ingredients_and_mark_pantry_staples(open_page, client):
    seed_recipe(client, "Linsensuppe")  # Kartoffeln, Salz, Sahne
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog button >> text=Einkaufsliste")
    expect(pg.locator("#cl .ck:checked")).to_have_count(3)
    pg.click("[aria-label='Salz: habe ich immer da']")
    expect(pg.locator("[aria-label='Salz: habe ich immer da']")).to_have_attribute("aria-pressed", "true")
    expect(pg.locator("#cl .row", has_text="Salz").locator(".ck")).not_to_be_checked()
    pg.locator("#cl .row", has_text="Sahne").locator(".ck").uncheck()  # still some in the fridge
    pg.click("dialog button >> text=Auf die Liste")
    pg.click("#toast >> text=Ansehen")

    expect(pg.locator("label.row span:not(.q)")).to_have_text(["Kartoffeln"])
    expect(pg.locator(".notice")).to_have_text("Vorrat prüfen: Salz")
    pg.locator("details summary").click()
    expect(pg.locator(".list-recipe")).to_contain_text("2 Zutaten weggelassen")
    pg.click(".list-recipe >> text=2 Zutaten weggelassen")
    pg.locator("#cl .row", has_text="Sahne").locator(".ck").check()
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("label.row span:not(.q)")).to_have_text(["Kartoffeln", "Sahne"])
    assert client.get("/api/pantry").json() == ["Salz"]

    pg.click("nav >> text=Sammlungen")
    pg.click("[aria-label=Zurück]")  # out of "Alle Rezepte"
    more(pg, "Zutaten und Vorrat")
    expect(pg.locator("#pantry")).to_contain_text("Salz")
    pg.click("[aria-label='Salz entfernen']")
    expect(pg.locator("#pantry")).to_have_count(0)
    assert client.get("/api/pantry").json() == []


# --- Planner: several days, meal prep, move, copy, suggestions (decision 0028) ---------------

def test_meal_prep_from_the_recipe(open_page, client):
    seed_recipe(client, "Chili", servings=4)
    monday = date.today() - timedelta(days=date.today().weekday())
    days = [monday + timedelta(days=7 + d) for d in (0, 1, 2)]  # next week, all inside the 14 days offered
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Einplanen")
    pg.locator("#pd input").first.uncheck()
    for d in days:
        pg.check(f"#pd input[value='{d.isoformat()}']")
    pg.fill("#ps", "6")
    pg.check("#pm")
    expect(pg.locator("#ph")).to_contain_text("Aufgeteilt: Mo 2 · Di 2 · Mi 2")  # no household: shared out evenly
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator("dialog p:not([id])")).to_contain_text("Eingeplant an 3 Tagen ab")
    expect(pg.locator("dialog p:not([id])")).to_contain_text("(Meal Prep)")
    pg.click("dialog >> text=Zum Planer")

    meals = pg.locator(".card.meal")
    expect(meals).to_have_count(3)
    expect(meals.nth(0)).to_contain_text("6 Portionen · Meal Prep")
    expect(meals.nth(1).locator(".leftover")).to_contain_text("Reste vom")
    expect(pg.locator(".cart")).to_have_count(1)  # only the cook day is shopped for
    pg.click("text=Woche auf die Einkaufsliste")
    expect(row(pg, "Kartoffeln")).to_contain_text("750 g")  # 6 of 4 servings


def test_undoing_the_removal_of_a_cook_day_relinks_its_leftovers(open_page, client):
    """BUG-004: "Rückgängig" brings the cook day back with its leftover days, so the week buys the recipe once."""
    rid = seed_recipe(client, "Chili", servings=4)
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    days = [(monday + timedelta(days=d)).isoformat() for d in range(3)]
    cook, *left = client.post("/api/plan", json={"days": days, "recipe_id": rid, "servings": 6, "meal_prep": True}).json()["ids"]
    client.post("/api/shopping/recipes", json={"plan_id": cook})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    meals = pg.locator(".card.meal")
    pg.locator("[aria-label='Chili ändern oder entfernen']").first.click()
    pg.click("dialog >> text=Entfernen")
    expect(meals).to_have_count(2)
    expect(pg.locator(".leftover")).to_have_count(0)
    client.post("/api/shopping/recipes", json={"plan_id": left[0]})  # a former leftover day put on the list meanwhile

    # The last of the requests the undo sends one after another; then the page is drawn (BUG-104).
    with pg.expect_response(lambda r: r.url.endswith("/api/shopping/restore")):
        pg.click("#toast >> text=Rückgängig")
    expect(meals).to_have_count(3)
    expect(meals.nth(0)).to_contain_text("6 Portionen · Meal Prep")
    expect(pg.locator(".leftover")).to_have_text([re.compile("^Reste vom Mo")] * 2)
    entries = [e for e in client.get(f"/api/plan?start={days[0]}&days=7").json() if e["leftover_of"]]
    assert [e["id"] for e in entries] == left  # the leftover days are the same entries
    pg.click("text=Woche auf die Einkaufsliste")
    expect(pg.locator("#toast")).to_contain_text("Alle Rezepte der Woche stehen schon auf der Liste.")
    assert [r["title"] for r in client.get("/api/shopping").json()["recipes"]] == ["Chili"]


def test_undoing_a_removal_brings_back_the_lists_own_servings_and_choice(open_page, client):
    """BUG-088: planned with 2 portions, bought for 4, without Sahne, with Salz (always at home, but ticked). What
    another phone does to the list between „Entfernen“ and „Rückgängig“ stays."""
    client.put("/api/pantry", json={"name": "Salz", "have": True})
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    chili, soup = (client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": rid, "servings": 2}).json()["id"]
                   for rid in (seed_recipe(client, "Chili"), seed_recipe(client, "Suppe", ingredients=ings(("Linsen", 200, "g", "Sonstiges")))))
    lid = client.post("/api/shopping/recipes", json={"plan_id": chili, "excluded": ["Sahne"]}).json()["id"]
    client.put(f"/api/shopping/recipes/{lid}", json={"servings": 4})
    soup_lid = client.post("/api/shopping/recipes", json={"plan_id": soup}).json()["id"]
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("[aria-label='Chili ändern oder entfernen']")
    pg.click("dialog >> text=Entfernen")
    expect(pg.locator(".card.meal")).to_have_count(1)

    client.put(f"/api/shopping/recipes/{soup_lid}", json={"servings": 6})
    client.post("/api/shopping", json={"name": "Brot"})
    for name, unit in (("Brot", None), ("Linsen", "g")):
        client.post("/api/shopping/check", json={"name": name, "unit": unit, "checked": True})
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal", has_text="Chili").locator(".cart.on")).to_have_count(1)
    expect(pg.locator(".card.meal", has_text="Chili")).to_contain_text("2 Portionen")  # the plan's own
    shopping = client.get("/api/shopping").json()
    assert {r["title"]: (r["servings"], r["excluded"]) for r in shopping["recipes"]} == {"Chili": (4, ["sahne"]), "Suppe": (6, [])}
    assert {i["name"]: (i["amount"], i["checked"]) for i in shopping["items"]} == {
        "Kartoffeln": (1000, 0), "Salz": (None, 0), "Linsen": (600, 1), "Brot": (None, 1)}


def test_undoing_a_removal_leaves_a_meal_off_the_list_it_was_taken_from_meanwhile(open_page, client):
    """BUG-088: another phone took the meal off the list after this one loaded the week: the undo doesn't put it back."""
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    pid = client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": seed_recipe(client, "Chili")}).json()["id"]
    lid = client.post("/api/shopping/recipes", json={"plan_id": pid}).json()["id"]
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    expect(pg.locator(".cart.on")).to_have_count(1)
    client.delete(f"/api/shopping/recipes/{lid}")
    pg.click("[aria-label='Chili ändern oder entfernen']")
    pg.click("dialog >> text=Entfernen")
    expect(pg.locator(".card.meal")).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_have_count(1)
    assert client.get("/api/shopping").json()["recipes"] == []


def test_undoing_a_removal_brings_back_the_ticks(open_page, client):
    """BUG-171: what was ticked for the meal is ticked again after „Rückgängig“; what another phone unticked meanwhile
    and what was open stays open."""
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    for title, items in (("Chili", (("Bohnen", 1, "Dose", "Sonstiges"), ("Linsen", 100, "g", "Sonstiges"), ("Mais", 1, "Dose", "Sonstiges"))),
                         ("Suppe", (("Linsen", 200, "g", "Sonstiges"),))):
        rid = seed_recipe(client, title, ingredients=ings(*items))
        pid = client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": rid}).json()["id"]
        client.post("/api/shopping/recipes", json={"plan_id": pid})
    for name, unit in (("Bohnen", "Dose"), ("Linsen", "g")):
        client.post("/api/shopping/check", json={"name": name, "unit": unit, "checked": True})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")

    def undo_after(meanwhile):
        pg.click("[aria-label='Chili ändern oder entfernen']")
        pg.click("dialog >> text=Entfernen")
        expect(pg.locator(".card.meal")).to_have_count(1)
        meanwhile()
        pg.click("#toast >> text=Rückgängig")
        expect(pg.locator(".card.meal")).to_have_count(2)
        return {i["name"]: (i["amount"], i["checked"]) for i in client.get("/api/shopping").json()["items"]}
    assert undo_after(lambda: None) == {"Bohnen": (1, 1), "Linsen": (300, 1), "Mais": (1, 0)}
    untick = {"name": "Linsen", "unit": "g", "checked": False}
    assert undo_after(lambda: client.post("/api/shopping/check", json=untick)) == {"Bohnen": (1, 1), "Linsen": (300, 0), "Mais": (1, 0)}


def test_a_meal_planned_again_shows_although_the_list_refused_it(open_page, client):
    """BUG-171: „Rückgängig“ planned the meal again, then the shopping list's part fails: the message shows, and so does
    the meal."""
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    pid = client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": seed_recipe(client, "Chili")}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    pg = open_page()
    pg.route("**/api/shopping/restore", lambda route: route.fulfill(status=422, json={"detail": "Geht gerade nicht"}))
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("[aria-label='Chili ändern oder entfernen']")
    pg.click("dialog >> text=Entfernen")
    expect(pg.locator(".card.meal")).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator("#toast")).to_contain_text("Geht gerade nicht")
    expect(pg.locator(".card.meal .title")).to_have_text("Chili")
    expect(pg.locator(".cart.on")).to_have_count(0)


def remove_from_next_week(open_page, client, body, linked=False):
    """Plans a meal on next Tuesday, thawed and on the list if it can be, and removes it in the Planer. linked: it eats
    the leftovers of a cook day on Monday. The page, the days, the cook day's id and the requests the page sends from now on."""
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    day = (monday + timedelta(days=1)).isoformat()
    cook = client.post("/api/plan", json={"day": monday.isoformat(), **body}).json()["id"] if linked else None
    pid = client.post("/api/plan", json={"day": day, "leftover_of": cook, **body}).json()["id"]
    if "recipe_id" in body and not linked:
        client.put(f"/api/plan/{pid}", json={"thaw": ["Kartoffeln"]})
        client.post("/api/shopping/recipes", json={"plan_id": pid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.locator("[aria-label$='ändern oder entfernen']").last.click()
    pg.click("dialog >> text=Entfernen")
    expect(pg.locator(".card.meal")).to_have_count(1 if linked else 0)
    sent = []
    pg.on("request", lambda r: sent.append((r.method, r.url.split("/api/")[1])) if r.method != "GET" else None)
    return pg, (monday.isoformat(), day), cook, sent


def week_meals(client, monday):
    return [(e["day"], e["title"], e["leftover_of"]) for e in client.get(f"/api/plan?start={monday}&days=7").json()]


@pytest.mark.parametrize("kind", ["recipe", "text", "leftovers"])
def test_undoing_a_removal_with_a_slow_answer_plans_the_meal_once(open_page, client, kind):
    """BUG-216: the server saves the meal, but its answer comes after the app has given up: the message shows, and so does
    the meal, once. What belongs to its unknown id isn't sent."""
    body = {"title": "Pizza bestellen"} if kind == "text" else {"recipe_id": seed_recipe(client, "Chili")}
    pg, (monday, day), cook, sent = remove_from_next_week(open_page, client, body, linked=kind == "leftovers")

    def saved_but_not_answered(route):  # the first one; another one would get through
        if len(sent) > 1:
            return route.continue_()
        route.fetch()
        route.abort("timedout")
    pg.route("**/api/plan", saved_but_not_answered)
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator("#toast")).to_contain_text("Keine Verbindung zu Home Assistant")
    title = body.get("title", "Chili")
    expect(pg.locator(".card.meal .title")).to_have_text([title] * (2 if cook else 1))
    assert week_meals(client, monday) == ([(monday, title, None)] if cook else []) + [(day, title, cook)]
    assert sent == [("POST", "plan")]


@pytest.mark.parametrize("linked", [False, True], ids=["meal", "leftovers"])
def test_undoing_a_removal_shows_a_server_error(open_page, client, linked):
    """BUG-216: a server error says nothing about what was saved: the message shows, and the meal isn't sent again."""
    pg, (monday, _), cook, sent = remove_from_next_week(open_page, client, {"recipe_id": seed_recipe(client, "Chili")}, linked)
    pg.route("**/api/plan", lambda route: route.fulfill(status=500, json={"detail": "Datenbank gesperrt"}))
    with pg.expect_response(lambda r: "/api/plan?" in r.url):  # the week is loaded again
        pg.click("#toast >> text=Rückgängig")
    expect(pg.locator("#toast")).to_contain_text("Datenbank gesperrt")
    expect(pg.locator(".card.meal")).to_have_count(1 if linked else 0)
    assert week_meals(client, monday) == ([(monday, "Chili", None)] if linked else [])
    assert sent == [("POST", "plan")]


def test_undoing_a_removal_offline_sends_the_meal_once(open_page, client):
    """BUG-216: without a connection the message shows; the meal isn't planned, also not when the connection is back."""
    pg, (monday, _), _, sent = remove_from_next_week(open_page, client, {"recipe_id": seed_recipe(client, "Chili")})
    pg.context.set_offline(True)
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator("#toast")).to_contain_text("Keine Verbindung zu Home Assistant")
    assert sent == [("POST", "plan")]
    pg.context.set_offline(False)
    pg.click("#app [data-act=reload]")
    expect(pg.locator(".day")).to_have_count(7)
    expect(pg.locator(".card.meal")).to_have_count(0)
    assert week_meals(client, monday) == []


def test_undoing_the_removal_of_leftovers_whose_cook_day_is_gone(open_page, client):
    """BUG-216: the server refuses the link to a cook day removed meanwhile: the meal is planned again as an ordinary one."""
    pg, (monday, day), cook, sent = remove_from_next_week(open_page, client, {"recipe_id": seed_recipe(client, "Chili")}, linked=True)
    client.delete(f"/api/plan/{cook}")
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".day").nth(1).locator(".card.meal .title")).to_have_text(["Chili"])
    expect(pg.locator(".card.meal")).to_have_count(1)
    expect(pg.locator(".leftover")).to_have_count(0)
    assert week_meals(client, monday) == [(day, "Chili", None)]
    assert sent == [("POST", "plan"), ("POST", "plan")]


def test_a_double_tap_on_remove_keeps_the_undo_of_a_cook_day(open_page, client):
    """BUG-097: a second tap on „Entfernen“ sends nothing, so "Rückgängig" still links the leftover day again."""
    rid = seed_recipe(client, "Chili", servings=4)
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    days = [(monday + timedelta(days=d)).isoformat() for d in range(2)]
    _, left = client.post("/api/plan", json={"days": days, "recipe_id": rid, "servings": 4, "meal_prep": True}).json()["ids"]
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.locator("[aria-label='Chili ändern oder entfernen']").first.click()
    held = hold(pg, "**/api/plan/*", "DELETE")
    remove = pg.locator("#dlg .actions button", has_text="Entfernen")
    remove.evaluate("b => { b.click(); b.click(); }")
    request = arrived(pg, held)
    pg.wait_for_timeout(400)  # past the 300 ms after which the button shows that it works
    assert held == []  # the second tap sent nothing
    expect_busy(remove)
    request.continue_()
    expect(pg.locator("#dlg")).to_be_hidden()
    expect(pg.locator(".card.meal")).to_have_count(1)

    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_have_count(2)
    expect(pg.locator(".leftover")).to_have_text([re.compile("^Reste vom Mo")])
    assert [e["id"] for e in client.get(f"/api/plan?start={days[0]}&days=7").json() if e["leftover_of"]] == [left]


def test_a_failed_removal_can_be_tried_again_at_once(open_page, client):
    """BUG-141: the error lies above the sheet's buttons, not over them for 8 s."""
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client, "Chili")})
    pg = open_page()
    pg.set_viewport_size({"width": 320, "height": 640})  # the three buttons take three rows
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Chili ändern oder entfernen']")
    pg.route("**/api/plan/*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    remove = pg.locator("#dlg .actions button", has_text="Entfernen")
    remove.click()
    expect(pg.locator("#toast")).to_have_text("Kaputt")
    pg.unroute("**/api/plan/*")
    remove.click(timeout=4000)
    expect(pg.locator("#toast")).to_contain_text("„Chili“ entfernt")
    expect(pg.locator(".card.meal")).to_have_count(0)


def test_move_a_meal_and_take_over_last_week(open_page, client):
    rid = seed_recipe(client, "Linsensuppe")
    monday = date.today() - timedelta(days=date.today().weekday())
    client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": rid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Linsensuppe ändern oder entfernen']")
    pg.click(f"#md input[value='{(monday + timedelta(days=2)).isoformat()}']")
    pg.fill("#mp", "5")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#toast")).to_contain_text("verschoben auf Mittwoch")
    expect(pg.locator(".day").nth(2).locator(".card.meal")).to_contain_text("5 Portionen")

    expect(pg.locator("text=Vorwoche übernehmen")).to_have_count(0)  # this week isn't empty
    pg.click("[aria-label='Nächste Woche']")
    pg.click("text=Vorwoche übernehmen")
    expect(pg.locator("#toast")).to_contain_text("1 Gericht aus der Vorwoche übernommen")
    expect(pg.locator(".day").nth(2).locator(".card.meal")).to_contain_text("Linsensuppe")
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_have_count(0)


# Moving a meal: the day as tiles, other days through the calendar (feature 0008). The browser's date is fixed, so
# week, month and year boundaries are the same on any day the tests run.

MOVE_TODAY = date(2026, 12, 30)  # a Wednesday; its week: Mon 28.12. to Sun 3.1.
MOVE_MONDAY = date(2026, 12, 28)
MOVE_TILES = "#dlg #md input:not([type=date])"
MOVE_CALENDAR = "#dlg input[type=date]"
MOVE_SAVE = "#dlg .actions >> text=Speichern"


def move_plan(client, day, **entry):
    r = client.post("/api/plan", json={"day": day.isoformat(), **entry})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def move_entries(client):
    """Every entry around the turn of the year by id."""
    return {e["id"]: e for e in client.get("/api/plan?start=2026-12-07&days=62").json()}


def move_planner(open_page, viewport=None):
    """The planner on Wednesday, 30.12.2026."""
    context = open_page.new_context()
    context.clock.set_fixed_time(f"{MOVE_TODAY.isoformat()}T12:00:00")
    pg = open_page(context)
    if viewport:
        pg.set_viewport_size(viewport)
    pg.click("nav >> text=Planer")
    expect(pg.locator(".day.today")).to_have_count(1)
    return pg


def move_menu(pg, title, nth=0):
    pg.locator(f"[aria-label='{title} ändern oder entfernen']").nth(nth).click()
    expect(pg.locator("#dlg[open] h3")).to_have_text(title)


def expect_move_tiles(pg, monday, chosen):
    """14 tiles from monday on with exactly one chosen, and the chosen day beside the question."""
    tiles = pg.locator(MOVE_TILES)
    expect(tiles).to_have_count(14)
    expect(tiles.first).to_have_value(monday.isoformat())
    assert tiles.evaluate_all("els => els.map((el) => el.value)") == [
        (monday + timedelta(days=n)).isoformat() for n in range(14)]
    expect_move_day(pg, chosen)


def expect_move_day(pg, chosen):
    expect(pg.locator(f"{MOVE_TILES}:checked")).to_have_count(1)
    expect(pg.locator(f"{MOVE_TILES}:checked")).to_have_value(chosen.isoformat())
    expect(move_day_text(pg, chosen)).to_be_visible()


def move_day_text(pg, day):
    """„Mi., 30.12.“ as a text of its own in the dialog."""
    weekday = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[day.weekday()]
    return pg.locator("#dlg").get_by_text(f"{weekday}., {day.day}.{day.month}.", exact=True).first


def tap_move_tile(pg, day):
    tile = pg.locator(f"{MOVE_TILES}[value='{day.isoformat()}']")
    expect(tile).to_have_count(1)
    tile.click()


def pick_move_date(pg, value):
    """What the native date picker does: sets the date (or clears it) and reports the change."""
    calendar = pg.locator(MOVE_CALENDAR)
    expect(calendar).to_have_count(1)
    calendar.fill(value)


@pytest.mark.parametrize("kind", ["recipe", "leftover", "free"])
def test_the_meal_menu_shows_the_days_as_tiles(open_page, client, kind):
    """Feature 0008, AC-1: no dropdown but two weeks from the shown Monday, for every kind of entry."""
    friday = MOVE_TODAY + timedelta(days=2)
    if kind == "free":
        title = "Pizza bestellen"
        move_plan(client, friday, title=title)
    else:
        title, rid = "Chili", seed_recipe(client, "Chili")
        # The leftover's cook day lies in the week before, so only one card is shown.
        cook = move_plan(client, MOVE_MONDAY - timedelta(days=1) if kind == "leftover" else friday, recipe_id=rid)
        if kind == "leftover":
            move_plan(client, friday, recipe_id=rid, leftover_of=cook)
    pg = move_planner(open_page)
    move_menu(pg, title)
    expect(pg.locator("#dlg")).to_contain_text("An welchem Tag?")
    expect(pg.locator("#dlg select")).to_have_count(1)  # only „Mahlzeit“ is a dropdown
    expect(pg.locator("#dlg select")).to_have_attribute("id", "mm")
    expect_move_tiles(pg, MOVE_MONDAY, friday)
    labels = pg.locator("#dlg #md label").filter(has=pg.locator("input:not([type=date])"))
    names = ["Mo", "Di", "Heute", "Do", "Fr", "Sa", "So", "Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    numbers = [28, 29, 30, 31, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    expect(labels).to_have_text([re.compile(rf"^\s*{w}\s*{n}\.\s*$") for w, n in zip(names, numbers, strict=True)])
    tops = labels.evaluate_all("els => els.map((el) => Math.round(el.getBoundingClientRect().top))")
    assert len(set(tops[:7])) == len(set(tops[7:])) == 1 and tops[0] < tops[7], tops  # two rows of seven


@pytest.mark.parametrize(("button", "monday", "today_at"), [
    ("Nächste Woche", date(2027, 1, 4), None),
    ("Vorige Woche", date(2026, 12, 21), 9),  # today is the Wednesday of the second row
], ids=["next week", "week before"])
def test_the_move_tiles_start_with_the_shown_week(open_page, client, button, monday, today_at):
    """Feature 0008, AC-1: the shown week and the next, also when it isn't the current one."""
    sunday = monday + timedelta(days=6)
    move_plan(client, sunday, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    pg.click(f"[aria-label='{button}']")
    move_menu(pg, "Chili")
    expect_move_tiles(pg, monday, sunday)
    labels = pg.locator("#dlg #md label").filter(has=pg.locator("input:not([type=date])"))
    assert [n for n, text in enumerate(labels.all_text_contents()) if "Heute" in text] == ([] if today_at is None else [today_at])


def test_one_move_tile_is_chosen_at_a_time(open_page, client):
    """Feature 0008, AC-2, AC-4: another tile moves the choice, the chosen one keeps it, the arrow keys move it; the
    day beside the question and the calendar follow."""
    move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    move_menu(pg, "Chili")
    expect_move_day(pg, MOVE_TODAY)
    for day in (date(2027, 1, 1), date(2027, 1, 1), MOVE_MONDAY, date(2027, 1, 10)):
        tap_move_tile(pg, day)
        expect_move_day(pg, day)
        expect(pg.locator(MOVE_CALENDAR)).to_have_value(day.isoformat())  # else picking the old date again does nothing
    tap_move_tile(pg, date(2027, 1, 3))
    pg.locator(f"{MOVE_TILES}:checked").focus()
    for key, day in (("ArrowRight", date(2027, 1, 4)), ("ArrowRight", date(2027, 1, 5)), ("ArrowLeft", date(2027, 1, 4))):
        pg.keyboard.press(key)
        expect_move_day(pg, day)


@pytest.mark.parametrize(("kind", "target", "toast"), [
    ("recipe", date(2026, 12, 28), "Montag, 28. Dezember"),  # back, before today
    ("recipe", date(2027, 1, 1), "Freitag, 1. Januar"),
    ("recipe", date(2027, 1, 10), "Sonntag, 10. Januar"),  # the last tile, in a week not shown
    ("leftover", date(2027, 1, 2), "Samstag, 2. Januar"),
    ("free", date(2026, 12, 29), "Dienstag, 29. Dezember"),
], ids=["recipe back", "recipe ahead", "recipe to the last tile", "leftover", "without recipe"])
def test_a_meal_moves_to_the_tapped_day(open_page, client, kind, target, toast):
    """Feature 0008, AC-3: tile and „Speichern“ move the entry and say where it went; nothing else changes."""
    title = "Essen bei Oma" if kind == "free" else "Chili"
    if kind == "free":
        pid = move_plan(client, MOVE_TODAY, title=title, meal="Mittag")
    else:
        rid = seed_recipe(client, title)
        cook = move_plan(client, date(2026, 12, 27), recipe_id=rid, servings=4) if kind == "leftover" else None
        pid = move_plan(client, MOVE_TODAY, recipe_id=rid, servings=2, meal="Abend", leftover_of=cook)
    before = move_entries(client)
    pg = move_planner(open_page)
    move_menu(pg, title)
    tap_move_tile(pg, target)
    pg.click(MOVE_SAVE)
    expect(pg.locator("#toast")).to_contain_text(f"„{title}“ verschoben auf {toast}")
    expect(pg.locator("#dlg")).to_be_hidden()
    shown = target < MOVE_MONDAY + timedelta(days=7)
    expect(pg.locator(".card.meal")).to_have_count(1 if shown else 0)
    if shown:
        expect(pg.locator(".day").nth(target.weekday()).locator(".card.meal")).to_contain_text(title)
    after = move_entries(client)
    assert after[pid]["day"] == target.isoformat()
    kept = ("recipe_id", "title", "servings", "meal", "leftover_of", "thaw")
    assert [after[pid][k] for k in kept] == [before[pid][k] for k in kept]
    assert {i: e["day"] for i, e in after.items() if i != pid} == {i: e["day"] for i, e in before.items() if i != pid}


def test_a_tapped_tile_alone_moves_nothing(open_page, client):
    """Feature 0008, AC-3: only „Speichern“ moves. „Abbrechen“ and the back gesture drop the choice; saving the
    meal's own day changes the portions without a word about moving."""
    pid = move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"), servings=2)
    before = move_entries(client)
    pg = move_planner(open_page)
    for leave in (lambda: pg.click("#dlg .actions >> text=Abbrechen"), pg.go_back):
        move_menu(pg, "Chili")
        expect_move_day(pg, MOVE_TODAY)
        tap_move_tile(pg, date(2027, 1, 1))
        expect_move_day(pg, date(2027, 1, 1))
        assert move_entries(client) == before
        leave()
        expect(pg.locator("#dlg")).to_be_hidden()
        layers_open(pg, 0)
        assert move_entries(client) == before
    move_menu(pg, "Chili")
    expect_move_day(pg, MOVE_TODAY)
    pg.fill("#mp", "5")
    pg.click(MOVE_SAVE)
    expect(pg.locator(".card.meal")).to_contain_text("5 Portionen")
    expect(pg.locator("body")).not_to_contain_text("verschoben auf")
    assert move_entries(client)[pid]["day"] == MOVE_TODAY.isoformat()


@pytest.mark.parametrize(("target", "calendar"), [(date(2027, 1, 1), False), (date(2027, 1, 20), True)], ids=["tile", "calendar"])
def test_moving_saves_the_other_changes_too(open_page, client, target, calendar):
    """Feature 0008, AC-3, AC-4: portions, slot and freezer marks go with the day; redrawn tiles don't reset them."""
    pid = move_plan(client, MOVE_TODAY, servings=2, meal="Abend", recipe_id=seed_recipe(client, "Bolognese", ingredients=[
        {"name": "Zwiebel", "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"},
        {"name": "Hackfleisch", "amount": 500, "unit": "g", "category": "Fleisch & Fisch"}]))
    pg = move_planner(open_page)
    move_menu(pg, "Bolognese")
    pg.fill("#mp", "5")
    pg.select_option("#mm", "Mittag")
    pg.locator("#mz label", has_text="Hackfleisch").click()
    if calendar:
        pick_move_date(pg, target.isoformat())
    else:
        tap_move_tile(pg, target)
    expect_move_day(pg, target)
    pg.click(MOVE_SAVE)
    expect(pg.locator("#toast")).to_contain_text("„Bolognese“ verschoben auf")
    entry = move_entries(client)[pid]
    assert (entry["day"], entry["servings"], entry["meal"], entry["thaw"]) == (target.isoformat(), 5, "Mittag", ["Hackfleisch"])


def test_the_text_of_an_entry_without_recipe_is_saved_with_its_day(open_page, client):
    """Feature 0008, AC-3 (error case): without a text the dialog stays with the chosen day, and nothing moves."""
    pid = move_plan(client, MOVE_TODAY, title="Essen bei Oma")
    pg = move_planner(open_page)
    move_menu(pg, "Essen bei Oma")
    tap_move_tile(pg, date(2027, 1, 1))
    pg.fill("#mt", " ")
    pg.click(MOVE_SAVE)
    expect(pg.locator("#mme")).to_have_text("Bitte eintragen, was es gibt.")
    expect_move_day(pg, date(2027, 1, 1))
    assert move_entries(client)[pid]["day"] == MOVE_TODAY.isoformat()
    pg.fill("#mt", "Pizza bestellen")
    pg.click(MOVE_SAVE)
    expect(pg.locator(".day").nth(4).locator(".card.free")).to_contain_text("Pizza bestellen")
    entry = move_entries(client)[pid]
    assert (entry["day"], entry["title"]) == ("2027-01-01", "Pizza bestellen")


def test_moving_a_meal_shows_that_it_works(open_page, client):
    """Feature 0008, AC-3 with decision 0098: „Speichern“ is busy while the move is sent, and sends it once."""
    pid = move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    move_menu(pg, "Chili")
    tap_move_tile(pg, date(2027, 1, 1))
    held = hold(pg, "**/api/plan/*", "PUT")
    save = pg.locator("#dlg .actions button", has_text="Speichern")
    save.evaluate("b => { b.click(); b.click(); }")
    request = arrived(pg, held)
    expect_busy(save)
    assert held == []  # the second tap sent nothing
    request.continue_()
    expect(pg.locator("#dlg")).to_be_hidden()
    assert move_entries(client)[pid]["day"] == "2027-01-01"


def test_the_chosen_day_stands_beside_the_question_and_opens_the_calendar(open_page, client):
    """Feature 0008, AC-4: the native picker itself is a manual check (MP-PLAN-007)."""
    move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    move_menu(pg, "Chili")
    day = move_day_text(pg, MOVE_TODAY)
    expect(day).to_be_visible()
    question = pg.locator("#dlg").get_by_text("An welchem Tag?").first.bounding_box()
    box = day.bounding_box()
    assert question["y"] < box["y"] + box["height"] / 2 < question["y"] + question["height"], (question, box)  # one line
    first_tile = pg.locator(MOVE_TILES).first.bounding_box()
    assert box["y"] + box["height"] <= first_tile["y"] + 1
    pg.evaluate("HTMLInputElement.prototype.showPicker = function () { window.pickerFor = this.type; }")
    pg.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    pg.wait_for_function("window.pickerFor === 'date' || document.activeElement.type === 'date'", timeout=5000)


@pytest.mark.parametrize(("picked", "monday", "toast"), [
    (date(2027, 1, 20), date(2027, 1, 18), "Mittwoch, 20. Januar"),
    (date(2027, 1, 24), date(2027, 1, 18), "Sonntag, 24. Januar"),  # a Sunday belongs to the week before it
    (date(2027, 1, 11), date(2027, 1, 11), "Montag, 11. Januar"),  # the day after the last tile
    (date(2026, 12, 27), date(2026, 12, 21), "Sonntag, 27. Dezember"),  # the day before the first
    (date(2027, 3, 28), date(2027, 3, 22), "Sonntag, 28. März"),  # the clocks change
    (date(2027, 1, 5), MOVE_MONDAY, "Dienstag, 5. Januar"),  # among the tiles: they stay
], ids=["Wednesday", "Sunday", "day after the tiles", "day before the tiles", "clock change", "among the tiles"])
def test_a_date_from_the_calendar(open_page, client, picked, monday, toast):
    """Feature 0008, AC-4: a day outside the tiles shows its two weeks with that day chosen; „Speichern“ moves there."""
    pid = move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    move_menu(pg, "Chili")
    expect_move_tiles(pg, MOVE_MONDAY, MOVE_TODAY)
    pick_move_date(pg, picked.isoformat())
    expect_move_tiles(pg, monday, picked)
    pg.click(MOVE_SAVE)
    expect(pg.locator("#toast")).to_contain_text(f"„Chili“ verschoben auf {toast}")
    [entry] = client.get(f"/api/plan?start={picked.isoformat()}&days=1").json()
    assert entry["id"] == pid


def test_the_redrawn_tiles_work_like_the_first(open_page, client):
    """Feature 0008, AC-2, AC-4: tapping and the arrow keys after a date from the calendar, and back to today's weeks."""
    pid = move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    move_menu(pg, "Chili")
    pick_move_date(pg, "2027-01-20")
    expect_move_tiles(pg, date(2027, 1, 18), date(2027, 1, 20))
    tap_move_tile(pg, date(2027, 1, 29))
    expect_move_day(pg, date(2027, 1, 29))
    pg.locator(f"{MOVE_TILES}:checked").focus()
    pg.keyboard.press("ArrowLeft")
    expect_move_day(pg, date(2027, 1, 28))
    pick_move_date(pg, "2026-12-31")
    expect_move_tiles(pg, MOVE_MONDAY, date(2026, 12, 31))
    expect(pg.locator("#dlg #md label", has_text="Heute")).to_have_count(1)
    pg.click(MOVE_SAVE)
    expect(pg.locator(".day").nth(3).locator(".card.meal")).to_contain_text("Chili")
    assert move_entries(client)[pid]["day"] == "2026-12-31"


def test_a_date_can_be_typed(open_page, client):
    """Feature 0008, decision 0102: a year typed digit by digit is a date after each digit. The tiles wait for the whole
    year, and drawing them again leaves the focus in the field."""
    move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    move_menu(pg, "Chili")
    pg.locator(MOVE_CALENDAR).focus()
    for typed in ("0002-01-20", "0202-01-20"):
        pick_move_date(pg, typed)
        expect_move_tiles(pg, MOVE_MONDAY, MOVE_TODAY)
    pick_move_date(pg, "2027-01-20")
    expect_move_tiles(pg, date(2027, 1, 18), date(2027, 1, 20))
    expect(pg.locator(MOVE_CALENDAR)).to_be_focused()


def test_clearing_the_date_changes_nothing(open_page, client):
    """Feature 0008, AC-4: the picker's „Löschen“ keeps the tiles and the choice."""
    pid = move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili"))
    pg = move_planner(open_page)
    move_menu(pg, "Chili")
    tap_move_tile(pg, date(2027, 1, 1))
    pick_move_date(pg, "")
    expect_move_tiles(pg, MOVE_MONDAY, date(2027, 1, 1))
    pg.click(MOVE_SAVE)
    expect(pg.locator("#toast")).to_contain_text("„Chili“ verschoben auf Freitag, 1. Januar")
    assert move_entries(client)[pid]["day"] == "2027-01-01"


@pytest.mark.parametrize(("nth", "refused", "message", "allowed"), [
    (1, date(2026, 12, 28), "Reste können nicht vor ihrem Kochtag liegen.", date(2026, 12, 29)),
    (0, date(2027, 1, 1), "Der Kochtag kann nicht nach seinen Resten liegen. Zuerst die Reste-Tage verschieben.", date(2026, 12, 30)),
    (0, date(2027, 1, 20), "Der Kochtag kann nicht nach seinen Resten liegen. Zuerst die Reste-Tage verschieben.", date(2026, 12, 28)),
], ids=["leftover before its cook day", "cook day after its leftovers", "cook day after them through the calendar"])
def test_a_refused_day_keeps_the_dialog_open(open_page, client, nth, refused, message, allowed):
    """Feature 0008, AC-5: cooked on Tuesday, leftovers on Wednesday. The server's message shows, the choice stays,
    nothing is saved; another day then works from the same dialog, also the other one's own."""
    rid = seed_recipe(client, "Chili")
    cook = move_plan(client, date(2026, 12, 29), recipe_id=rid, servings=4)
    rest = move_plan(client, date(2026, 12, 30), recipe_id=rid, servings=2, leftover_of=cook)
    before = move_entries(client)
    pg = move_planner(open_page)
    move_menu(pg, "Chili", nth)
    pg.fill("#mp", "7")
    if refused > date(2027, 1, 10):
        pick_move_date(pg, refused.isoformat())
    else:
        tap_move_tile(pg, refused)
    pg.click(MOVE_SAVE)
    expect(pg.get_by_text(message)).to_be_visible()
    expect(pg.locator("#dlg")).to_be_visible()
    expect_move_day(pg, refused)
    expect(pg.locator("#mp")).to_have_value("7")
    assert move_entries(client) == before
    if refused > date(2027, 1, 10):
        pick_move_date(pg, allowed.isoformat())
    else:
        tap_move_tile(pg, allowed)
    pg.click(MOVE_SAVE)
    expect(pg.locator("#dlg")).to_be_hidden()
    moved = move_entries(client)[[cook, rest][nth]]
    assert (moved["day"], moved["servings"]) == (allowed.isoformat(), 7)


def test_the_move_dialog_fits_a_small_phone(open_page, client):
    """Feature 0008, AC-6: 390 x 667 px and 10 ingredients; the tiles fit the width, the buttons stay in view."""
    names = ["Hackfleisch", "Zwiebeln", "Knoblauch", "Kidneybohnen", "Mais", "Tomaten", "Paprika", "Tomatenmark", "Kreuzkümmel", "Chilipulver"]
    move_plan(client, MOVE_TODAY, recipe_id=seed_recipe(client, "Chili", ingredients=[
        {"name": n, "amount": 100, "unit": "g", "category": "Sonstiges"} for n in names]))
    pg = move_planner(open_page, viewport={"width": 390, "height": 667})
    move_menu(pg, "Chili")
    expect(pg.locator("#mz label")).to_have_count(10)
    expect_move_tiles(pg, MOVE_MONDAY, MOVE_TODAY)
    fits = """() => { const d = document.querySelector('#dlg'), box = d.getBoundingClientRect();
        const tiles = [...d.querySelectorAll('#md label')].filter((l) => l.querySelector('input:not([type=date])'));
        return { sideways: d.scrollWidth > d.clientWidth, outside: tiles.filter((t) => { const r = t.getBoundingClientRect();
            return r.left < box.left || r.right > box.right; }).length, low: tiles.filter((t) => t.getBoundingClientRect().height < 44).length }; }"""
    assert pg.evaluate(fits) == {"sideways": False, "outside": 0, "low": 0}
    for part in (0, 0.5, 1):
        pg.evaluate("(part) => { const d = document.querySelector('#dlg'); d.scrollTop = part * (d.scrollHeight - d.clientHeight); }", part)
        for text in ("Entfernen", "Abbrechen", "Speichern"):
            button = pg.locator("#dlg .actions button", has_text=text)
            expect(button).to_be_in_viewport(ratio=0.99)
            assert button.evaluate("""b => { const r = b.getBoundingClientRect();
                return b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); }"""), (text, part)  # nothing over it


def test_einplanen_keeps_its_own_tiles(open_page, client):
    """Feature 0008, AC-7 (regression guard, passes before it): several of 14 days from the tapped day or today, no
    calendar, „Meal Prep“ from two days on."""
    seed_recipe(client, "Chili", servings=4)
    pg = move_planner(open_page)

    def check(start):
        tiles = pg.locator("#dlg #pd input")
        expect(tiles).to_have_count(14)
        assert tiles.evaluate_all("els => els.map((el) => el.value)") == [(start + timedelta(days=n)).isoformat() for n in range(14)]
        expect(pg.locator("#dlg #pd")).to_contain_text("An welchen Tagen?")
        expect(pg.locator("#pd input:checked")).to_have_count(1)
        expect(tiles.first).to_be_checked()
        expect(pg.locator(MOVE_CALENDAR)).to_have_count(0)
        expect(pg.locator("#pm-row")).to_be_hidden()
        tiles.nth(9).click()
        expect(pg.locator("#pd input:checked")).to_have_count(2)
        expect(pg.locator("#pm-row")).to_be_visible()
        tiles.nth(9).click()  # a second tap takes it back
        expect(pg.locator("#pd input:checked")).to_have_count(1)
        expect(pg.locator("#pm-row")).to_be_hidden()

    friday = date(2027, 1, 1)
    pg.locator(".day").nth(4).locator("[data-act=planDialog]").click()
    check(friday)
    pg.check(f"#pd input[value='{(friday + timedelta(days=1)).isoformat()}']")
    pg.check("#pm")
    pg.click("#dlg .actions >> text=Einplanen")
    expect(pg.locator(".card.meal")).to_have_count(2)
    first, second = sorted(move_entries(client).values(), key=lambda e: e["day"])
    assert (first["day"], second["day"], second["leftover_of"]) == ("2027-01-01", "2027-01-02", first["id"])
    pg.click("nav >> text=Sammlungen")
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card", has_text="Chili").click()
    pg.click("dialog >> text=Einplanen")
    check(MOVE_TODAY)


def test_what_shall_we_cook(open_page, client):
    good = seed_recipe(client, "Lieblingscurry")
    seed_recipe(client, "Neues Rezept")
    client.put(f"/api/recipes/{good}/rating", json={"rating": 5})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("text=Was kochen wir?")
    expect(pg.locator("dialog .card b")).to_have_text([re.compile("^Lieblingscurry"), re.compile("^Neues Rezept")])
    expect(pg.locator("dialog .card").first).to_contain_text("noch nie gekocht")
    pg.locator("dialog .card").first.click()
    expect(pg.locator("#pd input:checked")).to_have_count(1)
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator(".card.meal")).to_contain_text("Lieblingscurry")


def ings(*items):
    return [{"name": n, "amount": a, "unit": u, "category": c} for n, a, u, c in items]


def test_what_can_i_cook_with_what_is_at_home(open_page, client):
    seed_recipe(client, "Zucchini-Tarte", ingredients=ings(("Zucchini", 2, "Stk.", "Obst & Gemüse"), ("Feta", 200, "g", "Milch, Käse & Eier"),
                                                           ("Blätterteig", 1, "Packung", "Sonstiges")))
    seed_recipe(client, "Linsensuppe", ingredients=ings(("Linsen", 200, "g", "Nudeln, Reis & Getreide")))
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("text=Was kochen wir?")
    pg.fill("#have", "zucchini, Feta")
    pg.press("#have", "Enter")
    expect(pg.locator("dialog .card")).to_have_count(1)
    expect(pg.locator("dialog .card")).to_contain_text("mit zucchini, Feta · fehlt: Blätterteig")
    pg.locator("dialog .card").click()
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator(".card.meal")).to_contain_text("Zucchini-Tarte")
    pg.click("text=Was kochen wir?")
    expect(pg.locator("#have")).to_have_value("")  # a new dialog starts with the ranking again
    pg.fill("#have", "Kaviar")
    pg.click("dialog [aria-label='Rezepte dazu']")
    expect(pg.locator("dialog .empty")).to_have_text("Kein Rezept mit „Kaviar“.")
    pg.click("dialog >> text=Alle Vorschläge")
    expect(pg.locator("dialog .card")).to_have_count(1)  # the ranking: the Tarte is planned now


def test_fill_the_week_from_one_collection_for_lunch(open_page, client):
    """Decisions 0073, 0074, 0078: the household size comes from the ⋮ menu; the sheet's choices go into the plan
    and come back next time; the recipes' servings are planned, and the planner says what is missing."""
    client.post("/api/collections", json={"name": "Mittag"})
    seed_recipe(client, "Tomatensuppe", collection="Mittag", ingredients=ings(("Tomaten", 800, "g", "Obst & Gemüse")))
    seed_recipe(client, "Linseneintopf", collection="Mittag", ingredients=ings(("Linsen", 300, "g", "Nudeln, Reis & Getreide")))
    seed_recipe(client, "Käsekuchen", ingredients=ings(("Quark", 500, "g", "Milch, Käse & Eier")))
    pg = open_page()
    more(pg, "Haushalt")
    pg.fill("#hh", "3")
    pg.click("#dlg >> text=Speichern")
    expect(pg.locator("#dlg .menu")).to_contain_text("3 Personen")
    pg.click("#dlg >> text=Schließen")
    expect(pg.locator("#dlg")).to_be_hidden()
    pg.click(".tile >> text=Mittag")
    pg.click(".card >> text=Tomatensuppe")
    expect(pg.locator("#rs")).to_have_text("2 Portionen")  # the recipe's, whatever the household
    pg.click("#dlg [aria-label=Schließen]")
    expect(pg.locator("#dlg")).to_be_hidden()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("text=Woche füllen")
    expect(pg.locator("#fwp")).to_have_value("")
    pg.click("#fwc >> text=Mittag")
    pg.select_option("#fwm", "Mittag")
    pg.click("#dlg .actions >> text=Füllen")
    expect(pg.locator("#toast")).to_contain_text("2 Gerichte eingeplant")
    cards = pg.locator(".card.meal")
    expect(cards).to_have_count(2)
    expect(cards.first).to_contain_text("Mittag · 2 Portionen")
    expect(cards.first.locator(".chip.warn")).to_have_text("1 Portion fehlt")
    expect(pg.locator(".card.meal", has_text="Käsekuchen")).to_have_count(0)
    pg.click("text=Woche füllen")
    expect(pg.locator("#fwc input[value=Mittag]")).to_be_checked()
    expect(pg.locator("#fwm")).to_have_value("Mittag")


def test_fill_the_week_and_swap_a_day(open_page, client):
    seed_recipe(client, "Spaghetti Carbonara", ingredients=ings(("Spaghetti", 250, "g", "Nudeln, Reis & Getreide")))
    seed_recipe(client, "Penne all'arrabbiata", ingredients=ings(("Penne", 250, "g", "Nudeln, Reis & Getreide")))
    seed_recipe(client, "Hähnchencurry", ingredients=ings(("Hähnchenbrust", 400, "g", "Fleisch & Fisch")))
    seed_recipe(client, "Ratatouille", ingredients=ings(("Zucchini", 2, "Stk.", "Obst & Gemüse")))
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("text=Woche füllen")
    pg.click("#dlg .actions >> text=Füllen")
    expect(pg.locator("#toast")).to_contain_text("3 Gerichte eingeplant · für 4 Tage passte nichts")
    expect(pg.locator(".card.meal")).to_have_count(3)  # one pasta dish only
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_have_count(0)

    pg.click("text=Woche füllen")
    pg.click("#dlg .actions >> text=Füllen")
    expect(pg.locator(".card.meal")).to_have_count(3)
    pasta = pg.locator(".card.meal", has_text=re.compile("Spaghetti|Penne"))
    first = pasta.locator(".title").inner_text()
    pasta.locator("[data-act='mealMenu']").click()
    pg.click("dialog >> text=Anderes Rezept")
    expect(pg.locator("dialog h3")).to_have_text("Penne all'arrabbiata" if first.startswith("Spaghetti") else "Spaghetti Carbonara")
    pg.wait_for_timeout(450)  # sooner it would be the second tap of a double tap (BUG-139)
    pg.click("dialog >> text=Anderes Rezept")  # both pasta dishes offered; curry and ratatouille are in the week
    expect(pg.locator("#toast")).to_contain_text("Kein weiterer Vorschlag für diese Woche.")
    pg.click("dialog >> text=Abbrechen")
    expect(pg.locator(".card.meal")).to_have_count(3)


def test_a_toggle_chip_in_a_sheet_has_its_circle_beside_the_text(open_page, client):
    """BUG-098: in a sheet the circle sat above the text (a sheet's label rule won over the chip's), 48 px high."""
    for name in ("Mittag", "Abends"):
        seed_recipe(client, f"Suppe {name}", collection=name)
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client, "Chili")})
    pg = open_page()

    def check(chips):
        expect(pg.locator(f"{chips} label.chip.toggle").first).to_be_visible()
        for chip in pg.locator(f"{chips} label.chip.toggle").all():
            box, circle = chip.bounding_box(), chip.locator("input").bounding_box()
            assert abs(box["y"] + box["height"] / 2 - circle["y"] - circle["height"] / 2) <= 1, (chips, box, circle)
            assert box["height"] <= 34, (chips, box)
    pg.click("nav >> text=Planer")
    pg.click(".card.meal [data-act=mealMenu]")
    check("#mz")  # „Liegt im Tiefkühler“
    pg.click("#dlg >> text=Abbrechen")
    pg.click("text=Woche füllen")
    check("#fwc")
    pg.click("#dlg >> text=Abbrechen")
    pg.click("nav >> text=Sammlungen")
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.click("dialog >> text=Manuell eingeben")
    check("#ecs")
    check("#esea")


def test_a_long_word_in_a_sheets_title_breaks(open_page, client):
    """BUG-196: it ran out of the sheet. An ordinary title that fits stays on one line."""
    for title, meal in (("Donaudampfschifffahrtsgesellschaftskapitänskuchen", "Mittag"), ("Hähnchengeschnetzeltes", "Abend")):
        client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client, title), "meal": meal})
    pg = open_page()
    pg.set_viewport_size({"width": 320, "height": 820})
    pg.click("nav >> text=Planer")
    fits = """() => { const sheet = document.querySelector('#dlg'), h3 = sheet.querySelector('h3'), range = document.createRange();
        range.selectNodeContents(h3);
        return [range.getBoundingClientRect().right <= h3.getBoundingClientRect().right + 1, sheet.scrollWidth - sheet.clientWidth,
          new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size]; }"""
    for title, lines in (("Donaudampf", 2), ("Hähnchen", 1)):
        pg.locator(".card.meal", has_text=title).locator("[data-act=mealMenu]").click()
        expect(pg.locator("#dlg h3")).to_contain_text(title)
        assert pg.evaluate(fits) == [True, 0, lines], title
        pg.click("#dlg .actions >> text=Abbrechen")
        expect(pg.locator("#dlg")).to_be_hidden()


def test_a_double_tap_on_another_recipe_swaps_once(open_page, client):
    """BUG-110: a second tap on „Anderes Rezept“ while the first runs sends nothing, so no suggestion passes unseen."""
    seed_recipe(client, "Ratatouille", ingredients=ings(("Zucchini", 2, "Stk.", "Obst & Gemüse")))
    seed_recipe(client, "Hähnchencurry", ingredients=ings(("Hähnchenbrust", 400, "g", "Fleisch & Fisch")))
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": seed_recipe(client, "Chili")})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("[aria-label='Chili ändern oder entfernen']")
    held = hold(pg, "**/api/plan/*/swap")
    swap = pg.locator("#dlg button", has_text="Anderes Rezept")
    swap.evaluate("b => { b.click(); b.click(); }")
    request = arrived(pg, held)
    pg.wait_for_timeout(400)  # past the 300 ms after which the button shows that it works
    assert held == []  # the second tap sent nothing
    expect_busy(swap)
    request.continue_()
    expect(pg.locator("dialog h3")).to_have_text(re.compile("Ratatouille|Hähnchencurry"))
    expect_idle(swap)  # the menu of the new recipe, ready for another tap
    first = pg.locator("dialog h3").inner_text()
    swap.click()
    arrived(pg, held).continue_()
    expect(pg.locator("dialog h3")).to_have_text("Ratatouille" if first == "Hähnchencurry" else "Hähnchencurry")


def swap_next_week(open_page, client, leftovers=False):
    """The ⋮ sheet of „Chili“, planned with 2 portions for next Monday (leftovers: 1 more on Wednesday), with other
    recipes to swap to; → (page, Monday, plan id)."""
    seed_recipe(client, "Ratatouille", ingredients=ings(("Zucchini", 2, "Stk.", "Obst & Gemüse")))
    seed_recipe(client, "Hähnchencurry", ingredients=ings(("Hähnchenbrust", 400, "g", "Fleisch & Fisch")))
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    rid = seed_recipe(client, "Chili")
    pid = client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": rid, "servings": 2}).json()["id"]
    client.post("/api/plan", json={"day": (monday + timedelta(days=1)).isoformat(), "title": "Pizza"})
    if leftovers:
        plan_meal(client, rid, monday + timedelta(days=2), servings=1, leftover_of=pid)
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.locator("[aria-label='Chili ändern oder entfernen']").first.click()
    expect(pg.locator("#dlg h3")).to_have_text("Chili")
    return pg, monday, pid


SWAPPED = re.compile("Ratatouille|Hähnchencurry")


@pytest.mark.parametrize("waiting", ["swap", "recipe"])
@pytest.mark.parametrize("then", ["closed", "another meal"])
def test_a_meal_sheet_left_during_a_swap_does_not_come_back(open_page, client, waiting, then):
    """BUG-140: closed (or left for another meal's sheet) while the swap or the new recipe is on its way: the week shows
    the new recipe, and nothing opens by itself."""
    pg, _, _ = swap_next_week(open_page, client)
    held = hold(pg, "**/api/plan/*/swap") if waiting == "swap" else hold(pg, "**/api/recipes/*", "GET")
    pg.click("#dlg >> text=Anderes Rezept")
    request = arrived(pg, held)
    pg.click("#dlg .actions >> text=Abbrechen")
    expect(pg.locator("#dlg")).to_be_hidden()
    if then == "another meal":
        pg.click("[aria-label='Pizza ändern oder entfernen']")
        expect(pg.locator("#dlg h3")).to_have_text("Pizza")
    request.continue_()
    expect(pg.locator(".card.meal .title").first).to_have_text(SWAPPED)
    pg.wait_for_timeout(700)  # the sheet came back right after the week was drawn
    if then == "closed":
        assert not pg.locator("#dlg").is_visible()
    else:
        assert pg.locator("#dlg h3").inner_text() == "Pizza"


@pytest.mark.parametrize("opened_from", ["cook day", "leftover day"])
@pytest.mark.parametrize("save", ["before the week", "after the week"])
def test_the_leftovers_sheet_follows_a_swap(open_page, client, opened_from, save):
    """BUG-140: „Reste einplanen“ opened while the swap runs, from the meal itself or a day that eats its leftovers:
    it plans the new recipe's leftovers with the portions, slot and day chosen, instead of being refused."""
    pg, monday, pid = swap_next_week(open_page, client, leftovers=True)
    held = hold(pg, "**/api/plan/*/swap")
    week, week_open = gate(pg, r"/api/plan\?")
    pg.click("#dlg >> text=Anderes Rezept")
    answer = arrived(pg, held)
    if opened_from == "leftover day":
        pg.click("#dlg .actions >> text=Abbrechen")
        day_section(pg, monday + timedelta(days=2)).locator("[data-act=mealMenu]").click()
    pg.click(LEFTOVERS_BUTTON)
    expect(pg.locator("#dlg")).to_contain_text("Chili, Kochtag Mo.")
    friday = (monday + timedelta(days=4)).isoformat()
    pg.fill("#ps", "3")
    pg.select_option("#pml", "Mittag")
    pg.check(f"#pd input[value='{friday}']")
    answer.continue_()
    week_request = arrived(pg, week)
    week_open.append(True)
    if save == "after the week":
        week_request.continue_()
        expect(pg.locator(".card.meal .title").first).to_have_text(SWAPPED)
    expect(pg.locator("#dlg")).to_contain_text(re.compile(f"({SWAPPED.pattern}), Kochtag Mo\\."))
    pg.click("#dlg .actions >> text=Einplanen")
    expect(pg.locator("#dlg")).to_be_hidden()
    if save == "before the week":
        week_request.continue_()
    expect(pg.locator("#toast")).to_contain_text(re.compile(f"Reste von „({SWAPPED.pattern})“ eingeplant für Freitag"))
    entries = client.get(f"/api/plan?start={monday.isoformat()}&days=7").json()
    [cook] = [e for e in entries if e["id"] == pid]
    [new] = [e for e in entries if e["day"] == friday]
    assert SWAPPED.fullmatch(new["title"])
    assert (new["recipe_id"], new["leftover_of"], new["servings"], new["meal"]) == (cook["recipe_id"], pid, 3, "Mittag")


def test_a_meal_sheet_opened_again_during_a_swap_shows_the_new_recipe(open_page, client):
    """BUG-140: closed and opened again before the answer: it is open for this meal, so it follows."""
    pg, _, _ = swap_next_week(open_page, client)
    held = hold(pg, "**/api/plan/*/swap")
    pg.click("#dlg >> text=Anderes Rezept")
    request = arrived(pg, held)
    pg.click("#dlg .actions >> text=Abbrechen")
    pg.click("[aria-label='Chili ändern oder entfernen']")
    expect(pg.locator("#dlg h3")).to_have_text("Chili")
    request.continue_()
    expect(pg.locator("#dlg h3")).to_have_text(SWAPPED)


def gate(page, pattern):
    """Holds every GET to pattern (a regex) until open.append(…); → (held routes, open)."""
    held, opened = [], []
    page.route(re.compile(pattern), lambda route: held.append(route) if route.request.method == "GET" and not opened else route.fallback())
    return held, opened


@pytest.mark.parametrize(("tapped", "last"), [("before the answer", "recipe"), ("after the answer", "recipe"), ("after the answer", "week")])
def test_a_meal_sheet_still_loading_at_a_swap_shows_the_new_recipe(open_page, client, tapped, last):
    """BUG-140: closed, and ⋮ tapped again before the swap answered or while the week still loads: whatever arrives
    last, the sheet is the new recipe's, and „Speichern“ stores its freezer marks."""
    pg, _, pid = swap_next_week(open_page, client)
    swap = hold(pg, "**/api/plan/*/swap")
    week, week_open = gate(pg, r"/api/plan\?")
    recipe, recipe_open = gate(pg, r"/api/recipes/\d+$")
    pg.click("#dlg >> text=Anderes Rezept")
    answer = arrived(pg, swap)
    pg.click("#dlg .actions >> text=Abbrechen")
    more_button = pg.locator(".card.meal [data-act=mealMenu]").first
    if tapped == "before the answer":
        more_button.click()
        recipe_request = arrived(pg, recipe)
        answer.continue_()
        week_request = arrived(pg, week)
    else:
        answer.continue_()
        week_request = arrived(pg, week)
        more_button.click()
        recipe_request = arrived(pg, recipe)
    week_open.append(True)
    recipe_open.append(True)
    title = pg.locator(".card.meal .title").first
    if last == "recipe":
        week_request.continue_()
        expect(title).to_have_text(SWAPPED)
        recipe_request.continue_()
    else:
        recipe_request.continue_()
        expect(pg.locator("#dlg")).to_be_visible()
        week_request.continue_()
        expect(title).to_have_text(SWAPPED)
    expect(pg.locator("#dlg h3")).to_have_text(title.inner_text())
    chips = pg.locator("#mz .chip")
    expect(chips).to_have_text(["Zucchini" if title.inner_text() == "Ratatouille" else "Hähnchenbrust"])
    chips.first.click()
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#dlg")).to_be_hidden()
    [entry] = [e for e in client.get(f"/api/plan?start={date.today().isoformat()}&days=20").json() if e["id"] == pid]
    assert entry["thaw"] == chips.all_inner_texts()


def test_a_meal_sheet_closes_when_the_meal_is_gone_after_a_swap(open_page, client):
    """BUG-140: another device removes the meal between the swap's answer and the week: its buttons would do nothing."""
    pg, _, pid = swap_next_week(open_page, client)
    week, week_open = gate(pg, r"/api/plan\?")
    pg.click("#dlg >> text=Anderes Rezept")
    request = arrived(pg, week)
    client.delete(f"/api/plan/{pid}")
    week_open.append(True)
    request.continue_()
    expect(pg.locator(".card.meal .title")).to_have_text(["Pizza"])
    expect(pg.locator("#dlg")).to_be_hidden()


def test_saving_the_old_sheet_after_a_swap_stores_no_freezer_marks(open_page, client):
    """BUG-140: the swap has answered, the week still loads, so the sheet shows the old recipe: its freezer marks
    are not the new recipe's. The portions are saved."""
    pg, _, pid = swap_next_week(open_page, client)
    week, week_open = gate(pg, r"/api/plan\?")
    pg.click("#dlg >> text=Anderes Rezept")
    week_request = arrived(pg, week)
    week_open.append(True)
    expect(pg.locator("#dlg h3")).to_have_text("Chili")
    pg.click("#mz >> text=Kartoffeln")
    pg.fill("#mp", "3")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#dlg")).to_be_hidden()
    week_request.continue_()
    expect(pg.locator(".card.meal .title").first).to_have_text(SWAPPED)
    [entry] = [e for e in client.get(f"/api/plan?start={date.today().isoformat()}&days=20").json() if e["id"] == pid]
    assert (entry["thaw"], entry["servings"]) == ([], 3)


@pytest.mark.parametrize("weeks", [0, 3], ids=["tile", "calendar"])
def test_another_recipe_keeps_what_was_changed_in_the_sheet(open_page, client, weeks):
    """BUG-109: portions, slot and day chosen but not saved yet, also what is typed while the swap runs; „Speichern“
    then saves them for the new recipe."""
    pg, monday, pid = swap_next_week(open_page, client)
    day = monday + timedelta(days=3, weeks=weeks)
    if weeks:
        pg.fill("#md input[type=date]", day.isoformat())
    else:
        pg.click(f"#md input[value='{day.isoformat()}']")
    tiles = pg.locator("#md input[type=radio]")
    first_tile = (monday + timedelta(weeks=weeks)).isoformat()
    expect(tiles.first).to_have_value(first_tile)
    pg.select_option("#mm", "Mittag")
    held = hold(pg, "**/api/plan/*/swap")
    pg.click("#dlg >> text=Anderes Rezept")
    request = arrived(pg, held)
    pg.fill("#mp", "5")
    request.continue_()
    expect(pg.locator("#dlg h3")).to_have_text(SWAPPED)
    expect(pg.locator("#mp")).to_have_value("5")
    expect(pg.locator("#mm")).to_have_value("Mittag")
    expect(tiles).to_have_count(14)
    expect(tiles.first).to_have_value(first_tile)
    expect(pg.locator("#md input:checked")).to_have_value(day.isoformat())
    expect(pg.locator("#md input[type=date]")).to_have_value(day.isoformat())
    expect(pg.locator("#mz")).not_to_contain_text("Sahne")  # the new recipe's ingredients
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#dlg")).to_be_hidden()
    [entry] = [e for e in client.get(f"/api/plan?start={monday.isoformat()}&days=40").json() if e["id"] == pid]
    assert (entry["day"], entry["meal"], entry["servings"]) == (day.isoformat(), "Mittag", 5)
    assert SWAPPED.fullmatch(entry["title"])


def double_tap(pg, button):
    """Two real clicks on the same place 150 ms apart by the page's clock, which stands still meanwhile, so it doesn't
    matter how long the answer and the redraw take: the second one hits the redrawn button."""
    pg.clock.install()
    pg.clock.pause_at(pg.evaluate("Date.now()") + 1000)
    box = button.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    pg.evaluate("([x, y]) => { window.tapped = document.elementFromPoint(x, y).closest('button'); }", [x, y])
    pg.mouse.click(x, y)
    pg.wait_for_function("() => !window.tapped.isConnected", polling=20)
    pg.clock.run_for(150)
    pg.mouse.click(x, y)
    pg.clock.resume()


def test_a_double_tap_with_a_quick_answer_swaps_once(open_page, client):
    """BUG-139: the second tap hits the button of the redrawn sheet; it counts with the first. A later tap swaps again."""
    seed_recipe(client, "Ratatouille", ingredients=ings(("Zucchini", 2, "Stk.", "Obst & Gemüse")))
    seed_recipe(client, "Hähnchencurry", ingredients=ings(("Hähnchenbrust", 400, "g", "Fleisch & Fisch")))
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client, "Chili")})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Chili ändern oder entfernen']")
    swaps = []
    pg.on("request", lambda r: swaps.append(r.url) if r.url.endswith("/swap") else None)
    swap = pg.locator("#dlg button", has_text="Anderes Rezept")
    double_tap(pg, swap)
    pg.wait_for_timeout(600)
    assert len(swaps) == 1
    first = pg.locator("#dlg h3").inner_text()
    assert first in ("Ratatouille", "Hähnchencurry")
    swap.click()
    expect(pg.locator("#dlg h3")).to_have_text("Ratatouille" if first == "Hähnchencurry" else "Hähnchencurry")


def test_a_double_tap_with_a_quick_answer_takes_the_recipe_off_the_list(open_page, client):
    """BUG-139: the second tap on „Auf der Liste“ doesn't open „Was brauchst du?“ over „Rückgängig“; the chip of another
    meal works at once."""
    ids = [client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client, title)}).json()["id"]
           for title in ("Chili", "Suppe")]
    for pid in ids:
        client.post("/api/shopping/recipes", json={"plan_id": pid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    on_list = pg.locator(".card.meal .cart.on")
    expect(on_list).to_have_count(2)
    double_tap(pg, on_list.first)
    pg.wait_for_timeout(600)
    expect(pg.locator("#dlg")).to_be_hidden()
    expect(on_list).to_have_count(1)
    pg.click("#toast >> text=Rückgängig")
    expect(on_list).to_have_count(2)
    pg.evaluate("""async () => {
        const chips = () => document.querySelectorAll('.card.meal .cart');
        const first = chips()[0];
        first.click();
        while (first.isConnected) await new Promise((r) => setTimeout(r, 5));
        chips()[1].click();
    }""")
    expect(on_list).to_have_count(0)


def test_a_double_tap_on_cook_more_adds_the_portions_once(open_page, client):
    """BUG-136: a second tap on „2 mehr kochen“ sends nothing: 2 + 2 portions, planned and on the shopping list."""
    client.put("/api/household", json={"persons": 4})
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    rid = seed_recipe(client, "Chili", servings=2)
    pid = client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": rid, "servings": 2}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click(".chip.warn")
    held = hold(pg, "**/api/plan/*/more")
    cook = pg.locator("#dlg button", has_text="2 mehr kochen")
    cook.evaluate("b => { b.click(); b.click(); }")
    request = arrived(pg, held)
    pg.wait_for_timeout(400)  # past the 300 ms after which the button shows that it works
    assert held == []  # the second tap sent nothing
    expect_busy(cook)
    request.continue_()
    expect(pg.locator("#dlg")).to_be_hidden()
    expect(pg.locator(".chip.warn")).to_have_count(0)
    expect(pg.locator(".card.meal")).to_contain_text("4 Portionen")
    assert [r["servings"] for r in client.get("/api/shopping").json()["recipes"]] == [4]


def test_a_double_tap_on_fill_the_week_keeps_the_undo(open_page, client):
    """BUG-137: a second tap on „Füllen“ sends nothing, so its toast doesn't replace "Rückgängig"; after a refused
    number the button works again."""
    seed_recipe(client, "Chili")
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("text=Woche füllen")
    fill = pg.locator("#dlg .actions button", has_text="Füllen")
    pg.fill("#fwp", "0")
    fill.click()
    expect(pg.locator("#fwe")).to_have_text("Portionen: eine Zahl von 1 bis 100.")
    expect_idle(fill)
    pg.fill("#fwp", "3")
    held = hold(pg, "**/api/plan/fill")
    fill.evaluate("b => { b.click(); b.click(); }")
    request = arrived(pg, held)
    pg.wait_for_timeout(400)  # past the 300 ms after which the button shows that it works
    assert held == []  # the second tap sent nothing
    expect_busy(fill)
    request.continue_()
    expect(pg.locator("#toast")).to_contain_text("1 Gericht eingeplant")
    expect(pg.locator(".card.meal")).to_contain_text("3 Portionen")
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_have_count(0)


def test_a_double_tap_on_the_week_to_the_list_keeps_the_undo(open_page, client):
    """BUG-137: a second tap on „Woche auf die Einkaufsliste“ sends nothing, so "Rückgängig" stays."""
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": seed_recipe(client, "Chili")})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    held = hold(pg, "**/api/shopping/recipes/range")
    to_list = pg.locator("button", has_text="Woche auf die Einkaufsliste")
    to_list.evaluate("b => { b.click(); b.click(); }")
    request = arrived(pg, held)
    pg.wait_for_timeout(400)  # past the 300 ms after which the button shows that it works
    assert held == []  # the second tap sent nothing
    expect_busy(to_list)
    request.continue_()
    expect(pg.locator("#toast")).to_contain_text("1 Rezept auf die Liste")
    with pg.expect_response(lambda r: r.request.method == "DELETE"):
        pg.click("#toast >> text=Rückgängig")
    assert client.get("/api/shopping").json()["recipes"] == []


def test_a_double_tap_on_the_cart_chip_keeps_the_undo(open_page, client):
    """BUG-137: a second tap on „Auf der Liste“ sends nothing, so "Rückgängig" puts the recipe back; a chip that
    opens the check sheet isn't locked while the sheet is open."""
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    client.post("/api/plan", json={"day": monday.isoformat(), "recipe_id": seed_recipe(client, "Chili")})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    cart = pg.locator(".card.meal .cart")
    cart.click()
    expect(pg.locator("#cl")).to_be_visible()
    expect_idle(cart)
    pg.click("dialog >> text=Abbrechen")
    expect(pg.locator("#dlg")).to_be_hidden()
    cart.click()
    pg.click("dialog button >> text=Auf die Liste")
    on_list = pg.locator(".card.meal .cart.on")
    expect(on_list).to_have_count(1)

    held = hold(pg, "**/api/shopping/recipes/*", "DELETE")
    on_list.evaluate("b => { b.click(); b.click(); }")
    request = arrived(pg, held)
    pg.wait_for_timeout(400)  # past the 300 ms after which the chip shows that it works
    assert held == []  # the second tap sent nothing
    expect_busy(on_list)
    request.continue_()
    expect(on_list).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(on_list).to_have_count(1)
    assert [r["title"] for r in client.get("/api/shopping").json()["recipes"]] == ["Chili"]


FILL_MAINS = (("Hähnchenbrust", "Fleisch & Fisch"), ("Rinderhack", "Fleisch & Fisch"), ("Lachsfilet", "Fleisch & Fisch"),
              ("Spaghetti", "Nudeln, Reis & Getreide"), ("Reis", "Nudeln, Reis & Getreide"), ("Kartoffeln", "Obst & Gemüse"),
              ("Zucchini", "Obst & Gemüse"))


def test_fill_the_week_with_a_leftover_day_and_undo(open_page, client):
    """Feature 0002, AC-8, AC-4, AC-7: household 3, recipes of 4: the sheet says what happens to the surplus, Thursday
    eats the leftovers of Mon-Wed, no day is short, and "Rückgängig" takes back all of it."""
    for n, (name, cat) in enumerate(FILL_MAINS):
        seed_recipe(client, f"Gericht {n + 1}", servings=4, ingredients=ings((name, 500, "g", cat)))
    client.put("/api/household", json={"persons": 3})
    context = open_page.new_context()
    context.clock.install()
    pg = open_page(context)
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("text=Woche füllen")
    expect(pg.locator("#dlg")).to_contain_text(
        "Was ein Rezept mehr ergibt, als 3 Personen essen, kommt als Reste-Tag in den nächsten Tagen dran.")
    pg.clock.pause_at(datetime.now() + timedelta(seconds=10))  # "Rückgängig" stays while all this is checked (BUG-111)
    pg.click("#dlg .actions >> text=Füllen")
    expect(pg.locator("#toast")).to_contain_text("6 Gerichte eingeplant · 1 Reste-Tag")
    expect(pg.locator(".card.meal")).to_have_count(9)
    thursday = pg.locator(".day").nth(3)
    expect(thursday.locator(".chip.leftover")).to_have_text(
        [re.compile(r"^Reste vom Mo\."), re.compile(r"^Reste vom Di\."), re.compile(r"^Reste vom Mi\.")])
    expect(pg.locator(".day").nth(0).locator(".card.meal")).to_contain_text("4 Portionen · Meal Prep")
    expect(pg.locator(".chip.warn")).to_have_count(0)  # no "Portion fehlt" / "Portionen fehlen" anywhere
    expect(pg.locator(".cart")).to_have_count(6)  # only the cook days can go on the list

    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_have_count(0)
    monday = date.today() + timedelta(days=7 - date.today().weekday())
    assert client.get(f"/api/plan?start={monday.isoformat()}&days=7").json() == []


def test_fill_the_week_without_a_household_says_so(open_page, client):
    """Feature 0002, AC-8, AC-5: without a household size the sheet says each day gets a whole recipe; no Reste-Tag."""
    for n, (name, cat) in enumerate(FILL_MAINS[:2]):
        seed_recipe(client, f"Gericht {n + 1}", servings=4, ingredients=ings((name, 500, "g", cat)))
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("[aria-label='Nächste Woche']")
    pg.click("text=Woche füllen")
    expect(pg.locator("#dlg")).to_contain_text("Ohne Haushaltsgröße (Sammlungen → ⋮ → Haushalt) plant jeder Tag ein ganzes Rezept.")
    expect(pg.locator("#dlg")).not_to_contain_text("Reste-Tag")
    pg.click("#dlg .actions >> text=Füllen")
    expect(pg.locator("#toast")).to_contain_text("2 Gerichte eingeplant · für 5 Tage passte nichts")
    expect(pg.locator("#toast")).not_to_contain_text("Reste-Tag")
    expect(pg.locator(".chip.leftover")).to_have_count(0)


def test_the_shopping_list_is_shared_as_text(open_page, client):
    client.post("/api/shopping", json={"name": "Milch"})
    client.post("/api/shopping", json={"name": "Brot"})
    client.post("/api/shopping/check", json={"name": "Brot", "unit": None, "checked": True})
    context = open_page.new_context()
    context.add_init_script("navigator.share = (data) => { window.shared = data; return Promise.resolve(); };")
    pg = open_page(context)
    pg.click("nav >> text=Einkaufsliste")
    pg.click("[aria-label='Liste teilen']")
    pg.wait_for_function("() => window.shared")  # a function: a bare expression is eval()ed, which the CSP refuses
    assert pg.evaluate("window.shared") == {"title": "Einkaufsliste", "text": "Einkaufsliste\n\nSonstiges\n• Milch"}  # checked items stay out


def test_planned_kcal_per_day_and_the_product_on_the_list(open_page, client):
    """Decision 0066: the day shows what is planned per person; the list names the linked product."""
    rid = seed_recipe(client, "Linsensuppe")
    db.q("UPDATE recipes SET facts=? WHERE id=?", '{"nutrition": {"kcal": 512}}', rid)
    pid = client.post("/api/products", json={"name": "Schlagsahne 30 %", "brand": "Weihenstephan", "kcal": 290}).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Sahne", "product_id": pid})
    pid_plan = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid}).json()["id"]
    client.post("/api/plan", json={"day": date.today().isoformat(), "title": "Kuchen bei Oma"})
    client.post("/api/shopping/recipes", json={"plan_id": pid_plan})
    pg = open_page()
    pg.click("nav >> text=Planer")
    expect(pg.locator(".day.today .section-hd small")).to_have_text(re.compile(r"mind\. \d"))
    pg.click("nav >> text=Einkaufsliste")
    expect(row(pg, "Sahne").locator(".product-name")).to_have_text("Weihenstephan Schlagsahne 30 %")
    expect(row(pg, "Kartoffeln").locator(".product-name")).to_have_count(0)


# --- Cooking mode, tags, preparation hints ------------------------------------------------------

def test_cooking_mode_steps(open_page, client):
    client.post("/api/recipes", json={"title": "Pfannkuchen", "servings": 2, "steps": ["Teig rühren", "Backen"],
                                      "ingredients": [{"name": "Mehl", "amount": 200, "unit": "g"}]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog [aria-label='Mehr Portionen']")
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator("#dlg")).to_have_class("cooking")
    expect(pg.locator(".cook-step")).to_have_text("Teig rühren")
    expect(pg.locator(".cook-hd")).to_contain_text("Schritt 1 von 2")
    pg.click(".cook-ing summary")
    expect(pg.locator(".cook-ing li")).to_have_text(["300 g Mehl"])  # 3 servings
    pg.click("dialog >> text=Weiter")
    expect(pg.locator(".cook-step")).to_have_text("Backen")
    pg.click("dialog >> text=Fertig")
    expect(pg.locator("#dlg")).not_to_have_class("cooking")
    expect(pg.locator("#rs")).to_have_text("3 Portionen")


def test_cooking_mode_shows_all_ingredients_under_a_long_step(open_page, client):
    """BUG-064: with a long step the open ingredient list isn't squeezed to one row; the sheet scrolls instead."""
    names = ["Zwiebel", "Kartoffeln", "Hähnchen", "Sahne", "Käse", "Paprika", "Brokkoli", "Petersilie"]
    client.post("/api/recipes", json={"title": "Auflauf", "servings": 3, "steps": [" ".join(["Alles gut verrühren und würzen."] * 14)],
                                      "ingredients": [{"name": n, "amount": 1, "unit": "Stk."} for n in names]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click(".cook-ing summary")
    last = pg.locator(".cook-ing li").last
    # the list is as tall as its rows (it doesn't clip them), so the sheet itself scrolls
    assert pg.evaluate("(l => l.scrollHeight - l.clientHeight)(document.querySelector('.cook-ing'))") <= 1
    last.scroll_into_view_if_needed()
    expect(last).to_be_in_viewport()
    assert pg.evaluate("document.querySelector('#dlg').scrollTop") > 0
    sheet, actions = pg.locator("#dlg").bounding_box(), pg.locator("#dlg .actions.sticky").bounding_box()
    assert actions["y"] + actions["height"] <= sheet["y"] + sheet["height"] + 0.5  # the buttons stay at the bottom


def test_cooking_mode_keeps_the_buttons_at_the_bottom_under_a_short_step(open_page, client):
    """The step still fills the free space, so the buttons sit at the bottom of the full-screen sheet (BUG-064)."""
    client.post("/api/recipes", json={"title": "Toast", "servings": 1, "steps": ["Toasten"],
                                      "ingredients": [{"name": "Brot", "amount": 1, "unit": "Stk."}]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click(".cook-ing summary")
    sheet, actions = pg.locator("#dlg").bounding_box(), pg.locator("#dlg .actions.sticky").bounding_box()
    assert abs(actions["y"] + actions["height"] - (sheet["y"] + sheet["height"])) < 1


def test_tags_and_preparation_hints(open_page, client):
    seed_recipe(client, "Linsensuppe", collection="Mittag")
    seed_recipe(client, "Salat", collection="Mittag")
    pg = open_page()
    pg.locator(".tile", has_text="Mittag").click()
    pg.locator(".card", has_text="Salat").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    veggie = pg.locator("#etags label", has_text="vegetarisch")
    expect(veggie).to_have_class(re.compile("suggested"))  # nothing from the meat counter
    veggie.click()
    pg.fill("#etn", "schnell")
    pg.press("#etn", "Enter")
    expect(pg.locator("#etags label:has(input:checked)")).to_have_text(["vegetarisch", "schnell"])
    pg.locator("#ei .row.ingredient").first.locator(".ing-more summary").click()
    pg.locator("#ei .row.ingredient").first.locator(".ip").fill("gewürfelt")
    pg.locator("#ei .row.ingredient").first.locator(".io").fill("festkochend")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#ecs")).to_have_count(0)  # back on the recipe
    expect(pg.locator("dialog .chips")).to_contain_text("vegetarisch")
    expect(pg.locator("#ri li").first).to_have_text("500 g Kartoffeln festkochend, gewürfelt")
    pg.click("dialog [aria-label=Schließen]")

    pg.click("[aria-label='Sortieren und filtern'] >> text=schnell")
    expect(pg.locator(".card b")).to_have_text([re.compile("^Salat")])
    pg.click("[aria-label='Sortieren und filtern'] >> text=schnell")
    expect(pg.locator(".card")).to_have_count(2)
    pg.click("[aria-label=Zurück]")
    pg.fill("#q", "vegetar")
    expect(pg.locator(".card b")).to_have_text([re.compile("^Salat")])


def test_backup_and_restore(open_page, client, tmp_path):
    seed_recipe(client, "Linsensuppe")
    backup = client.get("/api/backup").json()
    backup["recipes"][0]["title"] = "Linsensuppe (alt)"
    path = tmp_path / "sicherung.json"
    path.write_text(__import__("json").dumps(backup), encoding="utf-8")
    bad = tmp_path / "kaputt.json"
    bad.write_text("kein json", encoding="utf-8")
    pg = open_page()
    more(pg, "Sichern und wiederherstellen")
    expect(pg.locator("dialog a.btn")).to_have_attribute("href", "api/backup")
    restore = pg.locator("dialog label.btn", has_text="Aus Datei wiederherstellen")
    colors = restore.evaluate("el => [getComputedStyle(el).color, getComputedStyle(el).backgroundColor]")
    assert colors[0] != colors[1], f"text invisible on the button: {colors}"
    pg.set_input_files("#bf", str(bad))
    expect(pg.locator("#bm")).to_have_text("Die Datei ist keine Essensplaner-Sicherung.")
    pg.set_input_files("#bf", str(path))
    expect(pg.locator("#toast")).to_contain_text("1 Rezept hinzugefügt.")
    assert sorted(r["title"] for r in client.get("/api/recipes").json()) == ["Linsensuppe", "Linsensuppe (alt)"]


def test_a_refused_backup_says_why_and_saves_no_file(open_page, client):
    """BUG-152: „Datei sichern“ asks first: a refusal (the Ernährungstagebuch is stopped) is said in the dialog, and
    the browser neither opens nor saves the error; the next try downloads the file."""
    seed_recipe(client, "Linsensuppe")
    pg = open_page()
    downloads = []
    pg.on("download", downloads.append)
    more(pg, "Sichern und wiederherstellen")
    held = hold(pg, "**/api/backup/check", "GET")
    save = pg.locator("dialog a.btn", has_text="Datei sichern")
    save.click()
    request = arrived(pg, held)
    expect(save).to_have_attribute("aria-busy", "true")
    save.click()  # no second one meanwhile
    request.fulfill(status=424, json={"detail": "Das Ernährungstagebuch läuft nicht."})
    expect(pg.locator("#bm")).to_have_text("Das Ernährungstagebuch läuft nicht.")
    expect(save).not_to_have_attribute("aria-busy", "true")
    assert (downloads, held) == ([], [])
    with pg.expect_download() as saved:
        save.click()
        arrived(pg, held).fallback()
    assert re.fullmatch(r"essensplaner-\d{4}-\d\d-\d\d\.json", saved.value.suggested_filename)
    expect(pg.locator("#bm")).to_have_text("")


# --- Batch 2: meal slots, suggestions, notes, timers, photos, frequent items ---------------------

def test_meal_slot_in_plan_form_and_menu(open_page, client):
    rid = seed_recipe(client, "Müsli")
    seed_recipe(client, "Linsensuppe")
    today = date.today().isoformat()
    client.post("/api/plan", json={"day": today, "recipe_id": rid, "meal": "Abend"})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card", has_text="Linsensuppe").click()
    pg.click("dialog >> text=Einplanen")
    pg.select_option("#pml", "Mittag")
    pg.click("dialog button >> text=Einplanen")
    pg.click("dialog >> text=Zum Planer")
    meals = pg.locator(".card.meal")
    expect(meals.nth(0)).to_contain_text("Linsensuppe")  # lunch before dinner
    expect(meals.nth(0)).to_contain_text("Mittag ·")
    pg.click("[aria-label='Müsli ändern oder entfernen']")
    expect(pg.locator("#mm")).to_have_value("Abend")
    pg.select_option("#mm", "Frühstück")
    pg.click("#dlg .actions >> text=Speichern")
    expect(meals.nth(0)).to_contain_text("Müsli")
    expect(meals.nth(0)).to_contain_text("Frühstück ·")


def test_other_suggestions_and_tag_filter(open_page, client):
    for n in range(8):
        seed_recipe(client, f"Rezept {n}")
    client.post("/api/recipes", json={"title": "Schnelle Nudeln", "servings": 2, "tags": ["schnell"], "steps": ["Kochen"],
                                      "ingredients": [{"name": "Nudeln", "amount": 250, "unit": "g"}]})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("text=Was kochen wir?")
    cards = pg.locator("dialog .card")
    expect(cards).to_have_count(6)
    first = cards.locator("b").all_inner_texts()
    pg.click("dialog >> text=Andere Vorschläge")
    expect(cards).to_have_count(3)
    assert not set(cards.locator("b").all_inner_texts()) & set(first)
    pg.click("dialog .chips >> text=schnell")
    expect(cards.locator("b")).to_have_text([re.compile("^Schnelle Nudeln")])
    expect(pg.locator("dialog >> text=Andere Vorschläge")).to_have_count(0)


def test_recipe_notes(open_page, client):
    rid = seed_recipe(client, "Linsensuppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Notiz hinzufügen")
    pg.fill("#nt", "Beim nächsten Mal weniger Salz")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("dialog .notes")).to_have_text("Beim nächsten Mal weniger Salz")
    assert client.get(f"/api/recipes/{rid}").json()["notes"] == "Beim nächsten Mal weniger Salz"
    pg.click("dialog .notes")
    expect(pg.locator("#nt")).to_have_value("Beim nächsten Mal weniger Salz")
    pg.fill("#nt", "")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("dialog >> text=Notiz hinzufügen")).to_be_visible()


def test_cooking_timer(open_page, client):
    client.post("/api/recipes", json={"title": "Reis", "servings": 2, "steps": ["Reis 1 Sek. ziehen lassen", "Servieren"],
                                      "ingredients": [{"name": "Reis", "amount": 200, "unit": "g"}]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click("dialog >> text=Timer 1 Sek.")
    expect(pg.locator("#timerctl .timer-row")).to_have_count(1)
    expect(pg.locator("#toast")).to_contain_text("Timer „1 Sek.“ ist abgelaufen.", timeout=5000)
    expect(pg.locator("#timerctl .timer-row")).to_have_count(0)
    pg.click("dialog >> text=Timer 1 Sek.")
    pg.click("#timerctl [aria-label='Timer 1 Sek. beenden']")  # stopped by hand
    expect(pg.locator("#timerctl .timer-row")).to_have_count(0)


def test_import_from_a_photo(open_page, client, monkeypatch, claude_key):
    from app import importer
    seen = {}

    def fake(url, caption, cookies, cookie_note=None, known_names=(), images=()):
        seen.update(images=len(images))
        return {"recipe_found": True, "title": "Omas Kuchen", "servings": 8, "steps": ["Backen"], "thumbnail": None,
                "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "ABC"]}
    monkeypatch.setattr(importer, "import_one", fake)
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.set_input_files("#ii", files=[{"name": f"seite{n}.png", "mimeType": "image/png", "buffer": png()} for n in (1, 2)])
    expect(pg.locator("#iin")).to_have_text("2 Bilder ausgewählt")
    pg.click("#ib")
    expect(pg.locator("#toast")).to_contain_text("„Omas Kuchen“ importiert.", timeout=20000)
    assert seen == {"images": 2}


def test_frequent_items_and_store_order(open_page, client):
    for _ in range(2):
        for name in ("Klopapier", "Äpfel"):
            client.post("/api/shopping", json={"name": name})
        client.delete("/api/shopping")
    rid = seed_recipe(client, "Auflauf", ingredients=[
        {"name": "Sahne", "amount": 200, "unit": "ml", "category": "Milch, Käse & Eier"},
        {"name": "Nudeln", "amount": 500, "unit": "g", "category": "Nudeln, Reis & Getreide"},
        {"name": "Zucchini", "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"},
        {"name": "Milch", "amount": 2, "unit": "EL", "category": "Milch, Käse & Eier"},
        {"name": "Milch", "amount": 100, "unit": "ml", "category": "Milch, Käse & Eier"}])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    expect(pg.locator("h4")).to_have_text(["Obst & Gemüse", "Nudeln, Reis & Getreide", "Milch, Käse & Eier"])
    expect(row(pg, "Milch").locator(".q")).to_have_text("130 ml")
    expect(pg.locator(".frequent .chip")).to_have_count(2)
    pg.click(".frequent >> text=Klopapier")
    expect(row(pg, "Klopapier")).to_have_count(1)
    expect(pg.locator(".frequent .chip")).to_have_text(["Äpfel"])


# --- Batch 3: timers survive a reload, "n.B." next to an amount ------------------------------------

def test_an_import_that_ends_while_the_app_is_closed_is_announced_on_return(open_page, client, monkeypatch, claude_key):
    """Closing the Companion app ends the session: the job id must outlive it (BUG-008)."""
    from app import importer
    closed = threading.Event()

    def fail_later(*a, **k):
        closed.wait(10)
        raise RuntimeError("Das Rezept steht nur in den Kommentaren")
    monkeypatch.setattr(importer, "import_one", fail_later)
    context = open_page.new_context()
    pg = open_page(context)
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.fill("#u", "https://www.instagram.com/p/late/")
    pg.click("#ib")
    expect(pg.locator("#imports")).to_contain_text("Ein Rezept wird importiert")
    pg.close()  # the app is closed while the import runs
    closed.set()
    deadline = time.time() + 10
    while client.get("/api/imports").json()[0]["status"] == "running" and time.time() < deadline:
        time.sleep(0.1)
    pg = open_page(context)  # reopened later: a new session on the same device
    expect(pg.locator("#toast")).to_contain_text("Import fehlgeschlagen: Das Rezept steht nur in den Kommentaren", timeout=10000)
    expect(pg.locator("#toast")).to_contain_text("Nochmal")
    for _ in range(50):
        if client.get("/api/imports").json() == []:
            break
        time.sleep(0.1)
    assert client.get("/api/imports").json() == []  # dismissed, so it is announced once


def test_timer_survives_a_reload(open_page, client):
    client.post("/api/recipes", json={"title": "Reis", "servings": 2, "steps": ["Reis 20 Minuten quellen lassen", "Servieren"],
                                      "ingredients": [{"name": "Reis", "amount": 200, "unit": "g"}]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click("dialog >> text=Timer 20 Min.")
    expect(pg.locator("#timerctl .timer-row b")).to_have_text(re.compile(r"^(20:00|19:5\d)$"))
    expect(pg.locator("#timerbar")).to_be_hidden()  # the cooking mode shows it in its header
    pg.reload()
    expect(pg.locator("#timerbar .timer")).to_contain_text(re.compile(r"19:\d\d"))
    pg.click("#timerbar .timer")  # stops it
    expect(pg.locator("#timerbar")).to_be_hidden()
    pg.reload()
    pg.wait_for_timeout(1500)
    expect(pg.locator("#timerbar .timer")).to_have_count(0)


def test_timer_that_ended_while_closed_rings_on_return(open_page):
    pg = open_page()
    pg.evaluate("localStorage.setItem('cookTimers', JSON.stringify([{id: 1, label: '5 Min.', end: Date.now() - 1000}]))")
    pg.reload()
    expect(pg.locator("#toast")).to_contain_text("Timer „5 Min.“ ist abgelaufen.")
    assert pg.evaluate("localStorage.getItem('cookTimers')") is None


def test_a_timer_started_on_another_device_runs_here_too(open_page, client):
    """Decision 0067: the page takes the server's timers when it opens and every few seconds; one stopped
    on the other device goes away here."""
    client.put("/api/timers/kitchen-tablet-1", json={"seconds": 600, "label": "10 Min.", "recipe": "Linsensuppe"})
    pg = open_page()
    expect(pg.locator("#timerbar .timer")).to_contain_text(re.compile(r"^\s*(10:00|9:5\d)\s*$"))
    client.delete("/api/timers/kitchen-tablet-1")
    pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # as when coming back to the app
    expect(pg.locator("#timerbar")).to_be_hidden()


def test_a_timer_started_here_is_on_the_server(open_page, client):
    client.post("/api/recipes", json={"title": "Reis", "servings": 2, "steps": ["Reis 20 Minuten quellen lassen"],
                                      "ingredients": [{"name": "Reis", "amount": 200, "unit": "g"}]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click("dialog >> text=Timer 20 Min.")
    for _ in range(50):
        if client.get("/api/timers").json()["timers"]:
            break
        pg.wait_for_timeout(100)
    [t] = client.get("/api/timers").json()["timers"]
    assert (t["label"], t["recipe"]) == ("20 Min.", "Reis") and 1190 < t["seconds"] <= 1200


def test_to_taste_next_to_an_amount(open_page, client):
    for title, amount in (("Tabouleh", 1), ("Suppe", None)):
        rid = seed_recipe(client, title, ingredients=[{"name": "Petersilie", "amount": amount, "unit": "Bund", "category": "Obst & Gemüse"}])
        client.post("/api/shopping/recipes", json={"recipe_id": rid})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    expect(row(pg, "Petersilie").locator(".q")).to_have_text("1 Bund + n.B.")



# --- Batch 4: cooking mode details, times and nutrition (decision 0033) ---------------------------

def test_cooking_mode_keeps_ingredients_open_and_adjusts_timers(open_page, client):
    client.post("/api/recipes", json={"title": "Nudeln", "servings": 2,
                                      "steps": ["Nudeln 10 bis 15 Minuten kochen", "Abgießen", "Servieren"],
                                      "ingredients": [{"name": "Nudeln", "amount": 250, "unit": "g"}]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator("dialog .chips [data-act=startTimer]")).to_have_text(["Timer 10 Min.", "Timer 15 Min."])
    pg.click("dialog >> text=Timer 10 Min.")
    clock = pg.locator("#timerctl .timer-row b")
    expect(clock).to_have_text(re.compile(r"^(10:00|9:5\d)$"))
    pg.click("#timerctl [aria-label='Fünf Minuten mehr']")
    expect(clock).to_have_text(re.compile(r"^(15:00|14:5\d)$"))
    pg.click("#timerctl [aria-label='Eine Minute weniger']")
    expect(clock).to_have_text(re.compile(r"^(14:00|13:5\d)$"))
    stored = pg.evaluate("JSON.parse(localStorage.getItem('cookTimers'))[0].end - Date.now()")
    assert 13 * 60_000 < stored <= 14 * 60_000  # the change is kept for a reload

    pg.click(".cook-ing summary")
    pg.click("dialog >> text=Weiter")
    expect(pg.locator(".cook-step")).to_have_text("Abgießen")
    expect(pg.locator(".cook-ing")).to_have_attribute("open", "")  # still open on the next step
    expect(clock).to_have_count(1)  # the timer stays visible across steps
    pg.click(".cook-ing summary")
    pg.click("dialog >> text=Zurück")
    expect(pg.locator(".cook-ing")).not_to_have_attribute("open", "")




SWIPE = """([from, to]) => {
  const el = document.querySelector('.cook-step');
  const y = el.getBoundingClientRect().top + 10;
  const touch = (x) => new Touch({ identifier: 1, target: el, clientX: x, clientY: y });
  el.dispatchEvent(new TouchEvent('touchstart', { touches: [touch(from)], changedTouches: [touch(from)], bubbles: true }));
  el.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [touch(to)], bubbles: true }));
}"""


def test_swiping_changes_the_cooking_step(browser, base_url, open_page, client):
    """Left for the next step, right for the one before; a short move is a tap (review UX-13)."""
    client.post("/api/recipes", json={"title": "Nudeln", "servings": 2, "steps": ["Wasser kochen", "Nudeln rein", "Abgießen"],
                                      "ingredients": [{"name": "Nudeln", "amount": 250, "unit": "g"}]})
    context = browser.new_context(viewport=PHONE, has_touch=True)
    try:
        pg = open_page(context)
        pg.locator(".tile", has_text="Alle Rezepte").click()
        pg.locator(".card").click()
        pg.click("dialog >> text=Kochmodus")
        expect(pg.locator(".cook-step")).to_have_text("Wasser kochen")
        pg.evaluate(SWIPE, [300, 120])
        expect(pg.locator(".cook-step")).to_have_text("Nudeln rein")
        pg.evaluate(SWIPE, [300, 280])  # too short
        expect(pg.locator(".cook-step")).to_have_text("Nudeln rein")
        pg.evaluate(SWIPE, [100, 300])
        expect(pg.locator(".cook-step")).to_have_text("Wasser kochen")
        pg.evaluate(SWIPE, [100, 300])  # the first step stays
        expect(pg.locator(".cook-step")).to_have_text("Wasser kochen")
    finally:
        context.close()

def test_cooking_timers_are_reported_to_the_server(open_page, client, monkeypatch):
    """Inside HA the server fires an event when a timer ends, for a phone notification (decision 0062)."""
    from app import timers
    cook_timers = timers.CookTimers(lambda data: None)
    monkeypatch.setattr(state, "cook_timers", cook_timers)
    client.post("/api/recipes", json={"title": "Nudeln", "servings": 2, "steps": ["Nudeln 10 Minuten kochen"],
                                      "ingredients": [{"name": "Nudeln", "amount": 250, "unit": "g"}]})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click("dialog >> text=Timer 10 Min.")
    key = pg.evaluate("JSON.parse(localStorage.getItem('cookTimers'))[0].key")
    deadline = time.monotonic() + 5
    while cook_timers.running() != [key] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert cook_timers.running() == [key]
    timer = cook_timers.timers[key]
    assert 590 <= timer.interval <= 600 and timer.args[1]["recipe"] == "Nudeln"
    pg.click("#timerctl [aria-label='Fünf Minuten mehr']")
    while cook_timers.timers.get(key) is timer and time.monotonic() < deadline:
        time.sleep(0.05)
    assert 890 <= cook_timers.timers[key].interval <= 900  # restarted with the new time
    pg.click("#timerctl [aria-label^='Timer 10 Min. beenden']")
    while cook_timers.running() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert cook_timers.running() == []
    cook_timers.stop_all()

def test_times_and_nutrition_in_the_recipe(open_page, client, monkeypatch, claude_key):
    from app import importer
    rid = seed_recipe(client, "Linsensuppe")
    monkeypatch.setattr(importer, "estimate_facts", lambda r, page=None: {
        "prep_minutes": 15, "cook_minutes": 30, "times_from_text": False,
        "nutrition": {"kcal": 420, "protein": 21, "carbs": 50, "fat": 12}, "nutrition_from_text": False})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Zeiten und Nährwerte ermitteln")
    facts = pg.locator("dialog .facts")
    expect(facts).to_contain_text("15 Min. Arbeitszeit · 45 Min. gesamt geschätzt")
    expect(facts).to_contain_text("420 kcal · 21 g Eiweiß · 50 g Kohlenhydrate · 12 g Fett pro Portion geschätzt")
    pg.click("dialog [aria-label=Schließen]")
    expect(pg.locator(".card small")).to_contain_text("45 Min.")

    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    expect(pg.locator("#eft")).to_have_value("15")
    pg.fill("#efc", "40")  # own value: the times are no longer an estimate, the nutrition still is
    pg.click("#dlg .actions >> text=Speichern")
    expect(facts).to_contain_text("15 Min. Arbeitszeit · 55 Min. gesamt")
    expect(facts.locator("p").first).not_to_contain_text("geschätzt")
    expect(facts.locator("p").nth(1)).to_contain_text("geschätzt")
    stored = client.get(f"/api/recipes/{rid}").json()["facts"]
    assert (stored["cook_minutes"], stored["times_estimated"], stored["nutrition_estimated"]) == (40, False, True)


def test_failed_times_and_nutrition_say_why(open_page, client, claude_key):
    """BUG-079: the recipe sheet is drawn again after the error, and its message stays visible."""
    seed_recipe(client, "Linsensuppe")
    pg = open_page()
    pg.route("**/api/recipes/*/facts", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Zeiten und Nährwerte ermitteln")
    expect(pg.locator("#toast")).to_have_text("Kaputt")
    expect(pg.locator("dialog").get_by_role("button", name="Zeiten und Nährwerte ermitteln")).to_be_enabled()  # drawn again
    expect(pg.locator("#toast")).to_be_visible()
    expect(pg.locator("#toast")).to_be_hidden(timeout=8000)  # and goes after its usual time


def determine_times(page, title):
    """Opens a recipe from the list and taps „Zeiten und Nährwerte ermitteln“: the held request."""
    held = hold(page, "**/api/recipes/*/facts")
    page.locator(".card", has_text=title).click()
    page.click("dialog >> text=Zeiten und Nährwerte ermitteln")
    return arrived(page, held)


TEN_MINUTES = '{"prep_minutes": 10, "cook_minutes": 0}'


@pytest.mark.parametrize("status", [200, 500])
def test_a_recipe_closed_while_its_times_are_determined_stays_closed(open_page, client, status):
    """BUG-095: the sheet opened again by itself when the answer came; now only the page is drawn again, and an
    error is readable on it."""
    rid = seed_recipe(client, "Linsensuppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    request = determine_times(pg, "Linsensuppe")
    pg.click("dialog [aria-label=Schließen]")
    expect(pg.locator("#dlg")).to_be_hidden()
    db.q("UPDATE recipes SET facts=? WHERE id=?", TEN_MINUTES, rid)
    request.fulfill(status=status, json={"detail": "Kaputt"} if status == 500 else {})
    expect(pg.locator(".card")).to_contain_text("10 Min.")  # drawn again: the last thing the action does
    expect(pg.locator("#dlg")).to_be_hidden()
    if status == 500:
        expect(pg.locator("#toast")).to_have_text("Kaputt")
        expect(pg.locator("#toast")).to_be_visible()


def test_another_recipe_opened_while_times_are_determined_stays_open(open_page, client):
    """BUG-095: the first recipe replaced it when the answer came."""
    rid = seed_recipe(client, "Linsensuppe")
    seed_recipe(client, "Salat")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    request = determine_times(pg, "Linsensuppe")
    pg.click("dialog [aria-label=Schließen]")
    pg.locator(".card", has_text="Salat").click()
    expect(pg.locator("#dlg h3")).to_have_text("Salat")
    db.q("UPDATE recipes SET facts=? WHERE id=?", TEN_MINUTES, rid)
    request.fulfill(json={})
    expect(pg.locator(".card", has_text="Linsensuppe")).to_contain_text("10 Min.")
    expect(pg.locator("#dlg h3")).to_have_text("Salat")


def test_a_recipe_opened_again_while_its_times_are_determined_shows_them(open_page, client):
    """BUG-095: closed and opened again meanwhile, it is drawn with the new times and keeps the portions shown."""
    rid = seed_recipe(client, "Linsensuppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    request = determine_times(pg, "Linsensuppe")
    pg.click("dialog [aria-label=Schließen]")
    pg.locator(".card").click()
    pg.click("dialog [aria-label='Mehr Portionen']")
    expect(pg.locator("#rs")).to_have_text("3 Portionen")
    db.q("UPDATE recipes SET facts=? WHERE id=?", TEN_MINUTES, rid)
    request.fulfill(json={})
    expect(pg.locator("#dlg .facts")).to_contain_text("10 Min. gesamt")
    expect(pg.locator("#rs")).to_have_text("3 Portionen")


def answered(page, request):
    """Lets a held request through and waits until the app has worked on its answer (a later one is back too)."""
    with page.expect_response(request.request.url) as answer:
        request.continue_()
    answer.value.finished()
    page.evaluate("async () => { for (let i = 0; i < 3; i++) await (await fetch('api/health')).text(); }")


def close_sheet(page, how):
    if how == "back":
        page.go_back()
    else:
        page.keyboard.press("Escape")
    expect(page.locator("#dlg")).to_be_hidden()


def write_note(page):
    page.click("#dlg >> text=Notiz hinzufügen")
    page.fill("#nt", "Weniger Salz")


def open_product_dialog(page):
    page.click("#ri li >> text=Salz")
    expect(page.locator("#dlg h3")).to_have_text("Salz")


# What draws the recipe's sheet again: (what comes before, the tap, the request it waits for: method and path).
TO_THE_RECIPE = {
    "star": (None, "#dlg [aria-label='4 Sterne']", "GET", "recipes/1"),
    "star, still saving": (None, "#dlg [aria-label='4 Sterne']", "PUT", "recipes/1/rating"),
    "Fertig": (lambda pg: pg.click("#dlg >> text=Kochmodus"), "#dlg >> text=Fertig", "GET", "recipes/1"),
    "note": (write_note, "#dlg >> text=Speichern", "GET", "recipes/1"),
    "note, still saving": (write_note, "#dlg >> text=Speichern", "PUT", "recipes/1/notes"),
    "note cancelled": (write_note, "#dlg >> text=Abbrechen", "GET", "recipes/1"),
    "editor": (lambda pg: pg.click("#dlg [aria-label=Bearbeiten]"), "#dlg .actions >> text=Speichern", "PUT", "recipes/1"),
    "put on the list": (lambda pg: pg.click("#dlg >> text=Einkaufsliste"), "#dlg >> text=Auf die Liste", "POST", "shopping/recipes"),
    "back from the check dialog": (lambda pg: pg.click("#dlg >> text=Einkaufsliste"), "#dlg >> text=Abbrechen", "GET", "recipes/1"),
    "no product needed": (open_product_dialog, "#dlg >> text=Kein Produkt nötig", "PUT", "ingredients/loose"),
}


def wait_for_the_recipe(page, action):
    """Opens the recipe „Suppe“ and does what draws its sheet again; the held request."""
    before, tap, method, path = TO_THE_RECIPE[action]
    page.locator(".tile", has_text="Alle Rezepte").click()
    page.locator(".card", has_text="Suppe").click()
    expect(page.locator("#dlg h3")).to_have_text("Suppe")
    if before:
        before(page)
    held = hold(page, f"**/api/{path}", method=method)
    page.click(tap)
    return arrived(page, held)


@pytest.mark.parametrize("action", TO_THE_RECIPE)
def test_a_recipe_closed_while_it_loads_stays_closed(open_page, client, action):
    """BUG-170: the sheet opened again by itself when the answer came."""
    seed_recipe(client, "Suppe")
    pg = open_page()
    request = wait_for_the_recipe(pg, action)
    close_sheet(pg, "back" if action == "star" else "Escape")
    answered(pg, request)
    pg.wait_for_load_state("networkidle")
    expect(pg.locator("#dlg")).to_be_hidden()
    layers_open(pg, 1)  # the collection's


@pytest.mark.parametrize("action", ["star", "star, still saving", "note", "Fertig"])
def test_another_recipe_opened_while_one_loads_stays_open(open_page, client, action):
    """BUG-170: the first recipe replaced it when the answer came."""
    seed_recipe(client, "Suppe")
    seed_recipe(client, "Salat")
    pg = open_page()
    request = wait_for_the_recipe(pg, action)
    close_sheet(pg, "Escape")
    pg.locator(".card", has_text="Salat").click()
    expect(pg.locator("#dlg h3")).to_have_text("Salat")
    answered(pg, request)
    pg.wait_for_load_state("networkidle")
    expect(pg.locator("#dlg h3")).to_have_text("Salat")
    pg.click("#dlg [aria-label='Mehr Portionen']")  # and works on its own recipe
    expect(pg.locator("#ri li").first).to_have_text("750 g Kartoffeln")


@pytest.mark.parametrize("first", ["Suppe", "Salat"])
def test_of_two_cards_tapped_quickly_the_second_opens(open_page, client, first):
    """BUG-170: whichever answer comes first; a sheet opened meanwhile (⋮) isn't replaced either."""
    seed_recipe(client, "Suppe")
    seed_recipe(client, "Salat")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    held = {title: hold(pg, f"**/api/recipes/{n}", method="GET") for n, title in ((1, "Suppe"), (2, "Salat"))}
    requests = {}
    for title in ("Suppe", "Salat"):
        pg.locator(".card", has_text=title).click()
        requests[title] = arrived(pg, held[title])
    answered(pg, requests.pop(first))
    answered(pg, *requests.values())
    expect(pg.locator("#dlg h3")).to_have_text("Salat")

    close_sheet(pg, "Escape")
    pg.locator(".card", has_text="Suppe").click()
    request = arrived(pg, held["Suppe"])
    pg.click("[aria-label='Rezept hinzufügen']")
    expect(pg.locator("#dlg h3")).to_have_text("Rezept hinzufügen")
    answered(pg, request)
    expect(pg.locator("#dlg h3")).to_have_text("Rezept hinzufügen")


def test_two_ratings_in_a_row_show_the_last_one(open_page, client):
    """The first one draws the sheet again while the second is on its way: that is no other sheet (BUG-170)."""
    seed_recipe(client, "Suppe")
    pg = open_page()
    first = wait_for_the_recipe(pg, "star, still saving")
    held = hold(pg, "**/api/recipes/1/rating", method="PUT")
    pg.click("#dlg [aria-label='2 Sterne']")
    second = arrived(pg, held)
    answered(pg, first)
    expect(pg.locator("#dlg .stars .on")).to_have_count(4)
    answered(pg, second)
    expect(pg.locator("#dlg .stars .on")).to_have_count(2)


@pytest.mark.parametrize("answer", ["saved", "refused"])
def test_another_editor_opened_while_a_recipe_is_saved_is_its_own(open_page, client, answer):
    """BUG-170: the second editor stays open now; the first one's answer must not make it save into the first recipe."""
    seed_recipe(client, "Suppe")
    seed_recipe(client, "Salat")
    pg = open_page()
    request = wait_for_the_recipe(pg, "editor")
    close_sheet(pg, "Escape")
    pg.locator(".card", has_text="Salat").click()
    expect(pg.locator("#dlg h3")).to_have_text("Salat")
    pg.click("#dlg [aria-label=Bearbeiten]")
    pg.fill("#et", "Gurkensalat")
    if answer == "saved":
        answered(pg, request)
    else:
        request.fulfill(status=422, json={"detail": "Kaputt"})
        expect(pg.locator("#toast")).to_have_text("Kaputt")
        pg.evaluate("document.querySelector('#toast').hidePopover()")  # it covers the buttons
    expect(pg.locator("#et")).to_have_value("Gurkensalat")
    expect(pg.locator("#em")).to_be_empty()
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#dlg h3")).to_have_text("Gurkensalat")
    assert {r["id"]: r["title"] for r in client.get("/api/recipes").json()} == {1: "Suppe", 2: "Gurkensalat"}


def test_another_product_dialog_opened_while_one_is_saved_works(open_page, client):
    """BUG-170: the same with the product of an ingredient."""
    seed_recipe(client, "Suppe")
    pg = open_page()
    request = wait_for_the_recipe(pg, "no product needed")
    close_sheet(pg, "Escape")
    pg.locator(".card").click()
    pg.click("#ri li >> text=Sahne")
    expect(pg.locator("#dlg h3")).to_have_text("Sahne")
    answered(pg, request)
    expect(pg.locator("#dlg h3")).to_have_text("Sahne")
    pg.click("#dlg >> text=Zurück")
    expect(pg.locator("#dlg h3")).to_have_text("Suppe")


def test_fill_times_and_nutrition_for_all_recipes(open_page, client, monkeypatch, claude_key):
    from app import importer
    for title in ("Suppe", "Salat"):
        seed_recipe(client, title)
    monkeypatch.setattr(importer, "estimate_facts", lambda r, page=None: {"prep_minutes": 10, "cook_minutes": 0, "seasons": []})
    monkeypatch.setattr(importer, "estimate_ingredients", lambda items: {
        i["name"].casefold(): {"name": i["name"], "kcal": 80, "protein": 2, "carbs": 15, "fat": 1, "unit_grams": {}} for i in items})
    pg = open_page()
    dot = pg.locator("#more-dot")
    expect(dot).to_be_visible()  # a hint waits in the ⋮ menu (decision 0072)
    pg.click("[aria-label=Mehr]")
    expect(dot).to_be_hidden()
    expect(pg.locator("#dlg .hint")).to_contain_text("2 Rezepte ohne vollständige Zeiten, Nährwerte oder Saison")
    pg.click("#dlg .hint >> text=Ermitteln")
    expect(pg.locator("#dlg")).to_contain_text("Für 2 Rezepte Zeiten, Nährwerte und Saison ermitteln? Das sind bis zu 2 Anfragen an Claude")
    pg.click("#dlg .actions >> text=Jetzt")
    expect(pg.locator("#toast")).to_contain_text("Zeiten, Nährwerte und Saison für 2 Rezepte ermittelt.", timeout=10000)
    expect(pg.locator("#factsfill")).to_be_empty()
    assert all(r["facts"]["prep_minutes"] == 10 for r in client.get("/api/recipes").json())

    seed_recipe(client, "Neu")
    pg.reload()
    expect(dot).to_be_visible()  # a new recipe without values is a new hint
    pg.click("[aria-label=Mehr]")
    expect(pg.locator("#dlg .hint")).to_contain_text("1 Rezept ohne vollständige Zeiten, Nährwerte oder Saison")
    pg.click("#dlg >> text=Schließen")
    expect(pg.locator("#dlg")).to_be_hidden()
    layers_open(pg, 0)  # the dialog's history entry goes first: it would abort the reload
    with pg.expect_response("**/api/facts") as answer:
        pg.reload()
    assert answer.value.json()["missing"] == 1  # the hint is known again
    expect(dot).to_be_hidden()  # seen: comes back only when more recipes are missing


@pytest.mark.parametrize("late", ["facts", "recipes/duplicates"])
def test_a_hint_seen_before_brings_no_dot_after_an_early_menu(open_page, client, late):
    """BUG-116: ⋮ opened before the hints had loaded stored 0 as seen, so the dot came back with them."""
    seed_recipe(client, "Linsensuppe")
    seed_recipe(client, "Linsensuppe!")
    pg = open_page()
    pg.wait_for_load_state("networkidle")  # both hints have arrived
    dot = pg.locator("#more-dot")
    expect(dot).to_be_visible()
    pg.click("[aria-label=Mehr]")
    expect(pg.locator("#dlg .hint")).to_have_count(2)
    pg.click("#dlg >> text=Schließen")
    expect(dot).to_be_hidden()
    layers_open(pg, 0)  # the dialog's history entry goes first: it would abort the reload
    held = hold(pg, f"**/api/{late}", method="GET")
    pg.reload()
    request = arrived(pg, held)
    pg.click("[aria-label=Mehr]")
    expect(pg.locator("#dlg h3")).to_have_text("Mehr")
    pg.click("#dlg >> text=Schließen")
    with pg.expect_response(f"**/api/{late}") as answer:
        request.continue_()
    answer.value.finished()
    pg.wait_for_timeout(500)  # the answer changes nothing on the page: time for the dot to come back
    expect(dot).to_be_hidden()
    pg.click("[aria-label=Mehr]")
    expect(pg.locator("#dlg .hint")).to_have_count(2)  # it had arrived


def test_a_fill_run_that_ends_before_its_start_is_answered_still_shows_the_result(open_page, client, monkeypatch, claude_key):
    # BUG-069: a quick run (here: forced) is over when POST api/facts answers; the result toast still shows
    from app import importer, jobs
    monkeypatch.setattr(importer, "estimate_facts", lambda r, page=None: {"prep_minutes": 10, "cook_minutes": 0, "seasons": []})
    monkeypatch.setattr(importer, "estimate_ingredients", lambda items: {
        i["name"].casefold(): {"name": i["name"], "kcal": 80, "protein": 2, "carbs": 15, "fat": 1, "unit_grams": {}} for i in items})
    start = jobs.FactsFiller.start

    def start_and_finish(self, batch=False):
        start(self, batch)
        self.join()
    monkeypatch.setattr(jobs.FactsFiller, "start", start_and_finish)
    seed_recipe(client, "Suppe")
    pg = open_page()
    expect(pg.locator("#more-dot")).to_be_visible()  # the hint has arrived
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ermitteln")
    pg.click("#dlg .actions >> text=Jetzt")
    expect(pg.locator("#toast")).to_contain_text("Zeiten, Nährwerte und Saison für 1 Rezept ermittelt.")
    pg.click("[data-name='*']")
    expect(pg.locator(".card")).to_contain_text("10 Min.")  # drawn again with the new times


def type_in(page, field):
    """Types „Suppx“ and puts the caret before the x."""
    page.click(field)
    page.keyboard.type("Suppx")
    page.keyboard.press("ArrowLeft")


def expect_still_typing(page, field):
    """The same field with the focus and the caret: what is typed next lands where it should."""
    expect(page.locator(field)).to_have_value("Suppx")
    expect(page.locator(field)).to_be_focused()
    page.keyboard.press("Delete")
    page.keyboard.type("e")
    expect(page.locator(field)).to_have_value("Suppe")


def mark(page, field):
    """Marks the field, to see that it is never replaced (a phone's keyboard belongs to the element)."""
    page.locator(field).evaluate("el => { el.dataset.mark = '1'; }")


def test_the_search_keeps_the_focus_when_the_times_arrive(open_page, client):
    """BUG-174: the page was drawn again, and the phone's keyboard closed. The cards show the times at once."""
    rid = seed_recipe(client, "Suppx-Topf")
    pg = open_page()
    pg.fill("#q", "topf")
    request = determine_times(pg, "Suppx-Topf")
    close_sheet(pg, "Escape")
    pg.fill("#q", "")
    mark(pg, "#q")
    type_in(pg, "#q")
    db.q("UPDATE recipes SET facts=? WHERE id=?", TEN_MINUTES, rid)
    request.fulfill(json={})
    expect(pg.locator(".card")).to_contain_text("10 Min.")
    expect(pg.locator("#q[data-mark]")).to_be_focused()
    expect_still_typing(pg, "#q")


def test_the_search_tapped_while_the_page_is_drawn_again_keeps_the_focus(open_page, client):
    """BUG-174: nobody typed when the times arrived, but someone does when the page is ready."""
    rid = seed_recipe(client, "Suppx-Topf")
    pg = open_page()
    pg.fill("#q", "topf")
    request = determine_times(pg, "Suppx-Topf")
    close_sheet(pg, "Escape")
    pg.fill("#q", "")
    pg.evaluate("document.activeElement.blur()")
    db.q("UPDATE recipes SET facts=? WHERE id=?", TEN_MINUTES, rid)
    held = []  # only the page's request waits, not the one for the cards alone
    pg.route("**/api/recipes", lambda route: route.fallback() if held else held.append(route))
    request.fulfill(json={})
    for _ in range(100):  # route handlers run while Playwright waits
        if held:
            break
        pg.wait_for_timeout(50)
    type_in(pg, "#q")
    held[0].continue_()
    expect(pg.locator(".card")).to_contain_text("10 Min.")
    expect_still_typing(pg, "#q")


def test_a_new_item_keeps_the_focus_when_the_times_arrive(open_page, client):
    """BUG-174: the same in „Artikel hinzufügen“ of the shopping list."""
    seed_recipe(client, "Linsensuppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    request = determine_times(pg, "Linsensuppe")
    close_sheet(pg, "Escape")
    pg.click("nav >> text=Einkaufsliste")
    type_in(pg, "#n")
    with pg.expect_response("**/api/recipes/*/facts") as answer:
        request.fulfill(json={})
    answer.value.finished()
    pg.evaluate("async () => { for (let i = 0; i < 3; i++) await (await fetch('api/health')).text(); }")
    pg.wait_for_load_state("networkidle")
    expect_still_typing(pg, "#n")


@pytest.mark.parametrize("action", ["star, still saving", "editor"])
def test_the_search_keeps_the_focus_when_a_closed_recipe_is_saved(open_page, client, action):
    """BUG-174: the same after a star or „Speichern“ in the editor, since the sheet stays closed (BUG-170)."""
    seed_recipe(client, "Suppe")
    pg = open_page()
    request = wait_for_the_recipe(pg, action)
    close_sheet(pg, "Escape")
    pg.click("#app [aria-label=Zurück]")
    mark(pg, "#q")
    type_in(pg, "#q")
    answered(pg, request)
    pg.wait_for_load_state("networkidle")
    expect(pg.locator("#q[data-mark]")).to_be_focused()
    expect_still_typing(pg, "#q")
    if action != "editor":
        expect(pg.locator(".card .rating")).to_have_attribute("aria-label", "4 von 5 Sternen")


def run_until_released(page, path, **ended):
    """Fakes a bulk run: starting it answers that it runs; the first question after that is held."""
    held, run = [], {"started": False}
    state_ = {"missing": 1, "running": True, "done": 0, "failed": 0, "total": 1, "batch": None, "batch_result": None}

    def answer(route):
        if route.request.method == "POST":
            run["started"] = True
            route.fulfill(json=state_)
        elif run["started"] and not run.get("over"):
            run["over"] = True
            held.append(route)
        elif run["started"]:
            route.fulfill(json=over)
        else:
            route.fallback()
    over = {**state_, "missing": 0, "running": False, "done": 1, **ended}
    page.route(f"**/api/{path}", answer)
    return held, over


def test_the_search_keeps_the_focus_when_a_bulk_run_ends(open_page, client):
    """BUG-174: the same at the end of „Ermitteln“ for all recipes."""
    rid = seed_recipe(client, "Suppx-Topf")
    pg = open_page()
    expect(pg.locator("#more-dot")).to_be_visible()  # the hint has arrived
    held, over = run_until_released(pg, "facts")
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ermitteln")
    pg.click("#dlg .actions >> text=Jetzt")
    expect(pg.locator("#factsfill")).to_contain_text("0 von 1")
    mark(pg, "#q")
    type_in(pg, "#q")
    request = arrived(pg, held)
    db.q("UPDATE recipes SET facts=? WHERE id=?", TEN_MINUTES, rid)
    request.fulfill(json=over)
    expect(pg.locator("#toast")).to_contain_text("für 1 Rezept ermittelt")
    expect(pg.locator(".card")).to_contain_text("10 Min.")
    expect(pg.locator("#factsfill")).to_be_empty()
    expect(pg.locator("#q[data-mark]")).to_be_focused()
    expect_still_typing(pg, "#q")


def test_the_ingredient_filter_keeps_the_focus_when_the_tidying_ends(open_page, client):
    """BUG-174: the same on the page of the ingredients; the new names and suggestions show at once."""
    for name in ("Suppxgrün", "Zwiebel", "Zwiebeln"):
        seed_recipe(client, f"Topf mit {name}", ingredients=[{"name": name, "amount": 1, "unit": "Stk."}])
    db.q("UPDATE recipes SET tidied=0")
    pg = open_page()
    more(pg, "Zutaten und Vorrat")
    expect(pg.locator(".suggestion")).to_have_count(1)
    held, over = run_until_released(pg, "tidy", changed=1)
    pg.click("#tidy button")
    pg.click("#dlg .actions >> text=Jetzt")
    expect(pg.locator("#tidy")).to_contain_text("0 von 1")
    mark(pg, "#iq")
    type_in(pg, "#iq")
    request = arrived(pg, held)
    client.post("/api/ingredients/merge", json={"names": ["Suppxgrün"], "target": "Suppxgemüse"})
    client.post("/api/ingredients/merge", json={"names": ["Zwiebeln"], "target": "Zwiebel"})
    request.fulfill(json=over)
    expect(pg.locator("#toast")).to_contain_text("1 Rezept aufgeräumt, 1 Zutat geändert.")
    expect(pg.locator("#il label")).to_have_count(1)
    expect(pg.locator("#il")).to_contain_text("Suppxgemüse")
    expect(pg.locator("#tidy")).to_be_empty()
    expect(pg.locator(".suggestion")).to_have_count(0)
    expect(pg.locator("#iq[data-mark]")).to_be_focused()
    expect_still_typing(pg, "#iq")


SAVE = "#dlg .actions >> text=Speichern"


def open_editor(page, title):
    """From „Alle Rezepte“: the editor of a recipe."""
    page.locator(".card", has_text=title).click()
    expect(page.locator("#dlg h3")).to_have_text(title)
    page.click("#dlg [aria-label=Bearbeiten]")
    expect(page.locator("#et")).to_have_value(title)


def pick_photo(page):
    page.set_input_files("#dlg .photo input[type=file]", files=[{"name": "suppe.png", "mimeType": "image/png", "buffer": png()}])
    expect(page.locator(".photo-preview")).to_have_attribute("src", re.compile("^blob:"))


def drop_photo(page):
    page.click("#dlg .photo >> text=Entfernen")
    expect(page.locator(".photo-preview")).to_have_count(0)


def has_photo(client, title):
    return next(r for r in client.get("/api/recipes").json() if r["title"] == title)["thumbnail"] is not None


@pytest.mark.parametrize("held_path, before, then", [
    ("recipes/1", None, pick_photo), ("recipes/1", pick_photo, drop_photo), ("recipes/1/photo", pick_photo, drop_photo)])
def test_a_photo_changed_while_the_recipe_is_saved_counts(open_page, client, held_path, before, then):
    """BUG-170: the photo was read at the tap: one picked meanwhile was lost without a word, one removed was uploaded."""
    seed_recipe(client, "Suppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Suppe")
    if before:
        before(pg)
    held = hold(pg, f"**/api/{held_path}", method="PUT")
    pg.click(SAVE)
    request = arrived(pg, held)
    then(pg)
    request.continue_()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert has_photo(client, "Suppe") is (then is pick_photo)


def test_photos_of_two_editors_stay_apart(open_page, client):
    """BUG-170: closed while it is saved, and another recipe's editor with its own photo open: each keeps its own."""
    seed_recipe(client, "Suppe")
    seed_recipe(client, "Salat")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Suppe")
    held = hold(pg, "**/api/recipes/1", method="PUT")
    pg.click(SAVE)
    request = arrived(pg, held)
    close_sheet(pg, "Escape")
    open_editor(pg, "Salat")
    pick_photo(pg)
    answered(pg, request)
    pg.wait_for_load_state("networkidle")
    assert not has_photo(client, "Suppe")
    pg.click(SAVE)
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert has_photo(client, "Salat")


def test_a_new_recipe_shows_after_the_editor_was_redrawn_during_the_save(open_page, client):
    """BUG-170: with its new id the editor counted as another sheet, and it stayed open without a word."""
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.click("#dlg >> text=Manuell eingeben")
    pg.fill("#et", "Testsuppe")
    pick_photo(pg)
    held = hold(pg, "**/api/recipes/1/photo", method="PUT")
    pg.click(SAVE)
    request = arrived(pg, held)
    pg.click("[data-act=addIngredient]")
    request.continue_()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    expect(pg.locator("#dlg h3")).to_have_text("Testsuppe")


def test_a_recipe_opens_from_the_duplicates_while_a_pair_goes(open_page, client):
    """BUG-170: „Kein Duplikat“ draws the dialog again; a recipe tapped meanwhile never opened. Shown first, it isn't
    replaced by the dialog, and the pair on its way out can't be tapped any more."""
    for title in ("Suppe", "Suppe!"):
        seed_recipe(client, title)
    for title in ("Salat", "Salat!"):
        seed_recipe(client, title, ingredients=[{"name": "Gurke", "amount": 1, "unit": "Stk."}])
    pg = open_page()
    expect(pg.locator("#more-dot")).to_be_visible()
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ansehen")
    pairs = pg.locator("#dlg .dupe-pair")
    expect(pairs).to_have_count(2)
    ignored = hold(pg, "**/api/recipes/duplicates/ignore")
    recipe = hold(pg, "**/api/recipes/3", method="GET")
    suppe, salat = pairs.filter(has_text="Suppe"), pairs.filter(has_text="Salat")
    suppe.locator("text=Kein Duplikat").click()
    first = arrived(pg, ignored)
    salat.locator(".dupe").first.click()
    second = arrived(pg, recipe)
    first.continue_()
    expect(pairs).to_have_count(1)  # drawn again
    second.continue_()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    expect(pg.locator("#dlg h3")).to_have_text("Salat")

    close_sheet(pg, "Escape")
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ansehen")
    pg.click("#dlg >> text=Kein Duplikat")
    request = arrived(pg, ignored)
    assert pairs.evaluate("el => el.inert") is True
    close_sheet(pg, "Escape")
    pg.click("[aria-label='Rezept hinzufügen']")
    expect(pg.locator("#dlg h3")).to_have_text("Rezept hinzufügen")
    answered(pg, request)
    pg.wait_for_load_state("networkidle")
    expect(pg.locator("#dlg h3")).to_have_text("Rezept hinzufügen")


def test_the_hints_are_counted_again_while_someone_types(open_page, client):
    """BUG-174: only the cards were loaded again, so the dot on ⋮ and its hints stayed as they were."""
    seed_recipe(client, "Suppe")
    seed_recipe(client, "Salat")
    pg = open_page()
    counted = {"missing": 0, "running": False, "done": 0, "failed": 0, "total": 0, "batch": None, "batch_result": None}
    pairs = []
    pg.route("**/api/facts", lambda route: route.fulfill(json=counted))
    pg.route("**/api/recipes/duplicates", lambda route: route.fulfill(json=pairs))
    pg.reload()
    pg.wait_for_load_state("networkidle")
    request = wait_for_the_recipe(pg, "star, still saving")
    close_sheet(pg, "Escape")
    pg.click("#app [aria-label=Zurück]")
    expect(pg.locator("#more-dot")).to_be_hidden()
    mark(pg, "#q")
    type_in(pg, "#q")
    counted["missing"] = 2
    pairs.append({"a": {"id": 1, "title": "Suppe", "thumbnail": None}, "b": {"id": 2, "title": "Salat", "thumbnail": None}, "reason": "title"})
    answered(pg, request)
    expect(pg.locator("#more-dot")).to_be_visible()
    expect(pg.locator("#q[data-mark]")).to_be_focused()
    expect_still_typing(pg, "#q")
    pg.click("[aria-label=Mehr]")
    expect(pg.locator("#dlg .hint")).to_have_count(2)


@pytest.mark.parametrize("page, field, rows", [("Zutaten und Vorrat", "#iq", "#il"), ("Produkte und Nährwerte", "#pq", "#ul")])
def test_the_pages_with_a_filter_show_a_saved_recipe_while_someone_types(open_page, client, page, field, rows):
    """BUG-174: a recipe saved meanwhile left its old ingredient name there until the page was opened again."""
    seed_recipe(client, "Suppe", ingredients=[{"name": "Suppxgrün", "amount": 1, "unit": "Bund"}])
    for n in range(7):  # with fewer there is no filter
        client.post("/api/products", json={"name": f"Produkt {n}", "kcal": 100})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Suppe")
    pg.fill("#ei .in", "Suppxgemüse")
    held = hold(pg, "**/api/recipes/1", method="PUT")
    pg.click(SAVE)
    request = arrived(pg, held)
    close_sheet(pg, "Escape")
    pg.click("#app [aria-label=Zurück]")
    more(pg, page)
    expect(pg.locator(rows)).to_contain_text("Suppxgrün")
    mark(pg, field)
    type_in(pg, field)
    request.continue_()
    expect(pg.locator(rows)).to_contain_text("Suppxgemüse")
    expect(pg.locator(rows)).not_to_contain_text("Suppxgrün")
    expect(pg.locator(f"{field}[data-mark]")).to_be_focused()
    expect_still_typing(pg, field)


def tidy_in_the_editor(open_page, client, monkeypatch):
    """The editor of „Pesto“ with „Aufräumen“ on its way; every name gets „fein“ as its preparation."""
    from app import importer
    monkeypatch.setattr(importer, "tidy_ingredients", lambda ings, known=(): [{"name": i["name"], "prep": "fein"} for i in ings])
    seed_recipe(client, "Pesto", ingredients=[{"name": n, "amount": 2, "unit": "Stk."} for n in ("Knoblauch", "Basilikum", "Käse")])
    seed_recipe(client, "Salat")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Pesto")
    held = hold(pg, "**/api/recipes/tidy")
    pg.click("#dlg >> text=Aufräumen")
    return pg, arrived(pg, held)


def test_what_is_typed_while_the_editor_tidies_stays(open_page, client, monkeypatch, claude_key):
    """BUG-198: every field jumped back to what it was at the tap. An ingredient changed, added or removed meanwhile
    stays so; the others are tidied."""
    pg, request = tidy_in_the_editor(open_page, client, monkeypatch)
    rows = pg.locator("#ei .row.ingredient")
    rows.filter(has=pg.locator(".in[value=Basilikum]")).locator("[aria-label*=entfernen]").click()  # draws the editor again
    expect(pg.locator("#eth")).to_contain_text("Claude räumt die Zutaten auf")
    expect(pg.locator("[data-act=tidyIngredients]")).to_be_disabled()
    rows.nth(1).locator(".ia").fill("5")
    pg.click("[data-act=addIngredient]")
    rows.nth(2).locator(".in").fill("Pinienkerne")
    rows.nth(2).locator(".ing-more summary").click()
    rows.nth(2).locator(".ip").fill("grob ")  # the next word is still to come
    pg.fill("#ez", "Mixen")
    pg.fill("#es", "4")
    pg.fill("#etn", "schnel")
    pg.fill("#et", "Pesto rosso")
    request.continue_()
    expect(pg.locator("#eth")).to_have_text("1 Zutat geändert. Bitte prüfen und speichern. Nicht aufgeräumt, weil inzwischen bearbeitet: Käse.")
    expect(pg.locator("[data-act=tidyIngredients]")).to_be_enabled()
    expect(pg.locator("#et")).to_have_value("Pesto rosso")
    expect(pg.locator("#es")).to_have_value("4")
    expect(pg.locator("#ez")).to_have_value("Mixen")
    expect(pg.locator("#etn")).to_have_value("schnel")
    assert [[rows.nth(n).locator(c).input_value() for c in (".in", ".ia", ".ip")] for n in range(rows.count())] == [
        ["Knoblauch", "2", "fein"], ["Käse", "5", ""], ["Pinienkerne", "", "grob "]]
    pg.click(SAVE)
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert client.get("/api/recipes/1").json()["ingredients"][2]["prep"] == "grob"


@pytest.mark.parametrize("then", ["closed", "saved", "another editor"])
@pytest.mark.parametrize("answer", ["tidied", "refused"])
def test_an_editor_left_while_it_tidies_stays_left(open_page, client, monkeypatch, claude_key, then, answer):
    """BUG-198: it opened again over whatever was shown."""
    pg, request = tidy_in_the_editor(open_page, client, monkeypatch)
    if then == "saved":
        pg.click(SAVE)
        expect(pg.locator("#dlg .hero")).to_be_visible()
    else:
        close_sheet(pg, "Escape")
    if then == "another editor":
        open_editor(pg, "Salat")
        pg.fill("#et", "Gurkensalat")
    if answer == "tidied":
        answered(pg, request)
    else:
        request.fulfill(status=500, json={"detail": "Kaputt"})
        expect(pg.locator("#toast")).to_have_text("Kaputt")
    if then == "closed":
        expect(pg.locator("#dlg")).to_be_hidden()
    elif then == "saved":
        expect(pg.locator("#dlg .hero")).to_be_visible()
    else:
        expect(pg.locator("#et")).to_have_value("Gurkensalat")
        expect(pg.locator("#em")).to_be_empty()
        expect(pg.locator("#ei .ip").first).to_have_value("")


def test_a_new_recipe_is_saved_once_when_the_editor_is_redrawn(open_page, client):
    """BUG-200: the redrawn „Speichern“ could be tapped again while the recipe had no id yet. After an error it works
    again, also when it was drawn anew."""
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.click("#dlg >> text=Manuell eingeben")
    pg.fill("#et", "Testsuppe")
    held = hold(pg, "**/api/recipes")
    save = pg.locator("#dlg [data-act=saveRecipe]")
    save.click()
    request = arrived(pg, held)
    pg.click("[data-act=addIngredient]")
    expect_busy(save)
    request.fulfill(status=500, json={"detail": "Kaputt"})
    expect(pg.locator("#em")).to_have_text("Kaputt")
    expect_idle(save)
    save.click()
    request = arrived(pg, held)
    pg.click("[data-act=addIngredient]")
    expect(save).to_be_disabled()
    request.continue_()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert [r["title"] for r in client.get("/api/recipes").json()] == ["Testsuppe"]


def hold_first(page, pattern, method):
    """Holds only the first request to pattern with this method."""
    held = []
    page.route(pattern, lambda route: route.fallback() if held or route.request.method != method else held.append(route))
    return held


def saving_editor(open_page, client, new=False):
    """An editor whose save is held: (page, the held requests). new: of a new recipe."""
    pg = open_page()
    if new:
        pg.click("[aria-label='Rezept hinzufügen']")
        pg.click("#dlg >> text=Manuell eingeben")
        pg.fill("#et", "Suppe")
        pg.locator("#ei .in").fill("Lauch")
    else:
        seed_recipe(client, "Suppe", ingredients=[{"name": "Lauch", "amount": 1.5, "unit": "Stk."}])
        pg.locator(".tile", has_text="Alle Rezepte").click()
        open_editor(pg, "Suppe")
    held = hold_first(pg, "**/api/recipes" if new else "**/api/recipes/1", method="POST" if new else "PUT")
    pg.click(SAVE)
    for _ in range(100):  # route handlers run while Playwright waits
        if held:
            return pg, held[0]
        pg.wait_for_timeout(50)
    raise AssertionError("the request never arrived")


def change_title(pg):
    pg.fill("#et", "Suppx")
    pg.keyboard.press("ArrowLeft")


def change_amount(pg):
    pg.locator("#ei .ia").fill("2")


def add_row(pg):
    pg.click("[data-act=addIngredient]")
    pg.locator("#ei .in").nth(1).fill("Sahne")


UNSAVED = re.compile("^Gespeichert, aber deine Änderungen seitdem noch nicht")


@pytest.mark.parametrize("new", [False, True], ids=["existing", "new"])
@pytest.mark.parametrize("change", [change_title, change_amount, add_row])
def test_what_is_typed_while_a_recipe_is_saved_stays(open_page, client, new, change):
    """BUG-208: the recipe replaced the editor and what was typed since „Speichern“. Saved again, it is one recipe."""
    pg, request = saving_editor(open_page, client, new)
    change(pg)
    focused = pg.evaluate_handle("document.activeElement")
    request.continue_()
    expect(pg.locator("#em")).to_have_text(UNSAVED)
    save = pg.locator("#dlg [data-act=saveRecipe]")
    expect_idle(save)
    assert focused.evaluate("el => el === document.activeElement") is True
    if change is change_title:
        pg.keyboard.press("Delete")
        pg.keyboard.type("engrün")  # the caret stayed where it was
        expect(pg.locator("#et")).to_have_value("Suppengrün")
    assert [r["title"] for r in client.get("/api/recipes").json()] == ["Suppe"]  # as sent
    save.click()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    recipes = client.get("/api/recipes").json()
    assert [r["title"] for r in recipes] == ["Suppengrün" if change is change_title else "Suppe"]
    assert [(i["name"], i["amount"]) for i in recipes[0]["ingredients"]] == [
        ("Lauch", 2 if change is change_amount else None if new else 1.5), *([("Sahne", None)] if change is add_row else [])]


@pytest.mark.parametrize("new", [False, True], ids=["existing", "new"])
def test_nothing_changed_while_a_recipe_is_saved_opens_it(open_page, client, new):
    """BUG-208: only what differs counts: not a redraw, an empty row, a number written another way or a space."""
    pg, request = saving_editor(open_page, client, new)
    if not new:
        expect(pg.locator("#ei .ia")).to_have_value("1,5")
        pg.locator("#ei .ia").fill("1.50")
    pg.fill("#et", "Suppe ")
    pg.click("[data-act=addIngredient]")
    season = pg.locator("#esea label", has_text="Sommer")
    season.click()
    pg.click("[data-act=addIngredient]")
    season.click()
    request.continue_()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert len(client.get("/api/recipes").json()) == 1


def test_a_season_taken_back_after_the_save_is_saved_too(open_page, client):
    """BUG-208: the second save compares with what the first one stored, not with what the editor opened with."""
    seed_recipe(client, "Suppe")
    db.q("UPDATE recipes SET seasons=?", '["Winter"]')
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Suppe")
    summer = pg.locator("#esea label", has_text="Sommer")
    summer.click()
    held = hold(pg, "**/api/recipes/1", method="PUT")
    pg.click(SAVE)
    request = arrived(pg, held)
    summer.click()
    request.continue_()
    expect(pg.locator("#em")).to_have_text(UNSAVED)
    assert client.get("/api/recipes/1").json()["seasons"] == ["Sommer", "Winter"]
    pg.click("#dlg [data-act=saveRecipe]")  # the message says „Speichern“ too
    arrived(pg, held).continue_()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert client.get("/api/recipes/1").json()["seasons"] == ["Winter"]


def test_what_is_typed_while_the_saved_recipe_loads_stays(open_page, client):
    """BUG-208: also between the save and the recipe's sheet."""
    seed_recipe(client, "Suppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Suppe")
    held = hold(pg, "**/api/recipes/1", method="GET")
    pg.click(SAVE)
    request = arrived(pg, held)
    pg.fill("#et", "Salat")
    request.continue_()
    expect(pg.locator("#em")).to_have_text(UNSAVED)
    expect(pg.locator("#et")).to_have_value("Salat")


def scale_by_hand(page):
    """Picked photos wait to be scaled down until the returned function is called with their number; ok=False: the
    browser can't open the picture."""
    page.evaluate("""() => {
      const real = window.createImageBitmap.bind(window);
      window.scalings = [];
      window.createImageBitmap = (file) => new Promise((resolve, reject) => window.scalings.push(
        (ok) => (ok ? resolve(real(file)) : reject(new Error('no picture')))));
    }""")
    return lambda n, ok=True: page.evaluate("([n, ok]) => window.scalings[n](ok)", [n, ok])


def choose_photo(page, *size):
    """Picks a photo of this size without waiting for its preview."""
    count = page.evaluate("window.scalings.length")
    page.set_input_files("#dlg .photo input[type=file]", files=[{"name": "suppe.png", "mimeType": "image/png", "buffer": png(*size)}])
    page.wait_for_function("(n) => window.scalings.length > n", arg=count)


def photo_size(client, title):
    """[width, height] of the recipe's stored photo, None without one."""
    if not has_photo(client, title):
        return None
    with open(f"{config.THUMBS}/1.jpg", "rb") as f:
        data = f.read()
    at = data.index(b"\xff\xc0") + 5  # start of frame: length (2), precision (1), height (2), width (2)
    return [int.from_bytes(data[at + 2:at + 4], "big"), int.from_bytes(data[at:at + 2], "big")]


@pytest.mark.parametrize("then", ["nothing", "another", "removed", "unreadable", "closed"])
def test_a_photo_still_scaled_down_at_the_save_counts(open_page, client, then):
    """BUG-170: „Speichern“ tapped before the picked photo was ready lost it without a word. The last action counts."""
    seed_recipe(client, "Suppe")
    client.put("/api/recipes/1/photo", content=b"\xff\xd8\xff old")
    old = client.get("/api/recipes/1").json()["thumbnail"]
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Suppe")
    pg.fill("#et", "Lauchsuppe")
    scaled = scale_by_hand(pg)
    choose_photo(pg, 40, 30)
    with pg.expect_response("**/api/recipes/1") as saved:
        pg.click(SAVE)
    saved.value.finished()
    expect_busy(pg.locator("#dlg [data-act=saveRecipe]"))
    if then == "another":
        choose_photo(pg, 20, 50)
        scaled(1)
        expect(pg.locator(".photo-preview")).to_have_attribute("src", re.compile("^blob:"))
    elif then == "removed":
        drop_photo(pg)
    elif then == "closed":
        close_sheet(pg, "Escape")
    if then == "closed":
        with pg.expect_response("**/api/recipes/1/photo") as uploaded:
            scaled(0)
        uploaded.value.finished()
        pg.wait_for_load_state("networkidle")
        expect(pg.locator("#dlg")).to_be_hidden()
    else:
        scaled(0, ok=then != "unreadable")
        expect(pg.locator("#dlg .hero")).to_be_visible()
        expect(pg.locator("#dlg h3")).to_have_text("Lauchsuppe")
    if then == "unreadable":
        expect(pg.locator("#toast")).to_have_text("Das Bild lässt sich nicht öffnen.")
        assert client.get("/api/recipes/1").json()["thumbnail"] == old
    else:
        assert photo_size(client, "Lauchsuppe") == {"nothing": [40, 30], "another": [20, 50], "removed": None, "closed": [40, 30]}[then]


@pytest.mark.parametrize("then", ["another", "another, unreadable first", "removed"])
def test_the_last_photo_picked_or_removed_stays(open_page, client, then):
    """BUG-170: a photo that took longer to scale down replaced the one picked after it, or came back after „Entfernen“."""
    seed_recipe(client, "Suppe")
    client.put("/api/recipes/1/photo", content=b"\xff\xd8\xff old")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    open_editor(pg, "Suppe")
    scaled = scale_by_hand(pg)
    choose_photo(pg, 40, 30)
    if then == "removed":
        drop_photo(pg)
    else:
        choose_photo(pg, 20, 50)
        scaled(1)
        expect(pg.locator(".photo-preview")).to_have_attribute("src", re.compile("^blob:"))
    scaled(0, ok="unreadable" not in then)
    pg.evaluate("async () => { for (let i = 0; i < 3; i++) await (await fetch('api/health')).text(); }")
    expect(pg.locator("#toast")).to_be_hidden()
    pg.click(SAVE)
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert photo_size(client, "Suppe") == (None if then == "removed" else [20, 50])


def test_a_removed_ingredient_leaves_its_product_behind(open_page, client, monkeypatch, claude_key):
    """BUG-211: the ingredient after it took over its product and „Habe ich immer da“."""
    pg, request = tidy_in_the_editor(open_page, client, monkeypatch)
    product = client.post("/api/products", json={"name": "Bio-Basilikum", "kcal": 40}).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Basilikum", "product_id": product})
    client.put("/api/pantry", json={"name": "Basilikum", "have": True})
    pg.locator("#ei .row.ingredient", has=pg.locator(".in[value=Basilikum]")).locator("[aria-label*=entfernen]").click()
    request.continue_()
    expect(pg.locator("#eth")).to_contain_text("2 Zutaten geändert")
    pg.click(SAVE)
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert [(i["name"], i.get("product")) for i in client.get("/api/recipes/1").json()["ingredients"]] == [("Knoblauch", None), ("Käse", None)]
    assert client.get("/api/pantry").json() == ["Basilikum"]


def test_an_ingredient_renamed_in_two_saves_keeps_its_mark(open_page, client, monkeypatch, claude_key):
    """BUG-211: after the first save the names to compare with are the saved ones, also for a row „Aufräumen“
    filled in while it was saved."""
    pg, request = tidy_in_the_editor(open_page, client, monkeypatch)
    request.continue_()
    expect(pg.locator("#eth")).to_contain_text("3 Zutaten geändert")
    client.post("/api/shopping/recipes", json={"recipe_id": 1, "excluded": ["Basilikum"]})
    excluded = lambda: db.q("SELECT excluded FROM shopping_recipes")[0]["excluded"]
    tidies, saves = hold(pg, "**/api/recipes/tidy"), hold(pg, "**/api/recipes/1", method="PUT")
    save = pg.locator("#dlg [data-act=saveRecipe]")
    names = pg.locator("#ei .in")
    pg.locator("#ei [aria-label*=entfernen]").first.click()
    names.nth(0).fill("Minze")
    pg.click("[data-act=tidyIngredients]")
    tidying = arrived(pg, tidies)
    save.click()
    saving = arrived(pg, saves)
    tidying.continue_()
    expect(pg.locator("#eth")).to_have_text("Die Zutaten entsprechen schon den Regeln.")
    pg.fill("#et", "Pesto rosso")
    saving.continue_()
    expect(pg.locator("#em")).to_have_text(UNSAVED)
    assert excluded() == '["minze"]'
    names.nth(0).fill("Koriander")
    pg.wait_for_timeout(400)  # faster than that, the second tap on the redrawn button is a double tap (BUG-139)
    save.click()
    arrived(pg, saves).continue_()
    expect(pg.locator("#dlg .hero")).to_be_visible()
    assert excluded() == '["koriander"]'
    assert [i["name"] for i in client.get("/api/recipes/1").json()["ingredients"]] == ["Koriander", "Käse"]


# --- Products (decision 0034) -----------------------------------------------------------

EAN = "4006040000006"


def test_scan_a_product_and_link_it(open_page, client, monkeypatch):
    from app import products
    seed_recipe(client, "Nudeln", ingredients=[
        {"name": "Frischkäse", "amount": 200, "unit": "g", "category": "Milch, Käse & Eier"},
        {"name": "Nudeln", "amount": 250, "unit": "g", "category": "Nudeln, Reis & Getreide"}])
    monkeypatch.setattr(products, "lookup_off", lambda ean: {
        "ean": ean, "name": "Frischkäse leicht", "brand": "Exquisa", "quantity": "200 g", "package_grams": 200,
        "piece_grams": None, "portions": [], "image_url": None, "source": "openfoodfacts",
        "kcal": 137, "protein": 10.5, "carbs": 4.1, "fat": 8.4, "saturated_fat": 5.6, "sugar": 4, "fiber": None, "salt": 0.85})
    pg = open_page()
    more(pg, "Produkte und Nährwerte")
    expect(pg.locator(".empty")).to_contain_text("Noch keine eigenen Produkte")
    pg.click("text=Produkt scannen")
    pg.fill("#se", "4006040000005")
    pg.click("dialog >> text=Suchen")
    expect(pg.locator("#sm")).to_contain_text("Die Nummer stimmt nicht")
    pg.fill("#se", "036000291453")  # UPC-A with a wrong check digit: the hint names every accepted length
    pg.click("dialog >> text=Suchen")
    expect(pg.locator("#sm")).to_contain_text("(8, 12, 13 oder 14 Stellen)")
    pg.fill("#se", EAN)
    pg.press("#se", "Enter")
    expect(pg.locator("dialog .notice")).to_contain_text("Von Open Food Facts")
    expect(pg.locator("#pn")).to_have_value("Frischkäse leicht")
    expect(pg.locator("#pv-carbs")).to_have_value("4,1")
    pg.fill("#pn", "Frischkäse light")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("dialog h3")).to_have_text("Für welche Zutaten?")
    expect(pg.locator("#ll label.row").first).to_have_text("Frischkäse")  # matching name first
    pg.locator("#ll label.row", has_text="Frischkäse").locator("input").check()
    pg.click("dialog >> text=Fertig")
    expect(pg.locator("#pl .row")).to_contain_text("137 kcal / 100 g · für Frischkäse")
    [p] = client.get("/api/products").json()
    assert (p["name"], p["ean"], p["ingredients"]) == ("Frischkäse light", EAN, ["Frischkäse"])

    # scanning it again finds the own product
    pg.click("text=Produkt scannen")
    pg.fill("#se", EAN)
    pg.press("#se", "Enter")
    expect(pg.locator("dialog h3")).to_have_text("Produkt bearbeiten")


def test_recipe_ingredient_uses_an_own_product(open_page, client):
    rid = seed_recipe(client, "Nudeln", ingredients=[
        {"name": "Frischkäse", "amount": 200, "unit": "g", "category": "Milch, Käse & Eier"},
        {"name": "Nudeln", "amount": 200, "unit": "g", "category": "Nudeln, Reis & Getreide"}])
    db.q("INSERT INTO ingredient_estimates(key,name,kcal,protein,carbs,fat,unit_grams) VALUES"
           "('frischkäse','Frischkäse',300,6,3,30,'{}'),('nudeln','Nudeln',350,12,70,2,'{}')")
    client.post("/api/products", json={"name": "Frischkäse light", "brand": "Exquisa", "kcal": 100, "protein": 10, "carbs": 4, "fat": 5})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    facts = pg.locator("dialog .facts")
    expect(facts).to_contain_text("650 kcal")  # (600 + 700) / 2
    expect(facts).to_contain_text("Aus den Zutaten berechnet: 2 geschätzt")
    pg.locator("dialog .ingredients li", has_text="Frischkäse").click()
    expect(pg.locator("dialog h3")).to_have_text("Frischkäse")
    pg.click("dialog button.row.product >> text=Frischkäse light")
    expect(pg.locator("dialog .ingredients li", has_text="Frischkäse")).to_contain_text("Exquisa Frischkäse light")
    expect(facts).to_contain_text("450 kcal")
    expect(facts).to_contain_text("1 mit eigenem Produkt, 1 geschätzt")
    pg.locator("dialog .ingredients li", has_text="Frischkäse").click()
    pg.click("dialog >> text=Lösen")
    expect(facts).to_contain_text("650 kcal")
    assert client.get(f"/api/recipes/{rid}").json()["ingredients"][0]["product"] is None


def test_unknown_product_typed_in_for_an_ingredient(open_page, client, monkeypatch):
    from app import products
    seed_recipe(client, "Hack", ingredients=[{"name": "Hackfleisch", "amount": 500, "unit": "g", "category": "Fleisch & Fisch"}])
    monkeypatch.setattr(products, "lookup_off", lambda ean: None)
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.locator("dialog .ingredients li", has_text="Hackfleisch").click()
    pg.click("dialog >> text=Produkt scannen")
    expect(pg.locator("dialog h3")).to_have_text("Produkt für „Hackfleisch“")
    pg.fill("#se", EAN)
    pg.press("#se", "Enter")
    expect(pg.locator("dialog h3")).to_have_text("Unbekanntes Produkt")
    pg.click("dialog >> text=Fotos auslesen")
    expect(pg.locator("#sm")).to_have_text("Bitte zuerst mindestens ein Foto aufnehmen.")
    pg.click("dialog >> text=Von Hand eingeben")
    expect(pg.locator("#pe")).to_have_value(EAN)
    pg.fill("#pn", "Rinderhack 5 %")
    pg.fill("#pv-kcal", "abc")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#pm")).to_have_text("Gewichte und Nährwerte müssen Zahlen sein.")
    pg.fill("#pv-kcal", "121")
    pg.fill("#pv-protein", "21,5")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#toast")).to_contain_text("„Hackfleisch“ rechnet jetzt mit Rinderhack 5 %.")
    expect(pg.locator("dialog .ingredients li")).to_contain_text("Rinderhack 5 %")
    # 500 g * 121 kcal / 100 / 2 servings; carbs and fat unknown: left out instead of counted as 0
    expect(pg.locator("dialog .facts")).to_contain_text("302 kcal · 54 g Eiweiß pro Portion")


# --- Plan entries without recipe (decision 0035) ----------------------------------------

def test_plan_entry_without_recipe(open_page, client):
    seed_recipe(client)
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.locator("[data-act=planDialog]").first.click()
    pg.click("dialog >> text=Ohne Rezept")
    expect(pg.locator("#pr")).to_be_hidden()
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator("#pe")).to_have_text("Bitte eintragen, was es gibt.")
    pg.fill("#pt", "Essen bei Oma")
    pg.select_option("#pml", "Mittag")
    pg.click("dialog button >> text=Einplanen")
    card = pg.locator(".card.free")
    expect(card).to_contain_text("Essen bei Oma")
    expect(card).to_contain_text("Mittag · Ohne Rezept")
    expect(card.locator(".cart")).to_have_count(0)
    expect(pg.locator("[data-act=weekToList]")).to_have_count(0)  # nothing to shop for

    card.click()
    expect(pg.locator("#mp")).to_have_count(0)
    pg.fill("#mt", "Pizza bestellen")
    pg.click("#dlg .actions >> text=Speichern")
    expect(card).to_contain_text("Pizza bestellen")
    card.click()
    pg.click("dialog >> text=Entfernen")
    expect(pg.locator(".card.free")).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.free")).to_contain_text("Pizza bestellen")


def test_plan_entry_without_recipe_when_there_are_no_recipes(open_page):
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.locator("[data-act=planDialog]").first.click()
    expect(pg.locator("dialog [data-act=planMode][data-value=recipe]")).to_be_disabled()
    pg.fill("#pt", "Restaurant")
    pg.click("dialog button >> text=Einplanen")
    expect(pg.locator(".card.free")).to_contain_text("Restaurant")


# --- Ingredients in the freezer (decision 0036) -------------------------------------------

def test_mark_ingredients_in_the_freezer(open_page, client):
    rid = seed_recipe(client, "Bolognese", ingredients=[
        {"name": "Zwiebel", "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"},
        {"name": "Hackfleisch", "amount": 500, "unit": "g", "category": "Fleisch & Fisch"}])
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click(".card.meal [data-act=mealMenu]")
    expect(pg.locator("#mz label")).to_have_text(["Hackfleisch", "Zwiebel"])  # meat first
    pg.locator("#mz label", has_text="Hackfleisch").click()
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator(".card.meal .chip.thaw")).to_have_text("Hackfleisch")
    pg.click(".card.meal .cart")
    expect(pg.locator("#cl .row", has_text="Hackfleisch").locator("input")).not_to_be_checked()
    expect(pg.locator("#cl .row", has_text="Zwiebel").locator("input")).to_be_checked()
    pg.click("dialog button >> text=Auf die Liste")
    pg.click("nav >> text=Einkaufsliste")
    expect(row(pg, "Zwiebel")).to_have_count(1)
    expect(row(pg, "Hackfleisch")).to_have_count(0)


# --- With the Ernährungstagebuch (decision 0042) -------------------------------------------------

def test_gegessen_in_the_planner_and_the_cooking_mode(open_page, client, monkeypatch):
    from test_tracker import FakeTracker
    fake = FakeTracker()
    monkeypatch.setattr(state, "tracker", fake)
    rid = seed_recipe(client, "Lasagne")
    db.q("UPDATE recipes SET facts=? WHERE id=?", '{"nutrition": {"kcal": 650, "protein": 32, "carbs": 55, "fat": 30}}', rid)
    today = date.today().isoformat()
    client.post("/api/plan", json={"day": today, "recipe_id": rid, "servings": 2, "meal": "Abend"})
    client.post("/api/plan", json={"day": today, "title": "Essen bei Oma"})
    pg = open_page()
    pg.click("nav >> text=Planer")
    lasagne = pg.locator(".card.meal", has_text="Lasagne").locator(".chip.eaten")
    expect(pg.locator(".chip.eaten")).to_have_count(2)
    expect(lasagne).to_have_text("Gegessen?")
    lasagne.click()
    expect(pg.locator("#toast")).to_contain_text("Lasagne: 1 Portion im Ernährungstagebuch")
    expect(lasagne).to_have_text("Gegessen")
    expect(lasagne).to_have_attribute("aria-pressed", "true")
    assert [e["kcal"] for e in fake.eaten.values()] == [650]
    pg.click("#toast >> text=Rückgängig")
    expect(lasagne).to_have_text("Gegessen?")
    assert fake.eaten == {}

    # Without known values the app asks for the kcal of a portion.
    pg.locator(".card.free .chip.eaten").click()
    expect(pg.locator("#dlg")).to_contain_text("Für „Essen bei Oma“ sind keine kcal bekannt.")
    pg.click("dialog button >> text=Eintragen")
    expect(pg.locator("#em")).to_have_text("Bitte die kcal als Zahl eingeben.")
    pg.fill("#ek", "900")
    pg.click("dialog button >> text=Eintragen")
    expect(pg.locator(".card.free .chip.eaten")).to_have_text("Gegessen")
    assert [(e["name"], e["kcal"]) for e in fake.eaten.values()] == [("Essen bei Oma", 900)]

    # The cooking mode records a portion for today at its last step.
    pg.locator(".card.meal", has_text="Lasagne").locator(".title").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click("dialog button >> text=Gegessen")
    expect(pg.locator("#toast")).to_contain_text("Lasagne: 1 Portion im Ernährungstagebuch")
    assert [e["plan_id"] for e in fake.eaten.values()] == [2, None]


def test_products_wait_while_the_ernaehrungstagebuch_is_stopped(open_page, client, monkeypatch):
    """BUG-220: after the move, a product added while it is stopped was gone once it ran again. The page says so on top,
    a refused change says why where it was made, and nothing typed is lost."""
    from test_tracker import EAN, FakeTracker
    client.post("/api/products", json={"name": "Quark", "kcal": 67})
    fake = FakeTracker()
    monkeypatch.setattr(state, "tracker", fake)
    seed_recipe(client, "Quarkspeise", ingredients=[{"name": "Quark", "amount": 500, "unit": "g"}])
    client.get("/api/products")  # the move
    fake.up = False
    pg = open_page()
    more(pg, "Produkte und Nährwerte")
    expect(pg.locator("#app .notice")).to_contain_text("Das Ernährungstagebuch läuft nicht. Deine Produkte liegen dort")
    expect(pg.locator("#pl .row")).to_contain_text("Quark")

    pg.click("text=Produkt scannen")
    pg.fill("#se", EAN)
    pg.locator("#dlg").get_by_role("button", name="Suchen").click()
    expect(pg.locator("#sm")).to_contain_text("starte es und versuche es dann noch einmal")
    pg.click("#dlg >> text=Abbrechen")

    pg.locator("#pl .row", has_text="Quark").click()  # looking at it works, linking doesn't
    pg.click("#dlg >> text=Zutaten verknüpfen")
    tick = pg.locator("#ll label", has_text="Quark").locator("input")
    tick.click()
    expect(pg.locator("#toast")).to_contain_text("starte es und versuche es dann noch einmal")
    expect(tick).not_to_be_checked()
    pg.click("#dlg >> text=Fertig")

    pg.click("text=Von Hand")
    pg.fill("#pn", "Skyr")
    pg.fill("#pv-kcal", "63")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#pm")).to_contain_text("starte es und versuche es dann noch einmal")
    expect(pg.locator("#pn")).to_have_value("Skyr")
    fake.up = True
    pg.click("#dlg .actions >> text=Speichern")  # a new product: no id from before
    expect(pg.locator("dialog h3")).to_have_text("Für welche Zutaten?")
    pg.click("dialog >> text=Fertig")
    expect(pg.locator("#app .notice")).to_contain_text("Die Produkte liegen im Ernährungstagebuch")
    expect(pg.locator("#pl .row", has_text="Skyr")).to_have_count(1)
    assert [p["name"] for p in fake.products.values()] == ["Quark", "Skyr"]


def test_a_product_opened_while_the_ernaehrungstagebuch_was_stopped_is_not_saved_over_another(open_page, client, monkeypatch):
    """The own Quark has the id of the Ernährungstagebuch's Apfel. Tried again once it runs, as the refusal says, the
    old id is refused, what was typed stays, and the list behind it is the right one again."""
    from test_tracker import FakeTracker
    client.post("/api/products", json={"name": "Quark", "kcal": 60})
    apple = {"id": 1, "name": "Apfel", "kcal": 58, "source": "manual", "image": None, "created": date.today().isoformat()}
    fake = FakeTracker([dict(apple)])
    monkeypatch.setattr(state, "tracker", fake)
    seed_recipe(client, "Quarkspeise", ingredients=[{"name": "Quark", "amount": 500, "unit": "g"}])
    client.get("/api/products")  # the move
    pg = open_page()
    moved = "Die Produkte kommen jetzt aus dem Ernährungstagebuch."

    def said_moved():
        expect(pg.locator("#toast")).to_contain_text(moved)
        pg.evaluate("() => document.querySelector('#toast').hidePopover()")  # it covers what is tapped next

    def open_while_stopped():
        fake.up = False
        more(pg, "Produkte und Nährwerte")
        expect(pg.locator("#app .notice")).to_contain_text("läuft nicht")

    quark = pg.locator("#pl .row", has_text="Quark")
    open_while_stopped()
    quark.click()
    pg.fill("#pn", "Quark mager")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#pm")).to_contain_text("starte es")
    fake.up = True
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#pm")).to_contain_text(moved)
    expect(pg.locator("#pn")).to_have_value("Quark mager")
    pg.click("#dlg [data-act=deleteProduct]")
    pg.locator("dialog[open]").last.get_by_role("button", name="Löschen").click()
    said_moved()
    pg.click("#dlg >> text=Abbrechen")
    expect(pg.locator("#app .notice")).to_contain_text("Die Produkte liegen im Ernährungstagebuch")  # loaded again
    quark.click()  # now the one there
    pg.fill("#pn", "Quark mager")
    pg.click("#dlg .actions >> text=Speichern")
    expect(quark).to_contain_text("Quark mager")
    assert fake.products[1] == apple and len(fake.products) == 2

    pg.click("[aria-label='Zurück']")
    open_while_stopped()
    fake.up = True
    quark.click()  # only looking: not the Apfel either
    said_moved()
    expect(pg.locator("#dlg")).not_to_be_visible()

    pg.click("[aria-label='Zurück']")
    open_while_stopped()
    quark.click()
    pg.click("#dlg >> text=Zutaten verknüpfen")
    tick = pg.locator("#ll label", has_text="Quark").locator("input")
    expect(tick).to_be_visible()
    fake.up = True
    tick.click()
    said_moved()
    expect(tick).not_to_be_checked()
    assert db.q("SELECT * FROM tracker_products") == [] and fake.products[1] == apple
    pg.click("#dlg >> text=Fertig")

    # From a recipe: the choices of the dialog are from the stopped one, too.
    pg.click("[aria-label='Zurück']")
    pg.locator(".tile", has_text="Alle Rezepte").click()
    fake.up = False
    pg.locator(".card", has_text="Quarkspeise").click()
    pg.click("#dlg [data-act=ingredientProduct]")
    expect(pg.locator("#dlg [data-act=pickProduct]")).to_have_count(1)
    fake.up = True
    pg.click("#dlg [data-act=pickProduct]")
    said_moved()
    assert db.q("SELECT * FROM tracker_products") == []


def test_without_the_ernaehrungstagebuch_there_is_no_gegessen(open_page, client):
    rid = seed_recipe(client, "Lasagne")
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid, "servings": 2})
    pg = open_page()
    pg.click("nav >> text=Planer")
    expect(pg.locator(".card.meal")).to_have_count(1)
    expect(pg.locator(".chip.eaten")).to_have_count(0)
    pg.locator(".card.meal .title").click()
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator("dialog button", has_text="Fertig")).to_be_visible()
    expect(pg.locator("dialog button", has_text="Gegessen")).to_have_count(0)


# --- UX quick wins (decision 0048) -------------------------------------------------------------------

def test_gegessen_shows_once_the_ernaehrungstagebuch_is_back(open_page, client, monkeypatch):
    """BUG-118: „not there“ (stopped, updating) was kept until the page was loaded again."""
    from test_tracker import FakeTracker
    fake = FakeTracker()
    fake.up = False
    monkeypatch.setattr(state, "tracker", fake)
    client.post("/api/recipes", json={"title": "Pfannkuchen", "servings": 2, "steps": ["Backen"], "ingredients": []})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator("#dlg")).to_have_class("cooking")
    expect(pg.locator("#dlg [data-act=cookEaten]")).to_have_count(0)
    fake.up = True
    pg.click("dialog >> text=Fertig")
    pg.click("#dlg [data-act=cook]")
    expect(pg.locator("#dlg [data-act=cookEaten]")).to_have_count(1)


def test_the_keyboard_stays_open_for_the_next_item(open_page):
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    for name in ("Milch", "Eier"):
        pg.locator("#n").fill(name)
        pg.press("#n", "Enter")
        expect(row(pg, name)).to_have_count(1)
        expect(pg.locator("#n")).to_be_focused()
        expect(pg.locator("#n")).to_have_value("")


def test_removals_from_the_list_can_be_undone(open_page, client):
    rid = seed_recipe(client)
    pid = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid, "servings": 4})
    client.post("/api/shopping", json={"name": "Kaffee"})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    row(pg, "Kaffee").locator("input").check()
    row(pg, "Sahne").locator("input").check()

    pg.click("[aria-label='Erledigte entfernen']")  # offline-capable, so its undo too
    expect(row(pg, "Kaffee")).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(row(pg, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))
    expect(row(pg, "Sahne")).to_have_class(re.compile(r"\bdone\b"))

    pg.locator("details summary").click()
    pg.locator("details [data-act=unlistRecipe]").click()
    expect(pg.locator("details")).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator("details summary")).to_have_text("Für 1 Rezept")
    assert [r["servings"] for r in client.get("/api/shopping").json()["recipes"]] == [4]

    pg.click("text=Liste leeren")  # no question: undo instead
    expect(pg.locator("label.row")).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(row(pg, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))
    expect(row(pg, "Kartoffeln")).to_contain_text("1 kg")


@pytest.mark.parametrize("act, message, left", [
    ("clearChecked", "2 Artikel entfernt", ["Kartoffeln", "Salz"]),
    ("unlistRecipe", "Von der Liste genommen", []),
    ("clearList", "Einkaufsliste geleert", []),
])
def test_a_removal_right_after_a_tick_can_be_undone(open_page, client, act, message, left):
    """BUG-108: the tick still waiting for its moment goes out first: its toast doesn't replace the removal's, and
    „Rückgängig“ brings back what was removed with the ticks as they were."""
    client.post("/api/shopping/recipes", json={"recipe_id": seed_recipe(client)})
    pg = open_list(open_page, client, items=("Kaffee",))
    tick(pg, "Kaffee")
    expect(row(pg, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))
    everything = [("Kaffee", 1), ("Kartoffeln", 0), ("Sahne", 1), ("Salz", 0)]
    if act == "unlistRecipe":
        pg.locator("details summary").click()
        left = ["Kaffee"]
    pg.evaluate("""(act) => { // both within the 0.6 s, however busy the machine is
      document.querySelector("input[data-name='Sahne']").click();
      document.querySelector(`[data-act=${act}]`).click();
    }""", act)
    expect(pg.locator("#toast")).to_contain_text(message)
    pg.wait_for_timeout(1000)
    expect(pg.locator("#toast")).to_contain_text(message)
    expect(pg.locator("label.row")).to_have_count(len(left))
    wait_for_server(pg, client, [(n, c) for n, c in everything if n in left])
    pg.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_server(pg, client, everything)
    for name, checked in everything:
        done = expect(row(pg, name))
        (done.to_have_class if checked else done.not_to_have_class)(re.compile(r"\bdone\b"))


@pytest.mark.parametrize("act, message", [("unlistRecipe", "Von der Liste genommen"), ("clearList", "Einkaufsliste geleert")])
def test_a_tick_while_the_removal_waits_for_the_server_keeps_its_undo(open_page, client, act, message):
    """BUG-108: the rows are still there until the answer; a tick made meanwhile doesn't replace the toast either."""
    client.post("/api/shopping/recipes", json={"recipe_id": seed_recipe(client)})
    pg = open_list(open_page, client, items=("Kaffee",))
    pg.locator("details summary").click()
    held = []
    pg.route(re.compile(r"/api/shopping(/recipes/\d+)?$"),
             lambda route: held.append(route) if route.request.method == "DELETE" else route.fallback())
    pg.click(f"[data-act={act}]")
    while not held:
        pg.wait_for_timeout(20)
    pg.evaluate("document.querySelector(\"input[data-name='Sahne']\").click()")
    held[0].continue_()
    expect(pg.locator("#toast")).to_contain_text(message)
    pg.wait_for_timeout(1000)
    expect(pg.locator("#toast")).to_contain_text(message)
    pg.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(pg.locator("details summary")).to_have_text("Für 1 Rezept")
    wait_for_server(pg, client, [("Kaffee", 0), ("Kartoffeln", 0), ("Sahne", 0), ("Salz", 0)])


@pytest.mark.parametrize("room_again", [False, True])
def test_the_clearing_keeps_its_undo_with_a_full_storage(open_page, client, room_again):
    """BUG-108: a tick only the page has shows its toast after it was tried; by then the clearing has shown its own."""
    pg = open_list(open_page, client, items=("Kaffee", "Sahne"))
    tick(pg, "Kaffee")
    expect(row(pg, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))
    wait_for_server(pg, client, [("Kaffee", 1), ("Sahne", 0)])
    fill_storage(pg)
    held = []
    pg.route("**/api/shopping/check", lambda route: route.fallback() if held else held.append(route))
    tick(pg, "Sahne")
    while not held:
        pg.wait_for_timeout(20)
    if room_again:  # the clearing is stored, so its toast doesn't wait
        pg.evaluate("() => { Storage.prototype.setItem = window.setItem; }")
    pg.click("[aria-label='Erledigte entfernen']")
    if room_again:
        expect(pg.locator("#toast")).to_contain_text("2 Artikel entfernt")
    held[0].continue_()
    wait_for_server(pg, client, [])
    expect(pg.locator("#toast")).to_contain_text("2 Artikel entfernt")
    pg.wait_for_timeout(300)
    expect(pg.locator("#toast")).to_contain_text("2 Artikel entfernt")
    pg.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_server(pg, client, [("Kaffee", 1), ("Sahne", 1)])
    wait_for_waiting(pg, [])  # else the page sends it again when it is closed, into the next test


def test_an_item_ticked_and_sent_before_the_list_is_fetched_again_is_cleared_with_undo(open_page, client):
    """BUG-108: the list shows it as done, and the server clears it, so „Rückgängig“ has to bring it back."""
    pg = open_list(open_page, client, items=("Kaffee", "Sahne"))
    held = []
    pg.route("**/api/shopping", lambda route: held.append(route) if held is not None and route.request.method == "GET" else route.fallback())
    tick(pg, "Kaffee")
    expect(row(pg, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))
    wait_for_server(pg, client, [("Kaffee", 1), ("Sahne", 0)])
    wait_for_waiting(pg, [])
    pg.evaluate("""() => {
      document.querySelector("input[data-name='Sahne']").click();
      document.querySelector('[data-act=clearChecked]').click();
    }""")
    expect(pg.locator("#toast")).to_contain_text("2 Artikel entfernt")
    waiting, held = held, None
    for route in waiting:
        route.continue_()
    wait_for_server(pg, client, [])
    expect(pg.locator("label.row")).to_have_count(0)
    pg.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_server(pg, client, [("Kaffee", 1), ("Sahne", 1)])


def test_a_removal_says_that_a_tick_made_meanwhile_is_only_in_the_page(open_page, client):
    """BUG-108: the tick fails, so it waits, and the storage is full: the removal's toast, the last one, says so."""
    pg = open_list(open_page, client, items=("Kaffee", "Sahne"))
    fill_storage(pg)
    pg.route("**/api/shopping/check", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    held = []
    pg.route("**/api/shopping", lambda route: held.append(route) if route.request.method == "DELETE" else route.fallback())
    pg.click("[data-act=clearList]")
    while not held:
        pg.wait_for_timeout(20)
    pg.evaluate("document.querySelector(\"input[data-name='Sahne']\").click()")
    held[0].continue_()
    expect(pg.locator("#toast")).to_contain_text(
        f"Einkaufsliste geleert. {STORAGE_FULL}: Eine Änderung bleibt nur erhalten, bis die App geschlossen wird.")
    pg.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_server(pg, client, [("Kaffee", 0), ("Sahne", 0)])
    pg.unroute("**/api/shopping/check")
    pg.evaluate("window.dispatchEvent(new Event('online'))")
    wait_for_server(pg, client, [("Kaffee", 0), ("Sahne", 1)])  # the tick still arrives
    wait_for_waiting(pg, [])


# --- A change that was sent, before the list is fetched again (BUG-160) ------------------------------

def hold_list(page):
    """The page's requests for the list wait until release() is called; with drop=True the connection is gone then."""
    held, holding = [], [True]
    page.route("**/api/shopping",
               lambda route: held.append(route) if holding[0] and route.request.method == "GET" else route.fallback())

    def release(drop=False):
        holding[0] = False
        if drop:
            no_connection(page)
        for route in held:
            route.abort() if drop else route.continue_()
    return release


def shown_names(page):
    return page.evaluate("async () => (await import('./js/shopping-store.js')).current().data.items.map((i) => i.name).sort()")


@pytest.mark.parametrize("full", [False, True])
def test_a_sent_change_stays_on_the_list_until_it_is_fetched_again(open_page, client, full):
    """Another change draws the list, then the connection drops: what was sent doesn't look undone, also not after the
    app was opened again."""
    page = open_list(open_page, client, items=("Kaffee", "Sahne"))
    if full:
        fill_storage(page)
    release = hold_list(page)
    add_to_list(page, "Brot")
    page.locator("#n").blur()
    wait_for_waiting(page, [])
    tick(page, "Kaffee")
    expect(page.locator("#toast")).to_contain_text("„Kaffee“ abgehakt")
    wait_for_waiting(page, [])
    tick(page, "Sahne")
    expect(page.locator("#toast")).to_contain_text("„Sahne“ abgehakt")
    wait_for_waiting(page, [])

    def shows_all():
        for name in ("Kaffee", "Sahne"):
            expect(row(page, name)).to_have_class(re.compile(r"\bdone\b"))
        expect(row(page, "Brot")).to_have_count(1)
        expect(page.locator(".pending")).to_have_count(0)
    release(drop=True)
    expect(page.locator(".off")).to_be_visible()
    shows_all()
    assert shown_names(page) == ["Brot", "Kaffee", "Sahne"]
    if not full:
        page.reload()
        page.click("nav >> text=Einkaufsliste")
        shows_all()


def test_clearing_counts_what_was_sent_before_the_list_is_fetched_again(open_page, client):
    """BUG-108: on a slow connection „Rückgängig“ brings back an item added and ticked just before, and leaves one
    that was just unticked alone."""
    client.post("/api/shopping", json={"name": "Kaffee"})
    client.post("/api/shopping/check", json={"name": "Kaffee", "unit": None, "checked": True})
    page = open_list(open_page, client, items=("Kaffee", "Eier"))
    release = hold_list(page)
    row(page, "Kaffee").locator("input").uncheck()
    wait_for_waiting(page, [])
    add_to_list(page, "Brot")
    page.locator("#n").blur()
    wait_for_waiting(page, [])
    tick(page, "Brot")
    expect(page.locator("#toast")).to_contain_text("„Brot“ abgehakt")
    wait_for_waiting(page, [])
    tick(page, "Eier")
    expect(page.locator("#toast")).to_contain_text("„Eier“ abgehakt")
    wait_for_waiting(page, [])
    page.click("[aria-label='Erledigte entfernen']")
    expect(page.locator("#toast")).to_contain_text("2 Artikel entfernt")
    wait_for_server(page, client, [("Kaffee", 0)])
    release()
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_server(page, client, [("Brot", 1), ("Eier", 1), ("Kaffee", 0)])


def test_an_added_item_in_a_list_fetched_while_it_was_sent_is_there_once(open_page, client):
    page = open_list(open_page, client)
    release_list = hold_list(page)
    with page.expect_request(lambda r: r.url.endswith("/api/shopping") and r.method == "GET"):
        page.evaluate("window.dispatchEvent(new Event('online'))")
    adding = []
    page.route("**/api/shopping", lambda route: adding.append((route, route.fetch())) if route.request.method == "POST" else route.fallback())
    add_to_list(page, "Brot")
    page.locator("#n").blur()
    wait_for_server(page, client, [("Brot", 0), ("Milch", 0)])
    with page.expect_response(lambda r: r.url.endswith("/api/shopping") and r.request.method == "GET"):
        release_list()
    page.wait_for_function("localStorage['meal_planner.shop'].includes('Brot')")
    hold_list(page)
    for route, answer in adding:
        route.fulfill(response=answer)
    wait_for_waiting(page, [])
    assert shown_names(page) == ["Brot", "Milch"]


@pytest.mark.parametrize("full", [False, True])
def test_the_other_tab_shows_a_sent_change_before_it_fetches_the_list(open_page, client, full):
    context = open_page.new_context()
    one, two = (open_list(open_page, client, context, items=("Milch", "Eier")) for _ in range(2))
    if full:
        fill_storage(one)
        fill_storage(two)
    hold_list(two)
    add_to_list(one, "Brot")
    one.locator("#n").blur()
    tick(one, "Milch")
    wait_for_server(one, client, [("Brot", 0), ("Eier", 0), ("Milch", 1)])
    wait_for_waiting(one, [])
    wait_for_waiting(two, [])
    tick(two, "Eier")
    expect(two.locator("#toast")).to_contain_text("„Eier“ abgehakt")
    expect(row(two, "Milch")).to_have_class(re.compile(r"\bdone\b"))
    assert shown_names(two) == ["Brot", "Eier", "Milch"]
    wait_for_waiting(two, [])  # else the page sends it again when it is closed, into the next test


# --- The list follows the other phones while the cursor is in "Artikel hinzufügen" (BUG-193) ----------

def paused_list(open_page, client, items):
    """A phone on the shopping list whose clock stands still: polls and ticks come only with clock.run_for()."""
    context = open_page.new_context()
    context.clock.install()
    page = open_list(open_page, client, context, items=items)
    page.clock.pause_at(datetime.now() + timedelta(minutes=1))
    page.wait_for_load_state("networkidle")
    return page


def next_poll(page):
    """The next poll comes and has its answer."""
    with page.expect_response(lambda r: r.url.endswith("/api/shopping") and r.request.method == "GET"):
        page.clock.run_for(5000)


def test_the_list_follows_other_phones_after_an_item_was_added(open_page, client):
    page = paused_list(open_page, client, ("Eier", "Kaffee", "Milch"))
    add_to_list(page, "Brot")
    wait_for_waiting(page, [])
    expect(page.locator("#n")).to_be_focused()
    expect(row(page, "Brot").locator(".pending")).to_have_count(0)  # it has arrived
    client.post("/api/shopping/check", json={"name": "Kaffee", "unit": None, "checked": True})
    client.post("/api/shopping", json={"name": "Salz"})
    db.q("DELETE FROM shopping WHERE name='Milch'")
    next_poll(page)
    expect(row(page, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))
    expect(row(page, "Salz")).to_have_count(1)
    expect(row(page, "Milch")).to_have_count(0)
    expect(page.locator("#n")).to_be_focused()


def test_typing_goes_on_while_the_list_follows_another_phone(open_page, client):
    """The field isn't replaced, so the phone's keyboard has no reason to close or to forget the word being typed."""
    page = paused_list(open_page, client, ("Eier", "Kaffee"))
    page.click("#n")
    page.keyboard.type("Milch")
    page.keyboard.press("ArrowLeft")
    page.evaluate("""() => {
      window.field = document.querySelector('#n');
      window.left = 0;
      window.field.addEventListener('blur', () => window.left++);
    }""")
    client.post("/api/shopping/check", json={"name": "Kaffee", "unit": None, "checked": True})
    next_poll(page)
    expect(row(page, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))
    assert page.evaluate("[document.querySelector('#n') === window.field, document.activeElement === window.field, window.left]") == [True, True, 0]
    page.keyboard.type("x")  # the caret stayed where it was
    expect(page.locator("#n")).to_have_value("Milcxh")
    page.press("#n", "Enter")
    wait_for_server(page, client, [("Eier", 0), ("Kaffee", 1), ("Milcxh", 0)])


def test_a_tick_waiting_for_its_moment_survives_the_list_of_another_phone(open_page, client):
    page = paused_list(open_page, client, ("Eier", "Kaffee"))
    tick(page, "Eier")
    page.click("#n")
    page.keyboard.type("Mil")
    client.post("/api/shopping", json={"name": "Salz"})
    with page.expect_response(lambda r: r.url.endswith("/api/shopping") and r.request.method == "GET"):
        page.evaluate("window.dispatchEvent(new Event('online'))")
    page.wait_for_load_state("networkidle")
    expect(row(page, "Eier")).to_have_class(re.compile(r"\bchecking\b"))
    expect(row(page, "Eier").locator("input")).to_be_checked()
    assert ("Eier", 0) in on_server(client)
    page.clock.run_for(600)
    expect(row(page, "Eier")).to_have_class(re.compile(r"\bdone\b"))
    wait_for_server(page, client, [("Eier", 1), ("Kaffee", 0), ("Salz", 0)])
    expect(row(page, "Salz")).to_have_count(1)
    expect(page.locator("#n")).to_have_value("Mil")
    expect(page.locator("#n")).to_be_focused()


def test_the_rows_stay_under_the_finger_when_the_list_follows(open_page, client):
    """What comes or goes above the part on the screen doesn't move it; at the top of the list new items show."""
    names = [f"Artikel {n:02}" for n in range(10, 50)]
    page = paused_list(open_page, client, names)
    page.click("#n")
    page.evaluate("window.scrollTo(0, 800)")
    top = "(name) => document.querySelector(`input[data-name='${name}']`).getBoundingClientRect().top"
    shown = page.evaluate("""() => [...document.querySelectorAll('#app label.row input')]
      .find((i) => i.getBoundingClientRect().top > 100).dataset.name""")
    before = page.evaluate(top, shown)
    for name in ("Aal", "Ananas"):
        client.post("/api/shopping", json={"name": name})
    next_poll(page)
    expect(row(page, "Ananas")).to_have_count(1)
    assert abs(page.evaluate(top, shown) - before) < 2
    client.post("/api/shopping/check", json={"name": names[0], "unit": None, "checked": True})  # goes down to "Erledigt"
    next_poll(page)
    expect(row(page, names[0])).to_have_class(re.compile(r"\bdone\b"))
    assert abs(page.evaluate(top, shown) - before) < 2

    page.evaluate("window.scrollTo(0, 0)")
    client.post("/api/shopping", json={"name": "Aachener Printen"})
    next_poll(page)
    expect(row(page, "Aachener Printen")).to_be_in_viewport()
    assert page.evaluate("window.scrollY") == 0


# --- "Erledigte entfernen" removes what this phone showed as ticked (BUG-167) -------------------------

def two_phones(open_page, client, ticked="Kaffee"):
    """Phones A and B show Kaffee, Brot and Eier."""
    for name in ("Kaffee", "Brot", "Eier"):
        client.post("/api/shopping", json={"name": name})
    client.post("/api/shopping/check", json={"name": ticked, "unit": None, "checked": True})
    phones = [open_list(open_page, client, open_page.new_context(), items=("Kaffee", "Brot", "Eier")) for _ in range(2)]
    for page in phones:
        expect(row(page, ticked)).to_have_class(re.compile(r"\bdone\b"))
    return phones


@pytest.mark.parametrize("offline", [False, True])
def test_clearing_leaves_what_another_phone_has_just_ticked(open_page, client, offline):
    a, b = two_phones(open_page, client)
    if offline:
        no_connection(a)
    else:
        release = hold_list(a)
    tick(b, "Brot")
    wait_for_server(b, client, [("Brot", 1), ("Eier", 0), ("Kaffee", 1)])
    a.click("[aria-label='Erledigte entfernen']")
    expect(a.locator("#toast")).to_contain_text("1 Artikel entfernt")
    if offline:
        connection_back(a)
    else:
        release()
    wait_for_server(a, client, [("Brot", 1), ("Eier", 0)])
    expect(row(a, "Brot")).to_have_class(re.compile(r"\bdone\b"), timeout=8000)
    a.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_server(a, client, [("Brot", 1), ("Eier", 0), ("Kaffee", 1)])


CLOSE_AND_CLEAR = """() => {  // at once: no newer list is drawn in between
  document.querySelector('#dlg').close();
  document.querySelector('[data-act=clearChecked]').click();
}"""


def stop_drawing(page):
    """The page doesn't draw the list while a dialog is open."""
    page.evaluate("document.querySelector('#dlg').showModal()")


def fetch_without_drawing(page):
    """The page has the newest list, but hasn't drawn it (see stop_drawing)."""
    with page.expect_response(lambda r: r.url.endswith("/api/shopping") and r.request.method == "GET"):
        page.evaluate("window.dispatchEvent(new Event('online'))")
    page.wait_for_load_state("networkidle")


def test_clearing_keeps_to_a_newer_list_not_drawn_yet(open_page, client):
    """BUG-108: another phone unticked Kaffee and ticked Brot: neither is removed, so „Rückgängig“ doesn't tick Kaffee."""
    client.post("/api/shopping", json={"name": "Salz"})
    client.post("/api/shopping/check", json={"name": "Salz", "unit": None, "checked": True})
    a, b = two_phones(open_page, client)
    stop_drawing(a)
    row(b, "Kaffee").locator("input").uncheck()
    tick(b, "Brot")
    wait_for_server(b, client, [("Brot", 1), ("Eier", 0), ("Kaffee", 0), ("Salz", 1)])
    fetch_without_drawing(a)
    expect(row(a, "Kaffee")).to_have_class(re.compile(r"\bdone\b"))  # not drawn
    a.evaluate(CLOSE_AND_CLEAR)
    expect(a.locator("#toast")).to_contain_text("1 Artikel entfernt")
    wait_for_server(a, client, [("Brot", 1), ("Eier", 0), ("Kaffee", 0)])
    a.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_server(a, client, [("Brot", 1), ("Eier", 0), ("Kaffee", 0), ("Salz", 1)])


def test_clearing_what_another_phone_has_removed_only_draws_the_list(open_page, client):
    a, b = two_phones(open_page, client)
    stop_drawing(a)
    b.click("[aria-label='Erledigte entfernen']")
    wait_for_server(b, client, [("Brot", 0), ("Eier", 0)])
    fetch_without_drawing(a)
    expect(row(a, "Kaffee")).to_have_count(1)
    a.evaluate(CLOSE_AND_CLEAR)
    expect(row(a, "Kaffee")).to_have_count(0)
    a.wait_for_timeout(300)
    expect(a.locator("#toast")).not_to_be_visible()  # no undo that would bring Kaffee back
    assert on_server(client) == [("Brot", 0), ("Eier", 0)]


def test_a_clearing_queued_by_the_version_before_clears_everything_ticked(open_page, client):
    page = open_list(open_page, client, items=("Milch", "Eier"))
    no_connection(page)
    client.post("/api/shopping/check", json={"name": "Milch", "unit": None, "checked": True})
    page.evaluate("localStorage['meal_planner.queue'] = JSON.stringify([{k: 'clear', id: 'old', at: 1}])")
    connection_back(page)
    wait_for_waiting(page, [])
    assert on_server(client) == [("Eier", 0)]


def test_week_on_the_list_says_so_and_can_be_undone(open_page, client):
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client)})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click("text=Woche auf die Einkaufsliste")
    expect(pg.locator("#toast")).to_contain_text("1 Rezept auf die Liste")
    expect(pg.locator("details summary")).to_have_text("Für 1 Rezept")
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator("details")).to_have_count(0)
    assert client.get("/api/shopping").json()["recipes"] == []


def test_an_error_shows_a_way_to_load_again(open_page):
    pg = open_page()
    pg.route("**/api/plan*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    pg.click("nav >> text=Planer")
    expect(pg.locator(".error-state")).to_contain_text("Kaputt")
    pg.unroute("**/api/plan*")
    pg.click("text=Neu laden")
    expect(pg.locator(".error-state")).to_have_count(0)
    expect(pg.locator(".day").first).to_be_visible()


@pytest.mark.parametrize("status", [502, 503, 504])
def test_a_service_error_of_the_add_on_shows_its_message_not_offline(open_page, status):
    """The add-on's own 502/503/504 (Claude, Open Food Facts or the other add-on failed) carries
    X-Addon-Version: its German message is shown; the same status from HA's proxy, without it, is offline."""
    pg = open_page()
    pg.route("**/api/plan*", lambda route: route.fulfill(
        status=status, headers={"X-Addon-Version": "0.0.0"}, json={"detail": "Das Ernährungstagebuch hat unlesbar geantwortet."}))
    pg.click("nav >> text=Planer")
    expect(pg.locator(".error-state")).to_contain_text("Das Ernährungstagebuch hat unlesbar geantwortet.")
    expect(pg.get_by_role("heading", name="Keine Verbindung")).to_have_count(0)
    pg.unroute("**/api/plan*")
    pg.route("**/api/plan*", lambda route: route.fulfill(status=status, body="Bad Gateway"))
    pg.click("text=Neu laden")
    expect(pg.get_by_role("heading", name="Keine Verbindung")).to_be_visible()


def test_a_slow_page_shows_that_it_loads_and_starts_at_the_top(open_page):
    pg = open_page()
    pg.evaluate("document.body.style.minHeight = '4000px'; window.scrollTo(0, 2000)")
    pg.route("**/api/plan*", lambda route: (time.sleep(1), route.continue_()))
    pg.click("nav >> text=Planer")
    expect(pg.locator(".loading")).to_have_text("Lädt …")
    expect(pg.locator(".day").first).to_be_visible()
    assert pg.evaluate("window.scrollY") == 0


def test_taking_a_meal_off_the_list_in_the_planner_can_be_undone(open_page, client):
    pid = client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client)}).json()["id"]
    client.post("/api/shopping/recipes", json={"plan_id": pid, "servings": 5})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.locator(".cart.on").click()
    expect(pg.locator(".cart.on")).to_have_count(0)
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".cart.on")).to_have_count(1)
    assert [r["servings"] for r in client.get("/api/shopping").json()["recipes"]] == [5]


def test_usage_page_lists_the_calls(open_page):
    """KI-Nutzung (decision 0051): reached from Sammlungen, every call with tokens and cost, totals per month."""
    from types import SimpleNamespace

    from app import claude
    claude.log_call("recipe", "claude-sonnet-5-5", SimpleNamespace(input_tokens=4000, output_tokens=2000), True)
    claude.log_call("barcode", "claude-haiku-5-5", SimpleNamespace(input_tokens=2000, output_tokens=100), False)
    pg = open_page()
    more(pg, "KI-Nutzung und Kosten")
    expect(pg.locator("h2")).to_have_text("KI-Nutzung")
    expect(pg.locator("nav .on")).to_have_text("Sammlungen")
    calls = pg.locator(".list").nth(1).locator(".row")
    expect(calls).to_have_count(2)
    expect(calls.nth(0)).to_contain_text("Strichcode-Foto")
    expect(calls.nth(0)).to_contain_text("ohne Ergebnis")
    expect(calls.nth(1)).to_contain_text("Rezept-Import")
    expect(calls.nth(1)).to_contain_text("4.000 + 2.000 Tokens")
    expect(calls.nth(1)).to_contain_text("2,80 ¢")
    expect(pg.locator(".list").nth(0)).to_contain_text("2 Aufrufe")
    expect(pg.locator(".list").nth(0)).to_contain_text("0,03 $")


def test_usage_page_names_a_replaced_model(open_page, monkeypatch):
    """A model Anthropic no longer knows was replaced by the default (decision 0060): KI-Nutzung says so."""
    from app import claude
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-4-0")
    monkeypatch.setattr(claude, "_retired", {"claude-sonnet-4-0": claude.DEFAULT_MODEL})
    pg = open_page()
    more(pg, "KI-Nutzung und Kosten")
    alert = pg.get_by_role("alert")
    expect(alert).to_contain_text("Modell claude-sonnet-4-0 gibt es bei Anthropic nicht (mehr)")
    expect(alert).to_contain_text(f"wird {claude.DEFAULT_MODEL} verwendet")


# --- Back gesture, keyboard, dialogs, updates (review UX-4, FE-5, FE-6, FE-10) ----------------

def layers_open(pg, n):
    """Waits until the history entry says n layers are open: a close in the app has landed (a person
    can't press back within the same milliseconds)."""
    pg.wait_for_function(f"() => (history.state?.layers ?? 0) === {n}")


def test_the_back_gesture_closes_sheets_and_subpages(open_page, client):
    seed_recipe(client, "Suppe", collection="Abends")
    pg = open_page()
    pg.locator(".tile", has_text="Abends").click()
    expect(pg.locator("#app h2")).to_have_text("Abends")
    pg.locator(".card", has_text="Suppe").click()
    expect(pg.locator("#dlg[open] h3")).to_have_text("Suppe")
    pg.go_back()  # the sheet closes, the collection stays
    expect(pg.locator("#dlg")).to_be_hidden()
    expect(pg.locator("#app h2")).to_have_text("Abends")
    pg.go_back()  # back to the overview, still in the app
    expect(pg.locator(".tile", has_text="Alle Rezepte")).to_be_visible()
    # A sheet closed in the app takes its entry along: one back leaves the collection.
    pg.locator(".tile", has_text="Abends").click()
    pg.locator(".card", has_text="Suppe").click()
    pg.click("dialog [aria-label=Schließen]")
    expect(pg.locator("#dlg")).to_be_hidden()
    layers_open(pg, 1)
    pg.go_back()
    expect(pg.locator(".tile", has_text="Alle Rezepte")).to_be_visible()
    # The in-app back button of a subpage, then the gesture on another one.
    more(pg, "Zutaten und Vorrat")
    expect(pg.locator("#app h2")).to_have_text("Zutaten")
    pg.click("#app [aria-label=Zurück]")
    expect(pg.locator(".tile", has_text="Alle Rezepte")).to_be_visible()
    layers_open(pg, 0)
    more(pg, "Produkte und Nährwerte")
    expect(pg.locator("#app h2")).to_have_text("Produkte")
    pg.go_back()
    expect(pg.locator(".tile", has_text="Alle Rezepte")).to_be_visible()
    # A question over a sheet: back answers "no" and leaves the sheet open.
    pg.click(".tile >> text=Abends")
    pg.locator(".card", has_text="Suppe").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.click("#dlg .actions >> text=Löschen")
    expect(pg.locator("#ask")).to_be_visible()
    pg.go_back()
    expect(pg.locator("#ask")).to_be_hidden()
    expect(pg.locator("#dlg")).to_be_visible()
    assert client.get("/api/recipes").json()[0]["title"] == "Suppe"


def test_cards_open_by_keyboard(open_page, client):
    rid = seed_recipe(client, "Suppe", collection="Abends")
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid, "servings": 2})
    pg = open_page()
    pg.locator(".tile", has_text="Abends").focus()
    pg.keyboard.press(" ")
    expect(pg.locator("#app h2")).to_have_text("Abends")
    pg.locator(".card", has_text="Suppe").focus()
    pg.keyboard.press("Enter")
    expect(pg.locator("#dlg[open] h3")).to_have_text("Suppe")
    expect(pg.locator("#dlg")).to_have_attribute("aria-labelledby", re.compile(".+"))
    pg.keyboard.press("Escape")
    layers_open(pg, 1)
    pg.click("nav >> text=Planer")
    card = pg.locator(".card.meal", has_text="Suppe")
    card.locator(".title").focus()  # a real button now, the card itself is no stop (decision 0083)
    pg.keyboard.press("Enter")
    expect(pg.locator("#dlg[open] h3")).to_have_text("Suppe")
    expect(pg.locator("#md")).to_have_count(0)  # the recipe, not the menu
    pg.keyboard.press("Escape")
    layers_open(pg, 0)
    card.locator("[aria-label='Suppe ändern oder entfernen']").focus()
    pg.keyboard.press("Enter")  # the button inside the card: its menu only
    expect(pg.locator("#md")).to_be_visible()


def test_a_dialog_is_named_after_its_heading_and_starts_there(open_page):
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    heading = pg.locator("#dlg[open] h3").first
    expect(pg.locator("#dlg")).to_have_attribute("aria-labelledby", heading.get_attribute("id"))
    expect(heading).to_be_focused()


def test_a_toast_moves_into_a_sheet_and_back(open_page):
    """BUG-100: whatever opens or closes, a toast sits where it can be tapped: in the topmost sheet or question, on the
    page when all are closed. Its time runs on."""
    pg = open_page()
    pg.evaluate("""async () => {
        window.ui = await import('./js/ui.js');
        window.undone = 0;
        window.show = (ms) => window.ui.toast('Gelöscht', { action: 'Rückgängig', run: () => { window.undone++; }, ms });
    }""")
    toast = pg.locator("#toast")

    def usable_in(host):
        expect(pg.locator(f"{host} > #toast")).to_be_visible(timeout=2000)
        toast.get_by_role("button", name="Rückgängig").click(trial=True, timeout=2000)  # nothing covers it, it isn't inert
    pg.evaluate("window.show(60000)")
    usable_in("body")
    pg.evaluate("window.ui.openDialog('<h3>Blatt</h3>')")
    usable_in("#dlg")
    expect(pg.locator("#dlg h3")).to_be_focused()  # as without a toast
    pg.evaluate("void window.ui.ask('Sicher?')")
    usable_in("#ask")
    pg.locator("#ask").get_by_role("button", name="Abbrechen").click()
    usable_in("#dlg")
    pg.keyboard.press("Escape")
    expect(pg.locator("#dlg")).to_be_hidden()
    usable_in("body")
    pg.evaluate("void window.ui.ask('Sicher?')")
    usable_in("#ask")
    toast.get_by_role("button", name="Rückgängig").click()
    expect(toast).to_be_hidden()
    assert pg.evaluate("window.undone") == 1
    pg.keyboard.press("Escape")
    expect(pg.locator("#ask")).to_be_hidden()
    expect(toast).to_be_hidden()  # one that has gone doesn't come back

    pg.evaluate("window.show(1500); window.ui.openDialog('<h3>Blatt</h3>'); window.ui.closeDialog();")
    usable_in("body")
    expect(toast).to_be_hidden(timeout=3000)


@pytest.mark.parametrize("width", [390, 320])
def test_a_toast_leaves_the_buttons_of_a_sheet_free(open_page, width):
    """BUG-141: it sits above the button bar whatever its height, and moves up when an error line or a wrapped button
    makes the bar higher; without a bar in the way it stays in its usual place."""
    pg = open_page()
    pg.set_viewport_size({"width": width, "height": 640})
    boxes = """() => new Promise((r) => requestAnimationFrame(() => setTimeout(() => {
        const box = (el) => { const b = el.getBoundingClientRect(); return [b.top, b.bottom]; };
        const bar = [...document.querySelectorAll('dialog[open] .actions')].pop() || document.querySelector('nav');
        r([box(document.querySelector('#toast')), box(bar)]);
    })))"""
    show = """async ([buttons, sticky, lines]) => {
        const { openDialog, toast } = await import('./js/ui.js');
        openDialog(`<h3>Blatt</h3>${'<p>Text</p>'.repeat(lines)}<div class="actions ${sticky ? 'sticky' : ''}"><p class="err"></p>${
            buttons.map((b) => `<button class="btn">${b}</button>`).join('')}</div>`);
        toast('Das hat nicht geklappt, bitte noch einmal versuchen.', { ms: 60000 });
    }"""
    three = ["Entfernen", "Abbrechen", "Speichern und weiter"]
    for buttons, sticky, lines in [(three[:1], True, 40), (three[:2], True, 40), (three, True, 40), (three, True, 1), (three, False, 1)]:
        pg.evaluate(show, [buttons, sticky, lines])
        toast, bar = pg.evaluate(boxes)
        assert 0 < bar[0] - toast[1] <= 13, (buttons, sticky, lines, toast, bar)
        pg.evaluate("document.querySelector('#dlg .err').textContent = 'Bitte einen Namen angeben. '.repeat(4)")
        toast, higher = pg.evaluate(boxes)
        assert higher[1] - higher[0] > bar[1] - bar[0] + 20
        assert 0 < higher[0] - toast[1] <= 13, (buttons, sticky, lines, toast, higher)
    pg.evaluate(show, [three, False, 40])  # the buttons are at the end of the sheet, out of view
    toast, bar = pg.evaluate(boxes)
    assert 640 - 64 - 13 < toast[1] < 640 - 64
    pg.evaluate("document.querySelector('#dlg').scrollTop = 1e6")
    toast, bar = pg.evaluate(boxes)
    assert 0 < bar[0] - toast[1] <= 13
    pg.evaluate("import('./js/ui.js').then((ui) => ui.closeDialog())")
    expect(pg.locator("body > #toast")).to_be_visible()
    toast, nav = pg.evaluate(boxes)
    assert 0 < nav[0] - toast[1] <= 13  # on the page above the navigation, as before


def test_a_toast_stays_when_its_question_is_replaced(open_page):
    """BUG-101: a second ask() keeps the toast that shows in the first one, with its button."""
    pg = open_page()
    pg.evaluate("""async () => {
        const { ask, toast } = await import('./js/ui.js');
        ask('Eins?');
        toast('Das Add-on wurde aktualisiert.', { action: 'Neu laden', run: () => { window.reloaded = true; }, ms: 60000 });
        ask('Zwei?');
    }""")
    toast = pg.locator("#toast")
    expect(pg.locator("#ask-text")).to_have_text("Zwei?")
    expect(toast).to_be_visible(timeout=2000)
    toast.get_by_role("button", name="Neu laden").click()
    expect(toast).to_be_hidden()
    assert pg.evaluate("window.reloaded") is True
    expect(pg.locator("#ask")).to_be_visible()  # the tap on the toast answered nothing


def test_the_cursor_stays_in_a_sheet_that_is_drawn_again(open_page):
    """BUG-124: a field that gets the focus back keeps its cursor or selection. If the new content has another text in it,
    the cursor stays behind the text it was behind, else before the text it was before; at the end it stays at the end."""
    pg = open_page()
    got = pg.evaluate("""async () => {
        const { openDialog } = await import('./js/ui.js');
        const field = () => document.querySelector('#text');
        const redraw = (before, start, end, after = before, kind = 'textarea') => {
            const sheet = (text) => openDialog(`<h3>Rezept</h3>${kind === 'textarea' ? `<textarea id="text" rows="2">${text}</textarea>`
                : `<input id="text" type="${kind}" value="${text}">`}`);
            sheet('');
            sheet(before);
            field().focus();
            if (start != null) field().setSelectionRange(start, end);
            sheet(after);
            return document.activeElement === field() && [field().selectionStart, field().selectionEnd];
        };
        const lines = 'Zeile\\n'.repeat(30);
        redraw(lines, 0, 0);
        field().scrollTop = 200;
        openDialog(`<h3>Rezept</h3><textarea id="text" rows="2">${lines}</textarea>`);
        return {
            scrolled: field().scrollTop,
            middle: redraw('Zwiebeln braten', 3, 3),
            selection: redraw('Zwiebeln braten', 3, 8),
            input: redraw('Chili', 2, 4, 'Chili', 'text'),
            withoutCursor: redraw('4', null, null, '4', 'number'),
            shorter: redraw('Kochen. Dann essen', 18, 18, 'Kochen.'),
            longerAfter: redraw('Kochen', 3, 3, 'Kochen. Essen.'),
            longerBefore: redraw('Kochen', 3, 3, 'Schneiden. Kochen'),
            empty: redraw('Kochen', 4, 6, ''),
        };
    }""")
    assert got == {"scrolled": 200, "middle": [3, 3], "selection": [3, 8], "input": [2, 4], "withoutCursor": [None, None],
                   "shorter": [7, 7], "longerAfter": [3, 3], "longerBefore": [14, 14], "empty": [0, 0]}


def test_typing_goes_on_while_the_ingredients_are_tidied(open_page, client, claude_key):
    """BUG-124: the answer of „Aufräumen“ draws the recipe editor again; what is typed on in „Zubereitung“ landed at its start."""
    seed_recipe(client, "Pesto", ingredients=[{"name": "Knoblauchzehen", "amount": 2, "unit": "Stk.", "category": "Sonstiges"}])
    pg = open_page()
    held = hold(pg, "**/api/recipes/tidy")
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.click("dialog >> text=Aufräumen")
    request = arrived(pg, held)
    pg.locator("#ez").focus()
    pg.keyboard.press("Control+End")
    pg.keyboard.type(" Dann")
    request.fulfill(json={"ingredients": [{"name": "Knoblauch", "amount": 2, "unit": "Zehe", "category": "Sonstiges", "note": "", "prep": ""}],
                          "changed": 1})
    expect(pg.locator("#eth")).to_contain_text("1 Zutat geändert")
    expect(pg.locator("#ez")).to_be_focused()
    pg.keyboard.type(" servieren.")
    text = pg.locator("#ez").input_value()
    assert text.startswith("Kochen") and text.endswith(" servieren.")


def test_the_focus_never_goes_to_another_control_of_the_same_name(open_page):
    """BUG-124: only the control that surely is the one before gets the focus back. Rows are drawn with their index, so after
    a removal another row's button can look the same: then the sheet's heading has it, and a second Enter does nothing."""
    pg = open_page()
    got = pg.evaluate("""async () => {
        const { openDialog } = await import('./js/ui.js');
        const d = document.querySelector('#dlg');
        const row = (label, args) => `<button data-act="remove" ${args} aria-label="${label} entfernen">x</button>`;
        const byIndex = (names) => names.map((name, i) => row(name, `data-i="${i}"`)).join('');
        const byId = (ids) => ids.map((id) => row('Eintrag', `data-id="${id}"`)).join('');
        const fields = (n) => [...Array(n).keys()].map((i) => `<input id="pon-${i}">`).join('');
        const redraw = (before, n, after) => {
            openDialog(`<h3>Rezept</h3>${before}`);
            d.querySelectorAll('button, input')[n].focus();
            openDialog(`<h3>Rezept</h3>${after}`);
            const at = document.activeElement;
            return at.localName === 'h3' ? 'heading' : [...d.querySelectorAll('button, input')].indexOf(at);
        };
        return {
            removedLast: redraw(byIndex(['Salz', 'Mehl', 'Salz']), 2, byIndex(['Salz', 'Mehl'])),
            removedFirst: redraw(byIndex(['Salz', 'Mehl', 'Salz']), 0, byIndex(['Mehl', 'Salz'])),
            removedBetween: redraw(byIndex(['Salz', 'Salz', 'Salz']), 1, byIndex(['Salz', 'Salz'])),
            otherRowGone: redraw(byIndex(['Mehl', 'Salz']), 1, byIndex(['Salz'])),
            gone: redraw(byId([1, 2, 3]), 2, byId([1, 2])),
            goneNextOne: redraw(byId([1, 2, 3]), 0, byId([2, 3, 4])),
            twins: redraw(row('Salz', '') + row('Salz', ''), 1, row('Salz', '') + row('Salz', '')),
            fieldOfARow: redraw(fields(3), 1, fields(2)),
            unchanged: redraw(byIndex(['Salz', 'Mehl', 'Salz']), 2, byIndex(['Salz', 'Mehl', 'Salz'])),
            unchangedById: redraw(byId([1, 2, 3]), 1, byId([1, 2, 3])),
            unchangedField: redraw(fields(3), 1, fields(3)),
        };
    }""")
    assert got == {"removedLast": "heading", "removedFirst": "heading", "removedBetween": "heading", "otherRowGone": "heading",
                   "gone": "heading", "goneNextOne": "heading", "twins": "heading", "fieldOfARow": "heading",
                   "unchanged": 2, "unchangedById": 1, "unchangedField": 1}


def test_a_second_enter_removes_no_other_row(open_page, client):
    """BUG-124: Enter on „Kein Duplikat“ of the last pair or on „Salz entfernen“ of the fourth row: the focus went to the first
    one of that name, and a second Enter took that away too."""
    for title in ("Linsensuppe", "Pfannkuchen", "Gulasch"):
        seed_recipe(client, title)
        seed_recipe(client, title + "!", ingredients=[{"name": f"{title}-Mix", "amount": 200, "unit": "g"}])
    pg = open_page()
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ansehen")
    pairs = pg.locator("dialog .dupe-pair")
    expect(pairs).to_have_count(3)
    kept = [pairs.nth(n).inner_text() for n in range(2)]
    pairs.nth(2).locator("button", has_text="Kein Duplikat").focus()
    pg.keyboard.press("Enter")
    expect(pairs).to_have_count(2)
    expect(pg.locator("#dlg h3")).to_be_focused()
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(300)
    assert [pairs.nth(n).inner_text() for n in range(pairs.count())] == kept
    pg.keyboard.press("Escape")

    seed_recipe(client, "Brot", ingredients=[{"name": n, "amount": a, "unit": "g"} for n, a in (("Salz", 1), ("Mehl", 2), ("Hefe", 3), ("Salz", 4))])
    pg.reload()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card", has_text="Brot").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.locator("dialog [aria-label='Salz entfernen']").nth(1).focus()
    pg.keyboard.press("Enter")
    expect(pg.locator("dialog .row.ingredient")).to_have_count(3)
    expect(pg.locator("#dlg h3")).to_be_focused()
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(100)
    assert pg.eval_on_selector_all("dialog .ingredient .in", "els => els.map((el) => el.value)") == ["Salz", "Mehl", "Hefe"]


def test_the_keyboard_goes_on_in_the_next_sheet(open_page, client):
    """BUG-124: ⋮ → „Reste einplanen“ starts on the new sheet's heading; „Weiter“ keeps the focus in the cooking mode."""
    rid = client.post("/api/recipes", json={"title": "Chili", "servings": 2, "ingredients": ings(("Tomaten", 400, "g", "Obst & Gemüse")),
                                            "steps": ["Schneiden", "Kochen", "Essen"]}).json()["id"]
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": rid})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.locator("[aria-label='Chili ändern oder entfernen']").focus()
    pg.keyboard.press("Enter")
    expect(pg.locator("#dlg h3")).to_be_focused()
    pg.locator("#dlg button", has_text="Reste einplanen").focus()
    pg.keyboard.press("Enter")
    expect(pg.locator("#dlg h3")).to_have_text("Reste einplanen")
    expect(pg.locator("#dlg h3")).to_be_focused()
    pg.keyboard.press("Escape")
    pg.click("nav >> text=Sammlungen")
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.locator("#dlg .cook-btn").focus()
    pg.keyboard.press("Enter")
    expect(pg.locator(".cook-step")).to_have_text("Schneiden")
    pg.locator("#dlg button", has_text="Weiter").focus()
    pg.keyboard.press("Enter")
    expect(pg.locator(".cook-step")).to_have_text("Kochen")
    expect(pg.locator("#dlg button", has_text="Weiter")).to_be_focused()
    pg.keyboard.press("Enter")
    expect(pg.locator(".cook-step")).to_have_text("Essen")
    expect(pg.locator("#dlg h3")).to_be_focused()  # there is no „Weiter“ any more


def test_the_focus_stays_in_a_sheet_that_is_replaced(open_page):
    """BUG-124: another sheet starts on its heading, its [autofocus] field or (without both) its first button, also when a
    disabled button lost the focus before; the same sheet drawn again gives it back to the control that had it. A
    question on top keeps it, and nothing scrolls."""
    pg = open_page()
    got = pg.evaluate("""async () => {
        const { ask, openDialog } = await import('./js/ui.js');
        const d = document.querySelector('#dlg');
        const at = () => { const a = document.activeElement; return a.dataset.act || a.id || a.localName; };
        const sheet = (title, more = '') => openDialog(`<h3>${title}</h3><button data-act="less">Weniger</button><input id="field">
            <button data-act="more">Mehr</button>${more}${'<p>Text</p>'.repeat(60)}`);
        const got = {};
        sheet('Eins');
        got.opened = at();
        d.querySelector('[data-act=more]').focus();
        sheet('Zwei');
        got.other = at();
        d.querySelector('[data-act=more]').focus();
        d.scrollTop = 200;
        sheet('Zwei');
        got.sameButton = [at(), d.scrollTop];
        d.querySelector('#field').focus();
        sheet('Zwei');
        got.sameField = at();
        sheet('Drei', '<input id="first" autofocus>');
        got.autofocus = at();
        d.querySelector('[data-act=more]').focus();
        d.querySelector('[data-act=more]').disabled = true; // once()
        await new Promise((r) => requestAnimationFrame(() => setTimeout(r)));
        sheet('Vier');
        got.disabled = at();
        openDialog('<p>Eingeplant.</p><button data-act="ok">OK</button>');
        got.noHeading = at();
        ask('Sicher?');
        const asked = document.activeElement;
        sheet('Fünf');
        got.question = document.activeElement === asked;
        return got;
    }""")
    assert got == {"opened": "dlg-title", "other": "dlg-title", "sameButton": ["more", 200], "sameField": "field", "autofocus": "first",
                   "disabled": "dlg-title", "noHeading": "ok", "question": True}


@pytest.mark.parametrize("size", [(390, 820), (1280, 720), (390, 400), (320, 640)])
def test_the_focused_field_is_never_behind_the_button_bar(open_page, client, size):
    """BUG-166: Tab through the product form, down and up again: what has the focus is in view, above the bar."""
    client.post("/api/products", json={"name": "Skyr"})
    pg = open_page()
    pg.set_viewport_size({"width": size[0], "height": size[1]})
    more(pg, "Produkte")
    pg.click(".row.product >> text=Skyr")
    expect(pg.locator("#pn")).to_be_visible()
    pg.evaluate("document.querySelector('#pm').textContent = 'Bitte einen Namen angeben.'")  # a higher bar
    pg.wait_for_function("""() => { // measured with the next frame
        const sheet = document.querySelector('#dlg');
        return parseFloat(sheet.style.getPropertyValue('--bar-h')) === sheet.querySelector('.actions.sticky').offsetHeight;
    }""")
    look = """() => {
        const el = document.activeElement, b = el.getBoundingClientRect(), sheet = document.querySelector('#dlg');
        const bar = sheet.querySelector('.actions.sticky');
        return { id: el.id || el.textContent.trim(), none: [document.body, sheet].includes(el), inBar: bar.contains(el), top: b.top, bottom: b.bottom,
            sheet: sheet.getBoundingClientRect().top, bar: bar.getBoundingClientRect().top };
    }"""
    seen, hidden = [], []
    for key in ["Tab"] * 24 + ["Shift+Tab"] * 24:
        pg.keyboard.press(key)
        at = pg.evaluate(look)
        seen.append(at["id"])
        if not at["inBar"] and not at["none"] and (at["bottom"] > at["bar"] or at["top"] < at["sheet"] - 1):
            hidden.append((key, at["id"], at["top"], at["bottom"], at["sheet"], at["bar"]))
    assert {"pn", "pb", "pq2", "ppg", "pps", "pe", "pv-kcal", "pv-salt", "Speichern"} <= set(seen)
    assert hidden == []


@pytest.mark.parametrize("size", [(390, 820), (320, 640), (1280, 720), (390, 400)])
def test_no_field_of_the_recipe_editor_is_behind_the_button_bar(open_page, client, size):
    """BUG-166: Tab through every field of the recipe editor, down and up again; „Zubereitung“, a textarea, stayed behind the
    bar. Also while typing in it, and the bar's own buttons don't scroll the sheet."""
    seed_recipe(client, "Chili")
    pg = open_page()
    pg.set_viewport_size({"width": size[0], "height": size[1]})
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    expect(pg.locator("#ez")).to_be_visible()
    fields = pg.evaluate("""() => {
        const d = document.querySelector('#dlg');
        d.querySelectorAll('details').forEach((el) => { el.open = true; });
        d.scrollTop = 0;
        return [...d.querySelectorAll('input, select, textarea, summary, button')]
            .filter((el) => !el.closest('.actions.sticky') && el.checkVisibility() && !el.disabled && el.type !== 'file')
            .map((el, n) => { el.dataset.nr = n; return el.id || el.className || el.localName; });
    }""")
    look = """() => {
        const el = document.activeElement, b = el.getBoundingClientRect(), sheet = document.querySelector('#dlg');
        return { nr: el.dataset.nr, name: el.id || el.className || el.localName, top: b.top, bottom: b.bottom, scroll: sheet.scrollTop,
            sheet: sheet.getBoundingClientRect().top, bar: sheet.querySelector('.actions.sticky').getBoundingClientRect().top };
    }"""
    # The browser centers the cursor's line of the textarea: 400 px are too low for the whole field, but its first lines show.
    cut = 60 if size[1] == 400 else None

    def free(at, first=None):
        return (at["top"] + first if first else at["bottom"]) <= at["bar"] and at["top"] >= at["sheet"] - 1

    for key in ("Tab", "Shift+Tab"):
        seen, hidden = set(), []
        for _ in range(len(fields) + 8):
            pg.keyboard.press(key)
            at = pg.evaluate(look)
            if at["nr"] is None:
                continue  # in the bar, or on the way round
            seen.add(int(at["nr"]))
            if not free(at, first=cut if at["name"] == "ez" else None):
                hidden.append((key, at))
        assert [name for n, name in enumerate(fields) if n not in seen] == []
        assert hidden == []
    pg.locator("#ez").focus()
    pg.keyboard.press("Control+End")
    pg.keyboard.type("\n".join(["", *"abcdefgh"]))
    at = pg.evaluate(look)
    assert at["name"] == "ez" and free(at), at
    pg.locator("dialog .actions.sticky button", has_text="Speichern").focus()
    assert pg.evaluate(look)["scroll"] == at["scroll"]


@pytest.mark.parametrize("size", [(390, 820), (390, 400)])
def test_the_buttons_of_a_bar_take_the_focus_without_scrolling(open_page, size):
    """BUG-166: the room kept for the bar doesn't scroll the sheet when a button in the bar gets the focus."""
    pg = open_page()
    pg.set_viewport_size({"width": size[0], "height": size[1]})
    got = pg.evaluate("""async () => {
        const { openDialog } = await import('./js/ui.js');
        const buttons = '<button class="btn">Eins</button><button class="btn">Zwei</button>';
        openDialog(`<h3>Blatt</h3>${'<p>Text</p>'.repeat(60)}<div class="actions sticky">${buttons}</div>`);
        const d = document.querySelector('#dlg');
        const got = [];
        for (const top of [0, 300]) {
            d.scrollTop = top;
            for (const b of d.querySelectorAll('button')) { b.focus(); got.push(d.scrollTop - top); }
        }
        return got;
    }""")
    assert got == [0, 0, 0, 0]


def test_an_update_offers_a_reload(open_page, monkeypatch):
    pg = open_page()
    expect(pg.locator(".tile", has_text="Alle Rezepte")).to_be_visible()
    monkeypatch.setattr(config, "VERSION", "9.9.9")
    pg.click("nav >> text=Planer")
    expect(pg.locator("#toast")).to_contain_text("Das Add-on wurde aktualisiert.")
    expect(pg.locator("#toast button")).to_have_text("Neu laden")


# --- JavaScript logic, table-driven (decision 0063) --------------------------------------------------
# Pure functions of the modules, called in a page of the running app: no build step, no Node, and one
# browser page for a whole table instead of a user flow per case.

CALL = """async ([module, fn, args]) => {
  const result = (await import('./js/' + module))[fn](...args);
  if (typeof result === 'number' && Number.isNaN(result)) return 'NaN';
  return result?.constructor?.name === 'Safe' ? String(result) : result;
}"""


@pytest.fixture
def js(browser, base_url):
    context = browser.new_context()
    pg = context.new_page()
    errors = []
    pg.on("pageerror", errors.append)
    pg.route(base_url + "js-test", lambda route: route.fulfill(content_type="text/html", body="<!doctype html><title>JS</title>"))
    pg.goto(base_url + "js-test")

    def call(module, fn, *args):
        return pg.evaluate(CALL, [module, fn, list(args)])
    call.page = pg
    yield call
    context.close()
    assert not errors


def check_table(js, module, fn, cases):
    wrong = [(args, want, got) for *args, want in cases if (got := js(module, fn, *args)) != want]
    assert not wrong, wrong


def test_js_amounts_and_formatting(js):
    check_table(js, "format.js", "parseAmount", [
        ("1,5", 1.5), ("1.5", 1.5), ("1/2", 0.5), ("1 / 4", 0.25), (" 3 ", 3), ("", None), ("2 Stück", "NaN"), ("1.500", 1500)])
    check_table(js, "format.js", "decimal", [  # every number field of both apps (decision 0084)
        ("1,5", 1.5), ("1.5", 1.5), (" 3 ", 3), ("0,25", 0.25), (",5", 0.5), ("", None), ("  ", None), (None, None), (12, 12),
        ("1.500", 1500), ("12.345", 12345), ("1.234.567", 1234567), ("12.345,6", 12345.6), ("-1.500", -1500),
        ("1.50", 1.5), ("1.5000", 1.5), ("0.500", 0.5), ("1,500", 1.5),  # not a thousands separator: a decimal point
        ("1/2", "NaN"), ("viel", "NaN"), ("1.2.3", "NaN"), ("1,5,0", "NaN")])
    check_table(js, "format.js", "fmt", [
        (1500, "g", "1,5 kg"), (999, "g", "999 g"), (2500, "ml", "2,5 l"), (None, "g", "n.B."), (0.25, "TL", "0,3 TL"), (3, None, "3")])
    check_table(js, "format.js", "minutes", [(75, "1 Std. 15 Min."), (60, "1 Std."), (45, "45 Min."), (0, "0 Min.")])
    check_table(js, "format.js", "int", [  # BUG-103: a little below 0 is 0, without a sign
        (-0.3, "0"), (-0.5, "0"), (0, "0"), (-0.7, "-1"), (1850.4, "1.850"), (None, "–")])


@contextmanager
def cut_answers(path, stall=False):
    """The add-on's answers to path end in the middle of the body: the connection closes, or nothing more comes."""
    app = main.app.middleware_stack

    async def cut(scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(path):
            return await app(scope, receive, send)
        await receive()
        await send({"type": "http.response.start", "status": 200, "headers": [
            (b"content-type", b"application/json"), (b"content-length", b"1000")]})
        await send({"type": "http.response.body", "body": b'{"a": ', "more_body": True})
        if stall:
            await receive()  # until the browser gives up
    main.app.middleware_stack = cut
    try:
        yield
    finally:
        main.app.middleware_stack = app


def test_js_an_answer_that_breaks_off_is_no_connection(js, base_url):
    """BUG-099: a connection lost, or a timeout, after the headers is „offline“ like one before them; a body that isn't
    JSON isn't, but its message is German too."""
    call = """(timeout) => import('./js/api.js').then(({ api }) => api('cut', 'GET', undefined, { timeout }))
        .then(() => 'no error', (e) => [e.message, e.offline ?? false])"""
    js.page.evaluate("document.body.innerHTML = '<div id=toast popover=manual></div>'")
    assert js.page.request.get(base_url + "api/health").ok  # the app's middlewares are built
    with cut_answers("/api/cut"):
        assert js.page.evaluate(call, 8000) == ["Keine Verbindung zu Home Assistant", True]
    with cut_answers("/api/cut", stall=True):
        assert js.page.evaluate(call, 500) == ["Keine Verbindung zu Home Assistant", True]
    js.page.route("**/api/cut", lambda route: route.fulfill(content_type="text/html", body="<html>Anmelden</html>"))
    assert js.page.evaluate(call, 8000) == ["Keine brauchbare Antwort von Home Assistant.", False]


def test_js_the_status_line_counts_the_waiting_changes(js):
    """BUG-131: one change „wartet“, several „warten“."""
    def line(waiting, online=False):
        return {"online": online, "waiting": waiting, "offlineText": "Gespeichert."}
    texts = {n: re.sub("<[^>]+>", "", js("ui.js", "statusLine", line(n))) for n in (0, 1, 2)}
    assert texts == {0: "Offline. Gespeichert.", 1: "Offline. Gespeichert. (1 Änderung wartet)", 2: "Offline. Gespeichert. (2 Änderungen warten)"}
    assert "1 Änderung wird übertragen …" in js("ui.js", "statusLine", line(1, online=True))


def test_js_planned_kcal_of_a_day_and_the_product_in_the_shared_list(js):
    """Decision 0066: one portion of each meal; "mind." when a meal has no values."""
    check_table(js, "views/planner.js", "dayKcalText", [
        ([], ""), ([{"kcal": None}], ""), ([{"kcal": 512}, {"kcal": 1338.4}], "ca. 1.850 kcal"),
        ([{"kcal": 640}, {"kcal": None}], "mind. 640 kcal"), ([{"kcal": 0}], "ca. 0 kcal")])
    item = {"name": "Frischkäse", "amount": 200, "unit": "g", "category": "Kühlregal", "checked": 0, "manual": 0}
    check_table(js, "views/shopping.js", "listText", [
        ([{**item, "product": {"name": "Frischkäse light", "brand": "Exquisa"}}],
         "Einkaufsliste\n\nKühlregal\n• Frischkäse – 200 g · Exquisa Frischkäse light"),
        ([{**item, "product": None}], "Einkaufsliste\n\nKühlregal\n• Frischkäse – 200 g")])


def test_js_the_week_in_words_and_names_compared(js):
    """Decision 0083: the planner's week as in the tracker's day; nameKey as the server's name_key (0063)."""
    check_table(js, "views/planner.js", "weekWord", [
        ("2026-12-21", "2026-12-21", "Diese Woche"), ("2026-12-28", "2026-12-21", "Nächste Woche"),
        ("2026-12-14", "2026-12-21", "Vorige Woche"), ("2027-01-11", "2026-12-21", "In 3 Wochen"),
        ("2026-11-30", "2026-12-21", "Vor 3 Wochen"), ("2026-03-30", "2026-03-23", "Nächste Woche")])  # over the DST change
    check_table(js, "format.js", "nameKey", [("  Weißwein ", "weisswein"), ("WEISSWEIN", "weisswein"), (None, "")])


def test_js_timers_of_other_devices_are_merged(js):
    """Decision 0067: added, moved to the server's end, dropped when stopped elsewhere; one about to end, one the
    server doesn't know yet and one shared before the add-on restarted (to be sent again) stay."""
    mine = {"id": 1, "key": "a", "label": "10 Min.", "end": 600_000, "shared": "i1"}
    on = lambda *timers: {"instance": "i1", "timers": list(timers)}
    check_table(js, "views/cook.js", "mergeTimers", [
        ([], on({"key": "b", "label": "5 Min.", "recipe": "Reis", "seconds": 300}), 0, 7,
         [{"id": 7, "key": "b", "label": "5 Min.", "recipe": "Reis", "end": 300_000, "shared": "i1"}]),
        ([mine], on({"key": "a", "label": "10 Min.", "recipe": "", "seconds": 599.5}), 0, 2, [mine]),  # the request's delay
        ([mine], on({"key": "a", "label": "10 Min.", "recipe": "", "seconds": 300}), 0, 2, [{**mine, "end": 300_000}]),
        ([mine], on(), 0, 2, []),  # stopped on the other device
        ([mine], on(), 599_000, 2, [mine]),  # ended there a moment earlier: rings here too
        ([{**mine, "shared": False}], on(), 0, 2, [{**mine, "shared": False}]),  # not on the server yet
        ([mine], {"instance": "i2", "timers": []}, 0, 2, [{**mine, "shared": False}]),  # the add-on restarted
        ([{"id": 1, "label": "alt", "end": 5000}], on(), 0, 2, [{"id": 1, "label": "alt", "end": 5000}]),  # from before 0062
    ])


def test_js_html_escapes_what_it_puts_in(js):
    check_table(js, "format.js", "html", [
        (["<b>", "</b>"], '<i>&"', "<b>&lt;i&gt;&amp;&quot;</b>"),
        (["<b>", "</b>"], ["a<", "b"], "<b>a&lt;b</b>"),
        (["<b>", "</b>"], None, "<b></b>"),
        (["<b>", "</b>"], False, "<b></b>"),
        (["<b>", "</b>"], 0, "<b>0</b>"),
    ])


def test_js_shopping_queue_applies_to_the_cached_list(js):
    """The offline queue on top of the last server state (decision 0010): checks by name and unit
    (case and ß/ss ignored), added items, "clear checked" and its undo."""
    js.page.evaluate("""() => {
      localStorage.setItem('meal_planner.shop', JSON.stringify({recipes: [], items: [
        {id: 1, name: 'Milch', unit: 'l', checked: 0}, {id: 2, name: 'Weißwein', unit: 'ml', checked: 0},
        {id: 3, name: 'Milch', unit: null, checked: 0}]}));
      localStorage.setItem('meal_planner.queue', JSON.stringify([
        {k: 'check', name: 'milch ', unit: 'l', checked: true},
        {k: 'check', name: 'WEISSWEIN', unit: 'ml', checked: true},
        {k: 'add', name: 'Brot'},
        {k: 'clear'},
        {k: 'restore', items: [{id: 1, name: 'Milch', unit: 'l', checked: 1}, {id: 3, name: 'Milch', unit: null, checked: 0}]},
      ]));
    }""")
    items = js("shopping-store.js", "current")["data"]["items"]
    assert [(i["name"], i["unit"], i["checked"], i.get("pending")) for i in items] == [
        ("Milch", None, 0, None), ("Brot", None, 0, 1), ("Milch", "l", 1, 1)]  # the unchecked Milch wasn't cleared: not restored twice


def test_js_a_queued_clearing_removes_only_its_ticked_items(js):
    """BUG-167: as the server does: by name and unit, and only if ticked."""
    js.page.evaluate("""() => {
      localStorage.setItem('meal_planner.shop', JSON.stringify({recipes: [], items: [
        {id: 1, name: 'Milch', unit: 'l', checked: 1}, {id: 2, name: 'Milch', unit: null, checked: 1},
        {id: 3, name: 'Weißwein', unit: 'ml', checked: 1}, {id: 4, name: 'Brot', unit: null, checked: 0}]}));
      localStorage.setItem('meal_planner.queue', JSON.stringify([{k: 'clear', items: [
        {name: 'milch', unit: 'l'}, {name: 'Weisswein', unit: 'ml'}, {name: 'Brot', unit: null}]}]));
    }""")
    assert [i["id"] for i in js("shopping-store.js", "current")["data"]["items"]] == [2, 4]


# --- Older recipes with today's rules, possible duplicates (decision 0068) -------------------------

TIDY_ANSWER = {"Knoblauchzehen": {"name": "Knoblauch", "note": None, "prep": "gehackt", "category": "Obst & Gemüse"}}


def test_the_editor_tidies_the_ingredients_for_review(open_page, client, monkeypatch, claude_key):
    from app import importer
    monkeypatch.setattr(importer, "tidy_ingredients", lambda ings, known=(): [TIDY_ANSWER.get(i["name"]) for i in ings])
    rid = seed_recipe(client, "Pesto", ingredients=[
        {"name": "Knoblauchzehen", "amount": 2, "unit": "Stk.", "category": "Sonstiges"},
        {"name": "Basilikum", "amount": 1, "unit": "Bund", "category": "Obst & Gemüse"}])
    db.q("UPDATE recipes SET tidied=0")
    client.put("/api/pantry", json={"name": "Knoblauchzehen", "have": True})
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.click("dialog >> text=Aufräumen")
    expect(pg.locator("#eth")).to_have_text("1 Zutat geändert. Bitte prüfen und speichern.")
    first = pg.locator("#ei .row.ingredient").nth(0)
    expect(first.locator(".in")).to_have_value("Knoblauch")
    expect(first.locator(".ia")).to_have_value("2")
    expect(first.locator(".ip")).to_have_value("gehackt")
    expect(pg.locator("#ei .row.ingredient")).to_have_count(2)
    assert client.get(f"/api/recipes/{rid}").json()["ingredients"][0]["name"] == "Knoblauchzehen"  # not saved yet
    pg.click("#dlg .actions >> text=Speichern")  # the hint above says "speichern" too
    expect(pg.locator("#dlg .ingredients")).to_contain_text("Knoblauch")
    assert [i["name"] for i in client.get(f"/api/recipes/{rid}").json()["ingredients"]] == ["Knoblauch", "Basilikum"]
    assert db.q("SELECT tidied FROM recipes") == [{"tidied": 1}]
    assert client.get("/api/pantry").json() == ["Knoblauch", "Knoblauchzehen"]


def test_older_recipes_are_tidied_from_the_ingredients_page(open_page, client, monkeypatch, claude_key):
    from app import importer
    monkeypatch.setattr(importer, "tidy_ingredients", lambda ings, known=(): [TIDY_ANSWER.get(i["name"]) for i in ings])
    for title in ("Pesto", "Aioli"):
        seed_recipe(client, title, ingredients=[{"name": "Knoblauchzehen", "amount": 2, "unit": "Stk."}])
    db.q("UPDATE recipes SET tidied=0")
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    more(pg, "Zutaten und Vorrat")
    expect(pg.locator("#tidy")).to_contain_text("2 Rezepte stammen von früher.")
    pg.click("#tidy button")
    expect(pg.locator("#dlg")).to_contain_text("Die Zutaten von 2 Rezepten aufräumen? Das sind 2 Anfragen")  # dative after "von"
    pg.click("#dlg .actions >> text=Jetzt")
    expect(pg.locator("#toast")).to_contain_text("2 Rezepte aufgeräumt, 2 Zutaten geändert.", timeout=10000)
    expect(pg.locator("#tidy")).to_be_empty()
    expect(pg.locator("#il")).to_contain_text("Knoblauch")
    expect(pg.locator("#il")).not_to_contain_text("Knoblauchzehen")


def test_a_tidy_run_that_ends_before_its_start_is_answered_still_shows_the_result(open_page, client, monkeypatch, claude_key):
    # BUG-052: a quick run (here: forced) is over when POST api/tidy answers; the result toast still shows
    from app import importer, tidy
    monkeypatch.setattr(importer, "tidy_ingredients", lambda ings, known=(): [TIDY_ANSWER.get(i["name"]) for i in ings])
    start = tidy.Tidier.start

    def start_and_finish(self, batch=False):
        start(self, batch)
        self.join()
    monkeypatch.setattr(tidy.Tidier, "start", start_and_finish)
    for title in ("Pesto", "Aioli"):
        seed_recipe(client, title, ingredients=[{"name": "Knoblauchzehen", "amount": 2, "unit": "Stk."}])
    db.q("UPDATE recipes SET tidied=0")
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    more(pg, "Zutaten und Vorrat")
    pg.click("#tidy button")
    pg.click("#dlg .actions >> text=Jetzt")
    expect(pg.locator("#toast")).to_contain_text("2 Rezepte aufgeräumt, 2 Zutaten geändert.")
    expect(pg.locator("#tidy")).to_be_empty()
    expect(pg.locator("#il")).not_to_contain_text("Knoblauchzehen")


def test_a_refused_tidy_start_shows_the_reason(open_page, client, monkeypatch, claude_key):
    from app import claude
    seed_recipe(client, "Pesto", ingredients=[{"name": "Knoblauchzehen", "amount": 2, "unit": "Stk."}])
    db.q("UPDATE recipes SET tidied=0")
    monkeypatch.setattr(claude, "DAILY_LIMIT", 1)
    claude.spend("local")  # the one action of the day is used
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    more(pg, "Zutaten und Vorrat")
    pg.click("#tidy button")
    expect(pg.locator("#dlg")).to_contain_text("Die Zutaten von 1 Rezept aufräumen? Das ist eine Anfrage")
    pg.click("#dlg .actions >> text=Jetzt")
    expect(pg.locator("#toast")).to_contain_text("Für heute sind die 1 Anfragen an Claude aufgebraucht")
    expect(pg.locator("#tidy")).to_contain_text("1 Rezept stammt von früher.")


def test_possible_duplicates_are_shown_and_can_be_kept(open_page, client):
    seed_recipe(client, "Linsensuppe")
    seed_recipe(client, "Linsensuppe!", ingredients=[{"name": "Linsen", "amount": 200, "unit": "g"}])
    seed_recipe(client, "Salat")
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    expect(pg.locator("#more-dot")).to_be_visible()
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ansehen")
    pair = pg.locator("dialog .dupe-pair")
    expect(pair).to_have_count(1)
    expect(pair).to_contain_text("gleicher Titel")
    expect(pair.locator(".dupe span")).to_have_text(["Linsensuppe", "Linsensuppe!"])
    pg.click("dialog >> text=Kein Duplikat")
    expect(pg.locator("#dlg")).to_be_hidden()
    pg.click("[aria-label=Mehr]")
    expect(pg.locator("#dlg .hint", has_text="doppelt")).to_have_count(0)
    assert client.get("/api/recipes/duplicates").json() == []


def test_times_and_nutrition_through_the_batch_api(open_page, client, monkeypatch):
    from app import claude
    rid = seed_recipe(client, "Suppe")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(claude, "submit_batch", lambda requests: "msgbatch_1")
    ended = []  # the add-on's own minute check may run any time: the batch ends only when the test says so
    monkeypatch.setattr(claude, "batch_status", lambda bid: "ended" if ended else "in_progress")
    monkeypatch.setattr(claude, "batch_results", lambda bid, missing: {
        f"save_facts-{rid}": {"prep_minutes": 10, "cook_minutes": 5, "seasons": []},
        "save_values-0": {"ingredients": [{"name": n, "kcal": 80, "grams_per_unit": []} for n in ("Kartoffeln", "Sahne")]}})
    pg = open_page()
    expect(pg.locator("#more-dot")).to_be_visible()  # the hint has arrived
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ermitteln")
    expect(pg.locator("#dlg")).to_contain_text("Für 1 Rezept Zeiten, Nährwerte und Saison ermitteln? Das ist höchstens eine Anfrage an Claude")
    expect(pg.locator("#dlg")).to_contain_text("Im Batch kostet es die Hälfte.")
    pg.click("#dlg .actions >> text=Im Batch")
    expect(pg.locator("#factsfill")).to_contain_text("Zeiten, Nährwerte und Saison für 1 Rezept im Batch angefragt")
    ended.append(True)
    state.batches.check()  # the add-on looks every minute
    pg.reload()  # a page that didn't see it end still announces it, once (decision 0075)
    expect(pg.locator("#toast")).to_contain_text("Zeiten, Nährwerte und Saison für 1 Rezept ermittelt.")
    expect(pg.locator("#factsfill")).to_be_empty()
    assert client.get(f"/api/recipes/{rid}").json()["facts"]["prep_minutes"] == 10
    pg.reload()
    pg.wait_for_timeout(2500)
    expect(pg.locator("#toast")).not_to_contain_text("ermittelt")


def batch_fails_at_once(monkeypatch, runs):
    """Sending a batch fails, and (forced) before the start of the run is answered."""
    from app import claude

    def fail(requests):
        raise RuntimeError("Kaputt")
    monkeypatch.setattr(claude, "submit_batch", fail)
    start = runs.start

    def start_and_finish(self, batch=False):
        start(self, batch)
        state.batches.join()
    monkeypatch.setattr(runs, "start", start_and_finish)


def open_after_the_announcement(open_page):
    """The page, once it has asked for batch results by itself (1.5 s after loading): from then on only the
    start's answer can announce one."""
    pg = open_page()
    with pg.expect_response("**/api/batches"):
        pg.reload()
    return pg


def test_a_times_batch_that_fails_at_once_says_so(open_page, client, monkeypatch, claude_key):
    """BUG-119: the dialog closed and nothing else happened until the app was loaded again."""
    from app import jobs
    batch_fails_at_once(monkeypatch, jobs.FactsFiller)
    seed_recipe(client, "Suppe")
    pg = open_after_the_announcement(open_page)
    pg.click("[aria-label=Mehr]")
    pg.click("#dlg .hint >> text=Ermitteln")
    pg.click("#dlg .actions >> text=Im Batch")
    expect(pg.locator("#toast")).to_contain_text("1 nicht möglich: Kaputt")
    with pg.expect_response("**/api/batches"):
        pg.reload()
    pg.wait_for_timeout(500)
    expect(pg.locator("#toast")).not_to_contain_text("Kaputt")  # said once


def test_a_tidy_batch_that_fails_at_once_says_so(open_page, client, monkeypatch, claude_key):
    """BUG-119: the same on the page of the ingredients."""
    from app import tidy
    batch_fails_at_once(monkeypatch, tidy.Tidier)
    seed_recipe(client, "Pesto")
    db.q("UPDATE recipes SET tidied=0")
    pg = open_after_the_announcement(open_page)
    more(pg, "Zutaten und Vorrat")
    pg.click("#tidy button")
    pg.click("#dlg .actions >> text=Im Batch")
    expect(pg.locator("#toast")).to_contain_text("1 nicht möglich: Kaputt")
    expect(pg.locator("#tidy")).to_contain_text("1 Rezept stammt von früher.")  # can be tried again


def test_a_recipe_in_several_collections(open_page, client):
    seed_recipe(client, "Salat", collection="Schnell")
    rid = seed_recipe(client, "Linsensuppe", collection="Abends")
    pg = open_page()
    pg.locator(".tile", has_text="Abends").click()
    pg.locator(".card", has_text="Linsensuppe").click()
    pg.click("#dlg [aria-label=Bearbeiten]")
    pg.locator("#ecs label", has_text="Schnell").click()
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#dlg .chip", has_text="Schnell")).to_be_visible()
    expect(pg.locator("#dlg .chip", has_text="Abends")).to_be_visible()
    assert client.get(f"/api/recipes/{rid}").json()["also_in"] == ["Schnell"]
    pg.click("#dlg [aria-label=Schließen]")
    pg.click("[aria-label=Zurück]")
    expect(pg.locator(".tile", has_text="Schnell")).to_contain_text("2")
    pg.locator(".tile", has_text="Schnell").click()
    expect(pg.locator(".card")).to_have_count(2)


def test_sticky_actions_flush_with_the_bottom(open_page, client):
    """Phones with a system bar below the page (theme.js sets --safe-bottom from HA's insets): the buttons
    at the bottom of a sheet sit on its lower edge, with the inset below them inside their own bar, both in
    a long sheet that scrolls and in cooking mode."""
    seed_recipe(client, "Linsensuppe")
    pg = open_page()
    pg.evaluate("document.documentElement.style.setProperty('--safe-bottom', '34px')")
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    gap = """() => { const d = document.querySelector('#dlg').getBoundingClientRect();
        return Math.round(d.bottom - document.querySelector('#dlg .actions.sticky').getBoundingClientRect().bottom); }"""
    assert pg.evaluate(gap) == 0
    assert pg.evaluate("document.querySelector('#dlg').scrollHeight > document.querySelector('#dlg').clientHeight")  # it scrolls
    pg.evaluate("document.querySelector('#dlg').scrollTop = 200")
    assert pg.evaluate(gap) == 0
    pg.click("#dlg .actions >> text=Abbrechen")
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator("#dlg")).to_have_class("cooking")
    assert pg.evaluate(gap) == 0


def test_cooking_mode_keeps_the_screen_on_without_wake_lock(browser, base_url, client):  # noqa: F811
    """Over plain http the browser has no Wake Lock API: a muted video plays while cooking instead."""
    seed_recipe(client, "Linsensuppe")
    context = browser.new_context(viewport=PHONE)
    context.add_init_script("delete Navigator.prototype.wakeLock")
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base_url)
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator(".cook-awake")).to_be_visible()
    pg.wait_for_function("() => (v => v && !v.paused && v.currentTime > 0)(document.querySelector('video.awake'))")
    pg.click("dialog [aria-label='Kochmodus beenden']")
    pg.wait_for_function("() => document.querySelector('video.awake').paused")
    context.close()
    assert errors == []


def test_product_by_hand_with_portions(open_page, client):
    """The product form is the tracker's (decision 0076): "Von Hand" on the products page, portions; a new
    product then asks which ingredients it is for."""
    seed_recipe(client, "Brotzeit", ingredients=[{"name": "Brot", "amount": 2, "unit": "Stk."}])
    pg = open_page()
    more(pg, "Produkte und Nährwerte")
    pg.click("text=Von Hand")
    pg.fill("#pn", "Vollkornbrot")
    pg.fill("#pv-kcal", "220")
    pg.click("[data-act=addPortion]")
    pg.fill("#pon-0", "Scheibe")
    pg.fill("#pog-0", "45")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("dialog h3")).to_have_text("Für welche Zutaten?")
    pg.locator("#ll label", has_text="Brot").locator("input").check()
    pg.click("dialog >> text=Fertig")
    expect(pg.locator("#pl .row")).to_contain_text("Vollkornbrot")
    product = client.get("/api/products").json()[0]
    assert (product["kcal"], product["portions"], product["ingredients"]) == (220, [{"name": "Scheibe", "grams": 45}], ["Brot"])


def test_the_editor_finds_categories_and_adds_scanned_products(open_page, client, monkeypatch):
    """Decision 0076: no category to choose; a known name shows its category at once, a new one gets it
    on saving (one model call for all new names). "Scannen" adds a product as an ingredient, linked."""
    from app import categories
    seed_recipe(client, "Salat", ingredients=[{"name": "Zwiebel", "amount": 1, "unit": "Stk.", "category": "Obst & Gemüse"}])
    client.post("/api/products", json={"name": "Skyr", "brand": "Arla", "kcal": 63, "ean": "4001234567891"})
    asked = []
    monkeypatch.setattr(categories, "guess", lambda names, person: asked.append(list(names)) or {"mehl": "Konserven & Vorräte"})
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.click("dialog >> text=Manuell eingeben")
    pg.fill("#et", "Bowl")
    rows = pg.locator("#ei .row.ingredient")
    rows.nth(0).locator(".in").fill("zwiebel")
    expect(rows.nth(0).locator(".note")).to_have_text("Obst & Gemüse")
    pg.click("[data-act=addIngredient]")
    rows.nth(1).locator(".in").fill("Mehl")
    expect(rows.nth(1).locator(".note")).to_have_text("Kategorie beim Speichern")
    expect(pg.locator("#etags label", has_text="vegetarisch")).to_have_class(re.compile("suggested"))

    pg.click("dialog >> text=Scannen")
    expect(pg.locator("#dlg h3")).to_have_text("Zutat scannen")
    pg.fill("#se", "4001234567891")
    pg.locator("#dlg").get_by_role("button", name="Suchen").click()
    expect(pg.locator("#dlg h3")).to_have_text("Neues Rezept")
    expect(pg.locator("#et")).to_have_value("Bowl")  # the editor kept what was typed
    expect(rows).to_have_count(3)
    expect(rows.nth(2).locator(".in")).to_have_value("Skyr")
    expect(rows.nth(2).locator(".note")).to_contain_text("Arla Skyr")
    rows.nth(2).locator(".ia").fill("150")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("dialog h3")).to_have_text("Bowl")
    assert asked == [["Mehl", "Skyr"]]
    rid = next(r["id"] for r in client.get("/api/recipes").json() if r["title"] == "Bowl")
    saved = client.get(f"/api/recipes/{rid}").json()["ingredients"]
    assert [(i["name"], i["amount"], i["category"]) for i in saved] == [
        ("zwiebel", None, "Obst & Gemüse"), ("Mehl", None, "Konserven & Vorräte"), ("Skyr", 150, "Sonstiges")]
    assert next(p for p in client.get("/api/products").json() if p["name"] == "Skyr")["ingredients"] == ["Skyr"]


def test_js_suggested_tags(js):
    """Decision 0077: what the editor suggests from the ingredients, times, nutrition and steps."""
    def draft(*cats, steps="", kcal="", protein="", minutes="", names=None):
        names = names or [f"Zutat {n}" for n in range(len(cats))]
        return {"ingredients": [{"name": n, "category": c} for n, c in zip(names, cats, strict=True)], "steps": steps,
                "factsRaw": {"eft": minutes, "efc": "", "efk": kcal, "efp": protein}}
    veg, meat, dairy = "Obst & Gemüse", "Fleisch & Fisch", "Milch, Käse & Eier"
    check_table(js, "views/recipe-editor.js", "autoTags", [
        (draft(veg, "Sonstiges"), ["vegetarisch", "vegan"]),
        (draft(veg, dairy), ["vegetarisch"]),
        (draft(veg, "Sonstiges", names=["Apfel", "Honig"]), ["vegetarisch"]),
        (draft(meat, minutes="20", kcal="450", protein="35"), ["schnell", "eiweißreich", "leicht"]),
        (draft(meat, kcal="800", protein="52"), ["eiweißreich"]),  # a quarter of the kcal
        (draft(meat, kcal="800", protein="40"), ["eiweißreich"]),  # 30 g and a fifth
        (draft(meat, kcal="1200", protein="35"), []),
        (draft(meat, protein="40"), []),  # without kcal: unknown
        (draft(meat, steps="Im Backofen bei 200 °C backen."), ["ofen"]),
        (draft(meat, steps="Bei 180 °C 12 Minuten in den Airfryer."), ["airfryer"]),
        (draft(meat, steps="In der Heißluftfritteuse garen, dann im Ofen überbacken."), ["ofen", "airfryer"]),
        (draft(meat, steps="Offen köcheln lassen."), []),
        (draft(), []),
    ])


def test_js_portions_for_the_household(js):
    """Decision 0078: what the plan form says about the portions, and where the planner says some are missing."""
    check_table(js, "household.js", "shares", [(4, 2, 3, [3, 1]), (3, 2, 3, [3, 0]), (7, 3, None, [3, 2, 2])])
    check_table(js, "household.js", "portions", [(1, "1 Portion"), (2, "2 Portionen"), (0, "0 Portionen")])
    check_table(js, "plan-form.js", "planHintText", [
        (4, ["Mo"], False, 3, {"text": "3 essen mit · 1 Portion bleibt übrig"}),
        (3, ["Mo"], False, 3, {"text": "Reicht für 3."}),
        (2, ["Mo"], False, 3, {"text": "Reicht für 2 von 3.", "short": True}),
        (4, ["Mo"], False, None, {"text": ""}),
        (4, ["Mo", "Di"], True, 3, {"text": "Pro Tag: Mo 3 · Di 1 · es fehlen 2 Portionen", "enough": 6, "empty": None}),
        (8, ["Mo", "Di"], True, 3, {"text": "Pro Tag: Mo 3 · Di 3 · 2 Portionen bleiben übrig", "enough": None, "empty": None}),
        (3, ["Mo", "Di"], True, 3, {"text": "Pro Tag: Mo 3 · Di 0 · es fehlen 3 Portionen", "enough": 6, "empty": "Di"}),
        (6, ["Mo", "Di", "Mi"], True, None, {"text": "Aufgeteilt: Mo 2 · Di 2 · Mi 2", "empty": None}),
    ])
    day, later = "2030-01-07", "2030-01-08"
    meals = [{"id": 1, "day": day, "meal": "Abend", "recipe_id": 5, "servings": 4, "eats": 3},
             {"id": 2, "day": later, "meal": "Abend", "recipe_id": 5, "servings": 1, "eats": 1},
             {"id": 3, "day": later, "meal": "Mittag", "recipe_id": 6, "servings": 2, "eats": 2},
             {"id": 4, "day": later, "meal": "Mittag", "recipe_id": None, "servings": None},
             {"id": 5, "day": later, "meal": None, "recipe_id": 7, "servings": 1, "eats": 1},
             {"id": 6, "day": later, "meal": None, "recipe_id": 8, "servings": 2, "eats": 2},
             {"id": 7, "day": "2020-01-01", "meal": None, "recipe_id": 8, "servings": 1, "eats": 1}]
    check_table(js, "views/planner.js", "missingPortions", [
        (meals, 3, "2026-01-01", {"2": 2}),  # Mittag has a free entry; no slot: 1 + 2; the past doesn't count
        (meals, 4, "2026-01-01", {"1": 1, "2": 3, "6": 1}),
        (meals, None, "2026-01-01", {}),
    ])


def test_missing_portions_in_the_plan_form_and_the_planner(open_page, client):
    """Decision 0078: 4 portions of chili, 3 eat; meal prep over two days leaves 1 for the second, which the
    planner marks; "mehr kochen" cooks 2 more on the cook day, and the list goes with it."""
    seed_recipe(client, "Chili", servings=4)
    client.put("/api/household", json={"persons": 3})
    monday = date.today() - timedelta(days=date.today().weekday())
    days = [monday + timedelta(days=7 + d) for d in (0, 1)]
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    expect(pg.locator("#rs")).to_have_text("4 Portionen")
    pg.click("dialog >> text=Einplanen")
    expect(pg.locator("#ph")).to_have_text("3 essen mit · 1 Portion bleibt übrig")
    pg.locator("#pd input").first.uncheck()
    for d in days:
        pg.check(f"#pd input[value='{d.isoformat()}']")
    pg.check("#pm")
    expect(pg.locator("#ph")).to_contain_text("Pro Tag: Mo 3 · Di 1 · es fehlen 2 Portionen")
    pg.click("#ph >> text=Für alle Tage: 6 kochen")
    expect(pg.locator("#ps")).to_have_value("6")
    expect(pg.locator("#ph")).to_have_text("Pro Tag: Mo 3 · Di 3")
    pg.fill("#ps", "4")
    pg.locator("#ps").dispatch_event("input")
    pg.click("dialog button >> text=Einplanen")
    pg.click("dialog >> text=Zum Planer")

    cards = pg.locator(".card.meal")
    expect(cards).to_have_count(2)
    expect(cards.nth(0).locator(".chip.warn")).to_have_count(0)
    cards.nth(0).locator(".cart").click()
    pg.click("dialog button >> text=Auf die Liste")
    expect(cards.nth(0).locator(".cart.on")).to_have_count(1)  # the plan came back with the list
    expect(cards.nth(1).locator(".chip.warn")).to_have_text("2 Portionen fehlen")
    cards.nth(1).locator(".chip.warn").click()
    expect(pg.locator("#dlg h3")).to_have_text("2 Portionen fehlen")
    expect(pg.locator("#dlg")).to_contain_text("die Einkaufsliste geht mit")
    pg.click("#dlg >> text=2 mehr kochen am Mo")
    expect(pg.locator(".chip.warn")).to_have_count(0)
    expect(cards.nth(0)).to_contain_text("6 Portionen · Meal Prep")
    expect(cards.nth(1)).to_contain_text("3 Portionen")
    assert client.get("/api/shopping").json()["recipes"][0]["servings"] == 6


def test_the_season_in_the_editor_and_the_recipe(open_page, client):
    """Decision 0078: chips under the tags; the recipe shows its seasons unless it fits all year."""
    rid = seed_recipe(client, "Kürbissuppe")
    pg = open_page()
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("[aria-label=Bearbeiten]")
    expect(pg.locator("#dlg")).to_contain_text("Noch nicht ermittelt.")
    pg.click("#esea >> text=Herbst")
    pg.click("#esea >> text=Winter")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#dlg .chips").first).to_contain_text("Herbst, Winter")
    assert client.get(f"/api/recipes/{rid}").json()["seasons"] == ["Herbst", "Winter"]
    pg.click("[aria-label=Bearbeiten]")
    pg.click("#et")
    pg.fill("#et", "Kürbissuppe mit Ingwer")
    pg.click("#dlg .actions >> text=Speichern")
    expect(pg.locator("#dlg h3")).to_have_text("Kürbissuppe mit Ingwer")
    assert client.get(f"/api/recipes/{rid}").json()["seasons"] == ["Herbst", "Winter"]


def test_shopping_items_are_sorted_in_later_and_can_be_changed(open_page, client, monkeypatch):
    """Decision 0077: an item by hand waits under "Noch nicht einsortiert" until the list is written; the quantity
    opens a sheet for amount, unit and category, without ticking the item."""
    from datetime import UTC, datetime, timedelta

    from app import categories
    rid = seed_recipe(client, "Suppe")
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(categories, "guess", lambda names, person: {"klopapier": "Sonstiges"})
    pg = open_page()
    pg.click("nav >> text=Einkaufsliste")
    pg.fill("#n", "Klopapier")
    pg.press("#n", "Enter")
    waiting = pg.locator("h4", has_text="Noch nicht einsortiert")
    expect(waiting).to_be_visible()
    for _ in range(50):  # until the item reached the server
        if any(i["name"] == "Klopapier" for i in client.get("/api/shopping").json()["items"]):
            break
        pg.wait_for_timeout(100)
    assert categories.sort_in_list(datetime.now(UTC) + timedelta(minutes=3)) == 1
    expect(waiting).to_have_count(0, timeout=10000)  # the next poll shows it sorted in
    expect(pg.locator("h4", has_text="Sonstiges")).to_be_visible()

    potatoes = pg.locator("label.row", has_text="Kartoffeln")
    potatoes.locator("button.q").click()
    expect(pg.locator("dialog h3")).to_have_text("Kartoffeln")
    expect(pg.locator("#iq")).to_have_value("500")
    pg.fill("#iq", "1")
    pg.select_option("#iun", "kg")
    pg.select_option("#icat", "Konserven & Vorräte")
    pg.click("#dlg .actions >> text=Speichern")
    expect(potatoes.locator("button.q")).to_have_text("1 kg")
    expect(potatoes.locator("input")).not_to_be_checked()
    expect(pg.locator("h4", has_text="Konserven & Vorräte")).to_be_visible()
    assert client.get(f"/api/recipes/{rid}").json()["ingredients"][0]["category"] == "Konserven & Vorräte"


@pytest.mark.parametrize("width", [390, 320])
def test_the_amount_of_a_shopping_item_can_be_read(open_page, client, width):
    """BUG-165: the unit took the whole row, and the amount's field was 26 px wide, with nothing of it to see."""
    rid = seed_recipe(client, "Brot", ingredients=[{"name": "Mehl", "amount": 1250.5, "unit": "g"}])
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    pg = open_page()
    pg.set_viewport_size({"width": width, "height": 820})
    pg.click("nav >> text=Einkaufsliste")
    pg.locator("label.row", has_text="Mehl").locator("button.q").click()
    amount, unit = pg.locator("#iq"), pg.locator("#iun")
    expect(amount).to_have_value("1250,5")
    a, u = amount.bounding_box(), unit.bounding_box()
    assert abs(a["width"] - u["width"]) <= 1, (a, u)
    assert abs(a["y"] - u["y"]) <= 1  # one row
    assert amount.evaluate("el => el.clientWidth > 0 && el.scrollWidth <= el.clientWidth")  # all of the number is in view


def test_js_the_general_food_of_an_ingredient(js):
    """Decision 0079: the general food the link dialog offers for an ingredient name."""
    check_table(js, "views/products.js", "sameFood", [
        ("Lauch", "Lauch", True), ("Möhren", "Möhre", True), ("Paprika", "Paprika, rot", True), ("Zwiebeln", "Zwiebel", True),
        ("Ei", "Eisbergsalat", False), ("Lauch", "Knoblauch", False), ("Straße", "Strasse", True),
        ("Porree", "Lauch/Porree", True), ("Karotten", "Möhre/Karotte", True), ("Lauch", "Frühlingszwiebel/Lauchzwiebel", False),
        ("Tomaten", "Tomatenmark", False), ("Tomaten", "Tomaten (Dose)", True), ("Kartoffeln", "Kartoffeln, gekocht", True)])


def test_ingredients_without_product_on_the_products_page(open_page, client):
    """Decision 0079: the most used first; "Kein Produkt nötig" takes one off the list, and the recipe's sheet can undo it."""
    seed_recipe(client, "Lauchsuppe", ingredients=ings(("Lauch", 2, "Stk.", "Obst & Gemüse"), ("Salz", 1, "Prise", "Gewürze, Öle & Soßen")))
    seed_recipe(client, "Kartoffelsuppe", ingredients=ings(("Salz", 1, "Prise", "Gewürze, Öle & Soßen")))
    pg = open_page()
    more(pg, "Produkte und Nährwerte")
    rows = pg.locator("#ul .row.product")
    expect(rows).to_have_count(2)
    expect(rows.first).to_contain_text("Salzin 2 Rezepten · Gewürze, Öle & Soßen")
    rows.first.click()
    expect(pg.locator("#dlg h3")).to_have_text("Salz")
    pg.click("#dlg >> text=Kein Produkt nötig")
    expect(pg.locator("#toast")).to_contain_text("„Salz“ rechnet mit allgemeinen Werten.")
    expect(rows).to_have_count(1)
    expect(pg.locator("#ul")).to_contain_text("Kein Produkt nötig: Salz")

    pg.click("#app [aria-label=Zurück]")
    pg.click(".tile >> text=Alle Rezepte")
    pg.click(".card >> text=Lauchsuppe")
    pg.click("#ri li >> text=Salz")
    expect(pg.locator("#dlg")).to_contain_text("Kein Produkt nötig: die Rezepte rechnen mit allgemeinen Werten.")
    pg.click("#dlg >> text=Doch ein Produkt")
    expect(pg.locator("#dlg h3")).to_have_text("Lauchsuppe")
    assert [i["name"] for i in client.get("/api/ingredients/unlinked").json()["missing"]] == ["Salz", "Lauch"]


# --- Review 2026-12-22, frontend findings (decision 0086) -------------------------------------------

def test_cooking_mode_closed_while_the_screen_lock_is_asked_for_lets_it_go(browser, base_url, client):
    """FE-13: the close listener is there before the await, and a lock granted after the end is given back."""
    seed_recipe(client, "Linsensuppe")
    context = browser.new_context(viewport=PHONE)
    context.add_init_script("""Object.defineProperty(Navigator.prototype, 'wakeLock', { get: () => ({
      request: () => new Promise((r) => setTimeout(() => r({
        release() { window.lockReleased = true; return Promise.resolve(); }, addEventListener() {} }), 800)) }) })""")
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base_url)
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator("#dlg")).to_have_class("cooking")
    pg.keyboard.press("Escape")  # closed before the lock arrives
    expect(pg.locator("#dlg")).not_to_be_visible()
    pg.wait_for_function("() => window.lockReleased === true")
    context.close()
    assert errors == []


def test_the_cooking_mode_goes_on_after_a_failed_fertig(open_page, client):
    """BUG-115: offline, „Fertig“ left the cooking mode open without its state: „Zurück“ did nothing but show an
    English error, and the screen could go dark. Closed while the recipe loads, the lock is still given back."""
    client.post("/api/recipes", json={"title": "Pfannkuchen", "servings": 2, "steps": ["Teig rühren", "Backen"], "ingredients": []})
    context = open_page.new_context()
    context.add_init_script("""Object.defineProperty(Navigator.prototype, 'wakeLock', { get: () => ({
      request: async () => { window.awake = true;
        return { release: async () => { window.awake = false; }, addEventListener() {} }; } }) })""")
    pg = open_page(context)
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    pg.click("dialog >> text=Weiter")
    pg.wait_for_function("() => window.awake === true")
    held = hold(pg, "**/api/recipes/1", method="GET")
    done = pg.locator("#dlg button", has_text="Fertig")
    done.click()
    arrived(pg, held).abort()
    expect(pg.locator("#toast")).to_contain_text("Keine Verbindung zu Home Assistant")
    expect_idle(done)
    assert pg.evaluate("window.awake") is True
    pg.evaluate("document.querySelector('#toast').hidePopover()")  # it covers the buttons
    pg.click("dialog >> text=Zurück")
    expect(pg.locator(".cook-step")).to_have_text("Teig rühren")
    expect(pg.locator("#toast")).to_be_hidden()

    pg.click("dialog >> text=Weiter")
    done.click()
    request = arrived(pg, held)
    pg.click("dialog >> text=Zurück")  # a step while the recipe loads
    expect(pg.locator(".cook-step")).to_have_text("Teig rühren")
    pg.keyboard.press("Escape")
    expect(pg.locator("#dlg")).to_be_hidden()
    pg.wait_for_function("() => window.awake === false")
    request.abort()


# The screen lock as a flag: window.awake while the page holds it.
SCREEN_LOCK = """Object.defineProperty(Navigator.prototype, 'wakeLock', { get: () => ({
  request: async () => { window.awake = true;
    return { release: async () => { window.awake = false; }, addEventListener() {} }; } }) })"""


@pytest.mark.parametrize("then", ["closed", "another recipe"])
@pytest.mark.parametrize("path", ["recipes/1", "tracker"])
def test_the_cooking_mode_stays_away_when_the_recipe_was_closed(open_page, client, path, then):
    """BUG-172: it opened full screen when the answer came, and kept the screen on."""
    seed_recipe(client, "Suppe")
    seed_recipe(client, "Salat")
    context = open_page.new_context()
    context.add_init_script(SCREEN_LOCK)
    pg = open_page(context)
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card", has_text="Suppe").click()
    held = hold(pg, f"**/api/{path}", method="GET")
    pg.click("#dlg >> text=Kochmodus")
    request = arrived(pg, held)
    close_sheet(pg, "Escape")
    if then == "another recipe":
        pg.locator(".card", has_text="Salat").click()
        expect(pg.locator("#dlg h3")).to_have_text("Salat")
    answered(pg, request)
    expect(pg.locator("#dlg.cooking")).to_have_count(0)
    if then == "closed":
        expect(pg.locator("#dlg")).to_be_hidden()
    else:
        expect(pg.locator("#dlg h3")).to_have_text("Salat")
    assert pg.evaluate("window.awake") is None  # never asked for


def cook_with_a_timer(open_page, client):
    """A page in the cooking mode of „Reis“ (recipe 1), opened from „Alle Rezepte“, with a timer running."""
    client.post("/api/recipes", json={"title": "Reis", "servings": 2, "steps": ["Reis 20 Min. ziehen lassen"], "ingredients": []})
    seed_recipe(client, "Salat")
    context = open_page.new_context()
    context.add_init_script(SCREEN_LOCK)
    pg = open_page(context)
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card", has_text="Reis").click()
    pg.click("#dlg >> text=Kochmodus")
    pg.click("#dlg >> text=Timer 20 Min.")
    expect(pg.locator("#timerctl .timer-row")).to_have_count(1)
    pg.wait_for_function("() => window.awake === true")
    return pg


@pytest.mark.parametrize("why, message", [("offline", "Keine Verbindung zu Home Assistant"), ("deleted", "Rezept nicht gefunden")])
def test_the_cooking_mode_can_always_be_left(open_page, client, why, message):
    """BUG-173: ✕ only showed the message when the recipe couldn't be loaded."""
    pg = cook_with_a_timer(open_page, client)
    if why == "deleted":
        client.delete("/api/recipes/1")
    else:
        pg.route("**/api/recipes/1", lambda route: route.abort())
    pg.click("[aria-label='Kochmodus beenden']")
    expect(pg.locator("#dlg")).to_be_hidden()
    expect(pg.locator("#toast")).to_contain_text(message)  # why the recipe isn't shown
    expect(pg.locator("#toast")).to_be_visible()
    pg.wait_for_function("() => window.awake === false")
    expect(pg.locator("#timerbar .timer")).to_have_count(1)
    layers_open(pg, 1)  # the collection's: one back leaves it
    pg.go_back()
    expect(pg.locator(".tile", has_text="Alle Rezepte")).to_be_visible()


def test_leaving_the_cooking_mode_closes_no_other_sheet(open_page, client):
    """BUG-173: closed and another recipe opened while ✕ still waits: that one stays. With an answer ✕ leads
    back to the recipe."""
    pg = cook_with_a_timer(open_page, client)
    held = hold(pg, "**/api/recipes/1", method="GET")
    pg.click("[aria-label='Kochmodus beenden']")
    request = arrived(pg, held)
    close_sheet(pg, "Escape")
    pg.locator(".card", has_text="Salat").click()
    expect(pg.locator("#dlg h3")).to_have_text("Salat")
    request.abort()
    expect(pg.locator("#toast")).to_contain_text("Keine Verbindung zu Home Assistant")
    expect(pg.locator("#dlg h3")).to_have_text("Salat")
    close_sheet(pg, "Escape")

    pg.locator(".card", has_text="Reis").click()
    arrived(pg, held).continue_()
    pg.click("#dlg >> text=Kochmodus")
    arrived(pg, held).continue_()
    pg.click("[aria-label='Kochmodus beenden']")
    request = arrived(pg, held)
    answered(pg, request)
    expect(pg.locator("#dlg:not(.cooking) h3")).to_have_text("Reis")
    pg.wait_for_function("() => window.awake === false")


def test_a_tick_waiting_for_its_moment_survives_another_tick_being_sent(open_page, client):
    """FE-14: drawing the list again (the first tick goes out) keeps the second row ticked, without flicker."""
    client.post("/api/shopping", json={"name": "Brot"})
    client.post("/api/shopping", json={"name": "Milch"})
    context = open_page.new_context()
    context.clock.install()
    pg = open_page(context)
    pg.click("nav >> text=Einkaufsliste")
    expect(row(pg, "Milch")).to_be_visible()
    pg.clock.pause_at(datetime.now() + timedelta(seconds=10))  # from here on only run_for() moves it (BUG-161)
    row(pg, "Brot").locator("input").check()
    pg.clock.run_for(400)
    row(pg, "Milch").locator("input").check()
    pg.clock.run_for(300)  # Brot goes out and the list is drawn again
    expect(row(pg, "Brot")).to_have_class(re.compile(r"\bdone\b"))
    expect(row(pg, "Milch").locator("input")).to_be_checked()
    expect(row(pg, "Milch")).to_have_class(re.compile(r"\bchecking\b"))
    pg.clock.run_for(400)
    expect(row(pg, "Milch")).to_have_class(re.compile(r"\bdone\b"))
    for _ in range(50):
        if all(i["checked"] for i in client.get("/api/shopping").json()["items"]):
            break
        pg.wait_for_timeout(100)
    assert {i["name"]: i["checked"] for i in client.get("/api/shopping").json()["items"]} == {"Brot": 1, "Milch": 1}


def test_a_failed_tracker_check_is_asked_again(open_page, client, monkeypatch):
    """FE-10: one failed request doesn't hide "Gegessen" until the page is loaded again."""
    from test_tracker import FakeTracker
    monkeypatch.setattr(state, "tracker", FakeTracker())
    client.post("/api/recipes", json={"title": "Pfannkuchen", "servings": 2, "steps": ["Backen"], "ingredients": []})
    pg = open_page()
    failed = []
    pg.route("**/api/tracker", lambda route: failed.append(1) or route.fulfill(status=500, json={"detail": "Kaputt"}))
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Kochmodus")
    expect(pg.locator("#dlg")).to_have_class("cooking")
    expect(pg.locator("#dlg [data-act=cookEaten]")).to_have_count(0)
    assert failed
    pg.unroute("**/api/tracker")
    pg.click("dialog >> text=Fertig")
    # The button, which waits for the recipe: "text=Kochmodus" also finds "solange der Kochmodus offen ist" in the
    # cooking mode, still shown while the recipe loads (BUG-081).
    pg.click("#dlg [data-act=cook]")
    expect(pg.locator("#dlg [data-act=cookEaten]")).to_have_count(1)


# --- Busy state on slow actions (feature 0006) --------------------------------------------------------
# once() (ui.js, shared; its own tests are in the tracker's test_ui.py) shows a spinner and aria-busy after
# 300 ms; the slow places run through it. A request is held (not answered) until the test lets it go.

CLOCK = "M12,20A8,8 0 0,0 20,12"  # the start of icon('pending'), mdi-clock-outline


def hold(page, pattern, method="POST"):
    """Holds the requests to pattern with this method; the list fills when one arrives."""
    held = []
    page.route(pattern, lambda route: held.append(route) if route.request.method == method else route.fallback())
    return held


def arrived(page, held):
    for _ in range(100):  # route handlers run while Playwright waits
        if held:
            return held.pop(0)
        page.wait_for_timeout(50)
    raise AssertionError("the request never arrived")


def expect_busy(el):
    expect(el).to_have_attribute("aria-busy", "true")
    expect(el.locator(".spinner")).to_have_count(1)
    expect(el).to_be_disabled()


def expect_idle(el):
    expect(el).not_to_have_attribute("aria-busy", "true")
    expect(el.locator(".spinner")).to_have_count(0)
    expect(el).to_be_enabled()


WAITING = """([text, clock]) => {
  const el = [...document.querySelectorAll('body *')].filter((e) => e.textContent.includes(text)).pop();
  if (!el) return null;
  const box = el.closest('p, li, button, label, .chip, div');
  return { spinner: box.querySelectorAll('.spinner').length, clock: !!box.querySelector(`path[d^="${clock}"]`) };
}"""


def waiting_look(page, text):
    """The spinner and clock in the element that shows a waiting text (AC-9: the spinner in front of the text)."""
    expect(page.locator("body")).to_contain_text(text)
    return page.evaluate(WAITING, [text, CLOCK])


def test_saving_a_recipe_shows_that_it_works(open_page):
    """AC-5: "Speichern" in the recipe editor is disabled with the spinner and aria-busy while the save runs
    (Claude may sort new ingredients); after an error it is usable again with the message in #em; the next try
    opens the recipe."""
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.click("dialog >> text=Manuell eingeben")
    pg.fill("#et", "Testsuppe")
    held = hold(pg, "**/api/recipes")
    save = pg.locator("#dlg .actions.sticky button", has_text="Speichern")
    save.click()
    request = arrived(pg, held)
    expect_busy(save)
    request.fulfill(status=500, json={"detail": "Kaputt"})
    expect(pg.locator("#em")).to_have_text("Kaputt")
    expect_idle(save)
    save.click()
    request = arrived(pg, held)
    expect_busy(save)
    request.fallback()
    expect(pg.locator("dialog h3")).to_have_text("Testsuppe")


def test_the_text_of_a_menu_row_stays_in_place_while_it_is_busy(open_page, client):
    """BUG-142: the icon in front stays, the spinner comes at the end of the row."""
    client.put("/api/household", json={"persons": 4})
    client.post("/api/plan", json={"day": date.today().isoformat(), "recipe_id": seed_recipe(client, "Chili"), "servings": 2})
    pg = open_page()
    pg.click("nav >> text=Planer")
    pg.click(".chip.warn")
    held = hold(pg, "**/api/plan/*/more")
    cook = pg.locator("#dlg button", has_text="2 mehr kochen")
    text = cook.locator("span").first
    before = text.bounding_box()
    cook.click()
    request = arrived(pg, held)
    expect_busy(cook)
    assert text.bounding_box()["x"] == before["x"]
    expect(cook.locator("> .i").first).to_be_visible()
    assert cook.locator(".spinner").bounding_box()["x"] > text.bounding_box()["x"] + text.bounding_box()["width"]
    request.fallback()
    expect(pg.locator("#dlg")).to_be_hidden()


def test_saving_a_product_shows_that_it_works(open_page, client):
    """AC-6: "Speichern" in the shared product form, in the Essensplaner: busy while it runs; after an error
    usable again with the message in #pm; the next try saves."""
    seed_recipe(client, "Brotzeit", ingredients=[{"name": "Brot", "amount": 2, "unit": "Stk."}])
    pg = open_page()
    more(pg, "Produkte und Nährwerte")
    pg.click("text=Von Hand")
    pg.fill("#pn", "Vollkornbrot")
    pg.fill("#pv-kcal", "220")
    held = hold(pg, "**/api/products")
    save = pg.locator("#dlg .actions button", has_text="Speichern")
    save.click()
    request = arrived(pg, held)
    expect_busy(save)
    request.fulfill(status=500, json={"detail": "Kaputt"})
    expect(pg.locator("#pm")).to_have_text("Kaputt")
    expect_idle(save)
    save.click()
    request = arrived(pg, held)
    expect_busy(save)
    request.fallback()
    expect(pg.locator("dialog h3")).to_have_text("Für welche Zutaten?")


def test_importing_shows_that_it_works(open_page, monkeypatch, claude_key):
    """AC-7: „Importieren“ (#ib) shows the spinner while its request runs (the photo upload); after an error it
    is usable again with the message in #m; the next try starts the import."""
    from app import importer
    monkeypatch.setattr(importer, "import_one", lambda url, caption, cookies, cookie_note=None, known_names=(), images=(): {
        "recipe_found": True, "title": "Omas Kuchen", "servings": 8, "steps": ["Backen"], "thumbnail": None,
        "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "ABC"]})
    pg = open_page()
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.set_input_files("#ii", files=[{"name": "seite1.png", "mimeType": "image/png", "buffer": png()}])
    held = hold(pg, "**/api/imports")
    button = pg.locator("#ib")
    button.click()
    request = arrived(pg, held)
    expect_busy(button)
    request.fulfill(status=500, json={"detail": "Kaputt"})
    expect(pg.locator("#m")).to_have_text("Fehlgeschlagen: Kaputt")
    expect_idle(button)
    button.click()
    request = arrived(pg, held)
    expect_busy(button)
    request.fallback()
    expect(pg.locator("#toast")).to_contain_text("„Omas Kuchen“ importiert.", timeout=20000)


def test_a_restore_shows_that_it_works_and_cannot_start_twice(open_page, client, tmp_path):
    """AC-7: during the restore the „Aus Datei wiederherstellen“ button shows the spinner and #bf is disabled;
    after an error or the answer both are back to normal, the messages unchanged."""
    seed_recipe(client, "Linsensuppe")
    backup = client.get("/api/backup").json()
    backup["recipes"][0]["title"] = "Linsensuppe (alt)"
    path = tmp_path / "sicherung.json"
    path.write_text(__import__("json").dumps(backup), encoding="utf-8")
    pg = open_page()
    more(pg, "Sichern und wiederherstellen")
    button = pg.locator("dialog label.btn", has_text="Aus Datei wiederherstellen")
    held = hold(pg, "**/api/backup")
    pg.set_input_files("#bf", str(path))
    request = arrived(pg, held)
    expect(button).to_have_attribute("aria-busy", "true")
    expect(button.locator(".spinner")).to_have_count(1)
    expect(pg.locator("#bf")).to_be_disabled()
    request.fulfill(status=500, json={"detail": "Kaputt"})
    expect(pg.locator("#bm")).to_have_text("Kaputt")
    expect(button).not_to_have_attribute("aria-busy", "true")
    expect(button.locator(".spinner")).to_have_count(0)
    expect(pg.locator("#bf")).to_be_enabled()
    pg.set_input_files("#bf", str(path))
    request = arrived(pg, held)
    expect(button).to_have_attribute("aria-busy", "true")
    request.fallback()
    expect(pg.locator("#toast")).to_contain_text("1 Rezept hinzugefügt.")


def test_finding_times_and_nutrition_shows_the_spinner(open_page, client, claude_key):
    """AC-9: „Wird ermittelt …“ with the spinner instead of the clock."""
    seed_recipe(client, "Linsensuppe")
    pg = open_page()
    held = hold(pg, "**/api/recipes/*/facts")
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog >> text=Zeiten und Nährwerte ermitteln")
    request = arrived(pg, held)
    assert waiting_look(pg, "Wird ermittelt …") == {"spinner": 1, "clock": False}
    request.fulfill(status=500, json={"detail": "Kaputt"})
    # the recipe is drawn again, without the spinner
    expect(pg.locator("dialog").get_by_role("button", name="Zeiten und Nährwerte ermitteln")).to_be_visible()
    expect(pg.locator("dialog .spinner")).to_have_count(0)


def test_the_import_notice_shows_the_spinner(open_page, monkeypatch, claude_key):
    """AC-9: „Ein Rezept wird importiert …“ with the spinner instead of the clock."""
    from app import importer
    go = threading.Event()

    def waiting_import(url, caption, cookies, cookie_note=None, known_names=(), images=()):
        go.wait(20)
        return {"recipe_found": True, "title": "Langsame Suppe", "servings": 2, "steps": ["Kochen"], "thumbnail": None,
                "ingredients": [{"name": n, "amount": 1, "unit": "Stk.", "category": "Sonstiges"} for n in "ABC"]}
    monkeypatch.setattr(importer, "import_one", waiting_import)
    pg = open_page()
    pg.click("nav >> text=Sammlungen")
    pg.click("[aria-label='Rezept hinzufügen']")
    pg.fill("#u", "https://www.instagram.com/p/abc/")
    pg.click("#ib")
    try:
        assert waiting_look(pg, "Ein Rezept wird importiert …") == {"spinner": 1, "clock": False}
    finally:
        go.set()
    expect(pg.locator("#toast")).to_contain_text("„Langsame Suppe“ importiert.", timeout=20000)


BULK_STATES = {
    "running": ({"missing": 2, "running": True, "done": 1, "failed": 0, "changed": 0, "total": 3, "error": None, "batch": None,
                 "batch_result": None},
                "Zeiten, Nährwerte und Saison werden ermittelt … 1 von 3", "Zutaten werden aufgeräumt … 1 von 3"),
    "batch": ({"missing": 2, "running": False, "done": 0, "failed": 0, "changed": 0, "total": 0, "error": None,
               "batch": {"state": "preparing", "total": 2}, "batch_result": None},
              "Zeiten, Nährwerte und Saison: Anfragen werden vorbereitet …", "Aufräumen: Anfragen werden vorbereitet …"),
}


@pytest.mark.parametrize("kind", BULK_STATES)
def test_the_bulk_run_notices_show_the_spinner(open_page, kind):
    """AC-9: the notices of a run over many recipes, now or as a batch (facts on the start page, tidying on
    Zutaten und Vorrat), with the spinner instead of the clock."""
    status, facts_text, tidy_text = BULK_STATES[kind]
    pg = open_page()
    for path in ("**/api/facts", "**/api/tidy"):
        pg.route(path, lambda route: route.fulfill(json=status) if route.request.method == "GET" else route.fallback())
    pg.click("nav >> text=Sammlungen")
    assert waiting_look(pg, facts_text) == {"spinner": 1, "clock": False}
    more(pg, "Zutaten und Vorrat")
    assert waiting_look(pg, tidy_text) == {"spinner": 1, "clock": False}


def test_tidying_in_the_editor_shows_the_spinner(open_page, client, claude_key):
    """AC-9: „Claude räumt die Zutaten auf …“ with the spinner in front; the text stays."""
    seed_recipe(client, "Pesto", ingredients=[{"name": "Knoblauchzehen", "amount": 2, "unit": "Stk.", "category": "Sonstiges"}])
    pg = open_page()
    held = hold(pg, "**/api/recipes/tidy")
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.click("dialog >> text=Aufräumen")
    request = arrived(pg, held)
    assert waiting_look(pg, "Claude räumt die Zutaten auf …") == {"spinner": 1, "clock": False}
    request.fulfill(status=500, json={"detail": "Kaputt"})
    expect(pg.locator("#em")).to_have_text("Kaputt")


# --- Leftovers of a planned meal for another day (feature 0009) ----------------------------------------
# The browser's date is fixed, so week boundaries and weekday names are the same on any day the tests run;
# the server answers for the days it is asked about.

WEDNESDAY = date(2026, 12, 30)  # its week: Mon 28.12. to Sun 3.1.
LEFTOVERS_BUTTON = "#dlg button >> text=Reste einplanen"


def planner_on(open_page, today=WEDNESDAY, weeks=0):
    """The planner with the browser's date set to today; weeks: other weeks to go to (negative: back)."""
    context = open_page.new_context()
    context.clock.set_fixed_time(f"{today.isoformat()}T12:00:00")
    pg = open_page(context)
    pg.click("nav >> text=Planer")
    expect(pg.locator(".day.today")).to_have_count(1)
    for _ in range(abs(weeks)):
        before = pg.locator(".period-pick b").inner_text()
        pg.click("[aria-label='Nächste Woche']" if weeks > 0 else "[aria-label='Vorige Woche']")
        expect(pg.locator(".period-pick b")).not_to_have_text(before)
    return pg


def plan_meal(client, rid, day, servings=3, meal="Abend", leftover_of=None):
    r = client.post("/api/plan", json={"day": day.isoformat(), "recipe_id": rid, "servings": servings, "meal": meal,
                                       "leftover_of": leftover_of})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def planned(client):
    """Every entry around the turn of the year by id."""
    return {e["id"]: e for e in client.get("/api/plan?start=2026-12-07&days=62").json()}


def day_section(pg, day):
    """The section of a day in the week shown."""
    return pg.locator(".day").nth(day.weekday())


def open_leftovers(pg, day, title="Chili"):
    """⋮ of the meal on that day → „Reste einplanen“."""
    day_section(pg, day).locator(f"[aria-label='{title} ändern oder entfernen']").click()
    expect(pg.locator(LEFTOVERS_BUTTON)).to_be_visible()
    pg.click(LEFTOVERS_BUTTON)
    expect(pg.locator("#dlg h3")).to_have_text("Reste einplanen")


def save_leftovers(pg):
    pg.click("#dlg .actions >> text=Einplanen")
    expect(pg.locator("#dlg")).to_be_hidden()


def test_the_menu_of_a_recipe_and_of_leftovers_offers_leftovers(open_page, client):
    """Feature 0009, AC-1: not for an entry without recipe (there is nothing to portion or to buy)."""
    rid = seed_recipe(client, "Chili")
    cook = plan_meal(client, rid, WEDNESDAY)
    plan_meal(client, rid, WEDNESDAY + timedelta(days=1), leftover_of=cook)
    client.post("/api/plan", json={"day": (WEDNESDAY + timedelta(days=2)).isoformat(), "title": "Pizza bestellen"})
    pg = planner_on(open_page)
    for offset, title, buttons in ((0, "Chili", 1), (1, "Chili", 1), (2, "Pizza bestellen", 0)):
        day_section(pg, WEDNESDAY + timedelta(days=offset)).locator(f"[aria-label='{title} ändern oder entfernen']").click()
        expect(pg.locator("#dlg h3")).to_have_text(title)
        expect(pg.locator(LEFTOVERS_BUTTON)).to_have_count(buttons)
        pg.click("#dlg .actions >> text=Abbrechen")
        expect(pg.locator("#dlg")).to_be_hidden()


def test_the_leftovers_sheet_and_the_back_gesture(open_page, client):
    """Feature 0009, AC-2: the dish and its cook day, portions, slot and 14 days of which one is chosen; no recipe
    choice, no Meal Prep. One back closes it and leaves the planner."""
    plan_meal(client, seed_recipe(client, "Chili"), WEDNESDAY)
    seed_recipe(client, "Suppe")
    client.put("/api/household", json={"persons": 3})
    pg = planner_on(open_page)
    open_leftovers(pg, WEDNESDAY)
    sheet = pg.locator("#dlg")
    expect(sheet).to_contain_text("Chili")
    expect(sheet).to_contain_text("Kochtag Mi., 30.12.")
    expect(sheet).to_contain_text("Reste kommen nicht auf die Einkaufsliste.")
    expect(sheet.locator("label", has=pg.locator("#ps"))).to_contain_text("Portionen")
    expect(sheet.locator("label", has=pg.locator("#pml"))).to_contain_text("Mahlzeit")
    expect(sheet.locator("#ph")).to_have_text("Reicht für 3.")
    pg.fill("#ps", "2")
    expect(sheet.locator("#ph")).to_have_text("Reicht für 2 von 3.")

    expect(sheet.locator("#pd legend")).to_have_text("An welchem Tag?")
    days = sheet.locator("#pd input")
    expect(days).to_have_count(14)
    assert days.evaluate_all("els => els.map((el) => el.value)") == [
        (WEDNESDAY + timedelta(days=n)).isoformat() for n in range(14)]
    expect(sheet.locator("#pd label").first).to_contain_text("Heute")
    for n in (5, 0, 13):  # choosing one takes back the one before
        days.nth(n).check()
        assert days.evaluate_all("els => els.flatMap((el, i) => el.checked ? [i] : [])") == [n]
    for gone in ("Meal Prep", "Rezept", "Ohne Rezept", "Suppe"):
        expect(sheet.get_by_text(gone, exact=True).filter(visible=True)).to_have_count(0)

    pg.go_back()
    expect(sheet).to_be_hidden()
    expect(pg.locator("#app h2")).to_have_text("Planer")
    layers_open(pg, 0)
    open_leftovers(pg, WEDNESDAY)
    pg.click("#dlg .actions >> text=Abbrechen")
    expect(sheet).to_be_hidden()
    assert len(planned(client)) == 1  # nothing planned by looking


@pytest.mark.parametrize(("entry", "weeks", "chosen"), [
    (date(2026, 12, 30), 0, date(2026, 12, 31)),  # today's meal: tomorrow
    (date(2026, 12, 29), 0, date(2026, 12, 30)),  # yesterday's: today
    (date(2026, 12, 28), 0, date(2026, 12, 30)),  # Monday's: today, later than the day after
    (date(2027, 1, 2), 0, date(2027, 1, 3)),  # a later meal: the day after it, not today
    (date(2026, 12, 17), -2, date(2026, 12, 30)),  # 13 days ago: today is the last tile
    (date(2026, 12, 16), -2, date(2026, 12, 17)),  # 14 days ago: today isn't among the tiles
])
def test_the_day_chosen_first_for_leftovers(open_page, client, entry, weeks, chosen):
    """Feature 0009, AC-3: the day after the entry, or today if that is later and among the tiles."""
    plan_meal(client, seed_recipe(client, "Chili"), entry)
    pg = planner_on(open_page, weeks=weeks)
    open_leftovers(pg, entry)
    expect(pg.locator("#pd input").first).to_have_value(entry.isoformat())
    expect(pg.locator("#pd input:checked")).to_have_count(1)
    expect(pg.locator("#pd input:checked")).to_have_value(chosen.isoformat())


@pytest.mark.parametrize(("persons", "cooked", "left", "opened", "portions"), [
    (3, 6, None, "cook", "3"),  # the household size
    (3, 6, 1, "leftover", "3"),  # also from a leftover day
    (None, 4, None, "cook", "4"),  # none given: what is eaten on the entry's day
    (None, 4, 1, "cook", "3"),  # 4 cooked, 1 of them eaten on another day
    (None, 4, 1, "leftover", "1"),
    (None, 3, 3, "cook", "1"),  # nothing left for the cook day itself: at least 1
])
def test_the_portions_and_slot_given_first_for_leftovers(open_page, client, persons, cooked, left, opened, portions):
    """Feature 0009, AC-3: the household size, else the portions eaten on the entry's day; the entry's own slot."""
    rid = seed_recipe(client, "Chili")
    cook = plan_meal(client, rid, WEDNESDAY, servings=cooked, meal=None)
    if left:
        plan_meal(client, rid, WEDNESDAY + timedelta(days=1), servings=left, meal="Mittag", leftover_of=cook)
    client.put("/api/household", json={"persons": persons})
    pg = planner_on(open_page)
    open_leftovers(pg, WEDNESDAY + timedelta(days=1 if opened == "leftover" else 0))
    expect(pg.locator("#ps")).to_have_value(portions)
    expect(pg.locator("#pml")).to_have_value("Mittag" if opened == "leftover" else "")


def test_leftovers_are_planned_for_the_chosen_day(open_page, client):
    """Feature 0009, AC-4: one linked entry with the chosen day, portions and slot; the cook day keeps its servings.
    A second tap doesn't plan it twice, and „+“ plans an ordinary meal afterwards as before (decision 2)."""
    rid = seed_recipe(client, "Chili")
    cook = plan_meal(client, rid, WEDNESDAY, servings=4)
    friday = WEDNESDAY + timedelta(days=2)
    pg = planner_on(open_page)
    open_leftovers(pg, WEDNESDAY)
    pg.check(f"#pd input[value='{friday.isoformat()}']")
    pg.fill("#ps", "2")
    pg.select_option("#pml", "Mittag")
    pg.locator("#dlg .actions button", has_text="Einplanen").evaluate("b => { b.click(); b.click(); }")
    expect(pg.locator("#dlg")).to_be_hidden()

    card = day_section(pg, friday).locator(".card.meal")
    expect(card).to_have_count(1)
    expect(card).to_contain_text("Mittag · 2 Portionen")
    expect(card.locator(".chip.leftover")).to_have_text("Reste vom Mi., 30.12.")
    expect(card.locator(".cart")).to_have_count(0)
    expect(day_section(pg, WEDNESDAY).locator(".card.meal")).to_contain_text("Abend · 4 Portionen · Meal Prep")
    entries = planned(client)
    assert entries.pop(cook)["servings"] == 4
    [new] = entries.values()
    assert (new["day"], new["recipe_id"], new["servings"], new["meal"], new["leftover_of"]) == (
        friday.isoformat(), rid, 2, "Mittag", cook)

    day_section(pg, WEDNESDAY + timedelta(days=1)).locator("[data-act=planDialog]").click()
    expect(pg.locator("#dlg h3")).to_have_text("Einplanen")
    expect(pg.locator("#pr")).to_be_visible()
    expect(pg.locator("#dlg")).not_to_contain_text("Reste einplanen")
    pg.click("#dlg .actions >> text=Einplanen")
    expect(pg.locator(".card.meal")).to_have_count(3)
    [ordinary] = [e for e in planned(client).values() if e["day"] == "2026-12-31"]
    assert ordinary["leftover_of"] is None


def test_lunch_is_eaten_again_in_the_evening(open_page, client):
    """Feature 0009, AC-2, AC-4: the entry's own day can be chosen."""
    cook = plan_meal(client, seed_recipe(client, "Chili"), WEDNESDAY, servings=6, meal="Mittag")
    pg = planner_on(open_page)
    open_leftovers(pg, WEDNESDAY)
    pg.check(f"#pd input[value='{WEDNESDAY.isoformat()}']")
    pg.select_option("#pml", "Abend")
    save_leftovers(pg)
    cards = day_section(pg, WEDNESDAY).locator(".card.meal")
    expect(cards).to_have_count(2)
    expect(cards.nth(1)).to_contain_text("Abend · ")
    expect(cards.nth(1).locator(".chip.leftover")).to_have_text("Reste vom Mi., 30.12.")
    [new] = [e for e in planned(client).values() if e["id"] != cook]
    assert (new["day"], new["leftover_of"]) == (WEDNESDAY.isoformat(), cook)


def test_more_leftovers_from_a_leftover_day_link_to_the_cook_day(open_page, client):
    """Feature 0009, AC-5: the cook day is Sunday, a week not shown; Monday's leftovers last until Wednesday."""
    rid = seed_recipe(client, "Chili")
    sunday, monday = date(2026, 12, 27), date(2026, 12, 28)
    cook = plan_meal(client, rid, sunday, servings=6)
    first = plan_meal(client, rid, monday, leftover_of=cook)
    pg = planner_on(open_page)
    open_leftovers(pg, monday)
    expect(pg.locator("#dlg")).to_contain_text("Kochtag So., 27.12.")
    save_leftovers(pg)
    expect(day_section(pg, WEDNESDAY).locator(".chip.leftover")).to_have_text("Reste vom So., 27.12.")
    [new] = [e for e in planned(client).values() if e["id"] not in (cook, first)]
    assert (new["day"], new["leftover_of"], new["leftover_day"]) == (WEDNESDAY.isoformat(), cook, sunday.isoformat())


@pytest.mark.parametrize("listed", [True, False], ids=["cook day on the list", "cook day not on the list"])
def test_leftovers_leave_the_shopping_list_alone_and_undo(open_page, client, listed):
    """Feature 0009, AC-6, AC-7: neither planning, „Woche auf die Einkaufsliste“ nor „Rückgängig“ buys anything more;
    the undo removes only the new entry."""
    rid = seed_recipe(client, "Chili")
    cook = plan_meal(client, rid, WEDNESDAY, servings=4)
    if listed:  # with servings of its own on the list (decision 0028)
        client.post("/api/shopping/recipes", json={"plan_id": cook})
        [entry] = client.get("/api/shopping").json()["recipes"]
        client.put(f"/api/shopping/recipes/{entry['id']}", json={"servings": 5})
    before, plan_before = client.get("/api/shopping").json(), planned(client)
    pg = planner_on(open_page)
    open_leftovers(pg, WEDNESDAY)
    save_leftovers(pg)
    expect(pg.locator("#toast")).to_contain_text("Reste von „Chili“ eingeplant für Donnerstag, 31. Dezember")
    assert len(planned(client)) == 2
    assert client.get("/api/shopping").json() == before
    pg.click("#toast >> text=Rückgängig")
    expect(pg.locator(".card.meal")).to_have_count(1)
    assert planned(client) == plan_before
    assert client.get("/api/shopping").json() == before

    open_leftovers(pg, WEDNESDAY)
    save_leftovers(pg)
    expect(pg.locator(".card.meal")).to_have_count(2)
    pg.click("text=Woche auf die Einkaufsliste")
    expect(pg.locator("#toast")).to_contain_text(
        "Alle Rezepte der Woche stehen schon auf der Liste." if listed else "1 Rezept auf die Liste")
    after = client.get("/api/shopping").json()
    assert [(r["plan_id"], r["servings"]) for r in after["recipes"]] == [(cook, 5 if listed else 4)]
    if listed:
        assert after == before


def test_sundays_leftovers_land_in_the_next_week(open_page, client):
    """Feature 0009, AC-4, AC-7: Monday isn't on screen; the toast says where the leftovers went, and undoes it."""
    sunday, monday = date(2027, 1, 3), date(2027, 1, 4)
    cook = plan_meal(client, seed_recipe(client, "Chili"), sunday)
    pg = planner_on(open_page, today=sunday)
    open_leftovers(pg, sunday)
    save_leftovers(pg)
    toast = pg.locator("#toast")
    expect(toast).to_contain_text("Reste von „Chili“ eingeplant für Montag, 4. Januar")
    [new] = [e for e in planned(client).values() if e["id"] != cook]
    assert (new["day"], new["leftover_of"]) == (monday.isoformat(), cook)
    pg.click("#toast >> text=Rückgängig")
    expect(toast).to_be_hidden()
    pg.click("[aria-label='Nächste Woche']")
    expect(pg.locator(".period-pick b")).to_have_text("Nächste Woche")
    expect(pg.locator(".card.meal")).to_have_count(0)
    assert list(planned(client)) == [cook]


def test_leftovers_of_a_cook_day_removed_meanwhile(open_page, client):
    """Feature 0009, AC-4 (error case): another phone removed the cook day; the message says so, nothing is planned."""
    cook = plan_meal(client, seed_recipe(client, "Chili"), WEDNESDAY)
    pg = planner_on(open_page)
    open_leftovers(pg, WEDNESDAY)
    client.delete(f"/api/plan/{cook}")
    pg.click("#dlg .actions >> text=Einplanen")
    expect(pg.get_by_text("Kochtag für die Reste nicht gefunden")).to_be_visible()
    assert planned(client) == {}


def test_a_dish_that_lasted_is_not_short_today(open_page, client):
    """Feature 0009, AC-8: 3 portions cooked today for 3 last for tomorrow too: neither day warns. A dish that is
    short by itself still does."""
    rid = seed_recipe(client, "Chili")
    plan_meal(client, rid, WEDNESDAY, servings=3)
    plan_meal(client, seed_recipe(client, "Suppe"), WEDNESDAY, servings=2, meal="Mittag")
    client.put("/api/household", json={"persons": 3})
    pg = planner_on(open_page)
    expect(pg.locator(".chip.warn")).to_have_text(["1 Portion fehlt"])
    open_leftovers(pg, WEDNESDAY)
    save_leftovers(pg)
    expect(day_section(pg, WEDNESDAY + timedelta(days=1)).locator(".card.meal")).to_contain_text("3 Portionen")
    chips = pg.locator(".chip.warn")
    expect(chips).to_have_text(["1 Portion fehlt"])
    expect(pg.locator(".card.meal", has=chips)).to_contain_text("Suppe")


def test_js_leftovers_beyond_the_surplus_warn_only_on_a_later_cook_day(js):
    """Feature 0009, AC-8, AC-9: a cook day that is today counts with its full servings, a later one with what its
    leftover days leave, a past one not at all."""
    yesterday, today, tomorrow = "2026-12-29", "2026-12-30", "2026-12-31"

    def entry(id, day, servings, eats, meal="Abend", leftover_of=None):
        return {"id": id, "day": day, "meal": meal, "recipe_id": 5, "servings": servings, "eats": eats, "leftover_of": leftover_of}
    rest = entry(2, "2027-01-01", 3, 3, leftover_of=1)
    check_table(js, "views/planner.js", "missingPortions", [
        ([entry(1, today, 3, 0), rest], 3, today, {}),
        ([entry(1, yesterday, 3, 0), rest], 3, today, {}),
        ([entry(1, tomorrow, 3, 0), rest], 3, today, {"1": 3}),
        ([entry(1, tomorrow, 4, 1), rest], 3, today, {"1": 2}),
        ([entry(1, today, 2, -1), rest], 3, today, {"1": 1}),  # short by itself: 2 for 3, whatever is left
        ([entry(1, today, 2, 2)], 3, today, {"1": 1}),
        ([entry(2, today, 2, 2, leftover_of=1)], 3, today, {"2": 1}),  # today's leftovers are too few
        ([entry(1, today, 2, 0), entry(3, today, 1, 1), rest], 3, today, {}),  # two dishes for one meal
        ([entry(1, today, 3, 0, meal="Mittag"), entry(2, today, 3, 3, leftover_of=1)], 3, today, {}),  # lunch, again in the evening
    ])


def test_leftovers_of_a_later_dish_ask_to_cook_more(open_page, client):
    """Feature 0009, AC-9: Friday's dish isn't cooked yet: 3 portions for Saturday are missing on Friday, and
    „3 mehr kochen“ cooks (and buys) 6."""
    friday = date(2027, 1, 1)
    cook = plan_meal(client, seed_recipe(client, "Chili"), friday, servings=3)
    client.post("/api/shopping/recipes", json={"plan_id": cook})
    client.put("/api/household", json={"persons": 3})
    pg = planner_on(open_page)
    expect(pg.locator(".chip.warn")).to_have_count(0)
    open_leftovers(pg, friday)
    save_leftovers(pg)
    expect(pg.locator(".chip.warn")).to_have_text(["3 Portionen fehlen"])
    day_section(pg, friday).locator(".chip.warn").click()
    pg.click("#dlg >> text=3 mehr kochen")
    expect(pg.locator(".chip.warn")).to_have_count(0)
    expect(day_section(pg, friday).locator(".card.meal")).to_contain_text("6 Portionen")
    entries = planned(client)
    assert (entries.pop(cook)["servings"], [e["servings"] for e in entries.values()]) == (6, [3])
    assert [r["servings"] for r in client.get("/api/shopping").json()["recipes"]] == [6]


def test_a_cook_day_says_meal_prep_when_its_leftovers_are_in_the_next_week(open_page, client):
    """BUG-086: Sunday's leftovers are on Monday, which isn't shown. A cook day without leftovers and the leftover
    day itself don't say it."""
    rid, sunday = seed_recipe(client, "Chili"), date(2027, 1, 3)
    cook = plan_meal(client, rid, sunday, servings=4)
    plan_meal(client, rid, sunday + timedelta(days=1), servings=2, leftover_of=cook)
    plan_meal(client, rid, WEDNESDAY, servings=4)
    pg = planner_on(open_page)
    portions = ".card.meal .body > small"
    expect(day_section(pg, sunday).locator(portions)).to_have_text("Abend · 4 Portionen · Meal Prep")
    expect(day_section(pg, WEDNESDAY).locator(portions)).to_have_text("Abend · 4 Portionen")
    pg.click("[aria-label='Nächste Woche']")
    expect(day_section(pg, sunday + timedelta(days=1)).locator(portions)).to_have_text("Abend · 2 Portionen")


@pytest.mark.parametrize("listed", [True, False], ids=["cook day on the list", "cook day not on the list"])
def test_missing_portions_say_the_list_follows_a_cook_day_in_the_week_before(open_page, client, listed):
    """BUG-087: cooked on Sunday, leftovers on Monday, whose week is shown: „2 mehr kochen“ raises the list too."""
    rid, sunday = seed_recipe(client, "Chili"), date(2027, 1, 3)
    cook = plan_meal(client, rid, sunday, servings=4)
    plan_meal(client, rid, sunday + timedelta(days=1), servings=1, leftover_of=cook)
    if listed:
        client.post("/api/shopping/recipes", json={"plan_id": cook})
    client.put("/api/household", json={"persons": 3})
    pg = planner_on(open_page, weeks=1)
    pg.locator(".chip.warn", has_text="2 Portionen fehlen").click()
    expect(pg.locator("[data-act=cookMore] small")).to_have_text(
        "Der Kochtag kocht mehr, dieser Tag bekommt es" + ("; die Einkaufsliste geht mit" if listed else ""))
    pg.click("[data-act=cookMore]")
    expect(pg.locator("#dlg")).to_be_hidden()
    assert [r["servings"] for r in client.get("/api/shopping").json()["recipes"]] == ([6] if listed else [])


def refuses_portions(pg, field, line, button):
    """Each invalid number: the message shows, the sheet stays open with what was typed, and nothing is sent."""
    sent = []
    pg.on("request", lambda r: sent.append(r.method) if r.method != "GET" else None)
    for value in ("2,5", "abc", "0", "-1", "101"):
        pg.evaluate("(s) => { const p = document.querySelector(s); if (p) p.textContent = ''; }", line)
        pg.fill(field, value)
        pg.click(button)
        expect(pg.locator("#dlg").get_by_text("Portionen: eine Zahl von 1 bis 100.")).to_be_visible()
        expect(pg.locator(line)).to_have_text("Portionen: eine Zahl von 1 bis 100.")
        expect(pg.locator(field)).to_have_value(value)
        expect_idle(pg.locator(button))
    assert sent == []


@pytest.mark.parametrize(("typed", "saved"), [("3", 3), ("", 5)], ids=["corrected", "left empty"])
def test_an_invalid_number_of_portions_is_refused_when_planning(open_page, client, typed, saved):
    """BUG-123: „Einplanen“ planned the recipe's servings instead. Empty still means those; an entry without
    recipe has no portions to refuse."""
    seed_recipe(client, "Chili", servings=5)
    pg = planner_on(open_page)
    day_section(pg, WEDNESDAY).locator("[data-act=planDialog]").click()
    refuses_portions(pg, "#ps", "#pe", "#dlg [data-act=savePlan]")
    assert planned(client) == {}
    pg.fill("#ps", typed)
    pg.click("#dlg [data-act=savePlan]")
    expect(pg.locator("#dlg")).to_be_hidden()
    assert [e["servings"] for e in planned(client).values()] == [saved]

    day_section(pg, WEDNESDAY).locator("[data-act=planDialog]").click()
    pg.fill("#ps", "abc")
    pg.click("#dlg >> text=Ohne Rezept")
    pg.fill("#pt", "Pizza")
    pg.click("#dlg [data-act=savePlan]")
    expect(pg.locator("#dlg")).to_be_hidden()
    assert [e["title"] for e in planned(client).values()] == ["Chili", "Pizza"]


@pytest.mark.parametrize(("typed", "saved"), [("3", 3), ("", 5)], ids=["corrected", "left empty"])
def test_an_invalid_number_of_portions_is_refused_for_leftovers(open_page, client, typed, saved):
    """BUG-123: „Reste einplanen“ planned the recipe's servings instead. Empty still means those."""
    cook = plan_meal(client, seed_recipe(client, "Chili", servings=5), WEDNESDAY, servings=4)
    pg = planner_on(open_page)
    open_leftovers(pg, WEDNESDAY)
    refuses_portions(pg, "#ps", "#pe", "#dlg [data-act=saveLeftovers]")
    assert list(planned(client)) == [cook]
    pg.fill("#ps", typed)
    save_leftovers(pg)
    assert [e["servings"] for e in planned(client).values() if e["leftover_of"] == cook] == [saved]


@pytest.mark.parametrize(("typed", "saved"), [("3", 3), ("", 4)], ids=["corrected", "left empty"])
def test_an_invalid_number_of_portions_is_refused_in_the_meal_menu(open_page, client, typed, saved):
    """BUG-123: „Speichern“ closed the dialog and kept the old number. Empty still changes nothing."""
    pid = plan_meal(client, seed_recipe(client, "Chili", servings=5), WEDNESDAY, servings=4)
    pg = planner_on(open_page)
    day_section(pg, WEDNESDAY).locator("[data-act=mealMenu]").click()
    refuses_portions(pg, "#mp", "#mme", "#dlg [data-act=saveMeal]")
    assert planned(client)[pid]["servings"] == 4
    pg.fill("#mp", typed)
    pg.click("#dlg [data-act=saveMeal]")
    expect(pg.locator("#dlg")).to_be_hidden()
    assert planned(client)[pid]["servings"] == saved


def shows_above_the_buttons(page, line, text):
    """The message is in view without scrolling, over the full width of the bar and above its buttons, and
    the empty line leaves no gap there (BUG-126)."""
    expect(page.locator(line)).to_have_text(text)
    expect(page.locator(line)).to_be_in_viewport(ratio=0.99)
    assert page.evaluate("document.querySelector('#dlg').scrollTop") == 0
    message, buttons = page.locator(line).bounding_box(), page.locator("#dlg .actions.sticky .btn").all()
    boxes = [b.bounding_box() for b in buttons]
    assert message["y"] + message["height"] <= min(b["y"] for b in boxes)
    assert message["width"] >= max(b["x"] + b["width"] for b in boxes) - min(b["x"] for b in boxes) - 1
    empty, without = page.evaluate("""(line) => {
        const p = document.querySelector(line), bar = p.closest('.actions.sticky'), height = () => bar.getBoundingClientRect().height;
        p.textContent = '';
        const empty = height();
        p.remove();
        return [empty, height()]; }""", line)
    assert empty == without


@pytest.mark.parametrize("width", [390, 320])
def test_a_refused_value_shows_above_the_buttons_of_a_long_sheet(open_page, client, width):
    """BUG-126: „Speichern“ at the top of the recipe editor or the product form seemed to do nothing: the message
    stood at the end of the sheet."""
    seed_recipe(client, "Linsensuppe")
    client.post("/api/products", json={"name": "Skyr"})
    pg = open_page()
    pg.set_viewport_size({"width": width, "height": 640})
    pg.locator(".tile", has_text="Alle Rezepte").click()
    pg.locator(".card").click()
    pg.click("dialog [aria-label=Bearbeiten]")
    pg.fill("#et", "")
    pg.click("#dlg .actions >> text=Speichern")
    shows_above_the_buttons(pg, "#em", "Bitte einen Titel eingeben.")
    pg.click("#dlg .actions >> text=Abbrechen")
    pg.click("#dlg [aria-label=Schließen]")
    pg.click("[aria-label=Zurück]")
    more(pg, "Produkte")
    pg.click(".row.product >> text=Skyr")
    pg.fill("#pn", "")
    pg.click("#dlg .actions >> text=Speichern")
    shows_above_the_buttons(pg, "#pm", "Bitte einen Namen angeben.")

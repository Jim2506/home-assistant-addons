"""Browser tests (opt-in: pytest -m ui).

Needs `pip install -r requirements-ui.txt` and a browser: by default the installed Microsoft Edge
(UI_BROWSER_CHANNEL=msedge); set UI_BROWSER_CHANNEL="" to use Playwright's Chromium
(`playwright install chromium`). The app runs in a background thread against the same
per-test temporary database as the API tests; every test fails on JavaScript errors.
Without ingress headers, the browser is the local person.
"""
import base64
import json
import os
import re
import socket
import threading
import time
import typing
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import db, main, models, products, profiles, sensor_feed, state
from open_food_facts import pictures_done

pytestmark = pytest.mark.ui
playwright_api = pytest.importorskip("playwright.sync_api")
expect = playwright_api.expect
PHONE = {"width": 390, "height": 820}
TODAY = date.today().isoformat()


@pytest.fixture(scope="session")
def base_url():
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
def page(browser, base_url):
    errors = []
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    pg = context.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: "Content Security Policy" in m.text and errors.append(m.text))  # decision 0082
    pg.goto(base_url)
    yield pg
    context.close()
    assert errors == [], f"JavaScript errors: {errors}"


@pytest.fixture
def local():
    """API client as the browser's person (no ingress headers)."""
    return TestClient(main.app)


def seed_product(local, name="Haferflocken", **values):
    body = {"name": name, "kcal": 370, "protein": 13.5, "carbs": 58.7, "fat": 7, **values}
    return local.post("/api/products", json=body).json()


def seed_entry(local, product_id, day=TODAY, time_="08:00", amount=50, **body):
    import uuid
    eid = str(uuid.uuid4())
    local.put(f"/api/entries/{eid}", json={"day": day, "time": time_, "product_id": product_id, "amount": amount, **body})
    return eid


def test_enter_a_product_from_the_search(page, local):
    seed_product(local)
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    expect(page.locator("#fv")).to_contain_text("222 kcal")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry")).to_contain_text("Haferflocken")
    expect(page.locator(".row.entry")).to_contain_text("60 g")
    expect(page.locator(".summary")).to_contain_text("222 kcal gegessen")
    # chosen from a search: shown under "Zuletzt gesucht", and under "Kürzlich eingetragen" with "+"
    page.get_by_role("button", name="Frühstück eintragen").click()
    expect(page.locator("#ar")).to_contain_text("Zuletzt gesucht")
    page.get_by_role("button", name="Noch einmal eintragen").click()
    expect(page.locator(".row.entry")).to_have_count(2)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.entry")).to_have_count(1)


def test_portions_in_the_amount_form(page, local):
    seed_product(local, "Brot", kcal=250, portions=[{"name": "Scheibe", "grams": 40}])
    page.reload()
    page.get_by_role("button", name="Mittag eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("brot")
    page.locator("#ar").get_by_role("button", name="Brot").first.click()
    expect(page.locator("#fu")).to_have_value("portion:Scheibe")
    page.locator("#fa").fill("2")
    expect(page.locator("#fv")).to_contain_text("200 kcal")
    page.locator("#fs").select_option("noon")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".slot", has_text="Mittag").locator(".row.entry")).to_contain_text("2 × Scheibe (80 g)")



@pytest.mark.parametrize("font", [None, 'Verdana, "DejaVu Sans"'], ids=["app-font", "wide-font"])
def test_a_long_word_in_a_sheets_title_stays_beside_the_button(page, local, font):
    """BUG-158: „Sonnenblumenkernen“ ran under the heart of the amount form."""
    seed_product(local, "Vollkornbrot mit Sonnenblumenkernen vom Bäcker")
    page.set_viewport_size({"width": 320, "height": 820})
    page.reload()
    if font:
        page.add_style_tag(content=f":root {{ --font: {font} !important; }}")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("vollkorn")
    page.locator("#ar").get_by_role("button", name="Vollkornbrot").first.click()
    expect(page.locator("#dlg .dlg-hd").get_by_role("button", name="Favorit")).to_be_visible()
    text, heart = page.evaluate("""() => { const range = document.createRange();
        range.selectNodeContents(document.querySelector('#dlg .dlg-hd h3'));
        return [range.getBoundingClientRect().right, document.querySelector('#dlg .dlg-hd .fav').getBoundingClientRect().left]; }""")
    assert text <= heart


HEADER = """() => {
    const h3 = document.querySelector('#dlg h3'), text = h3.firstChild, range = document.createRange(), broken = [];
    for (const word of text.data.matchAll(/\\S+/g)) {
      range.setStart(text, word.index);
      range.setEnd(text, word.index + word[0].length);
      if (new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size > 1) broken.push(word[0]);
    }
    range.selectNodeContents(h3);
    const t = range.getBoundingClientRect(), buttons = [...document.querySelectorAll('#dlg .dlg-hd .icon-btn')].map((b) => b.getBoundingClientRect());
    return { broken, covered: buttons.some((b) => b.left < t.right && b.right > t.left && b.top < t.bottom && b.bottom > t.top),
      small: buttons.some((b) => b.width < 44 || b.height < 44), buttons: buttons.length }; }"""


@pytest.mark.parametrize("width", [390, 360, 320])
def test_ordinary_words_in_a_recipes_title_stay_whole(page, local, width):
    """BUG-158: with the heart, the pencil and ✕ beside it, the title had 122 px at 390 px: „Gemüsesupp/e“, and at 320 px
    it ran under the buttons. Only a word longer than the sheet breaks."""
    long = "Donaudampfschifffahrtsgesellschaftskapitänskuchen"
    for name in ("Gemüsesuppe", "Frühstücksbrot mit Marmelade", "Milch mit Proteinpulver", "Hähnchengeschnetzeltes", long):
        local.post("/api/recipes", json={"name": name, "servings": 1, "items": [{"quick": {"name": "x", "kcal": 100}, "amount": 1}]})
    page.set_viewport_size({"width": width, "height": 820})
    page.get_by_role("button", name="Rezepte").click()
    found = {}
    for name in local.get("/api/recipes").json():
        page.locator("#rl .row", has_text=name["name"]).click()
        expect(page.locator("#dlg h3")).to_have_text(name["name"])
        found[name["name"]] = page.evaluate(HEADER)
        page.locator("#dlg .actions").get_by_role("button", name="Schließen").click()
        expect(page.locator("#dlg")).to_be_hidden()
    assert found == {name: {"broken": [long] if name == long else [], "covered": False, "small": False, "buttons": 3} for name in found}


def test_a_long_word_in_a_title_without_buttons_breaks(page, local):
    """BUG-196: it ran out of the sheet. An ordinary title that fits stays on one line."""
    for name in ("Donaudampfschifffahrtsgesellschaftskapitänskuchen", "Hähnchengeschnetzeltes"):
        local.post("/api/recipes", json={"name": name, "servings": 1, "items": [{"quick": {"name": "x", "kcal": 100}, "amount": 1}]})
    page.set_viewport_size({"width": 320, "height": 820})
    page.get_by_role("button", name="Rezepte").click()
    fits = """() => { const sheet = document.querySelector('#dlg'), h3 = sheet.querySelector('h3'), range = document.createRange();
        range.selectNodeContents(h3);
        return [range.getBoundingClientRect().right <= h3.getBoundingClientRect().right + 1, sheet.scrollWidth - sheet.clientWidth,
          new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size]; }"""
    for name, lines in (("Donaudampf", 2), ("Hähnchen", 1)):
        page.locator("#rl .row", has_text=name).click()
        page.get_by_role("button", name="Zutaten einzeln eintragen").click()
        expect(page.locator("#dlg > h3")).to_contain_text(name)
        assert page.evaluate(fits) == [True, 0, lines], name
        page.locator("#dlg .actions").get_by_role("button", name="Abbrechen").click()
        page.locator("#dlg .actions").get_by_role("button", name="Schließen").click()
        expect(page.locator("#dlg")).to_be_hidden()


def test_a_product_without_kcal_is_not_entered_until_completed(page, local):
    """BUG-020: the amount form says the kcal are missing and sends nothing; „Produkt bearbeiten“ completes it."""
    seed_product(local, "Brot", kcal=None, protein=None, carbs=None, fat=None)
    page.reload()
    sent = []
    page.on("request", lambda r: sent.append(r.method) if "/api/entries/" in r.url else None)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("brot")
    page.locator("#ar").get_by_role("button", name="Brot").first.click()
    page.locator("#fa").fill("50")
    expect(page.locator("#fm")).to_have_text("Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
    expect(page.get_by_role("button", name="Eintragen", exact=True)).to_be_disabled()
    page.locator("#fa").press("Enter")
    page.wait_for_timeout(300)
    assert sent == []
    page.locator("#fu").select_option("ml")
    page.locator("#ft").fill("09:15")
    page.locator("#fs").select_option("noon")
    page.get_by_role("button", name="Produkt bearbeiten").click()
    page.locator("#pv-kcal").fill("250")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    # What was typed is still there (BUG-047).
    expect(page.locator("#fa")).to_have_value("50")
    expect(page.locator("#fu")).to_have_value("ml")
    expect(page.locator("#ft")).to_have_value("09:15")
    expect(page.locator("#fs")).to_have_value("noon")
    expect(page.locator("#fv")).to_contain_text("125 kcal")
    expect(page.locator("#fm")).to_have_text("")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry")).to_contain_text("Brot")
    expect(page.locator(".summary")).to_contain_text("125 kcal gegessen")
    expect(page.locator(".slot", has_text="Mittag").locator(".row.entry")).to_contain_text("Brot")


def test_a_kept_portion_deleted_in_the_product_falls_back_to_the_default_amount(page, local):
    """BUG-058: „2 Scheiben“ became „2 g“ when the portion was deleted in „Produkt bearbeiten“."""
    seed_product(local, "Brot", kcal=None, protein=None, carbs=None, fat=None, portions=[{"name": "Scheibe", "grams": 40}])
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("brot")
    page.locator("#ar").get_by_role("button", name="Brot").first.click()
    page.locator("#fu").select_option("portion:Scheibe")
    page.locator("#fa").fill("2")
    page.locator("#ft").fill("09:15")
    page.locator("#fs").select_option("noon")
    page.get_by_role("button", name="Produkt bearbeiten").click()
    page.locator("#pv-kcal").fill("250")
    page.get_by_role("button", name="Portion entfernen").click()
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator("#fu")).to_have_value("g")
    expect(page.locator("#fa")).to_have_value("100")
    expect(page.locator("#fv")).to_contain_text("250 kcal")
    # Mahlzeit and Uhrzeit are still kept.
    expect(page.locator("#ft")).to_have_value("09:15")
    expect(page.locator("#fs")).to_have_value("noon")


def _brot_without_kcal(page, local):
    p = seed_product(local, "Brot", kcal=None, protein=None, carbs=None, fat=None)
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("brot")
    page.locator("#ar").get_by_role("button", name="Brot").first.click()
    expect(page.locator("#fm")).to_contain_text("keine kcal bekannt")
    return p


def test_produkt_bearbeiten_twice_loads_the_product_once(page, local):
    """BUG-047: a double tap on „Produkt bearbeiten“ loaded the product twice and drew the form twice."""
    p = _brot_without_kcal(page, local)
    loads = []
    page.on("request", lambda r: loads.append(r.url) if r.method == "GET" and r.url.endswith(f"/api/products/{p['id']}") else None)
    page.route(f"**/api/products/{p['id']}", lambda route: (time.sleep(0.3), route.continue_()))
    page.get_by_role("button", name="Produkt bearbeiten").dblclick()
    expect(page.locator("#pv-kcal")).to_be_visible()
    page.wait_for_timeout(500)
    assert len(loads) == 1


def test_produkt_bearbeiten_for_a_deleted_product_says_it_is_gone(page, local):
    """BUG-047: deleted on another device, the form kept asking to complete it and offering the button."""
    p = _brot_without_kcal(page, local)
    assert local.delete(f"/api/products/{p['id']}").status_code == 200
    page.get_by_role("button", name="Produkt bearbeiten").click()
    expect(page.locator("#fm")).to_have_text("„Brot“ gibt es nicht mehr. Bitte ein anderes Lebensmittel wählen.")
    expect(page.get_by_role("button", name="Produkt bearbeiten")).to_have_count(0)
    expect(page.get_by_role("button", name="Eintragen", exact=True)).to_be_disabled()


def test_the_add_button_stays_while_scrolling(page, local):
    """It stays in place in both directions (decision 0092); the page has room for it below the last row."""
    product = seed_product(local)
    for n in range(12):
        seed_entry(local, product["id"], time_=f"{7 + n:02d}:00")
    page.reload()
    expect(page.locator(".row.entry")).to_have_count(12)
    fab = page.get_by_role("button", name="Mahlzeit eintragen")
    expect(fab).to_be_visible()
    page.mouse.wheel(0, 600)
    page.wait_for_timeout(400)  # the old button left with a 0.2 s transition
    assert page.evaluate("scrollY") > 0
    expect(fab).not_to_have_class(re.compile(r"\baway\b"))
    expect(fab).to_be_in_viewport()
    page.mouse.wheel(0, -300)
    expect(fab).to_be_in_viewport()
    fab.click()
    expect(page.locator("#dlg[open] h3")).to_contain_text("eintragen")


def test_quick_entry_edit_and_delete_with_undo(page):
    page.get_by_role("button", name="Abend eintragen").click()
    page.get_by_role("button", name="Schnelleintrag (nur kcal)").click()
    page.locator("#qn").fill("Kuchen")
    page.locator("#qk").fill("420")
    page.locator("#fs").select_option("evening")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    entry = page.locator(".slot", has_text="Abend").locator(".row.entry")
    expect(entry).to_contain_text("420 kcal")
    entry.click()
    page.locator("#qk").fill("380")
    page.get_by_role("button", name="Speichern").click()
    expect(entry).to_contain_text("380 kcal")
    entry.click()
    page.get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.entry")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.entry")).to_have_count(1)


def test_changing_the_time_picks_the_slot(page, local):
    seed_product(local)
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#ft").fill("19:30")
    page.locator("#ft").dispatch_event("change")
    expect(page.locator("#fs")).to_have_value("evening")


def test_an_entry_for_yesterday_gets_a_time_inside_its_meal(page, local):
    """BUG-077: with „Mittag ab“ 13:00 the fixed 12:30 is Frühstück, so Mittag takes 13:30."""
    assert local.put("/api/profile", json={"noon_from": "13:00", "evening_from": "17:00"}).status_code == 200
    seed_product(local)
    page.reload()
    page.get_by_role("button", name="Tag davor").click()
    expect(page.locator(".period-pick")).to_contain_text("Gestern")
    page.get_by_role("button", name="Mittag eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    expect(page.locator("#ft")).to_have_value("13:30")
    page.locator("#ft").dispatch_event("change")
    expect(page.locator("#fs")).to_have_value("noon")


def test_edit_mode_moves_and_deletes_several(page, local):
    p = seed_product(local)
    seed_entry(local, p["id"], time_="08:00")
    seed_entry(local, p["id"], time_="12:00", amount=80)
    page.reload()
    page.get_by_role("button", name="Auswählen").click()
    page.get_by_role("checkbox", name="Frühstück auswählen").check()
    page.locator(".row.entry", has_text="80 g").locator("input").check()
    expect(page.locator(".select-bar span")).to_have_text("2 Einträge")
    page.locator(".select-bar").get_by_role("button", name="Verschieben").click()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    page.locator("#bd").fill(tomorrow)
    page.locator("#dlg").get_by_role("button", name="Verschieben").click()
    expect(page.locator(".row.entry")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.entry")).to_have_count(2)
    expect(page.locator(".slot", has_text="Mittag").locator(".row.entry")).to_have_count(1)  # back in its own slot
    page.get_by_role("button", name="Auswählen").click()
    page.locator(".row.entry", has_text="80 g").locator("input").check()
    page.get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.entry")).to_have_count(1)


@pytest.mark.parametrize("width", [390, 360])
@pytest.mark.parametrize("font", [None, 'Verdana, "DejaVu Sans"'], ids=["app-font", "wide-font"])
def test_select_bar_names_the_count_on_one_line(page, local, width, font):
    """BUG-065: the bar read „0 ausgewählt“ before anything was picked and wrapped it onto two lines.
    BUG-080: „Einträge antippen“ was cut off on narrow phones and with wide system fonts."""
    p = seed_product(local)
    for i in range(12):
        seed_entry(local, p["id"], time_=f"{8 + i:02}:00")
    page.set_viewport_size({"width": width, "height": 844})
    page.reload()
    if font:
        page.add_style_tag(content=f":root {{ --font: {font} !important; }}")
    page.get_by_role("button", name="Auswählen").click()
    label = page.locator(".select-bar span")
    expect(label).to_have_text("Antippen")
    # Waits for the state instead of measuring once: right after a redraw the bar may still be laying out (BUG-068).
    one_line = ("() => { const el = document.querySelector('.select-bar span');"
                " return el && el.scrollHeight <= parseFloat(getComputedStyle(el).lineHeight) * 1.5 && el.scrollWidth <= el.clientWidth; }")
    page.wait_for_function(one_line, timeout=2000)
    page.locator(".row.entry").first.locator("input").check()
    expect(label).to_have_text("1 Eintrag")
    page.wait_for_function(one_line, timeout=2000)
    for row in page.locator(".row.entry").all():
        row.locator("input").check()
    expect(label).to_have_text("12 Einträge")
    page.wait_for_function(one_line, timeout=2000)


def test_copy_a_slot_from_yesterday(page, local):
    p = seed_product(local)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    seed_entry(local, p["id"], day=yesterday, time_="08:00")
    seed_entry(local, p["id"], day=yesterday, time_="19:00", amount=100)
    page.reload()
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    page.locator("label", has_text="Frühstück").locator("input").check()
    page.locator("#dlg").get_by_role("button", name="Kopieren").click()
    expect(page.locator(".row.entry")).to_have_count(1)
    expect(page.locator(".slot", has_text="Frühstück").locator(".row.entry")).to_contain_text("50 g")
    page.get_by_role("button", name="Tag davor").click()
    expect(page.locator(".period-pick")).to_contain_text("Gestern")
    expect(page.locator(".row.entry")).to_have_count(2)


def test_copy_from_a_day_with_one_entry_reads_1_eintrag(page, local):
    """BUG-040: „Ganzer Tag“ read „1 Einträge“ for a day with one entry."""
    p = seed_product(local)
    seed_entry(local, p["id"], day=(date.today() - timedelta(days=1)).isoformat(), time_="08:00")
    page.reload()
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    expect(page.locator("label", has_text="Ganzer Tag")).to_contain_text("1 Eintrag,")


def test_bulk_move_without_a_day_says_so(page, local):
    """BUG-023: a cleared „Tag“ showed nothing and sent nothing."""
    p = seed_product(local)
    seed_entry(local, p["id"], time_="08:00")
    page.reload()
    page.get_by_role("button", name="Auswählen").click()
    page.locator(".row.entry").locator("input").check()
    page.locator(".select-bar").get_by_role("button", name="Verschieben").click()
    page.locator("#bd").fill("")
    page.locator("#dlg").get_by_role("button", name="Verschieben").click()
    expect(page.locator("#bm")).to_have_text("Bitte einen Tag wählen.")
    expect(page.locator("#dlg")).to_be_visible()
    page.locator("#dlg").get_by_role("button", name="Abbrechen").click()
    expect(page.locator(".row.entry")).to_have_count(1)


def test_copy_from_a_cleared_day_disables_copying(page, local):
    """BUG-023: clearing „Von“ kept the day shown before and its enabled „Kopieren“."""
    p = seed_product(local)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    seed_entry(local, p["id"], day=yesterday, time_="08:00")
    page.reload()
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    expect(page.locator("#cs")).to_contain_text("Frühstück")
    page.locator("#cd").fill("")
    page.locator("#cd").dispatch_event("change")
    expect(page.locator("#cgo")).to_be_disabled()
    expect(page.locator("#cs")).not_to_contain_text("Frühstück")


def test_copy_from_the_shown_day_is_refused(page, local):
    """BUG-024: picking the shown day as „Von“ offered to copy the day into itself."""
    p = seed_product(local)
    seed_entry(local, p["id"], time_="08:00")
    page.reload()
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    page.locator("#cd").fill(date.today().isoformat())
    page.locator("#cd").dispatch_event("change")
    expect(page.locator("#cs")).to_have_text("Das ist der Tag, in den kopiert wird.")
    expect(page.locator("#cgo")).to_be_disabled()


def test_goals_in_the_profile_show_in_the_diary(page, local):
    p = seed_product(local)
    seed_entry(local, p["id"], amount=100)
    page.get_by_role("button", name="Profil").click()
    expect(page.locator(".notice")).to_contain_text("Kein Home-Assistant-Benutzer erkannt")
    page.locator("#g-kcal").fill("2000")
    page.locator("#g-protein").fill("120")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#week")).to_contain_text("14000 kcal")
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".summary")).to_contain_text("noch 1.630 kcal")
    expect(page.locator(".macros")).to_contain_text("/120")
    expect(page.locator(".macros")).to_contain_text("noch 106 g")  # 13.5 g Eiweiß, shown as 14/120 (BUG-127)


def test_a_kcal_goal_of_0_saves_as_no_goal(page):
    """BUG-022: 0 is "no goal" for kcal as for the macros, not a refused input."""
    page.get_by_role("button", name="Profil").click()
    page.locator("#g-kcal").fill("0")
    page.locator("#g-fat").fill("0")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast")).to_contain_text("Profil gespeichert")
    expect(page.locator("#pm")).to_have_text("")
    expect(page.locator("#week")).to_have_text("Das Wochenziel ist 7 × das Tagesziel.")
    assert db.q("SELECT kcal, fat FROM profiles") == [{"kcal": None, "fat": None}]


def test_backup_and_restore(page, local, tmp_path):
    """Decision 0065: the file is downloaded from the profile; a restore brings the entries back into the diary."""
    p = seed_product(local)
    seed_entry(local, p["id"], amount=100)
    path = tmp_path / "sicherung.json"
    path.write_text(json.dumps(local.get("/api/backup").json()), encoding="utf-8")
    bad = tmp_path / "kaputt.json"
    bad.write_text("kein json", encoding="utf-8")
    db.q("DELETE FROM entries")
    page.get_by_role("button", name="Profil").click()
    page.get_by_role("button", name="Sichern und wiederherstellen").click()
    expect(page.locator("dialog a.btn")).to_have_attribute("href", "api/backup")
    # BUG-041: another person's file adds no entries on the same installation; the dialog says so.
    expect(page.locator("#dlg")).to_contain_text("Einträge, die es hier schon gibt, auch bei einer anderen Person, kommen nicht noch einmal dazu.")
    upload = page.locator("dialog input[type=file]")
    upload.set_input_files(str(bad))
    expect(page.locator("#bm")).to_have_text("Die Datei ist keine Sicherung des Ernährungstagebuchs.")
    upload.set_input_files(str(path))
    expect(page.locator("#toast")).to_contain_text("Wiederhergestellt: 1 Eintrag, 0 Rezepte, 0 Produkte, 0 Messwerte.")
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".row.entry")).to_contain_text("Haferflocken")


def test_saving_the_profile_offline_says_it_needs_a_connection(page):
    """Goals are not queued like entries; offline the form says so and keeps the input (review UX-11)."""
    page.get_by_role("button", name="Profil").click()
    page.locator("#g-kcal").fill("1800")
    go_offline(page)
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#pm")).to_contain_text("Ohne Verbindung lässt sich das Profil nicht speichern")
    expect(page.locator("#g-kcal")).to_have_value("1800")
    page.context.set_offline(False)
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#week")).to_contain_text("12600 kcal")


# --- Changing the slot times moves the entries (feature 0005) ----------------------------------------

def seed_quick(local, name, time_, day=TODAY, **body):
    import uuid
    eid = str(uuid.uuid4())
    r = local.put(f"/api/entries/{eid}", json={"day": day, "time": time_, "name": name, "kcal": 420, **body})
    assert r.status_code == 200, r.text
    return eid


def slot_of(local, eid, day=TODAY):
    return next(e["slot"] for e in local.get(f"/api/entries?from={day}&to={day}").json() if e["id"] == eid)


def wait_for_slot(local, eid, slot, day=TODAY):
    """The undo is a queued change: the server has it a moment after the tap."""
    for _ in range(50):
        if slot_of(local, eid, day) == slot:
            return
        time.sleep(0.1)
    assert slot_of(local, eid, day) == slot


def set_slot_times(page, noon=None, evening=None):
    page.get_by_role("button", name="Profil").click()
    expect(page.locator("#evening")).to_be_visible()
    page.wait_for_load_state("networkidle")  # a fresh profile after the copy redraws the page: fill in after it
    page.wait_for_timeout(200)
    if noon:
        page.locator("#noon").fill(noon)
    if evening:
        page.locator("#evening").fill(evening)


def test_new_slot_times_move_the_entries_and_the_diary_shows_them_at_once(page, local):
    """AC-6: „Abend ab“ 17:00 moves the 15:00 entry into Mittag; the snackbar counts it, and the Tagebuch shows it
    under Mittag from the phone's copy (offline here, so it isn't the next fetch that shows it)."""
    eid = seed_quick(local, "Kuchen", "15:00")
    page.reload()
    expect(page.locator(".slot", has_text="Abend").locator(".row.entry")).to_contain_text("Kuchen")
    set_slot_times(page, evening="17:00")
    expect(page.locator(".small-print", has_text="wandern deine Einträge mit")).to_contain_text(
        "Änderst du die Zeiten, wandern deine Einträge mit, außer denen, die du selbst einer anderen Mahlzeit zugeordnet hast.")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast span")).to_have_text("Profil gespeichert · 1 Eintrag neu zugeordnet")
    expect(page.locator("#toast").get_by_role("button", name="Rückgängig")).to_be_visible()
    assert slot_of(local, eid) == "noon"
    go_offline(page)
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".slot", has_text="Mittag").locator(".row.entry")).to_contain_text("Kuchen")
    expect(page.locator(".slot", has_text="Abend").locator(".row.entry")).to_have_count(0)


def test_the_snackbar_counts_moved_entries_and_says_nothing_extra_when_none_moved(page, local):
    """AC-6: plural „N Einträge neu zugeordnet“; with nothing moved the snackbar is „Profil gespeichert“ as before,
    without „Rückgängig“. An entry put into a meal by hand (10:30 as Mittag) doesn't count."""
    seed_quick(local, "Kuchen", "15:00")
    seed_quick(local, "Tee", "16:30", day=(date.today() - timedelta(days=40)).isoformat())
    seed_quick(local, "Apfel", "10:30", slot="noon")
    page.reload()
    set_slot_times(page, evening="17:00")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast span")).to_have_text("Profil gespeichert · 2 Einträge neu zugeordnet")
    page.locator("#g-kcal").fill("1800")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#week")).to_contain_text("12600 kcal")
    expect(page.locator("#toast span")).to_have_text("Profil gespeichert")
    expect(page.locator("#toast button")).to_have_count(0)


def test_undo_puts_the_moved_entries_back_and_keeps_the_new_times(page, local):
    """AC-7: „Rückgängig“ moves the entries back into their old meal on the server and in the Tagebuch; the profile
    keeps 17:00, and saving the same times again moves nothing."""
    eid = seed_quick(local, "Kuchen", "15:00")
    page.reload()
    set_slot_times(page, evening="17:00")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast span")).to_have_text("Profil gespeichert · 1 Eintrag neu zugeordnet")
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_for_slot(local, eid, "evening")
    assert local.get("/api/profile").json()["evening_from"] == "17:00"
    expect(page.locator("#evening")).to_have_value("17:00")
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".slot", has_text="Abend").locator(".row.entry")).to_contain_text("Kuchen")
    set_slot_times(page)
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast span")).to_have_text("Profil gespeichert")
    assert slot_of(local, eid) == "evening"


def test_an_entry_waiting_on_this_phone_is_sent_before_the_slot_times_are_saved(page, local):
    """AC-8: an entry saved while Home Assistant was out of reach (queued) is sent before the profile when
    „Speichern“ is tapped, and so it is re-slotted with the others. No "online" event or 15 s tick sends it first:
    the requests fail until just before the tap."""
    seed_product(local)
    page.reload()
    page.wait_for_load_state("networkidle")
    entries = lambda url: "/api/entries/" in url  # noqa: E731  (the entry's PUT, not the day loads)
    page.route(entries, lambda route: route.abort())
    page.get_by_role("button", name="Abend eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#ft").fill("15:00")
    page.locator("#ft").dispatch_event("change")
    expect(page.locator("#fs")).to_have_value("evening")
    with page.expect_event("requestfailed", predicate=lambda r: r.method == "PUT"):
        page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    set_slot_times(page, evening="17:00")
    assert local.get(f"/api/diary?day={TODAY}").json()["entries"] == []
    order = []
    page.on("request", lambda r: r.method == "PUT" and order.append(r.url.split("/api/")[1].split("/")[0]))
    page.unroute(entries)
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast span")).to_have_text("Profil gespeichert · 1 Eintrag neu zugeordnet")
    assert order[:2] == ["entries", "profile"]
    assert [(e["time"], e["slot"]) for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == [("15:00", "noon")]


def test_favorites(page, local):
    seed_product(local)
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Favoriten").click()
    expect(page.locator("#ar")).to_contain_text("Noch keine Favoriten")
    page.get_by_role("button", name="Suche", exact=True).click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.get_by_role("button", name="Favorit", exact=True).click()
    expect(page.get_by_role("button", name="Favorit", exact=True)).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Abbrechen").click()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Favoriten").click()
    expect(page.locator("#ar")).to_contain_text("Haferflocken")


def test_open_food_facts_search_saves_the_picked_product(page, monkeypatch):
    draft = {"ean": "40084060", "name": "Vollmilch", "brand": "Weihenstephan", "quantity": "1 l", "package_grams": 1000,
             "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
             **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    asked = []
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: asked.append((text, auto)) or [draft])
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(draft))
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("weihenstephan")
    # Nothing of the own, nothing in the BLS (a brand): Open Food Facts is asked by itself after a pause (0079, 0080)
    page.locator("#off").get_by_role("button", name="Vollmilch").click()
    assert asked == [("weihenstephan", True)]
    page.locator("#fa").fill("200")
    expect(page.locator("#fv")).to_contain_text("128 kcal")
    page.locator("#fu").select_option("ml")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry")).to_contain_text("200 ml")
    open_products(page)
    expect(page.locator("#pl")).to_contain_text("Vollmilch")


def open_products(page):
    """Produkte is reached from Profil (decision 0040); the nav keeps Profil marked."""
    page.get_by_role("button", name="Profil").click()
    page.get_by_role("button", name="Produkte").click()
    expect(page.locator("nav .on")).to_have_text("Profil")


def test_product_by_hand_with_a_portion(page):
    open_products(page)
    page.get_by_role("button", name="Von Hand").click()
    page.locator("#pn").fill("Skyr")
    page.locator("#pv-kcal").fill("63")
    page.get_by_role("button", name="Portion").click()
    page.locator("#pon-0").fill("Becher")
    page.locator("#pog-0").fill("150")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#pl")).to_contain_text("63 kcal / 100 g")
    page.locator("#pl").get_by_role("button", name="Skyr").click()
    expect(page.locator("#pon-0")).to_have_value("Becher")


# --- Phase 2: week strip, Übersicht, own recipes (decision 0039) -----------------------------------

def test_week_strip_and_overview(page, local):
    p = seed_product(local)
    local.put("/api/profile", json={"goals": {"kcal": 500, "fat": 20, "carbs": 100, "protein": 50}})
    seed_entry(local, p["id"], amount=100)  # 370 kcal today
    monday = date.today() - timedelta(days=date.today().weekday())
    other = monday + timedelta(days=1 if date.today() == monday else 0)
    seed_entry(local, p["id"], day=other.isoformat(), amount=200)  # 740 kcal: over the goal
    page.get_by_role("button", name="Übersicht").click()
    expect(page.locator(".gauge-text")).to_contain_text("370")
    expect(page.locator(".gauge-left")).to_contain_text("noch 130 kcal")
    expect(page.locator(".wday")).to_have_count(7)
    expect(page.locator(".wday.on")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".wday .ring.over")).to_have_count(1)
    expect(page.locator("table.split")).to_contain_text("davon Zucker")
    expect(page.locator("table.days tr")).to_have_count(8)
    expect(page.locator(".week-sum")).to_contain_text("1.110 kcal")
    expect(page.locator(".week-sum")).to_contain_text("3.500 kcal")  # week goal 7 x 500
    page.locator(f'.wday[data-day="{other.isoformat()}"]').click()
    expect(page.locator(".gauge-left")).to_contain_text("240 kcal zu viel")
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".summary")).to_contain_text("240 kcal zu viel")  # the same day stays chosen


# --- Kept days (feature 0010): a past day from 80 % of the kcal goal up to the goal is green --------
# The browser's clock is set to a Wednesday, so the week always has past days, today and days to come.

WEDNESDAY = datetime(2026, 12, 23, 12, 0)
MON, TUE, WED, THU, FRI, SAT, SUN = (f"2026-12-{d}" for d in range(21, 28))
LAST_WEEK = [f"2026-12-{d}" for d in range(14, 21)]
SUCCESS, ERROR, PRIMARY = "var(--success-color)", "var(--error-color)", "var(--primary-color)"

STATES = """(sel) => [...document.querySelectorAll(sel)].map((el) =>
    ['kept', 'over', 'missing', 'nogoal'].filter((c) => el.classList.contains(c)).join(' '))"""


def open_tab(page, name):
    """Switches the tab and waits until it is drawn: both tabs have a week strip, so the strip alone doesn't tell."""
    page.get_by_role("button", name=name).click()
    expect(page.locator("#app h2")).to_have_text(name)


def open_week(page, local, kcal_by_day, goal=2000, now=WEDNESDAY, **goals):
    """The app opened at `now` (the browser's clock) with a quick entry per (day, kcal), on the Übersicht."""
    r = local.put("/api/profile", json={"goals": {"kcal": goal, **goals}})
    assert r.status_code == 200, r.text
    for day, kcal in kcal_by_day.items():
        seed_quick(local, "Tagesessen", "08:00", day=day, kcal=kcal)
    page.clock.install(time=now)
    page.reload()
    page.wait_for_load_state("networkidle")
    open_tab(page, "Übersicht")
    expect(page.locator(f'.wday.today[data-day="{now.date().isoformat()}"]')).to_have_count(1)


def choose_day(page, day):
    page.locator(f'.wday[data-day="{day}"]').click()
    expect(page.locator(f'.wday.on[data-day="{day}"]')).to_have_count(1)


def ring_states(page):
    return page.evaluate(STATES, ".wday .ring")


def bar_states(page):
    """The bars of „Deine Woche“; a day not on the phone has its mark on the column."""
    return page.evaluate(STATES, ".chart .bar")


def marks(page, day):
    """The state of all four marks for one day, chosen in the strip: ring, bar, gauge and the Tagebuch's bar."""
    open_tab(page, "Übersicht")
    choose_day(page, day)
    i = date.fromisoformat(day).weekday()
    expect(page.locator(".gauge .fill")).to_have_count(1)
    found = {"ring": ring_states(page)[i], "bar": bar_states(page)[i], "gauge": page.evaluate(STATES, ".gauge .fill")[0]}
    open_tab(page, "Tagebuch")
    expect(page.locator(".summary .bar-track span")).to_have_count(1)
    assert ring_states(page)[i] == found["ring"]  # the same strip in both tabs
    return {**found, "diary": page.evaluate(STATES, ".summary .bar-track span")[0]}


def all_marks(value):
    return dict.fromkeys(("ring", "bar", "gauge", "diary"), value)


def drawn(page, selector, prop, want):
    """Whether the element's computed color is the one `want` (a CSS color, may use theme variables) gives."""
    got, wanted = page.locator(selector).evaluate("""(el, [prop, want]) => {
        const probe = document.createElement('i');
        probe.style.color = want;
        document.body.append(probe);
        const colors = [getComputedStyle(el)[prop], getComputedStyle(probe).color];
        probe.remove();
        return colors;
    }""", [prop, want])
    assert got == wanted, f"{selector}: {prop} is {got}, not {wanted} ({want})"


def test_kept_days_are_green_in_the_strip_and_the_week_chart(page, local):
    """AC-1, AC-2, AC-4: exactly 80 % and exactly the goal are kept; today and days to come aren't."""
    open_week(page, local, {MON: 1600, TUE: 2000, WED: 1700, THU: 1700})
    want = ["kept", "kept", "", "", "", "", ""]
    assert ring_states(page) == want
    assert bar_states(page) == want
    fills = page.locator(".wday .ring .fill")
    expect(fills.nth(0)).to_have_attribute("stroke-dasharray", "80.0 100")  # the fill still shows the share
    expect(fills.nth(1)).to_have_attribute("stroke-dasharray", "100.0 100")
    open_tab(page, "Tagebuch")
    expect(page.locator(".summary")).to_be_visible()
    assert ring_states(page) == want


def test_kept_days_of_a_past_week_by_the_rounded_percentage(page, local):
    """AC-1, AC-2, AC-4: 79,6 % shows as 80 % and is kept, 79,4 % isn't; nor a day with 0 kcal or no entries."""
    kcal = dict(zip(LAST_WEEK, [1592, 1588, 0, 2400, 500, 1999.5], strict=False))  # nothing on Sunday
    open_week(page, local, kcal)
    pick_day(page, LAST_WEEK[0])
    want = ["kept", "", "", "over", "", "kept", ""]
    assert ring_states(page) == want
    assert bar_states(page) == want
    percent = page.locator("table.days tr td:last-child")
    expect(percent.nth(0)).to_have_text("80 %")
    expect(percent.nth(1)).to_have_text("79 %")


def test_kept_marks_are_drawn_in_the_themes_success_color(page, local):
    """AC-1, AC-4, AC-5: the color comes from --success-color, as Home Assistant's theme sets it; a bar of a day
    that isn't chosen is paler, like the primary one."""
    open_week(page, local, {MON: 1700, TUE: 1500, WED: 1700})
    page.evaluate("document.documentElement.style.setProperty('--success-color', 'rgb(1, 2, 3)')")
    drawn(page, f'.wday[data-day="{MON}"] .ring .fill', "stroke", SUCCESS)
    drawn(page, ".chart .col:nth-of-type(1) .bar", "backgroundColor", f"color-mix(in srgb, {SUCCESS} 55%, transparent)")
    drawn(page, f'.wday[data-day="{TUE}"] .ring .fill', "stroke", PRIMARY)
    drawn(page, f'.wday[data-day="{WED}"] .ring .fill', "stroke", PRIMARY)
    drawn(page, ".gauge .fill", "stroke", PRIMARY)  # today
    choose_day(page, MON)
    drawn(page, ".chart .col.on .bar", "backgroundColor", SUCCESS)
    drawn(page, ".gauge .fill", "stroke", SUCCESS)
    open_tab(page, "Tagebuch")
    drawn(page, ".summary .bar-track span", "backgroundColor", SUCCESS)


def test_only_the_marks_of_a_kept_day_change_their_color(page, local):
    """AC-5: with a kept day chosen, macro bars, texts, table and week sums look as before."""
    open_week(page, local, {}, fat=50, carbs=300, protein=100)
    seed_quick(local, "Pizza", "12:00", day=MON, kcal=1700, fat=60, carbs=200, protein=70)
    page.reload()
    page.wait_for_load_state("networkidle")
    open_tab(page, "Übersicht")
    choose_day(page, MON)
    expect(page.locator(".gauge .fill")).to_have_class(re.compile(r"\bkept\b"))
    expect(page.locator(".gauge-left")).to_have_text("noch 300 kcal")
    expect(page.locator("#app .kept")).to_have_count(3)  # ring, bar and gauge, nothing else
    drawn(page, ".gauge-left", "color", "var(--primary-text-color)")
    drawn(page, ".mbar .fat", "backgroundColor", ERROR)  # over its own goal
    drawn(page, ".mbar .carbs", "backgroundColor", SUCCESS)
    drawn(page, ".mbar .protein", "backgroundColor", "var(--info-color)")
    drawn(page, "table.days tr:nth-of-type(2) td:nth-of-type(3)", "color", "var(--primary-text-color)")
    drawn(page, ".week-sum span:nth-of-type(3) b", "color", "var(--primary-text-color)")
    open_tab(page, "Tagebuch")
    expect(page.locator(".summary .bar-track span")).to_have_class(re.compile(r"\bkept\b"))
    expect(page.locator("#app .kept")).to_have_count(2)  # ring and kcal bar
    expect(page.locator(".kcal-line")).to_contain_text("noch 300 kcal")
    expect(page.locator(".macros em.over")).to_have_text("10 g zu viel")


def test_the_gauge_and_the_diary_bar_are_green_only_for_a_kept_day(page, local):
    """AC-5: a kept past day is green in both; today and a day to come with the same kcal aren't."""
    open_week(page, local, {MON: 1700, WED: 1700, THU: 1700})
    assert marks(page, MON) == all_marks("kept")
    assert marks(page, WED) == all_marks("")
    assert marks(page, THU) == all_marks("")


def test_the_labels_of_the_week_strip_say_kept_and_over(page, local):
    """AC-6: aria-label and title; a past day below 80 %, today and days to come within the goal as before."""
    open_week(page, local, {MON: 1850, TUE: 2400, WED: 1223, THU: 1700, FRI: 2100})
    want = ["Montag, 21. Dezember: 1.850 kcal, Ziel eingehalten", "Dienstag, 22. Dezember: 2.400 kcal, über dem Ziel",
            "Mittwoch, 23. Dezember: 1.223 kcal", "Donnerstag, 24. Dezember: 1.700 kcal",
            "Freitag, 25. Dezember: 2.100 kcal, über dem Ziel", "Samstag, 26. Dezember: nichts eingetragen",
            "Sonntag, 27. Dezember: nichts eingetragen"]
    for tab in ("Übersicht", "Tagebuch"):
        open_tab(page, tab)
        for attr in ("aria-label", "title"):
            assert page.locator(".wday").evaluate_all("(els, a) => els.map((el) => el.getAttribute(a))", attr) == want
    pick_day(page, LAST_WEEK[0])
    expect(page.locator(".wday").first).to_have_attribute("aria-label", "Montag, 14. Dezember: nichts eingetragen")


def test_the_label_of_a_past_day_below_80_percent_is_unchanged(page, local):
    """AC-6 (guard): no „Ziel eingehalten“ for a day with only a breakfast."""
    open_week(page, local, {MON: 500})
    expect(page.locator(".wday").first).to_have_attribute("aria-label", "Montag, 21. Dezember: 500 kcal")
    expect(page.locator(".wday").first).to_have_attribute("title", "Montag, 21. Dezember: 500 kcal")


def test_a_day_over_the_goal_is_red_in_all_marks(page, local):
    """AC-3 (guard): past, today and to come."""
    open_week(page, local, {TUE: 2400, WED: 2400, THU: 2400})
    assert ring_states(page) == bar_states(page) == ["", "over", "over", "over", "", "", ""]
    for day in (TUE, WED, THU):
        assert marks(page, day) == all_marks("over"), day
        drawn(page, f'.wday[data-day="{day}"] .ring .fill', "stroke", ERROR)
        drawn(page, ".summary .bar-track span", "backgroundColor", ERROR)


def test_without_a_kcal_goal_no_day_is_marked_as_kept(page, local):
    """AC-2, AC-6 (guard): grey rings, plain bars and labels."""
    open_week(page, local, {MON: 1700, WED: 1700}, goal=None)
    assert ring_states(page) == ["nogoal"] * 7
    assert bar_states(page) == [""] * 7
    choose_day(page, MON)
    expect(page.locator(".gauge .fill")).to_have_count(0)
    expect(page.locator("#app .kept")).to_have_count(0)
    expect(page.locator(".wday").first).to_have_attribute("aria-label", "Montag, 21. Dezember: 1.700 kcal")


@pytest.mark.parametrize("goal, kcal, state", [
    (370, 370.3, "kept"),   # AC-7: "noch 0 kcal", so not over in any mark (BUG-093)
    (370, 370.7, "over"),   # rounds to 1 kcal too much
    (2000, 1600, "kept"),
    (2000, 1580, ""),       # 79 %
])
def test_all_marks_agree_on_a_past_day(page, local, goal, kcal, state):
    """AC-7: ring, bar, gauge and the Tagebuch's bar, by the rounded difference and the rounded percentage."""
    open_week(page, local, {MON: kcal}, goal=goal)
    assert marks(page, MON) == all_marks(state)


def test_all_marks_agree_on_a_day_half_a_kcal_over_the_goal(page, local):
    """AC-7: exactly at the rounding limit the criteria leave open which state it is, but it is one for all marks."""
    open_week(page, local, {MON: 370.5}, goal=370)
    found = marks(page, MON)
    assert len(set(found.values())) == 1, found


@pytest.mark.parametrize("kcal, text, diff", [(370.3, "noch 0 kcal", "0"), (370.5, "1 kcal zu viel", "+1")])
def test_texts_and_table_say_what_the_marks_show_near_the_goal(page, local, kcal, text, diff):
    """Feature 0010, decision 0101: whole kcal count, as shown; half a kcal too much is shown and counted as one."""
    open_week(page, local, {MON: kcal}, goal=370)
    choose_day(page, MON)
    expect(page.locator(".gauge-left")).to_have_text(text)
    expect(page.locator("table.days tr").nth(1).locator("td").nth(2)).to_have_text(diff)
    assert (ring_states(page)[0] == "over") == (diff != "0")
    open_tab(page, "Tagebuch")
    expect(page.locator(".kcal-line")).to_contain_text(text)


def test_a_macro_just_over_its_goal_has_0_g_left(page, local):
    """BUG-103: „noch 0 g“, not „noch -0 g“."""
    open_week(page, local, {}, fat=70)
    seed_quick(local, "Tagesessen", "08:00", day=WED, kcal=1000, fat=70.3)
    page.reload()
    open_tab(page, "Tagebuch")
    expect(page.locator(".macros span").first).to_contain_text("70/70 g")
    expect(page.locator(".macros em").first).to_have_text("noch 0 g")


@pytest.mark.parametrize("sunday, label, left, over", [(2000.3, "Übrig", "0 kcal", False), (2000.5, "Zu viel", "1 kcal", True)])
def test_the_weeks_sum_is_red_only_when_over_as_shown(page, local, sunday, label, left, over):
    """BUG-127: the week's goal and sum are compared in the whole kcal shown, like a day's."""
    open_week(page, local, {**dict.fromkeys(LAST_WEEK, 2000), LAST_WEEK[6]: sunday})
    pick_day(page, LAST_WEEK[0])
    rest = page.locator(".week-sum > span").nth(2)
    expect(rest).to_have_text(f"{label}{left}")
    assert ("over" in (rest.locator("b").get_attribute("class") or "")) == over


@pytest.mark.parametrize("goal, fat, shown, text, over", [
    (70, 70.3, "70 / 70 g", "noch 0 g", False),
    (70, 70.5, "71 / 70 g", "1 g zu viel", True),
    (70.4, 70.5, "71 / 70 g", "1 g zu viel", True),  # both rounded, then compared
    (70.5, 70.9, "71 / 71 g", "noch 0 g", False),
])
def test_a_macro_is_over_its_goal_in_whole_grams_as_shown(page, local, goal, fat, shown, text, over):
    """BUG-127: the bar of the Übersicht and the text of the Tagebuch agree with the numbers beside them."""
    open_week(page, local, {}, fat=goal)
    seed_quick(local, "Tagesessen", "08:00", day=WED, kcal=1000, fat=fat)
    page.reload()
    open_tab(page, "Übersicht")
    expect(page.locator(".mbar-hd").first).to_contain_text(shown)
    assert page.evaluate(STATES, ".mbar .fat") == ["over" if over else ""]
    open_tab(page, "Tagebuch")
    expect(page.locator(".macros em").first).to_have_text(text)
    assert page.evaluate(STATES, ".macros em")[0] == ("over" if over else "")


def test_all_marks_agree_on_today_just_over_the_goal(page, local):
    """AC-3, AC-7: less than half a kcal too much today is red in no mark."""
    open_week(page, local, {WED: 370.3}, goal=370)
    assert marks(page, WED) == all_marks("")


def test_js_a_day_not_on_the_phone_is_never_kept(js):
    """Feature 0010, AC-2: an entry waiting for a day that isn't on the phone doesn't make it a kept day; the
    Tagebuch's kcal bar has no "missing" mark of its own."""
    day = {"day": "2020-01-06", "count": 1, "kcal": 1800}
    check_table(js, "week.js", "goalMark", [({**day, "known": True}, 2000, "kept"), ({**day, "known": False}, 2000, "")])


def test_offline_kept_days_follow_the_phones_copy_and_its_waiting_changes(page, local):
    """AC-1, AC-2: offline too; a day not on the phone stays dashed, a change not sent yet counts at once."""
    open_week(page, local, {MON: 1700, TUE: 1700})
    seed_quick(local, "Kuchen", "16:00", day=TUE, kcal=700)
    page.reload()
    go_offline(page)
    forget_day(page, date.fromisoformat(MON))
    open_tab(page, "Übersicht")
    choose_day(page, TUE)
    assert ring_states(page)[:2] == ["missing", "over"]
    open_tab(page, "Tagebuch")
    page.locator(".row.entry", has_text="Kuchen").click()
    page.get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.entry")).to_have_count(1)
    expect(page.locator(".summary")).to_contain_text("noch 300 kcal")
    assert ring_states(page) == ["missing", "kept", "", "", "", "", ""]
    expect(page.locator(".wday").nth(0)).to_have_attribute("aria-label", "Montag, 21. Dezember: nicht auf dem Handy gespeichert")
    expect(page.locator(".wday").nth(1)).to_have_attribute("aria-label", "Dienstag, 22. Dezember: 1.700 kcal, Ziel eingehalten")


def test_today_turns_green_at_midnight_in_an_open_page(page, local):
    """AC-1, AC-2: today isn't kept yet; after midnight it is, without loading the page again."""
    open_week(page, local, {WED: 1700}, now=WEDNESDAY.replace(hour=23, minute=59, second=0))
    assert ring_states(page)[2] == ""
    page.clock.run_for(120_000)  # the check runs every 15 s
    expect(page.locator(f'.wday.today[data-day="{THU}"]')).to_have_count(1)
    expect(page.locator(f'.wday[data-day="{WED}"] .ring')).to_have_class(re.compile(r"\bkept\b"))
    assert bar_states(page)[2] == "kept"


def test_a_new_kcal_goal_judges_past_days_again(page, local):
    """AC-1, AC-3: goals aren't stored per day, so past days follow the current one."""
    open_week(page, local, {MON: 1700, TUE: 1300})
    assert ring_states(page)[:2] == ["kept", ""]
    page.get_by_role("button", name="Profil").click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)  # a fresh profile after the copy redraws the page
    page.locator("#g-kcal").fill("1500")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast")).to_contain_text("Profil gespeichert")
    open_tab(page, "Übersicht")
    expect(page.locator(".gauge-text")).to_contain_text("von 1.500 kcal")
    assert ring_states(page)[:2] == bar_states(page)[:2] == ["over", "kept"]


def item(page, n, field):
    """A field of ingredient row n in the recipe editor (js/recipe-form.js): in, ia, iu, ik."""
    return page.locator(f'#ri .row[data-i="{n}"] .{field}')


def test_create_share_and_enter_a_recipe(page, local):
    seed_product(local, "Milch", kcal=64, protein=3.4, carbs=4.8, fat=3.5)
    seed_product(local, "Proteinpulver", kcal=380, protein=80, carbs=6, fat=5, portions=[{"name": "Messlöffel", "grams": 30}])
    TestClient(main.app, headers={"X-Remote-User-Id": "u-ben", "X-Remote-User-Display-Name": "Ben"}).get("/api/profile")
    page.get_by_role("button", name="Rezepte").click()
    page.get_by_role("button", name="Rezept hinzufügen").click()
    page.locator("#rn").fill("Shake")
    for name, amount in (("Milch", "300"), ("Proteinpulver", None)):
        page.get_by_role("button", name="Zutat suchen").click()
        page.get_by_placeholder("Produkt suchen …").fill(name.lower())
        page.locator("#ar").get_by_role("button", name=name).first.click()
        if amount:
            page.locator(".row.ingredient", has_text=name).locator("input").fill(amount)
            page.locator(".row.ingredient", has_text=name).locator("input").dispatch_event("input")
    expect(item(page, 1, "iu")).to_have_value("portion:Messlöffel")
    expect(page.locator("#rv")).to_contain_text("306 kcal pro Portion")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#dlg .values")).to_contain_text("306 kcal")
    expect(page.locator("#dlg")).to_contain_text("Nur für dich")
    page.get_by_role("button", name="Teilen").click()
    page.get_by_text("Bestimmte Personen").click()
    page.locator(".share-persons").get_by_text("Ben").click()
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#dlg")).to_contain_text("Geteilt mit 1 Person")
    assert [r["name"] for r in TestClient(main.app, headers={"X-Remote-User-Id": "u-ben"}).get("/api/recipes").json()] == ["Shake"]
    page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#fu")).to_have_value("portion:Portion")
    page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True).click()
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".row.entry")).to_contain_text("1 × Portion (330 g)")


def test_a_recipe_with_a_picture_and_an_item_without_product(page, local):
    """Decision 0075."""
    seed_product(local, "Haferflocken", kcal=370, protein=13, carbs=59, fat=7)
    jpeg = base64.b64decode(page.evaluate(
        "() => { const c = document.createElement('canvas'); c.width = c.height = 8; return c.toDataURL('image/jpeg').split(',')[1]; }"))
    page.get_by_role("button", name="Rezepte").click()
    page.get_by_role("button", name="Rezept hinzufügen").click()
    page.locator("#rn").fill("Porridge")
    page.locator("#dlg input[type=file]").set_input_files({"name": "p.jpg", "mimeType": "image/jpeg", "buffer": jpeg})
    expect(page.locator("#dlg .photo-preview")).to_be_visible()
    expect(page.locator("#rn")).to_have_value("Porridge")
    page.get_by_role("button", name="Zutat suchen").click()
    page.get_by_placeholder("Produkt suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    item(page, 0, "ia").fill("50")
    page.get_by_role("button", name="Ohne Produkt").click()
    item(page, 1, "in").fill("Honig (1 TL)")
    item(page, 1, "ik").fill("20")
    item(page, 1, "ia").fill("2")
    item(page, 1, "ia").dispatch_event("input")
    expect(page.locator("#rv")).to_contain_text("225 kcal")  # 185 + 2 × 20
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#dlg .values")).to_contain_text("225 kcal")
    expect(page.locator("#dlg")).to_contain_text("2 × · ohne Produkt")
    expect(page.locator("#dlg .dlg-hd img")).to_be_visible()
    page.get_by_role("button", name="Bearbeiten").click()
    expect(item(page, 1, "in")).to_have_value("Honig (1 TL)")
    page.get_by_role("button", name="Entfernen", exact=True).click()
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#dlg .dlg-hd img")).to_have_count(0)
    expect(page.locator("#dlg .values")).to_contain_text("225 kcal")


def test_recipe_from_the_add_dialog_and_again_from_recent(page, local):
    milk = seed_product(local, "Milch", kcal=64, protein=3.4, carbs=4.8, fat=3.5)
    local.post("/api/recipes", json={"name": "Kakao", "servings": 2, "items": [{"product_id": milk["id"], "amount": 500, "unit": "ml"}]})
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.locator("#dlg").get_by_role("button", name="Rezepte", exact=True).click()
    expect(page.locator("#ar")).to_contain_text("160 kcal / Portion")
    page.locator("#ar").get_by_role("button", name="Kakao").first.click()
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry")).to_contain_text("Kakao")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Noch einmal eintragen").click()
    expect(page.locator(".row.entry")).to_have_count(2)
    expect(page.locator(".summary")).to_contain_text("320 kcal gegessen")


def test_essensplaner_recipes_are_entered_by_portions(page, local, monkeypatch):
    from test_planner import FakePlanner
    monkeypatch.setattr(state, "planner", FakePlanner())
    page.reload()
    page.get_by_role("button", name="Abend eintragen").click()
    page.locator("#dlg").get_by_role("button", name="Rezepte", exact=True).click()
    expect(page.locator("#ar h4")).to_have_text("Aus dem Essensplaner")
    expect(page.locator("#ar")).to_contain_text("650 kcal / Portion · aus dem Essensplaner")
    page.locator("#ar").get_by_role("button", name="Lasagne").first.click()
    expect(page.locator("#dlg")).to_contain_text("650 kcal pro Portion · aus dem Essensplaner")
    expect(page.locator("#fu option")).to_have_text(["Portion"])
    page.locator("#fa").fill("1,5")
    expect(page.locator("#fv")).to_contain_text("975 kcal")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    entry = page.locator(".row.entry", has_text="Lasagne")
    expect(entry).to_contain_text("1,5 × Portion")
    expect(entry).not_to_contain_text(" g)")  # the weight of a portion isn't known
    expect(page.locator(".summary")).to_contain_text("975 kcal gegessen")
    # In "Kürzlich eingetragen" too, and "+" enters it again (decision 0075)
    page.get_by_role("button", name="Abend eintragen").click()
    expect(page.locator("#ar")).to_contain_text("Kürzlich eingetragen")
    page.locator("#ar .row", has_text="Lasagne").get_by_role("button", name="Noch einmal eintragen").click()
    expect(page.locator(".row.entry", has_text="Lasagne")).to_have_count(2)
    page.locator("#dlg").get_by_role("button", name="Schließen").click()
    expect(page.locator("#dlg")).to_be_hidden()
    # On the Rezepte page, and the profile tells about the link.
    page.get_by_role("button", name="Rezepte").click()
    expect(page.locator("#rl")).to_contain_text("Aus dem Essensplaner")
    expect(page.locator("#rl")).to_contain_text("420 kcal / Portion · geschätzt")
    page.get_by_role("button", name="Profil").click()
    expect(page.locator("#app")).to_contain_text("Verbunden mit dem Essensplaner")


def test_the_entry_form_says_where_a_recipe_without_weight_is_from(page, local, monkeypatch):
    """BUG-154: an own recipe without weight has a portion basis like the Essensplaner's, and its entry said „Aus dem
    Essensplaner“. Once the recipe is deleted, the entry no longer knows whose it was: only the kcal are said."""
    from test_planner import FakePlanner
    monkeypatch.setattr(state, "planner", FakePlanner())
    planner_recipe = local.get("/api/planner/recipes").json()[0]
    made = [local.post("/api/recipes", json={"name": name, "servings": 1, "items": [
        {"quick": {"name": "Kakao fertig", "kcal": 300}, "amount": 1}]}).json()["id"] for name in ("Kakao", "Kaba")]

    def enter(**source):
        return seed_entry(local, None, amount=1, unit="portion", portion="Portion", **source)
    enter(recipe_id=made[0])
    enter(recipe_id=made[1])
    enter(planner_recipe_id=planner_recipe["id"])
    recorded = enter(planner_recipe_id=planner_recipe["id"])
    with db.tx() as c:  # „Gegessen?“ for a planned meal without a recipe
        db.run(c, "UPDATE entries SET name='Resteessen', planner_recipe_id=NULL, plan_id=7 WHERE id=?", recorded)
    local.delete(f"/api/recipes/{made[1]}")
    page.reload()
    page.wait_for_function("() => Object.keys(localStorage).some((k) => k.endsWith('.get:recipes') && localStorage[k].includes('Kakao'))")
    for name, about in (("Kakao", "Eigenes Rezept"), ("Kaba", "300 kcal pro Portion"),
                        (planner_recipe["name"], "Aus dem Essensplaner"), ("Resteessen", "Aus dem Essensplaner")):
        page.locator(".row.entry", has_text=name).click()
        expect(page.locator("#dlg .dlg-hd")).to_contain_text(name)
        expect(page.locator("#dlg .dlg-hd + small")).to_have_text(about)
        page.locator("#dlg").get_by_role("button", name="Abbrechen").click()
        expect(page.locator("#dlg")).to_be_hidden()


def test_an_entry_of_a_shared_recipe_says_whose_it_is(page, local):
    """BUG-195: it said „Eigenes Rezept“. No longer shared, the phone doesn't know whose it is: only „Rezept“."""
    ben = TestClient(main.app, headers={"X-Remote-User-Id": "u-ben", "X-Remote-User-Display-Name": "Ben"})
    bread = seed_product(local, "Brot")
    made = {}
    for name, item_ in (("Kakao", {"quick": {"name": "Kakao fertig", "kcal": 300}, "amount": 1}),
                        ("Toast", {"product_id": bread["id"], "amount": 50, "unit": "g"}),
                        ("Waffel", {"product_id": bread["id"], "amount": 80, "unit": "g"})):
        made[name] = ben.post("/api/recipes", json={"name": name, "servings": 1, "items": [item_]}).json()["id"]
        ben.put(f"/api/recipes/{made[name]}/sharing", json={"all": True, "persons": []})
        seed_entry(local, None, recipe_id=made[name], amount=1, unit="portion", portion="Portion")
    ben.put(f"/api/recipes/{made['Waffel']}/sharing", json={"all": False, "persons": []})
    page.reload()
    page.wait_for_function("() => Object.keys(localStorage).some((k) => k.endsWith('.get:recipes') && localStorage[k].includes('Kakao'))")
    for name, about in (("Kakao", "Rezept von Ben"), ("Toast", "Rezept von Ben"), ("Waffel", "Rezept")):
        page.locator(".row.entry", has_text=name).click()
        expect(page.locator("#dlg .dlg-hd")).to_contain_text(name)
        expect(page.locator("#dlg .dlg-hd + small")).to_have_text(about)
        page.locator("#dlg").get_by_role("button", name="Abbrechen").click()
        expect(page.locator("#dlg")).to_be_hidden()


def test_a_planned_meal_changed_offline_is_still_from_the_essensplaner(page, local):
    """BUG-154: the phone's copy of a changed entry had no plan_id, so a planned meal without a recipe, opened again
    before it was sent, no longer said where it was from."""
    eid = seed_entry(local, None, name="Resteessen", kcal=650, amount=None)
    basis = {"kcal": 650, "portions": [{"name": "Portion", "grams": 100}], "per_portion": True}
    with db.tx() as c:  # as POST api/link/eaten records it
        db.run(c, "UPDATE entries SET plan_id=7, amount=1, unit='portion', portion='Portion', basis=? WHERE id=?", json.dumps(basis), eid)
    page.reload()
    entry = page.locator(".row.entry", has_text="Resteessen")
    expect(entry).to_be_visible()
    page.context.set_offline(True)
    entry.click()
    expect(page.locator("#dlg .dlg-hd + small")).to_have_text("Aus dem Essensplaner")
    page.locator("#fa").fill("2")
    page.get_by_role("button", name="Speichern", exact=True).click()
    expect(entry).to_contain_text("1300 kcal")
    entry.click()
    expect(page.locator("#dlg .dlg-hd + small")).to_have_text("Aus dem Essensplaner")


# --- Recently entered at the other meals (feature 0004) ---------------------------------------------

def recent_section(page, heading):
    """The list below the heading in the add dialog's empty search."""
    return page.locator("#ar h4", has_text=heading).locator("xpath=following-sibling::div[1]")


def seed_spoons_of_oats(local, slot="morning"):
    """Haferflocken, 3 × Esslöffel at Frühstück today."""
    oats = seed_product(local, portions=[{"name": "Esslöffel", "grams": 10}])
    seed_entry(local, oats["id"], time_="07:00", amount=3, unit="portion", portion="Esslöffel", slot=slot)
    return oats


def entries_today(local, count):
    """The person's entries of today as (slot, amount, unit, portion), once there are count of them."""
    for _ in range(50):
        got = local.get(f"/api/diary?day={TODAY}").json()["entries"]
        if len(got) == count:
            break
        time.sleep(0.1)
    return sorted((e["slot"], e["amount"], e["unit"], e["portion"]) for e in got)


def test_recently_entered_at_other_meals_in_the_add_dialog(page, local):
    """Feature 0004 AC-3: below the meal's own list, „andere Mahlzeiten“ with amount and „+“, above „Zuletzt
    gesucht“; a meal without own entries shows the other meals; the empty note only when all lists are empty."""
    page.get_by_role("button", name="Mittag eintragen").click()
    expect(page.locator("#ar .empty")).to_have_text("Suche ein Lebensmittel oder scanne einen Strichcode.")
    page.locator("#dlg").get_by_role("button", name="Schließen").click()
    seed_spoons_of_oats(local)
    skyr = seed_product(local, "Skyr", kcal=63, protein=11, carbs=4, fat=0.2)
    apple = seed_product(local, "Apfel", kcal=52, protein=0.3, carbs=14, fat=0.2)
    seed_entry(local, skyr["id"], time_="19:00", amount=150, slot="evening")
    local.post("/api/searched", json={"product_id": apple["id"]})
    page.reload()
    page.get_by_role("button", name="Abend eintragen").click()
    expect(page.locator("#ar h4")).to_have_text(
        ["Kürzlich eingetragen · Abend", "Kürzlich eingetragen · andere Mahlzeiten", "Zuletzt gesucht"])
    own, others = recent_section(page, "· Abend"), recent_section(page, "andere Mahlzeiten")
    expect(own.locator(".row")).to_have_count(1)
    expect(own).to_contain_text("150 g")
    expect(others.locator(".row")).to_have_count(1)
    expect(others.locator(".row")).to_contain_text("Haferflocken")
    expect(others.locator(".row")).to_contain_text("3 × Esslöffel")
    expect(others.get_by_role("button", name="Noch einmal eintragen")).to_have_count(1)
    page.locator("#dlg").get_by_role("button", name="Schließen").click()
    # Mittag has no entries of its own: the other meals, latest first, and no empty note
    page.get_by_role("button", name="Mittag eintragen").click()
    expect(page.locator("#ar h4")).to_have_text(["Kürzlich eingetragen · andere Mahlzeiten", "Zuletzt gesucht"])
    rows = recent_section(page, "andere Mahlzeiten").locator(".row")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text("Skyr")
    expect(rows.nth(1)).to_contain_text("Haferflocken")
    expect(page.locator("#ar .empty")).to_have_count(0)


def test_plus_on_an_item_of_another_meal_enters_it_in_the_dialogs_meal(page, local):
    """Feature 0004 AC-4: Haferflocken from Frühstück, „+“ in „Abend eintragen“: the same amount, now, at Abend."""
    seed_spoons_of_oats(local)
    page.reload()
    page.get_by_role("button", name="Abend eintragen").click()
    recent_section(page, "andere Mahlzeiten").locator(".row", has_text="Haferflocken").get_by_role(
        "button", name="Noch einmal eintragen").click()
    expect(page.locator("#toast")).to_contain_text("Haferflocken eingetragen")
    evening = page.locator(".slot", has_text="Abend").locator(".row.entry")
    expect(evening).to_have_count(1)
    expect(evening).to_contain_text("3 × Esslöffel")
    assert entries_today(local, 2) == [("evening", 3, "portion", "Esslöffel"), ("morning", 3, "portion", "Esslöffel")]
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(evening).to_have_count(0)
    assert entries_today(local, 1) == [("morning", 3, "portion", "Esslöffel")]


def test_recently_entered_products_when_picking_an_ingredient(page, local):
    """Feature 0004 AC-5: the recipe editor's „Zutat hinzufügen“ lists the products entered at any meal, no
    recipes and no „+“; tapping one adds it to the recipe."""
    milk = seed_product(local, "Milch", kcal=64, protein=3.4, carbs=4.8, fat=3.5)
    powder = seed_product(local, "Proteinpulver", kcal=380, protein=80, carbs=6, fat=5)
    seed_entry(local, milk["id"], time_="07:00", amount=200, slot="morning")
    seed_entry(local, powder["id"], time_="19:00", amount=30, slot="evening")
    kakao = local.post("/api/recipes", json={"name": "Kakao", "servings": 2, "items": [
        {"product_id": milk["id"], "amount": 500, "unit": "ml"}]}).json()
    import uuid
    local.put(f"/api/entries/{uuid.uuid4()}", json={
        "day": TODAY, "time": "12:00", "slot": "noon", "recipe_id": kakao["id"], "amount": 1, "unit": "portion",
        "portion": "Portion"})
    page.reload()
    page.get_by_role("button", name="Rezepte").click()
    page.get_by_role("button", name="Rezept hinzufügen").click()
    page.locator("#rn").fill("Shake")
    page.get_by_role("button", name="Zutat suchen").click()
    expect(page.locator("#ar h4")).to_have_text(["Kürzlich eingetragen"])
    rows = recent_section(page, "Kürzlich eingetragen").locator(".row")
    expect(rows).to_have_count(2)
    expect(page.locator("#ar")).to_contain_text("Milch")
    expect(page.locator("#ar")).to_contain_text("Proteinpulver")
    expect(page.locator("#ar")).not_to_contain_text("Kakao")
    expect(page.locator("#ar").get_by_role("button", name="Noch einmal eintragen")).to_have_count(0)
    rows.filter(has_text="Proteinpulver").get_by_role("button", name="Proteinpulver").click()
    expect(page.locator("#ri .row.ingredient")).to_contain_text("Proteinpulver")
    expect(page.locator("#rn")).to_have_value("Shake")


def test_other_meals_and_plus_work_offline_from_the_copy(page, local):
    """Feature 0004 AC-6: offline, „andere Mahlzeiten“ comes from the phone's copy and „+“ is queued."""
    seed_spoons_of_oats(local)
    page.reload()
    go_offline(page)
    page.get_by_role("button", name="Abend eintragen").click()
    recent_section(page, "andere Mahlzeiten").get_by_role("button", name="Noch einmal eintragen").click()
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    expect(page.locator(".slot", has_text="Abend").locator(".row.entry .pending")).to_have_count(1)
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    # The page isn't redrawn under an open dialog (review FE-8): it catches up once the dialog closes.
    page.locator("#dlg").get_by_role("button", name="Schließen").click()
    expect(page.locator(".status")).to_have_count(0)
    assert entries_today(local, 2) == [("evening", 3, "portion", "Esslöffel"), ("morning", 3, "portion", "Esslöffel")]


@pytest.mark.parametrize("offline", [False, True])
@pytest.mark.parametrize("unit", [{"unit": "portion", "portion": "Scheibe"}, {"unit": "piece"}, {"unit": "package"}])
def test_plus_on_an_item_whose_unit_was_removed_opens_the_amount_form(page, local, unit, offline):
    """BUG-083: „+“ sent the last amount in a portion (or Stück, Packung) the product no longer has; it was refused
    and the Tagebuch showed an entry with 0 kcal."""
    brot = seed_product(local, "Brot", kcal=250, portions=[{"name": "Scheibe", "grams": 40}], piece_grams=60, package_grams=500)
    seed_entry(local, brot["id"], amount=2, slot="morning", **unit)
    local.put(f"/api/favorites/{brot['id']}")
    assert local.put(f"/api/products/{brot['id']}", json={"name": "Brot", "kcal": 250, "protein": 13.5, "carbs": 58.7, "fat": 7}).is_success
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    expect(page.get_by_role("button", name="Noch einmal eintragen")).to_have_count(1)
    if offline:
        go_offline(page)
    sent = []
    page.on("request", lambda r: sent.append(r.method) if "/api/entries/" in r.url else None)
    page.get_by_role("button", name="Noch einmal eintragen").click()
    # The default amount, as when the item itself is tapped (with its heart).
    expect(page.locator("#fa")).to_have_value("100")
    expect(page.locator("#fu")).to_have_value("g")
    expect(page.locator("#fs")).to_have_value("morning")
    if not offline:
        expect(page.locator("#dlg").get_by_role("button", name="Favorit")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".row.entry")).to_have_count(1)
    assert sent == []
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry", has_text="100 g")).to_contain_text("250 kcal")


@pytest.mark.parametrize("offline", [False, True])
def test_plus_on_a_product_without_kcal_opens_the_amount_form(page, local, offline):
    """BUG-096: „+“ sent the entry although the product has no kcal any more; the server refused it after the toast
    „Brot eingetragen“."""
    brot = seed_product(local, "Brot", kcal=250)
    seed_entry(local, brot["id"], amount=50, slot="morning")
    assert local.put(f"/api/products/{brot['id']}", json={"name": "Brot"}).is_success
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    expect(page.get_by_role("button", name="Noch einmal eintragen")).to_have_count(1)
    if offline:
        go_offline(page)
    sent = []
    page.on("request", lambda r: sent.append(r.method) if "/api/entries/" in r.url else None)
    page.get_by_role("button", name="Noch einmal eintragen").click()
    # As when the item itself is tapped (BUG-020).
    expect(page.locator("#fm")).to_have_text("Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
    expect(page.get_by_role("button", name="Eintragen", exact=True)).to_be_disabled()
    expect(page.get_by_role("button", name="Produkt bearbeiten")).to_be_visible()
    expect(page.locator(".row.entry")).to_have_count(1)
    assert sent == []


@pytest.mark.parametrize("offline", [False, True])
def test_plus_on_a_recipe_in_grams_without_weight_opens_the_amount_form(page, local, offline):
    """BUG-102: „+“ sent the last amount in g although the recipe has no weight any more and is entered in portions;
    the server refused it after the toast „Kakao eingetragen“."""
    milk = seed_product(local, "Milch", kcal=64)
    rid = local.post("/api/recipes", json={"name": "Kakao", "servings": 1, "items": [
        {"product_id": milk["id"], "amount": 500, "unit": "ml"}]}).json()["id"]
    seed_entry(local, None, recipe_id=rid, amount=200, unit="g", slot="morning")
    assert local.put(f"/api/recipes/{rid}", json={"name": "Kakao", "servings": 1, "items": [
        {"quick": {"name": "Kakao fertig", "kcal": 300}, "amount": 1}]}).is_success
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    expect(page.get_by_role("button", name="Noch einmal eintragen")).to_have_count(1)
    if offline:
        go_offline(page)
    sent = []
    page.on("request", lambda r: sent.append(r.method) if "/api/entries/" in r.url else None)
    page.get_by_role("button", name="Noch einmal eintragen").click()
    # One portion, as when the recipe itself is tapped.
    expect(page.locator("#fa")).to_have_value("1")
    expect(page.locator("#fu option")).to_have_text(["Portion"])
    expect(page.locator("#fs")).to_have_value("morning")
    expect(page.locator(".row.entry")).to_have_count(1)
    assert sent == []
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry", has_text="1 × Portion")).to_contain_text("300 kcal")


def test_an_old_copy_of_the_recent_items_without_others_still_shows(page, local):
    """Feature 0004 AC-6: a copy saved by the version before has no „others“: the meal's list and „Zuletzt
    gesucht“ show, without an error (the page fixture fails on one)."""
    skyr = seed_product(local, "Skyr", kcal=63, protein=11, carbs=4, fat=0.2)
    seed_entry(local, skyr["id"], time_="19:00", amount=150, slot="evening")
    seed_spoons_of_oats(local)
    local.post("/api/searched", json={"product_id": skyr["id"]})
    page.reload()
    go_offline(page)
    assert page.evaluate("""() => {
        const k = `nutrition_tracker.${localStorage.getItem('nutrition_tracker.person') || 'local'}.get:recent?slot=evening`;
        const copy = JSON.parse(localStorage.getItem(k));
        if (!copy) return false;
        localStorage.setItem(k, JSON.stringify({ entered: copy.entered, searched: copy.searched }));
        return true; }""")
    page.get_by_role("button", name="Abend eintragen").click()
    expect(page.locator("#ar h4")).to_have_text(["Kürzlich eingetragen · Abend", "Zuletzt gesucht"])
    expect(recent_section(page, "· Abend")).to_contain_text("Skyr")


# --- Phase 3: Bericht (decision 0040) ---------------------------------------------------------------

def test_weight_report_quick_entry_and_undo(page, local):
    local.put("/api/profile", json={"height_cm": 180, "start_weight": 90, "target_weight": 80})
    local.put(f"/api/measurements/weight/{(date.today() - timedelta(days=7)).isoformat()}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".big-value")).to_contain_text("86,0 kg")
    expect(page.locator(".target-left")).to_contain_text("noch 6,0 kg bis zum Ziel")
    expect(page.locator(".bmi")).to_contain_text("26,5")
    expect(page.locator("#mv")).to_have_value("86,0")
    page.get_by_role("button", name="Weniger").click()
    page.get_by_role("button", name="Weniger").click()
    expect(page.locator("#mv")).to_have_value("85,8")
    page.get_by_role("button", name="Eintragen").click()
    expect(page.locator(".big-value")).to_contain_text("85,8 kg")
    expect(page.locator(".row.measure").first).to_contain_text("−0,2 kg")
    expect(page.locator(".line-chart circle")).to_have_count(2)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.measure")).to_have_count(1)


def test_waist_on_another_day_edit_and_delete(page):
    page.get_by_role("button", name="Bericht").click()
    page.get_by_role("button", name="Taille").click()
    page.get_by_role("button", name="Taille für einen anderen Tag").click()
    page.locator("#md").fill((date.today() - timedelta(days=2)).isoformat())
    page.locator("#mx").fill("91,5")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_contain_text("91,5 cm")
    page.locator(".row.measure").click()
    page.locator("#mx").fill("90")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_contain_text("90,0 cm")
    page.locator(".row.measure").click()
    page.locator("#dlg").get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.measure")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.measure")).to_contain_text("90,0 cm")


def test_a_value_out_of_range_is_refused_before_sending(page, local):
    """BUG-015: 500 kg is refused in the dialog and in the quick entry, nothing is sent, day A keeps its value."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=3)).isoformat()
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    sent = []
    page.on("request", lambda r: sent.append(r.method) if "/api/measurements/" in r.url else None)
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("500")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator("#mm")).to_have_text("Gewicht muss zwischen 20 und 400 kg liegen.")
    page.locator("#dlg").get_by_role("button", name="Abbrechen").click()
    page.locator("#mv").fill("10")
    page.get_by_role("button", name="Eintragen").click()
    expect(page.locator("#qm")).to_have_text("Gewicht muss zwischen 20 und 400 kg liegen.")
    page.wait_for_timeout(300)
    assert sent == []
    assert [(v["day"], v["value"]) for v in local.get("/api/report?kind=weight").json()["values"]] == [(day_a, 86)]


def test_a_refused_move_keeps_the_old_day(page, local):
    """BUG-015: a move is one change; when the server refuses it, the value stays on its old day. BUG-055: a
    refusal that comes before the page is drawn again keeps its message ("gespeichert" doesn't cover it)."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=3)).isoformat()
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    page.route("**/api/measurements/**", lambda route: route.fulfill(status=400, json={"detail": "Abgelehnt."})
               if route.request.method == "PUT" else route.continue_())
    page.evaluate("""() => { const f = window.fetch; window.slow = 0; window.fetch = (url, ...rest) => {
        if (!String(url).includes('api/report')) return f(url, ...rest);
        window.slow++;  // a slow redraw: the refusal comes first
        return new Promise((r) => setTimeout(r, 500)).then(() => f(url, ...rest)).finally(() => window.slow--); }; }""")
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("85")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Abgelehnt.")
    page.wait_for_function("() => window.slow === 0")
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Abgelehnt.")
    assert [(v["day"], v["value"]) for v in local.get("/api/report?kind=weight").json()["values"]] == [(day_a, 86)]


def test_a_value_moved_offline_moves_once_online(page, local):
    """BUG-015: the move waits in the queue as one change; the old day is shown as gone at once."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=3)).isoformat()
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    go_offline(page)
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("85")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_have_count(1)
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
    expect(page.locator(".row.measure .pending")).to_have_count(1)
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.measure .pending")).to_have_count(0)
    assert [(v["day"], v["value"]) for v in local.get("/api/report?kind=weight").json()["values"]] == [(day_b, 85)]


def test_undo_of_a_move_puts_the_value_back(page, local):
    """BUG-015: undoing a move to an empty day moves the value back."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=3)).isoformat()
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("85")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
    with page.expect_response(lambda r: r.request.method == "PUT" and r.request.post_data_json["value"] == 86):  # shown before (BUG-114)
        page.locator("#toast").get_by_role("button", name="Rückgängig").click()
        expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    assert [(v["day"], v["value"]) for v in local.get("/api/report?kind=weight").json()["values"]] == [(day_a, 86)]


def test_undo_of_a_move_onto_a_day_outside_the_period_puts_its_value_back(page, local):
    """BUG-016: a value moved onto a day before the shown period overwrites that day's value; undo puts both
    back (the server's answer has the replaced value), it doesn't delete the older day's value."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day_b}", json={"value": 85})
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_have_count(1)  # "1 Monat": day B isn't shown
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("86")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    values = local.get("/api/report?kind=weight&days=90").json()["values"]
    assert [(v["day"], v["value"]) for v in values] == [(day_b, 85), (day_a, 86)]


def test_undo_of_a_move_onto_a_day_with_a_value_puts_both_back(page, local):
    """BUG-015/016, NT-BODY-011: a value moved onto a day of the shown period that has a value replaces it (two
    rows become one); undo puts both days back as they were (since BUG-045 from the phone's copy, at once)."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=3)).isoformat()
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    local.put(f"/api/measurements/weight/{day_b}", json={"value": 85})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_have_count(2)
    page.locator(f'.row.measure[data-day="{day_a}"]').click()
    page.locator("#md").fill(day_b)
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_have_count(1)
    expect(page.locator(f'.row.measure[data-day="{day_b}"]')).to_contain_text("86,0 kg")
    page.wait_for_load_state("networkidle")
    assert [(v["day"], v["value"]) for v in local.get("/api/report?kind=weight").json()["values"]] == [(day_b, 86)]
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.measure")).to_have_count(2)
    expect(page.locator(f'.row.measure[data-day="{day_a}"]')).to_contain_text("86,0 kg")
    expect(page.locator(f'.row.measure[data-day="{day_b}"]')).to_contain_text("85,0 kg")
    expect(page.locator(".row.measure .pending")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    values = local.get("/api/report?kind=weight").json()["values"]
    assert [(v["day"], v["value"]) for v in values] == [(day_a, 86), (day_b, 85)]


def test_undo_of_a_move_made_offline_waits_for_the_answer(page, local):
    """BUG-016: offline the undo waits for the server's answer of the move, then puts both days back."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day_b}", json={"value": 85})
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_have_count(1)
    go_offline(page)
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("86")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    # BUG-045: day B is outside the shown period, so the phone doesn't know its value: the undo says it waits.
    expect(page.locator("#toast")).to_contain_text("Wird rückgängig gemacht, sobald Home Assistant erreichbar ist.")
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    expect(page.locator(".row.measure .pending")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    values = local.get("/api/report?kind=weight&days=90").json()["values"]
    assert [(v["day"], v["value"]) for v in values] == [(day_b, 85), (day_a, 86)]


def test_undo_waiting_for_the_answer_is_kept_over_a_reload(page, local):
    """BUG-059: offline, the undo of a move onto a day before the shown period waits for the server's answer;
    a reload before it arrives doesn't drop it: the undo still goes out after the move."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day_b}", json={"value": 85})
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_have_count(1)
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())  # Home Assistant out of reach, the page still loads
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("87")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator("#toast")).to_contain_text("Wird rückgängig gemacht, sobald Home Assistant erreichbar ist.")
    page.reload()
    page.get_by_role("button", name="Bericht").click()
    page.unroute("**/api/**")
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg", timeout=5000)
    expect(page.locator(".row.measure .pending")).to_have_count(0, timeout=5000)
    page.wait_for_load_state("networkidle")
    values = local.get("/api/report?kind=weight&days=90").json()["values"]
    assert [(v["day"], v["value"]) for v in values] == [(day_b, 85), (day_a, 86)]


def test_undo_says_it_is_not_possible_when_another_tab_sent_the_value(browser, base_url, local):
    """BUG-073: a value saved onto a day before the shown period and sent by another tab can't be undone here
    (this page never hears the answer with the day's earlier value): Rückgängig says so and changes nothing."""
    day = (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day}", json={"value": 85})
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    one, two = context.new_page(), context.new_page()
    for pg in (one, two):
        pg.goto(base_url)
        pg.wait_for_load_state("networkidle")
    one.get_by_role("button", name="Bericht").click()
    one.wait_for_load_state("networkidle")
    one.route("**/api/**", lambda route: route.abort())  # this tab can't send, the other one can
    one.get_by_role("button", name="Gewicht für einen anderen Tag").click()
    one.locator("#md").fill(day)
    one.locator("#mx").fill("87")
    one.locator("#dlg").get_by_role("button", name="Speichern").click()
    undo = one.locator("#toast").get_by_role("button", name="Rückgängig")
    expect(undo).to_be_visible()
    with two.expect_response(lambda r: f"/api/measurements/weight/{day}" in r.url):
        two.evaluate("window.dispatchEvent(new Event('online'))")
    one.wait_for_function("() => !Object.keys(localStorage).some((k) => k.endsWith('.queue') && localStorage[k].includes('measurements/'))")
    undo.click()
    expect(one.locator("#toast")).to_contain_text("Rückgängig ist hier nicht mehr möglich.")
    values = local.get("/api/report?kind=weight&days=90").json()["values"]
    assert [(v["day"], v["value"]) for v in values] == [(day, 87)]
    context.close()


def test_undo_while_this_tab_is_sending_the_value_still_undoes_it(page, local):
    """BUG-073, BUG-059: the change is on its way from this tab when Rückgängig is tapped: it is undone once
    the answer arrives, not reported as impossible."""
    day = (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day}", json={"value": 85})
    page.get_by_role("button", name="Bericht").click()
    page.wait_for_load_state("networkidle")
    held = []
    page.route("**/api/measurements/**", lambda route: route.continue_() if held else held.append(route))
    page.get_by_role("button", name="Gewicht für einen anderen Tag").click()
    page.locator("#md").fill(day)
    page.locator("#mx").fill("87")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator("#toast")).to_contain_text("Wird rückgängig gemacht")
    assert len(held) == 1
    with page.expect_response(lambda r: "/api/measurements/" in r.url and (r.request.post_data_json or {}).get("value") == 85):
        held[0].continue_()
    values = local.get("/api/report?kind=weight&days=90").json()["values"]
    assert [(v["day"], v["value"]) for v in values] == [(day, 85)]


def test_undo_of_a_move_offline_is_queued_at_once_and_kept_over_a_reload(page, local):
    """BUG-045: offline, the undo of a move within the shown period is queued at once (the phone knows both
    days), shows at once, and is still sent after a reload."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=3)).isoformat()
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())  # Home Assistant out of reach, the page still loads
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#mx").fill("85")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    page.reload()
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    bodies = []
    page.on("request", lambda r: bodies.append(r.post_data_json) if r.method == "PUT" and "/api/measurements/" in r.url else None)
    page.unroute("**/api/**")
    # BUG-057: the first contact asks whose phone it is; once Home Assistant named the person, the queue goes
    # out at once, not at the next sync 15 s later.
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.measure .pending")).to_have_count(0, timeout=5000)
    page.wait_for_load_state("networkidle")
    assert [(v["day"], v["value"]) for v in local.get("/api/report?kind=weight").json()["values"]] == [(day_a, 86)]
    # Each change carries its id, so one sent again answers the same earlier value (part 2).
    assert [b["value"] for b in bodies] == [85, 86] and len({b["change"] for b in bodies}) == 2


def wait_until_sent(page):
    """Until no change waits in the queue on the phone (polled here: the page's CSP forbids eval)."""
    deadline = time.monotonic() + 10
    while page.evaluate("Object.keys(localStorage).some((k) => k.endsWith('.queue') && localStorage[k] !== '[]')"):
        assert time.monotonic() < deadline, "changes still waiting"
        page.wait_for_timeout(20)


def save_weight(page, day, value):
    page.get_by_role("button", name="Gewicht für einen anderen Tag").click()
    page.locator("#md").fill(day)
    page.locator("#mx").fill(str(value))
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator("#dlg")).not_to_be_visible()


def undo_that_waits(page):
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator("#toast")).to_contain_text("Wird rückgängig gemacht, sobald Home Assistant erreichbar ist.")


def weights(local):
    return [(v["day"], v["value"]) for v in local.get("/api/report?kind=weight&days=90").json()["values"]]


def test_an_undo_that_waits_keeps_a_later_edit_of_the_same_day(page, local):
    """BUG-074: offline, the undo of a value before the shown period waits for the answer; the same day edited
    again afterwards keeps the later value, also when the undo's change is sent first."""
    day = (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day}", json={"value": 85})
    page.get_by_role("button", name="Bericht").click()
    page.get_by_role("button", name="3 Monate").click()  # its copy is on the phone
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
    page.get_by_role("button", name="1 Monat").click()
    expect(page.locator(".row.measure")).to_have_count(0)
    go_offline(page)
    save_weight(page, day, 87)
    undo_that_waits(page)
    page.get_by_role("button", name="3 Monate").click()
    page.locator(".row.measure").click()
    page.locator("#mx").fill("88")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_contain_text("88,0 kg")
    page.context.set_offline(False)
    back_online(page)
    wait_until_sent(page)
    assert weights(local) == [(day, 88)]


@pytest.mark.parametrize("before", [85, None], ids=["onto a value", "onto an empty day"])
@pytest.mark.parametrize("undo_later", [False, True], ids=["later edit", "later edit undone"])
def test_an_undone_move_keeps_a_later_edit_of_the_old_day(page, local, before, undo_later):
    """BUG-074: a move is undone offline, then its old day gets another value: that value stays, the other day
    is as before the move. The later value undone too: both days are as before the move."""
    day_a, day_b = (date.today() - timedelta(days=5)).isoformat(), (date.today() - timedelta(days=60)).isoformat()
    if before:
        local.put(f"/api/measurements/weight/{day_b}", json={"value": before})
    local.put(f"/api/measurements/weight/{day_a}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    go_offline(page)
    page.locator(".row.measure").click()
    page.locator("#md").fill(day_b)
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_have_count(0)
    undo_that_waits(page)
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")  # undone here at once, still to be sent
    expect(page.locator(".row.measure .pending")).to_have_count(1)
    notice = page.locator(".notice", has_text="Noch nicht übertragen")
    expect(notice).to_have_count(0)  # as the list: the move isn't named any more
    save_weight(page, day_a, 90)
    expect(page.locator(".row.measure")).to_contain_text("90,0 kg")
    expect(notice).to_contain_text("90,0 kg")
    expect(notice).not_to_contain_text("gelöscht")
    if undo_later:
        page.locator("#toast").get_by_role("button", name="Rückgängig").click()
        expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    page.context.set_offline(False)
    back_online(page)
    wait_until_sent(page)
    assert weights(local) == [*([(day_b, before)] if before else []), (day_a, 86 if undo_later else 90)]


def test_an_undone_change_sent_again_keeps_a_later_edit(page, local):
    """BUG-074, BUG-045: the change reached the server but its answer was lost; sent again, its undo still goes
    out before the later edit, whose own undo puts back the value from before the first change."""
    day = (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day}", json={"value": 85})
    page.get_by_role("button", name="Bericht").click()
    page.wait_for_load_state("networkidle")
    lost = []

    def lose_the_answer(route):
        if not lost and route.request.method == "PUT":
            lost.append(route.fetch().status)
        route.abort()
    page.route("**/api/**", lose_the_answer)
    save_weight(page, day, 87)
    undo_that_waits(page)
    save_weight(page, day, 88)
    assert lost == [200] and weights(local) == [(day, 87)]
    page.unroute("**/api/**")
    back_online(page)
    wait_until_sent(page)
    assert weights(local) == [(day, 88)]
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    wait_until_sent(page)
    assert weights(local) == [(day, 85)]


def undone_after_a_lost_answer(page, local, day):
    """The day has 85; 87 reached the server, its answer was lost, and its undo waits."""
    local.put(f"/api/measurements/weight/{day}", json={"value": 85})
    page.get_by_role("button", name="Bericht").click()
    page.wait_for_load_state("networkidle")
    lost = []

    def lose_the_answer(route):
        if not lost and route.request.method == "PUT":
            lost.append(route.fetch().status)
        route.abort()
    page.route("**/api/**", lose_the_answer)
    save_weight(page, day, 87)
    expect(page.locator(".status")).to_contain_text("Offline")  # the answer is lost
    undo_that_waits(page)
    assert lost == [200] and weights(local) == [(day, 87)]


def test_a_fresh_bericht_comes_without_a_value_undone_after_a_lost_answer(page, local):
    """BUG-125: the undo goes out before a fresh report is loaded, so the undone value isn't shown again and isn't
    the earlier value of the next undo."""
    day = (date.today() - timedelta(days=60)).isoformat()
    undone_after_a_lost_answer(page, local, day)
    page.unroute("**/api/**")
    page.get_by_role("button", name="3 Monate").click()  # before the next sync
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
    page.locator(".row.measure").click()
    page.locator("#mx").fill("88")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.measure")).to_contain_text("88,0 kg")
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
    wait_until_sent(page)
    assert weights(local) == [(day, 85)]


def test_a_bericht_is_not_loaded_while_an_undo_cannot_be_sent(page, local):
    """BUG-125: as long as sending the undo fails for lack of a connection, a report without a copy isn't shown with
    the undone value; it comes once the undo is sent."""
    day = (date.today() - timedelta(days=60)).isoformat()
    undone_after_a_lost_answer(page, local, day)
    page.route("**/api/measurements/**", lambda route: route.abort())  # before the rest is back: a redraw sends too
    page.unroute("**/api/**")
    page.get_by_role("button", name="3 Monate").click()
    expect(page.locator("#app")).to_contain_text("diese Seite ist nicht auf dem Handy gespeichert")
    page.unroute("**/api/measurements/**")
    back_online(page)
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")


@pytest.mark.parametrize("status", [500, 503])
@pytest.mark.parametrize("copy", [False, True], ids=["no copy", "copy"])
def test_an_undone_value_stays_away_while_its_change_gets_a_server_error(page, local, status, copy):
    """BUG-125: the change reached the server but its undo can't be sent, as the add-on answers with an error: the
    Bericht shows its copy, or without one that error, and a later edit starts from the value before the undone one."""
    day = (date.today() - timedelta(days=60)).isoformat()
    if copy:
        local.put(f"/api/measurements/weight/{day}", json={"value": 85})
        page.get_by_role("button", name="Bericht").click()
        page.get_by_role("button", name="3 Monate").click()
        expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
        page.get_by_role("button", name="1 Monat").click()
        expect(page.locator(".row.measure")).to_have_count(0)
    undone_after_a_lost_answer(page, local, day)
    version = local.get("/api/health").headers["X-Addon-Version"]
    page.route("**/api/measurements/**", lambda route: route.fulfill(
        status=status, json={"detail": "Datenbank gesperrt"}, headers={"X-Addon-Version": version}))
    page.unroute("**/api/**")
    with page.expect_response("**/api/measurements/**"):
        page.get_by_role("button", name="3 Monate").click()
    page.wait_for_timeout(700)  # a fresh report would be shown by now
    if copy:
        expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
        page.locator(".row.measure").click()
        page.locator("#mx").fill("88")
        page.locator("#dlg").get_by_role("button", name="Speichern").click()
        expect(page.locator(".row.measure")).to_contain_text("88,0 kg")
        page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    else:
        expect(page.locator(".error-state")).to_contain_text("Datenbank gesperrt")
    page.unroute("**/api/measurements/**")
    back_online(page)
    expect(page.locator(".row.measure")).to_contain_text("85,0 kg")
    wait_until_sent(page)
    assert weights(local) == [(day, 85)]


def entry_before_a_waiting_undo(page, local, day):
    """An entry waits first in the queue, behind it a weight with its undo; all periods of the Bericht have a copy."""
    seed_product(local)
    local.put(f"/api/measurements/weight/{day}", json={"value": 85})
    page.reload()
    page.get_by_role("button", name="Bericht").click()
    for period in ("3 Monate", "6 Monate", "1 Jahr", "1 Monat"):
        with page.expect_response("**/api/report?*"):
            page.get_by_role("button", name=period).click()
    page.get_by_role("button", name="Tagebuch").click()
    no_connection(page)
    enter_oats(page)
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    page.get_by_role("button", name="Bericht").click()
    save_weight(page, day, 87)
    expect(page.locator(".status")).to_contain_text("Offline")
    undo_that_waits(page)


def test_drawing_the_bericht_uses_up_no_try_of_an_entry(page, local):
    """BUG-125: the Bericht sends the queue while an undo waits; with a server error for the entry before it, opening
    period after period must not use up the entry's tries, or it would be dropped within seconds."""
    day = (date.today() - timedelta(days=60)).isoformat()
    entry_before_a_waiting_undo(page, local, day)
    page.route("**/api/entries/*", lambda route: route.fulfill(status=500, json={"detail": "Datenbank gesperrt"}))
    page.unroute("**/api/**")
    for period in ("3 Monate", "6 Monate", "1 Jahr", "1 Monat", "3 Monate", "6 Monate"):
        with page.expect_response("**/api/entries/*"):
            page.get_by_role("button", name=period).click()
        page.wait_for_timeout(100)
    expect(page.locator("#toast")).not_to_contain_text("Nicht gespeichert")
    page.unroute("**/api/entries/*")
    back_online(page)
    wait_until_sent(page)
    assert entries(local) == [("Haferflocken", 60)]
    assert weights(local) == [(day, 85)]


def test_a_waiting_undo_holds_back_only_its_own_kind(page, local):
    """BUG-125: the undo of a weight waits behind an entry that can't be sent: „Hüfte“ has nothing to do with it and is
    loaded, also without a copy."""
    local.put(f"/api/measurements/hip/{TODAY}", json={"value": 100})
    entry_before_a_waiting_undo(page, local, (date.today() - timedelta(days=60)).isoformat())
    version = local.get("/api/health").headers["X-Addon-Version"]
    page.route("**/api/entries/*", lambda route: route.fulfill(
        status=503, json={"detail": "Der Essensplaner ist gerade nicht erreichbar."}, headers={"X-Addon-Version": version}))
    page.unroute("**/api/**")
    page.get_by_role("button", name="Hüfte").click()
    expect(page.locator(".row.measure")).to_contain_text("100,0 cm")


def test_a_sync_that_joins_the_berichts_sending_counts_its_try(page, local):
    """BUG-125: a sync while the Bericht is sending the queue waits for that; its server error counts as one try, so
    an entry the server never takes is still given up some day."""
    entry_before_a_waiting_undo(page, local, (date.today() - timedelta(days=60)).isoformat())
    held = []  # one route for all: a redraw may be sending the entry right now
    page.route("**/api/**", lambda route: held.append(route) if "/api/entries/" in route.request.url else None)
    page.get_by_role("button", name="3 Monate").click()
    put = arrived(page, held)
    wait_for_queue(page, lambda tries: tries == [0, 0])
    back_online(page)  # joins
    page.wait_for_timeout(100)
    assert held == []
    put.fulfill(status=500, json={"detail": "Datenbank gesperrt"})
    wait_for_queue(page, lambda tries: tries == [1, 0])


def test_an_undo_that_waits_keeps_an_edit_made_and_sent_in_another_tab(browser, base_url, local):
    """BUG-074: two tabs share the queue: the other tab edits the day later and sends everything."""
    day = (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day}", json={"value": 85})
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    one, two = context.new_page(), context.new_page()
    for pg in (one, two):
        pg.goto(base_url)
        pg.get_by_role("button", name="Bericht").click()
        pg.wait_for_load_state("networkidle")
        pg.route("**/api/**", lambda route: route.abort())
    save_weight(one, day, 87)
    undo_that_waits(one)
    save_weight(two, day, 88)
    two.unroute("**/api/**")
    back_online(two)
    wait_until_sent(two)
    assert weights(local) == [(day, 88)]
    context.close()


# --- Phase 4: offline (decision 0041) ---------------------------------------------------------------

def pick_day(page, day):
    """Sets the day picker. The page may be drawn again in the background (a change was queued) just as the
    picker is set; a change on the replaced input is lost, so it is set again until the day shows."""
    for _ in range(10):
        page.locator(".period-pick input").evaluate("(el, d) => { el.value = d; el.dispatchEvent(new Event('change', {bubbles: true})); }", day)
        try:
            expect(page.locator(".period-pick input")).to_have_value(day, timeout=1000)
            page.wait_for_timeout(300)  # still there after a late redraw
            if page.locator(".period-pick input").input_value() == day:
                return
        except AssertionError:
            pass
    raise AssertionError(f"day {day} not picked")


def go_offline(page):
    page.wait_for_load_state("networkidle")  # the copy on the phone is loaded
    page.context.set_offline(True)


def test_offline_entry_is_kept_and_sent_later(page, local):
    seed_product(local)
    page.reload()
    go_offline(page)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".status")).to_contain_text("Offline")
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    expect(page.locator(".row.entry")).to_contain_text("60 g")
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    expect(page.locator(".summary")).to_contain_text("222 kcal gegessen")
    expect(page.locator(".wday.on .ring")).to_be_visible()
    assert local.get(f"/api/diary?day={TODAY}").json()["entries"] == []
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".status")).to_have_count(0)
    expect(page.locator(".row.entry .pending")).to_have_count(0)
    assert [e["grams"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == [60]


def test_an_offline_entry_of_a_product_deleted_meanwhile_is_kept(page, local):
    """BUG-017: the product is deleted on another device before the phone is back online: the entry is saved
    with the values the phone has, like an entry whose product was deleted later."""
    p = seed_product(local)
    page.reload()
    go_offline(page)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    assert local.delete(f"/api/products/{p['id']}").status_code == 200
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.entry .pending")).to_have_count(0)
    expect(page.locator(".row.entry")).to_contain_text("60 g")
    expect(page.locator("#toast")).not_to_contain_text("Nicht gespeichert")
    saved = local.get(f"/api/diary?day={TODAY}").json()["entries"]
    assert [(e["name"], e["grams"], e["kcal"], e["product_id"]) for e in saved] == [("Haferflocken", 60, 222, None)]


def test_an_offline_entry_of_an_essensplaner_recipe_deleted_meanwhile_is_kept(page, local, monkeypatch):
    """BUG-043: the Essensplaner recipe is deleted there before the phone is back online: the entry is saved with
    the values the phone has, without the link to the recipe."""
    from test_planner import FakePlanner
    planner = FakePlanner()
    monkeypatch.setattr(state, "planner", planner)
    page.reload()
    page.get_by_role("button", name="Abend eintragen").click()
    page.locator("#dlg").get_by_role("button", name="Rezepte", exact=True).click()
    expect(page.locator("#ar")).to_contain_text("Lasagne")  # the phone has the Essensplaner's recipes
    page.locator("#dlg").get_by_role("button", name="Schließen").click()
    go_offline(page)
    page.get_by_role("button", name="Abend eintragen").click()
    page.locator("#dlg").get_by_role("button", name="Rezepte", exact=True).click()
    page.locator("#ar").get_by_role("button", name="Lasagne").first.click()
    page.locator("#fa").fill("1,5")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    planner.recipes.clear()
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.entry .pending")).to_have_count(0)
    expect(page.locator(".row.entry", has_text="Lasagne")).to_contain_text("1,5 × Portion")
    expect(page.locator("#toast")).not_to_contain_text("Nicht gespeichert")
    saved = local.get(f"/api/diary?day={TODAY}").json()["entries"]
    assert [(e["name"], e["amount"], e["kcal"], e["planner_recipe_id"]) for e in saved] == [("Lasagne", 1.5, 975, None)]


def test_an_entry_answered_with_a_server_error_is_kept_and_sent_again(page, local):
    """Review 2026-12-22 FE-1: a 500 (a locked database) is not a refusal: the entry waits and goes out later."""
    seed_product(local)
    page.reload()
    failed = []
    def once_500(route):
        if route.request.method == "PUT" and not failed:
            failed.append(1)
            return route.fulfill(status=500, body="Internal Server Error")
        return route.fallback()
    page.route("**/api/entries/*", once_500)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    expect(page.locator("#toast")).not_to_contain_text("Nicht gespeichert")
    assert failed and local.get(f"/api/diary?day={TODAY}").json()["entries"] == []
    page.evaluate("window.dispatchEvent(new Event('online'))")  # the next sync
    expect(page.locator(".row.entry .pending")).to_have_count(0)
    assert [e["grams"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == [60]


def test_an_entry_answered_with_a_service_error_of_the_add_on_waits_without_offline(page, local):
    """The add-on's own 502 (the Essensplaner or Open Food Facts not reachable) carries X-Addon-Version: the app
    is not offline, and the entry waits for as long as it takes, without using up its tries (RETRIES = 5)."""
    seed_product(local)
    page.reload()
    failed = []
    def unavailable(route):
        if route.request.method == "PUT" and len(failed) < 6:
            failed.append(1)
            return route.fulfill(status=502, headers={"X-Addon-Version": "0.0.0"},
                                 json={"detail": "Der Essensplaner ist gerade nicht erreichbar."})
        return route.fallback()
    page.route("**/api/entries/*", unavailable)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    with page.expect_response("**/api/entries/*"):
        page.get_by_role("button", name="Eintragen", exact=True).click()
    for _ in range(5):  # as many failed tries as a server error gets before the entry is given up
        with page.expect_response("**/api/entries/*"):
            page.evaluate("window.dispatchEvent(new Event('online'))")
    assert len(failed) == 6
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    expect(page.locator(".status")).not_to_contain_text("Offline")
    expect(page.locator("#toast")).not_to_contain_text("Nicht gespeichert")
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.entry .pending")).to_have_count(0)
    assert [e["grams"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == [60]


def test_a_diary_left_open_overnight_moves_on_to_the_new_day(browser, base_url):
    """Review 2026-12-22 FE-3: the Companion app keeps the page; after midnight it shows the new today, so
    nothing is entered on yesterday by mistake."""
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    page = context.new_page()
    page.clock.install(time=datetime.combine(date.today(), datetime.min.time()) - timedelta(seconds=30))
    page.goto(base_url)
    expect(page.locator(".periodnav")).to_contain_text("Heute")
    page.clock.run_for(60_000)  # past midnight; the check runs every 15 s
    page.get_by_role("button", name="Bericht").click()
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".periodnav")).to_contain_text("Heute")  # not "Gestern"
    context.close()


def test_offline_delete_with_undo_and_unknown_day(page, local):
    p = seed_product(local)
    seed_entry(local, p["id"])
    page.reload()
    go_offline(page)
    page.locator(".row.entry").click()
    page.get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.entry")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.entry")).to_have_count(1)
    pick_day(page, (date.today() - timedelta(days=40)).isoformat())
    expect(page.locator("#app p.off")).to_contain_text("nicht auf dem Handy gespeichert")
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".status")).to_have_count(0)
    assert len(local.get(f"/api/diary?day={TODAY}").json()["entries"]) == 1


def test_offline_overview_of_a_day_not_on_the_phone_says_so(page, local):
    """BUG-019: offline, the Übersicht of a day the phone never loaded shows the Tagebuch's notice, not 0 kcal."""
    p = seed_product(local)
    seed_entry(local, p["id"], day=(date.today() - timedelta(days=40)).isoformat())
    page.reload()
    go_offline(page)
    page.get_by_role("button", name="Übersicht").click()
    expect(page.locator(".gauge")).to_have_count(1)  # today is on the phone
    pick_day(page, (date.today() - timedelta(days=40)).isoformat())
    expect(page.locator("#app p.off")).to_contain_text("Dieser Tag ist nicht auf dem Handy gespeichert")
    expect(page.locator(".gauge")).to_have_count(0)
    expect(page.locator("table.split")).to_have_count(0)
    expect(page.locator(".week-sum")).to_have_count(0)  # no "Gegessen 0 kcal" for a week never loaded
    expect(page.locator("#app")).not_to_contain_text("Deine Woche")


def forget_day(page, day):
    """Takes a day out of the phone's copy, as if it had never been loaded."""
    page.evaluate("""(d) => {
        for (const k of ['fetched', 'entries']) {
            const all = JSON.parse(localStorage['nutrition_tracker.local.' + k] || '{}');
            delete all[d];
            localStorage['nutrition_tracker.local.' + k] = JSON.stringify(all);
        }
    }""", day.isoformat())


def test_offline_overview_week_sums_only_when_the_whole_week_is_on_the_phone(page, local):
    """BUG-019: offline, a week only partly on the phone gives no sums as if complete; online all as before."""
    old = date.today() - timedelta(days=40)
    p = seed_product(local)
    seed_entry(local, p["id"], day=old.isoformat())
    page.reload()
    go_offline(page)
    page.get_by_role("button", name="Übersicht").click()
    expect(page.locator(".week-sum")).to_contain_text("Gegessen")  # this week is on the phone
    first = date.today() - timedelta(days=13)  # the oldest day loaded at start
    if not first.weekday():  # a Monday: its week is all on the phone, so one of its days is taken out (BUG-046)
        forget_day(page, first + timedelta(days=1))
    pick_day(page, first.isoformat())  # its week begins with days the phone never loaded
    expect(page.locator(".gauge")).to_have_count(1)
    expect(page.locator(".week-sum")).to_have_count(0)
    expect(page.locator("table.days")).to_contain_text("–")
    expect(page.locator("#app")).to_contain_text("Nicht alle Tage dieser Woche sind auf dem Handy gespeichert")
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    pick_day(page, old.isoformat())
    expect(page.locator(".week-sum")).to_contain_text("Gegessen")  # online: loaded on the spot
    expect(page.locator(".week-sum")).not_to_contain_text("0 Tage")


def test_offline_days_not_on_the_phone_are_marked_in_the_chart_and_the_strip(page, local):
    """BUG-046: offline, a day of the week that isn't on the phone isn't drawn as a day with nothing eaten."""
    target = date.today() - timedelta(days=7)  # its whole week was loaded at start
    gone = target - timedelta(days=target.weekday()) + timedelta(days=0 if target.weekday() else 1)
    p = seed_product(local)
    for d in (target - timedelta(days=target.weekday()) + timedelta(days=i) for i in range(7)):
        seed_entry(local, p["id"], day=d.isoformat())
    page.reload()
    go_offline(page)
    forget_day(page, gone)
    page.get_by_role("button", name="Übersicht").click()
    pick_day(page, target.isoformat())
    expect(page.locator(".chart .col.missing")).to_have_count(1)
    expect(page.locator(".chart .col").nth(gone.weekday())).to_have_class(re.compile(r"\bmissing\b"))
    expect(page.locator(".wday .ring.missing")).to_have_count(1)
    strip = page.locator(".wday").nth(gone.weekday())
    expect(strip).to_have_attribute("aria-label", re.compile(r": nicht auf dem Handy gespeichert$"))
    expect(page.locator(".wday").nth(target.weekday())).to_have_attribute("aria-label", re.compile(r": 185 kcal$"))
    expect(page.locator('.wday[aria-label$="nichts eingetragen"]')).to_have_count(0)
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".wday .ring.missing")).to_have_count(1)
    expect(page.locator(".wday").nth(gone.weekday())).to_have_attribute("aria-label", re.compile(r": nicht auf dem Handy gespeichert$"))


def test_a_day_older_than_the_phone_keeps_shows_online(page, local):
    """BUG-035: online, a day more than 62 days ago shows its entries in Tagebuch, Übersicht and the copy dialog."""
    old = (date.today() - timedelta(days=70)).isoformat()
    p = seed_product(local)
    seed_entry(local, p["id"], day=old)
    page.reload()
    pick_day(page, old)
    expect(page.locator(".row.entry")).to_have_count(1)
    expect(page.locator("#app p.off")).to_have_count(0)
    page.get_by_role("button", name="Übersicht").click()
    expect(page.locator(".gauge")).to_have_count(1)
    expect(page.locator(".week-sum")).to_contain_text("185 kcal")
    expect(page.locator("#app p.off")).to_have_count(0)
    page.get_by_role("button", name="Tagebuch").click()
    pick_day(page, TODAY)
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    page.locator("#cd").fill(old)
    page.locator("#cd").dispatch_event("change")
    expect(page.locator("#cs")).to_contain_text("Ganzer Tag")


def test_a_day_that_fails_to_load_says_so_not_offline(page, local):
    """BUG-056: a server error while loading a week isn't shown as "nicht auf dem Handy gespeichert" (Home
    Assistant is reachable), but as a day that couldn't be loaded, with the add-on's message; no unhandled
    error (the page fixture fails on one)."""
    old = (date.today() - timedelta(days=40)).isoformat()
    page.wait_for_load_state("networkidle")
    page.route("**/api/entries?*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    pick_day(page, old)
    expect(page.locator("#app")).to_contain_text("Dieser Tag konnte nicht geladen werden: Kaputt")
    expect(page.locator("#app")).not_to_contain_text("nicht auf dem Handy gespeichert.")
    page.get_by_role("button", name="Übersicht").click()
    expect(page.locator("#app")).to_contain_text("Dieser Tag konnte nicht geladen werden: Kaputt")
    expect(page.locator("#app")).not_to_contain_text("nicht auf dem Handy gespeichert.")
    page.get_by_role("button", name="Tagebuch").click()
    pick_day(page, TODAY)
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    page.locator("#cd").fill(old)
    page.locator("#cd").dispatch_event("change")
    expect(page.locator("#cs")).to_contain_text("Dieser Tag konnte nicht geladen werden: Kaputt")


def test_a_week_that_fails_to_load_isnt_called_not_on_the_phone(page, local):
    """BUG-062: online, the days of a partly loaded week that failed to load with a server error aren't
    called "nicht auf dem Handy gespeichert" in the week table's note and the strip's labels."""
    page.wait_for_load_state("networkidle")
    first = date.today() - timedelta(days=13)  # the oldest day loaded at start
    if not first.weekday():  # a Monday: its week is all on the phone, so one of its days is taken out
        forget_day(page, first + timedelta(days=1))
    page.route("**/api/entries?*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    page.get_by_role("button", name="Übersicht").click()
    pick_day(page, first.isoformat())  # its week has days the phone never loaded
    expect(page.locator(".gauge")).to_have_count(1)
    expect(page.locator("table.days")).to_contain_text("–")
    expect(page.locator("#app")).to_contain_text("Nicht alle Tage dieser Woche konnten geladen werden.")
    expect(page.locator("#app")).not_to_contain_text("auf dem Handy gespeichert")
    expect(page.locator('.wday[aria-label$=": konnte nicht geladen werden"]').first).to_be_visible()
    expect(page.locator('.wday[aria-label$="nicht auf dem Handy gespeichert"]')).to_have_count(0)
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator('.wday[aria-label$=": konnte nicht geladen werden"]').first).to_be_visible()
    expect(page.locator('.wday[aria-label$="nicht auf dem Handy gespeichert"]')).to_have_count(0)


def test_a_profile_that_fails_with_a_server_error_isnt_called_offline(page, local):
    """BUG-067: when the profile answers with a server error before the person is confirmed, a day the phone
    never loaded says it couldn't be loaded, with the add-on's message, not "nicht auf dem Handy gespeichert"."""
    page.wait_for_load_state("networkidle")  # the copy on the phone is loaded
    page.route("**/api/profile", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    page.reload()
    page.get_by_role("button", name="Übersicht").click()
    pick_day(page, (date.today() - timedelta(days=40)).isoformat())
    expect(page.locator("#app")).to_contain_text("Dieser Tag konnte nicht geladen werden: Kaputt")
    expect(page.locator("#app")).not_to_contain_text("auf dem Handy gespeichert")
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator("#app")).to_contain_text("Dieser Tag konnte nicht geladen werden: Kaputt")
    expect(page.locator('.wday[aria-label$="nicht auf dem Handy gespeichert"]')).to_have_count(0)


def test_a_page_without_a_copy_shows_the_profiles_server_error(page):
    """BUG-090: a page the phone has no copy of shows the add-on's message when the profile answers with a server
    error before the person is confirmed, not the offline notice."""
    page.wait_for_load_state("networkidle")
    page.route("**/api/profile", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    page.reload()
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".error-state")).to_contain_text("Kaputt")
    expect(page.locator("#app")).not_to_contain_text("nicht erreichbar")


def test_a_server_error_after_an_offline_spell_ends_offline(page, local):
    """BUG-067: a server error proves Home Assistant is reachable again: the status line and the week texts
    leave the offline wording at once, not only after a request that succeeds."""
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())  # out of reach without an "online" event that would sync
    pick_day(page, (date.today() - timedelta(days=40)).isoformat())
    expect(page.locator(".status")).to_contain_text("Offline")
    expect(page.locator("#app p.off")).to_contain_text("nicht auf dem Handy gespeichert")
    page.unroute("**/api/**")
    page.route("**/api/**", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    pick_day(page, (date.today() - timedelta(days=50)).isoformat())
    expect(page.locator("#app")).to_contain_text("Dieser Tag konnte nicht geladen werden: Kaputt")
    expect(page.locator(".status")).to_have_count(0)
    expect(page.locator('.wday[aria-label$=": konnte nicht geladen werden"]').first).to_be_visible()
    expect(page.locator('.wday[aria-label$="nicht auf dem Handy gespeichert"]')).to_have_count(0)


def test_a_waiting_change_answered_with_a_server_error_ends_offline(page, local):
    """BUG-091: back in reach, the waiting entry is answered with a server error: Home Assistant is reachable, so
    the status line stops saying „Offline“; the entry stays marked as waiting."""
    seed_product(local)
    page.reload()
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())  # out of reach without an "online" event that would sync
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".status")).to_contain_text("Offline")
    page.wait_for_timeout(300)  # the redraw for „Offline“ has asked for the day too
    # Only the entry is answered: a redraw's answer for the day would end „Offline“ as well, without the fix.
    page.route("**/api/**", lambda route: None)
    page.route("**/api/entries/*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    with page.expect_response("**/api/entries/*"):
        page.evaluate("window.dispatchEvent(new Event('online'))")  # the next sync
    expect(page.locator(".status")).not_to_contain_text("Offline")
    expect(page.locator(".row.entry .pending")).to_have_count(1)


def test_an_answer_that_cannot_be_read_does_not_end_offline(page, local):
    """BUG-067: an answer without a readable body (a cut connection, a captive portal's page) doesn't prove Home
    Assistant is reachable: the status line stays, and an unloaded day still speaks of the phone."""
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())
    pick_day(page, (date.today() - timedelta(days=40)).isoformat())
    expect(page.locator(".status")).to_contain_text("Offline")
    page.unroute("**/api/**")
    page.route("**/api/**", lambda route: route.fulfill(status=200, content_type="text/html", body="<html>Anmelden</html>"))
    with page.expect_response("**/api/entries?*"):
        pick_day(page, (date.today() - timedelta(days=50)).isoformat())
    page.wait_for_timeout(300)  # a redraw after the answer would take the line away
    expect(page.locator(".status")).to_contain_text("Offline")
    page.reload()  # the person isn't confirmed now: the profile's answer can't be read either
    pick_day(page, (date.today() - timedelta(days=50)).isoformat())
    expect(page.locator("#app p.off")).to_contain_text("Dieser Tag ist nicht auf dem Handy gespeichert")
    expect(page.locator("#app")).not_to_contain_text("Dieser Tag konnte nicht geladen werden")


def test_a_connection_lost_while_an_answer_is_read_is_offline(page, local):
    """BUG-099: the day speaks of the phone, the status line of „Offline“, and a waiting change isn't given up after
    5 tries that all lost the connection in the answer."""
    seed_product(local)
    page.reload()
    page.wait_for_load_state("networkidle")
    with cut_answers("/api/"):
        pick_day(page, (date.today() - timedelta(days=40)).isoformat())
        expect(page.locator(".status")).to_contain_text("Offline")
        expect(page.locator("#app p.off")).to_contain_text("Dieser Tag ist nicht auf dem Handy gespeichert")
        pick_day(page, TODAY)
        page.get_by_role("button", name="Frühstück eintragen").click()
        page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
        page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
        with page.expect_response(lambda r: r.request.method == "PUT"):
            page.get_by_role("button", name="Eintragen", exact=True).click()
        for _ in range(6):
            page.evaluate("import('./js/store.js').then((store) => store.flush())")
        expect(page.locator(".row.entry .pending")).to_have_count(1)
        assert [op.get("tries") for op in page.evaluate("import('./js/store.js').then((store) => store.queue())")] == [None]
    page.evaluate("import('./js/store.js').then((store) => store.sync())")
    expect(page.locator(".status")).to_have_count(0)
    assert [e["name"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == ["Haferflocken"]


def test_a_failed_load_at_start_still_sends_the_waiting_changes(page, local):
    """BUG-056: a server error in the start's loading doesn't skip the sync that sends waiting changes."""
    seed_product(local)
    page.reload()
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())  # out of reach without an "online" event that would send it
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    with page.expect_event("requestfailed", predicate=lambda r: r.method == "PUT"):  # its sending failed
        page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    page.unroute("**/api/**")
    assert local.get(f"/api/diary?day={TODAY}").json()["entries"] == []
    page.route("**/api/entries?*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    page.reload()
    expect(page.locator(".row.entry")).to_have_count(1)
    expect(page.locator(".row.entry .pending")).to_have_count(0, timeout=5000)  # not only at the 15 s tick
    assert [e["grams"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == [60]


def test_offline_change_of_an_entry_changed_elsewhere_is_refused(page, local):
    p = seed_product(local)
    seed_entry(local, p["id"], amount=50)
    e = local.get(f"/api/diary?day={TODAY}").json()["entries"][0]
    page.reload()
    go_offline(page)
    page.locator(".row.entry").click()
    page.locator("#fa").fill("80")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.entry")).to_contain_text("80 g")
    # Meanwhile, on another phone: 120 g.
    r = local.put(f"/api/entries/{e['id']}", json={"day": TODAY, "time": "08:00", "product_id": p["id"], "amount": 120, "base": e["updated"]})
    assert r.status_code == 200
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Der Eintrag wurde inzwischen auf einem anderen Gerät geändert.")
    expect(page.locator(".row.entry")).to_contain_text("120 g")  # the newer change, not the old one from this phone
    assert [x["grams"] for x in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == [120]


def test_a_failed_reload_after_a_refused_change_is_no_stray_error(page, local):
    """BUG-061: when the days of a refused change can't be loaded again (a server error), the refusal is
    still shown and nothing ends as an unhandled error with a toast of its own (the page fixture fails on one)."""
    p = seed_product(local)
    seed_entry(local, p["id"], amount=50)
    e = local.get(f"/api/diary?day={TODAY}").json()["entries"][0]
    page.reload()
    go_offline(page)
    page.locator(".row.entry").click()
    page.locator("#fa").fill("80")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.entry")).to_contain_text("80 g")
    r = local.put(f"/api/entries/{e['id']}", json={"day": TODAY, "time": "08:00", "product_id": p["id"], "amount": 120, "base": e["updated"]})
    assert r.status_code == 200
    page.route("**/api/entries?*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    page.context.set_offline(False)
    with page.expect_response(lambda res: "/api/entries?" in res.url and res.status == 500):
        page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Der Eintrag wurde inzwischen auf einem anderen Gerät geändert.")
    page.wait_for_timeout(300)
    expect(page.locator("#toast")).not_to_contain_text("Kaputt")


def test_a_failed_refresh_behind_the_copy_is_no_stray_error(page, local):
    """BUG-061: Produkte shows the copy on the phone when refreshing it fails with a server error; the error
    is logged, not shown as a toast nor left unhandled (the page fixture fails on one)."""
    seed_product(local)
    page.reload()
    open_products(page)
    expect(page.locator("#app")).to_contain_text("Haferflocken")
    page.get_by_role("button", name="Übersicht").click()
    page.route("**/api/products", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    with page.expect_response(lambda res: res.url.endswith("/api/products") and res.status == 500):
        open_products(page)
    expect(page.locator("#app")).to_contain_text("Haferflocken")
    page.wait_for_timeout(300)
    expect(page.locator("#toast")).not_to_contain_text("Kaputt")


def test_unknown_barcode_offline_is_entered_later(page, local, monkeypatch):
    draft = {"ean": "40084060", "name": "Vollmilch", "brand": None, "quantity": None, "package_grams": None,
             "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
             **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(draft))
    go_offline(page)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    page.locator("#se").fill("40084060")
    page.locator("#dlg").get_by_role("button", name="Suchen").click()
    page.locator("#pa").fill("250")
    page.locator("#fs").select_option("morning")
    page.get_by_role("button", name="Merken").click()
    expect(page.locator(".row.parked")).to_contain_text("EAN 40084060")
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.parked")).to_have_count(0)
    expect(page.locator(".row.entry")).to_contain_text("Vollmilch")
    expect(page.locator(".summary")).to_contain_text("160 kcal gegessen")


def test_after_an_offline_reload_the_queue_goes_out_at_once_and_a_parked_barcode_is_looked_up_once(page, local, monkeypatch):
    """BUG-057: after a reload without connection, the first contact names the person and the queue goes out
    at once; the parked barcode is looked up once, though several reads asked whose phone it is."""
    draft = {"ean": "40084060", "name": "Vollmilch", "brand": None, "quantity": None, "package_grams": None,
             "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
             **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(draft))
    seed_product(local)
    page.reload()
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())  # Home Assistant out of reach, the page still loads
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    page.locator("#se").fill("40084060")
    page.locator("#dlg").get_by_role("button", name="Suchen").click()
    page.locator("#pa").fill("250")
    page.locator("#fs").select_option("morning")
    page.get_by_role("button", name="Merken").click()
    expect(page.locator(".row.parked")).to_contain_text("EAN 40084060")
    expect(page.locator("#dlg")).to_be_hidden()
    page.wait_for_timeout(300)  # the sheet's history entry is gone: a reload during that step is aborted
    page.reload()
    expect(page.locator(".row.parked")).to_contain_text("EAN 40084060")
    lookups = []
    page.on("request", lambda r: lookups.append(r.url) if r.method == "POST" and r.url.endswith("/api/products/off") else None)
    page.unroute("**/api/**")
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.entry .pending")).to_have_count(0, timeout=5000)
    expect(page.locator(".row.parked")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    assert len(lookups) == 1
    assert sorted(e["grams"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]) == [60, 250]


def park_barcode(page, ean="40084060"):
    go_offline(page)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    page.locator("#se").fill(ean)
    page.locator("#dlg").get_by_role("button", name="Suchen").click()
    page.locator("#pa").fill("250")
    page.locator("#fs").select_option("morning")
    page.get_by_role("button", name="Merken").click()
    expect(page.locator(".row.parked")).to_contain_text("Wird ergänzt, sobald Home Assistant erreichbar ist")


def sync_parked(page):
    """Goes online, waits for the lookup of the parked barcode and returns whether the phone marked it unknown."""
    with page.expect_response("**/api/products/off"):
        page.context.set_offline(False)  # the browser's own event may start the lookup already
        page.evaluate("window.dispatchEvent(new Event('online'))")
    page.wait_for_load_state("networkidle")
    return [x.get("unknown", False) for x in page.evaluate("JSON.parse(localStorage['nutrition_tracker.local.parked'])")]


def test_a_parked_barcode_waits_while_open_food_facts_is_busy_or_failing(page, local, monkeypatch):
    """BUG-018: a 429 (the add-on's Open Food Facts limit a minute) or a server error is not "not found": the
    barcode keeps waiting and is entered with a later sync."""
    draft = {"ean": "40084060", "name": "Vollmilch", "brand": None, "quantity": None, "package_grams": None,
             "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
             **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    def busy(ean):
        raise products.Busy("Open Food Facts erlaubt nur wenige Abfragen pro Minute.")
    monkeypatch.setattr(products, "lookup_off", busy)
    park_barcode(page)
    assert sync_parked(page) == [False]
    expect(page.locator(".row.parked")).to_contain_text("Wird ergänzt, sobald Home Assistant erreichbar ist")
    page.route("**/api/products/off", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    assert sync_parked(page) == [False]
    expect(page.locator(".row.parked")).to_contain_text("Wird ergänzt, sobald Home Assistant erreichbar ist")
    page.unroute("**/api/products/off")
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(draft))
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.parked")).to_have_count(0)
    expect(page.locator(".row.entry")).to_contain_text("Vollmilch")


def test_a_parked_barcode_open_food_facts_does_not_know_is_marked_not_found(page, local, monkeypatch):
    monkeypatch.setattr(products, "lookup_off", lambda ean: None)
    park_barcode(page)
    assert sync_parked(page) == [True]
    expect(page.locator(".row.parked")).to_contain_text("Nicht gefunden: antippen zum Anlegen")


def test_a_parked_barcode_with_unusable_data_is_marked_not_found_and_the_next_is_entered(page, local, monkeypatch):
    """BUG-037: Open Food Facts data that can't be stored is final for that barcode: it is marked unknown and
    the next parked barcode is still looked up and entered."""
    good = {"ean": "4006040000013", "name": "Vollmilch", "brand": None, "quantity": None, "package_grams": None,
            "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
            **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    monkeypatch.setattr(products, "lookup_off",
                        lambda ean: {**good, "ean": ean, "name": "Kaputt", "kcal": 1100} if ean == "40084060" else dict(good))
    park_barcode(page, "40084060")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    page.locator("#se").fill("4006040000013")
    page.locator("#dlg").get_by_role("button", name="Suchen").click()
    page.locator("#pa").fill("250")
    page.locator("#fs").select_option("morning")
    page.get_by_role("button", name="Merken").click()
    expect(page.locator(".row.parked")).to_have_count(2)
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.entry:not(.parked)")).to_contain_text("Vollmilch")
    expect(page.locator(".row.parked")).to_have_count(1)
    expect(page.locator(".row.parked")).to_contain_text("Nicht gefunden: antippen zum Anlegen")


@pytest.mark.parametrize("width", [390, 320])
def test_a_parked_barcode_whose_product_has_no_kcal_waits_for_them(page, local, width):
    """BUG-153: the product was saved without kcal meanwhile: the barcode stays in the Tagebuch and says so. A tap leads
    to the product; with its kcal it is entered with the parked amount and time."""
    page.set_viewport_size({"width": width, "height": 820})
    park_barcode(page)
    at = page.locator(".row.parked .note").first.text_content().split(" · ")[-1]
    seed_product(local, "Brot", kcal=None, protein=None, carbs=None, fat=None, ean="40084060")
    assert sync_parked(page) == [False]
    row = page.locator(".row.parked")
    expect(row).to_contain_text("Brot")
    expect(row).to_contain_text("Ohne kcal: ergänzen")
    expect(page.locator("#toast")).not_to_contain_text("Nicht gespeichert")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert row.locator(".note").last.evaluate("(el) => el.offsetHeight < 1.9 * parseFloat(getComputedStyle(el).fontSize)")  # one line
    with page.expect_response("**/api/products/off"):  # each later sync looks again
        back_online(page)
    expect(row).to_have_count(1)
    row.click()
    expect(page.locator("#dlg")).to_contain_text("Für „Brot“ sind keine kcal bekannt.")
    assert page.locator("#dlg").evaluate("(el) => el.scrollWidth <= el.clientWidth")
    page.locator("#dlg").get_by_role("button", name="Produkt bearbeiten").click()
    page.locator("#dlg").get_by_role("button", name="Speichern").click()  # still without
    expect(page.locator("#toast")).to_contain_text("„Brot“ hat noch keine kcal und ist nicht eingetragen")
    expect(row).to_contain_text("Ohne kcal: ergänzen")
    row.click()
    page.locator("#dlg").get_by_role("button", name="Produkt bearbeiten").click()
    page.locator("#pv-kcal").fill("250")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast")).to_contain_text("Brot eingetragen")
    expect(row).to_have_count(0)
    wait_until_sent(page)
    [e] = local.get(f"/api/diary?day={TODAY}").json()["entries"]
    assert (e["name"], e["grams"], e["kcal"], e["slot"], e["time"]) == ("Brot", 250, 625, "morning", at)


def test_a_parked_barcode_is_entered_once_someone_adds_the_kcal(page, local):
    """BUG-153: the kcal can also come from someone else: the next sync enters it."""
    park_barcode(page)
    body = {"name": "Brot", "ean": "40084060"}
    product = local.post("/api/products", json=body).json()
    sync_parked(page)
    expect(page.locator(".row.parked")).to_contain_text("Ohne kcal: ergänzen")
    assert local.put(f"/api/products/{product['id']}", json={**body, "kcal": 250}).status_code == 200
    back_online(page)
    expect(page.locator(".row.parked")).to_have_count(0)
    expect(page.locator(".row.entry")).to_contain_text("250 g")
    wait_until_sent(page)
    assert entries(local) == [("Brot", 250)]


def test_an_unknown_barcode_created_without_kcal_stays_parked(page, local, monkeypatch):
    """BUG-153: „Nicht gefunden: antippen zum Anlegen“, then the product is saved without kcal: nothing is refused, the
    barcode stays with the reason."""
    monkeypatch.setattr(products, "lookup_off", lambda ean: None)
    park_barcode(page)
    assert sync_parked(page) == [True]
    page.locator(".row.parked").click()
    page.get_by_role("button", name="Von Hand").click()
    page.locator("#pn").fill("Brot")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.parked")).to_contain_text("Ohne kcal: ergänzen")
    expect(page.locator("#toast")).to_contain_text("„Brot“ hat noch keine kcal und ist nicht eingetragen")
    assert entries(local) == []


def five_server_errors(page):
    """Five lookups of the parked barcode in a row that end with a server error. Counted, as one sync can look it up
    twice (the browser's own event and this one) and an unknown barcode isn't looked up any more."""
    failed = []

    def fail(route):
        failed.append(route)
        route.fulfill(status=500, json={"detail": "Datenbank gesperrt"})
    page.route("**/api/products/off", fail)
    page.context.set_offline(False)
    deadline = time.monotonic() + 20
    while len(failed) < 5:
        assert time.monotonic() < deadline, f"{len(failed)} of 5 lookups"
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_timeout(50)
    page.wait_for_load_state("networkidle")
    page.unroute("**/api/products/off")


def test_a_parked_barcode_waiting_for_kcal_survives_server_errors(page, local, monkeypatch):
    """BUG-153: its product is known, so server errors don't make it „Nicht gefunden“ and it is still looked up; only
    when the product is gone and Open Food Facts doesn't know it, it is."""
    monkeypatch.setattr(products, "lookup_off", lambda ean: None)
    park_barcode(page)
    product = local.post("/api/products", json={"name": "Brot", "ean": "40084060"}).json()
    sync_parked(page)
    row = page.locator(".row.parked")
    expect(row).to_contain_text("Ohne kcal: ergänzen")
    five_server_errors(page)
    expect(row).to_contain_text("Ohne kcal: ergänzen")
    expect(row).to_contain_text("Brot")
    local.delete(f"/api/products/{product['id']}")
    assert sync_parked(page) == [True]
    expect(row).to_contain_text("Nicht gefunden: antippen zum Anlegen")


@pytest.mark.parametrize("kcal", [250, None])
def test_an_unknown_barcode_someone_else_saved_meanwhile_goes_on_with_that_product(page, local, kcal):
    """BUG-153: given up after server errors, while someone else saved the product: a tap doesn't ask to create it,
    which the server would refuse."""
    park_barcode(page)
    five_server_errors(page)
    row = page.locator(".row.parked")
    expect(row).to_contain_text("Nicht gefunden: antippen zum Anlegen")
    seed_product(local, "Brot", kcal=kcal, ean="40084060")
    row.click()
    if kcal is None:
        expect(row).to_contain_text("Ohne kcal: ergänzen")
        expect(page.locator("#dlg")).not_to_be_visible()
        return
    expect(page.locator("#toast")).to_contain_text("Brot eingetragen")
    expect(row).to_have_count(0)
    wait_until_sent(page)
    assert entries(local) == [("Brot", 250)]


class HeldLookups:
    """Keeps the lookups of parked barcodes (POST api/products/off) waiting until the test lets them go."""
    def __init__(self, context):
        self.held, self.eans = [], []
        context.route("**/api/products/off", self._hold)

    def _hold(self, route):
        self.eans.append(route.request.post_data_json["ean"])
        self.held.append(route)

    def wait(self, page, count=1):
        deadline = time.monotonic() + 10
        while len(self.held) < count:
            assert time.monotonic() < deadline, f"{len(self.held)} of {count} lookups"
            page.wait_for_timeout(20)

    def go(self):
        self.held.pop(0).continue_()


def stub_milk(monkeypatch):
    draft = {"name": "Vollmilch", "brand": None, "quantity": None, "package_grams": None,
             "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
             **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    monkeypatch.setattr(products, "lookup_off", lambda ean: {**draft, "ean": ean})


def back_online(*pages):
    for pg in pages:
        pg.evaluate("window.dispatchEvent(new Event('online'))")


def test_syncs_at_once_look_up_a_parked_barcode_once(page, local, monkeypatch):
    """BUG-075: syncs started while a parked barcode is being looked up don't look it up again."""
    stub_milk(monkeypatch)
    lookups = HeldLookups(page.context)
    park_barcode(page)
    page.context.set_offline(False)
    back_online(page)
    lookups.wait(page)
    back_online(page, page)  # nothing to send and online: these get to the parked barcodes at once
    page.wait_for_timeout(500)
    assert lookups.eans == ["40084060"]
    lookups.go()
    expect(page.locator(".row.parked")).to_have_count(0)
    expect(page.locator(ENTRY)).to_contain_text("Vollmilch")
    assert lookups.eans == ["40084060"]


@pytest.fixture
def two_tabs(browser, base_url):
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    tabs = [context.new_page(), context.new_page()]
    errors = []
    for pg in tabs:
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url)
        pg.wait_for_load_state("networkidle")
    yield tabs
    context.close()
    assert errors == [], f"JavaScript errors: {errors}"


def test_two_tabs_look_up_a_parked_barcode_once(two_tabs, local, monkeypatch):
    """BUG-075: while one tab looks up the parked barcodes the other doesn't, still sends its changes, and
    shows the entries afterwards."""
    stub_milk(monkeypatch)
    one, two = two_tabs
    lookups = HeldLookups(one.context)
    park_barcode(one)
    one.evaluate("""() => {
      const key = 'nutrition_tracker.local.parked';
      const [x] = JSON.parse(localStorage[key]);
      localStorage[key] = JSON.stringify([x, { ...x, id: crypto.randomUUID(), ean: '4006040000013' }]);
    }""")
    one.context.set_offline(False)
    back_online(one, two)
    lookups.wait(one)
    back_online(one, two)
    one.wait_for_timeout(500)
    assert lookups.eans == ["40084060"]
    for n, pg in enumerate((one, two)):  # a slow lookup holds back the changes of neither tab
        with pg.expect_response(lambda r: "/api/measurements/" in r.url, timeout=5000) as sent:
            pg.evaluate("""async ([day, value]) => {
              (await import('./js/store.js')).change({ path: 'measurements/weight/' + day, method: 'PUT', body: { value } });
            }""", [(date.today() - timedelta(days=n)).isoformat(), 80 + n])
        assert sent.value.ok
    lookups.go()
    lookups.wait(one)
    lookups.go()
    for pg in (one, two):
        expect(pg.locator(".row.parked")).to_have_count(0)
        expect(pg.locator(ENTRY)).to_have_count(2)
        expect(pg.locator(".row.entry .pending")).to_have_count(0)
    assert lookups.eans == ["40084060", "4006040000013"]
    assert [e["grams"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]] == [250, 250]


def test_two_tabs_count_a_failed_lookup_once(two_tabs, local):
    """BUG-075: the tab that waited doesn't try again what just failed in the other one."""
    one, two = two_tabs
    lookups = HeldLookups(one.context)
    park_barcode(one)
    one.context.set_offline(False)
    back_online(one, two)
    lookups.wait(one)
    back_online(one, two)
    one.wait_for_timeout(500)
    for route in lookups.held:
        route.fulfill(status=500, body="Internal Server Error")
    one.wait_for_timeout(500)
    assert lookups.eans == ["40084060"]
    assert [x["tries"] for x in one.evaluate("JSON.parse(localStorage['nutrition_tracker.local.parked'])")] == [1]


def test_two_tabs_without_web_locks_enter_a_parked_barcode_once(browser, base_url, local, monkeypatch):
    """BUG-075: over plain HTTP there are no Web Locks, so both tabs may look a barcode up, but the one
    answered second finds it entered already and doesn't queue it again."""
    stub_milk(monkeypatch)
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    context.add_init_script("Object.defineProperty(navigator, 'locks', { value: undefined })")
    one, two = context.new_page(), context.new_page()
    for pg in (one, two):
        pg.goto(base_url)
        pg.wait_for_load_state("networkidle")
    lookups = HeldLookups(context)
    puts = []
    context.on("request", lambda r: puts.append(r.url) if r.method == "PUT" and "/api/entries/" in r.url else None)
    park_barcode(one)
    context.set_offline(False)
    back_online(one, two)
    lookups.wait(one, 2)
    lookups.go()
    deadline = time.monotonic() + 10
    while one.evaluate("JSON.parse(localStorage['nutrition_tracker.local.parked']).length"):
        assert time.monotonic() < deadline
        one.wait_for_timeout(20)
    with context.expect_event("response", predicate=lambda r: r.url.endswith("/api/products/off")):
        lookups.go()
    for pg in (one, two):
        expect(pg.locator(".row.parked")).to_have_count(0)
        expect(pg.locator(ENTRY)).to_have_count(1)
    one.wait_for_timeout(300)
    assert len(puts) == 1
    context.close()


# --- The phone's storage is full (BUG-105) ----------------------------------------------------------

STORAGE_FULL = "Der Speicher auf dem Handy ist voll"
# As browsers do it: a value that is no longer than the one before always fits.
FILL_STORAGE = """(spare) => {
  const set = Storage.prototype.setItem;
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
    page.wait_for_load_state("networkidle")
    page.evaluate(FILL_STORAGE, spare)


def no_connection(page):
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.abort())  # Home Assistant out of reach, the page still loads


def connection_back(page):
    page.unroute("**/api/**")
    back_online(page)


def sent_changes(page, faked=False):
    """The changes the page sends from now on, as (path, body). A sync (the 15 s tick, a redraw) may be sending one at
    this moment, whose request the page didn't report any more: it counts once it is answered. A try that a route of the
    test ends doesn't count, as the change is sent again later: aborted, or, unless faked, answered by the route
    (BUG-155, BUG-182, BUG-204)."""
    tries, out = [], []

    def count(r, counts):
        if not (r.method in ("PUT", "DELETE") or r.url.endswith("/bulk")) or counts == (r in tries):
            return
        tries.append(r) if counts else tries.remove(r)
        out[:] = [(t.url.split("/api/")[1], t.post_data_json) for t in tries]
    page.on("request", lambda r: count(r, True))
    page.on("requestfailed", lambda r: count(r, r in tries and r.failure != "net::ERR_FAILED"))  # what route.abort() gives
    page.on("response", lambda r: count(r.request, faked or "server" in r.headers))  # uvicorn's; a route's answer has none
    return out


def stored(page, key):
    return page.evaluate("(k) => JSON.parse(localStorage['nutrition_tracker.local.' + k] || 'null')", key)


def enter_oats(page, amount=60):
    open_oats(page)
    page.locator("#fa").fill(str(amount))
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#dlg")).not_to_be_visible()


def scan_unknown(page):
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    page.locator("#se").fill("40084060")
    page.locator("#dlg").get_by_role("button", name="Suchen").click()
    page.locator("#pa").fill("250")
    page.locator("#fs").select_option("morning")
    page.get_by_role("button", name="Merken").click()
    expect(page.locator("#dlg")).not_to_be_visible()


def entries(local):
    return [(e["name"], e["grams"]) for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]]


# What is changed: opens its page, makes the change; the row that shows it, the success toast, what the server has then.
CHANGES = {
    "weight": ("Bericht", lambda page: save_weight(page, TODAY, 85), ".row.measure", "Gewicht gespeichert",
               lambda local: weights(local) == [(TODAY, 85)]),
    "entry": ("Tagebuch", enter_oats, ".row.entry:not(.parked)", "Haferflocken eingetragen", lambda local: entries(local) == [("Haferflocken", 60)]),
    "barcode": ("Tagebuch", scan_unknown, ".row.parked", "Gemerkt, wird mit Verbindung eingetragen",
                lambda local: entries(local) == [("Vollmilch", 250)]),
}


def open_for_change(page, local, monkeypatch, kind):
    """Opens the page of a change with its copies on the phone, the connection and the storage as usual."""
    stub_milk(monkeypatch)
    seed_product(local)
    page.reload()
    page.wait_for_load_state("networkidle")
    tab, change, row, message, on_server = CHANGES[kind]
    page.get_by_role("button", name=tab).click()
    page.wait_for_load_state("networkidle")
    return change, page.locator(row), message, on_server


@pytest.mark.parametrize("kind", ["weight", "entry"])
def test_with_a_full_storage_a_change_is_sent(page, local, monkeypatch, kind):
    """BUG-105: with a connection the change is on the server and the success toast is true, also when nothing at all
    can be stored; the page shows it as sent, and it goes out once."""
    change, row, message, on_server = open_for_change(page, local, monkeypatch, kind)
    fill_storage(page)
    sent = sent_changes(page)
    change(page)
    expect(page.locator("#toast")).to_contain_text(message)
    assert on_server(local), "the toast says it is saved, but the server doesn't have it"
    expect(page.locator("#toast")).not_to_contain_text(STORAGE_FULL)
    page.wait_for_load_state("networkidle")
    expect(row).to_have_count(1)
    expect(row.locator(".pending")).to_have_count(0)
    expect(page.locator(".status")).to_have_count(0)
    page.wait_for_timeout(300)
    assert len(sent) == 1


def test_with_a_full_storage_an_entry_can_be_changed_again(page, local, monkeypatch):
    """BUG-105: the phone's copy of the days goes on in the page: the state the next change starts from is right, so
    the server doesn't take it for a change from another device; other days load as well."""
    p = seed_product(local)
    yesterday = (date.today() - timedelta(days=30)).isoformat()
    seed_entry(local, p["id"], day=yesterday, amount=20)
    change, row, _, _ = open_for_change(page, local, monkeypatch, "entry")
    fill_storage(page)
    change(page)
    expect(row).to_contain_text("60 g")
    for amount in (70, 80):
        row.click()
        page.locator("#fa").fill(str(amount))
        with page.expect_response(lambda r: r.request.method == "PUT" and "/api/entries/" in r.url):
            page.get_by_role("button", name="Speichern").click()
        expect(page.locator("#toast")).to_contain_text("Gespeichert")
        expect(row).to_contain_text(f"{amount} g")
        page.wait_for_load_state("networkidle")
    assert entries(local) == [("Haferflocken", 80)]
    pick_day(page, yesterday)
    expect(row).to_contain_text("20 g")
    expect(page.locator("#app")).not_to_contain_text("nicht auf dem Handy gespeichert")


@pytest.mark.parametrize("kind", ["weight", "entry", "barcode"])
def test_a_full_storage_makes_room_for_a_change(page, local, monkeypatch, kind):
    """BUG-105: the copies Home Assistant can send again make room: offline the change is stored, waits over a reload
    and goes out later. Another person's waiting changes stay, and the page keeps its copies until it is closed."""
    change, row, message, on_server = open_for_change(page, local, monkeypatch, kind)
    theirs = json.dumps([{"id": "b1", "req": {"path": f"measurements/hip/{TODAY}", "method": "PUT", "body": {"value": 90}},
                          "effects": [], "owner": "u-ben"}])
    page.evaluate("(q) => { localStorage['nutrition_tracker.u-ben.queue'] = q; }", theirs)
    no_connection(page)
    fill_storage(page, 0)
    change(page)
    expect(page.locator("#toast")).to_contain_text(message)
    expect(page.locator("#toast")).not_to_contain_text(STORAGE_FULL)
    expect(page.locator(".status")).to_contain_text("Einträge werden auf dem Handy gespeichert.")
    assert len(stored(page, "parked" if kind == "barcode" else "queue") or []) == 1, "the change isn't on the phone"
    page.get_by_role("button", name="Tagebuch").click()
    open_oats(page)  # the search still finds what was on the phone
    page.get_by_role("button", name="Abbrechen").click()
    expect(page.locator("#dlg")).not_to_be_visible()
    page.wait_for_timeout(300)  # the sheet's history entry is gone: a reload during that step is aborted
    page.reload()
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    connection_back(page)
    expect(page.locator(".status")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    assert on_server(local)
    assert not stored(page, "queue") and not stored(page, "parked")
    assert page.evaluate("localStorage['nutrition_tracker.u-ben.queue']") == theirs


def test_the_days_make_room_for_a_change_when_the_cached_reads_are_not_enough(page, local):
    """BUG-105: the days leave the storage for a change, too, but not the page."""
    p = seed_product(local)
    seed_entry(local, p["id"])
    page.reload()
    no_connection(page)
    page.evaluate("Object.keys(localStorage).filter((k) => k.includes('.get:')).forEach((k) => localStorage.removeItem(k))")
    fill_storage(page, 0)
    page.locator(".row.entry").click()
    page.locator("#fa").fill("80")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast")).to_have_text("Gespeichert")
    expect(page.locator(".row.entry")).to_contain_text("80 g")
    assert len(stored(page, "queue") or []) == 1 and stored(page, "entries") is None
    connection_back(page)
    expect(page.locator(".status")).to_have_count(0)
    expect(page.locator(".row.entry .pending")).to_have_count(0)
    assert entries(local) == [("Haferflocken", 80)]


def test_a_day_whose_entries_did_not_fit_is_not_shown_as_empty_later(page, local):
    """BUG-105: a day loaded with the storage nearly full shows, and after a reload without connection it is „nicht auf
    dem Handy gespeichert“, not a day with nothing eaten."""
    p = seed_product(local)
    day = (date.today() - timedelta(days=30)).isoformat()
    for n in range(4):
        seed_entry(local, p["id"], day=day, amount=20 + n)
    page.reload()
    fill_storage(page, 500)  # the list of the known days fits, the entries don't
    pick_day(page, day)
    expect(page.locator(".row.entry")).to_have_count(4)
    no_connection(page)
    page.reload()
    pick_day(page, day)
    expect(page.locator("#app")).to_contain_text("nicht auf dem Handy gespeichert")


@pytest.mark.parametrize("kind", ["weight", "entry", "barcode"])
def test_a_change_only_the_page_has_says_so_and_is_sent_later(page, local, monkeypatch, kind):
    """BUG-105: without connection and without any room the change stays in the page: the toast and the status line say
    that it is kept only until the app is closed; back online it goes out once."""
    change, row, message, on_server = open_for_change(page, local, monkeypatch, kind)
    no_connection(page)
    fill_storage(page)
    change(page)
    expect(page.locator("#toast")).to_contain_text(
        f"{message}. {STORAGE_FULL}: Die Änderung bleibt nur erhalten, bis die App geschlossen wird.")
    expect(page.locator(".status")).to_contain_text(f"{STORAGE_FULL}: Neue Änderungen bleiben nur, bis die App geschlossen wird.")
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    expect(row).to_have_count(1)
    if kind != "barcode":
        expect(row.locator(".pending")).to_have_count(1)
        expect(page.locator("#toast").get_by_role("button", name="Rückgängig")).to_be_visible()
    sent = sent_changes(page)
    connection_back(page)
    expect(page.locator(".status")).to_have_count(0)
    expect(page.locator(".row .pending")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert on_server(local)
    assert len(sent) == 1


def test_the_note_of_the_full_storage_follows_a_message_with_a_dot(page, local):
    """BUG-105: a date ends with a dot already („Sa., 2.1.“)."""
    p = seed_product(local)
    seed_entry(local, p["id"])
    page.reload()
    no_connection(page)
    fill_storage(page)
    copy = refused_copy(page)
    page.locator("#bd").fill((date.today() + timedelta(days=3)).isoformat())
    copy.click()
    expect(page.locator("#toast")).to_contain_text(re.compile(rf"^1 kopiert nach .*\d\. {STORAGE_FULL}: "))


@pytest.mark.parametrize("stored_before", [False, True], ids=["only in the page", "stored before"])
def test_undo_of_changes_only_the_page_has(page, local, stored_before):
    """BUG-105: „Rückgängig“ works for a change that is only in the page, also where it has to wait for the answer (a
    day before the shown period); so does the waiting undo of a stored change, if only the undo doesn't fit."""
    before_period = (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{before_period}", json={"value": 85})
    local.put(f"/api/measurements/weight/{TODAY}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    no_connection(page)
    if not stored_before:
        fill_storage(page)
    save_weight(page, before_period, 87)
    expect(page.locator("#toast")).to_contain_text("Gewicht gespeichert" + ("" if stored_before else f". {STORAGE_FULL}"))
    if stored_before:
        fill_storage(page)
    undo_that_waits(page)
    expect(page.locator(".status")).to_contain_text(STORAGE_FULL)
    save_weight(page, TODAY, 88)
    expect(page.locator(".row.measure")).to_contain_text("88,0 kg")
    expect(page.locator("#toast")).to_contain_text(STORAGE_FULL)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.measure")).to_contain_text("86,0 kg")
    sent = sent_changes(page)
    connection_back(page)
    expect(page.locator(".status")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    assert [body["value"] for _, body in sent] == [87, 85, 88, 86]  # the undo that waited right after its change
    assert weights(local) == [(before_period, 85), (TODAY, 86)]


def test_success_of_a_change_only_the_page_has_waits_for_the_answer(page, local):
    """BUG-105: while the change is on its way it could still be lost, so the success toast comes with the answer; if
    the connection breaks instead, the toast says that the change is only in the page."""
    page.get_by_role("button", name="Bericht").click()
    fill_storage(page)
    held = hold(page, "**/api/measurements/**", "PUT")
    save_weight(page, TODAY, 85)
    answer = arrived(page, held)
    expect(page.locator(".row.measure .pending")).to_have_count(1)
    page.wait_for_timeout(300)
    expect(page.locator("#toast")).not_to_be_visible()
    answer.abort()
    expect(page.locator("#toast")).to_contain_text(f"Gewicht gespeichert. {STORAGE_FULL}")
    page.unroute("**/api/measurements/**")
    back_online(page)
    expect(page.locator(".row.measure .pending")).to_have_count(0)
    assert weights(local) == [(TODAY, 85)]


def test_a_refused_change_only_the_page_has_says_so(page, local):
    """BUG-105: refused by the server it is gone and „Nicht gespeichert“ shows, not the success toast."""
    page.get_by_role("button", name="Bericht").click()
    fill_storage(page)
    page.route("**/api/measurements/**", lambda route: route.fulfill(status=400, json={"detail": "Abgelehnt."}))
    save_weight(page, TODAY, 85)
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Abgelehnt.")
    expect(page.locator(".row.measure")).to_have_count(0)
    expect(page.locator(".status")).to_have_count(0)
    page.wait_for_timeout(300)
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Abgelehnt.")


@pytest.mark.parametrize("stored_before", [True, False], ids=["stored", "only in the page"])
def test_a_failing_change_is_given_up_with_a_full_storage(page, local, stored_before):
    """BUG-105: the tries of a change the server fails on are counted although they can't be stored, so it isn't sent
    without end; one that is on the phone stays there until then."""
    page.get_by_role("button", name="Bericht").click()
    page.wait_for_load_state("networkidle")
    if not stored_before:
        fill_storage(page)
    page.route("**/api/measurements/**", lambda route: route.fulfill(status=500, body="Internal Server Error"))
    sent = sent_changes(page, faked=True)
    save_weight(page, TODAY, 85)
    expect(page.locator("#toast")).to_contain_text("Gewicht gespeichert" + ("" if stored_before else f". {STORAGE_FULL}"))
    if stored_before:
        fill_storage(page)
    for n in range(2, 6):
        assert len(sent) == n - 1
        if stored_before:
            assert len(stored(page, "queue")) == 1
        with page.expect_response("**/api/measurements/**"):
            back_online(page)
        page.wait_for_timeout(100)
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert")
    back_online(page)
    page.wait_for_timeout(300)
    assert len(sent) == 5
    expect(page.locator(".status")).to_have_count(0)


def test_stored_changes_go_out_once_when_the_storage_takes_nothing_any_more(page, local):
    """BUG-105: a sent change that can't be taken out of the stored queue isn't sent again and again."""
    page.get_by_role("button", name="Bericht").click()
    no_connection(page)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    for day, value in ((yesterday, 86), (TODAY, 85)):
        save_weight(page, day, value)
    expect(page.locator(".status")).to_contain_text("2 Änderungen warten")
    fill_storage(page)
    sent = sent_changes(page)
    connection_back(page)
    page.wait_for_timeout(1000)
    assert [body["value"] for _, body in sent] == [86, 85]
    expect(page.locator(".status")).to_have_count(0)
    assert weights(local) == [(yesterday, 86), (TODAY, 85)]
    page.reload()
    page.wait_for_load_state("networkidle")
    assert len(sent) == 2


def test_a_barcode_stays_parked_until_its_entry_is_sent(page, local, monkeypatch):
    """BUG-105: the parked barcode is looked up, but its entry fits only into the page and the connection breaks: a
    reload loses the entry, not the barcode, which is then entered once."""
    stub_milk(monkeypatch)
    no_connection(page)
    scan_unknown(page)
    expect(page.locator(".row.parked")).to_have_count(1)
    fill_storage(page)
    page.unroute("**/api/**")
    page.route("**/api/entries/*", lambda route: route.abort())
    back_online(page)
    expect(page.locator(ENTRY)).to_contain_text("Vollmilch")
    expect(page.locator(".row.parked")).to_have_count(0)  # shown once: as the entry
    expect(page.locator(".status")).to_contain_text("1 Änderung")
    page.unroute("**/api/entries/*")
    page.reload()
    expect(page.locator(".row.parked")).to_have_count(0)
    expect(page.locator(ENTRY)).to_contain_text("Vollmilch")
    expect(page.locator(".row .pending")).to_have_count(0)
    wait_until_sent(page)
    page.wait_for_load_state("networkidle")
    assert entries(local) == [("Vollmilch", 250)]
    assert stored(page, "parked") == []


def test_a_barcode_is_off_the_list_once_its_entry_is_stored(page, local, monkeypatch):
    """BUG-105: with room in the storage the waiting entry replaces the barcode there. Otherwise a tab that still runs an
    older version, which doesn't connect the two, looks the barcode up again and overwrites or brings back the entry."""
    stub_milk(monkeypatch)
    no_connection(page)
    scan_unknown(page)
    assert len(stored(page, "parked")) == 1
    page.unroute("**/api/**")
    page.route("**/api/entries/*", lambda route: route.abort())
    back_online(page)
    expect(page.locator(ENTRY)).to_contain_text("Vollmilch")
    expect(page.locator(".status")).to_contain_text("1 Änderung")
    assert len(stored(page, "queue")) == 1 and stored(page, "parked") == []
    page.unroute("**/api/entries/*")
    back_online(page)
    wait_until_sent(page)
    assert entries(local) == [("Vollmilch", 250)]


def test_a_barcode_not_found_is_entered_by_hand_with_a_full_storage(page, local, monkeypatch):
    """BUG-105: the entry of a barcode completed by hand is sent, and the barcode is gone with it."""
    monkeypatch.setattr(products, "lookup_off", lambda ean: None)
    park_barcode(page)
    assert sync_parked(page) == [True]
    fill_storage(page)
    page.locator(".row.parked").click()
    page.get_by_role("button", name="Von Hand").click()
    page.locator("#pn").fill("Hofmilch")
    page.locator("#pv-kcal").fill("64")
    page.locator("#dlg").get_by_role("button", name="Speichern").click()
    expect(page.locator("#toast")).to_have_text("Hofmilch eingetragen")
    assert entries(local) == [("Hofmilch", 250)]
    expect(page.locator(".row.parked")).to_have_count(0)
    expect(page.locator(".row.entry")).to_have_count(1)
    expect(page.locator(".status")).to_have_count(0)


def test_a_change_only_one_tab_has_goes_out_after_the_shared_queue(two_tabs, local):
    """BUG-105: the other tab doesn't know the change; the tab that has it sends what waits before it first."""
    one, two = two_tabs
    for pg in (one, two):
        pg.get_by_role("button", name="Bericht").click()
        no_connection(pg)
    fill_storage(one)
    save_weight(two, TODAY, 87)
    save_weight(one, TODAY, 88)
    expect(one.locator("#toast")).to_contain_text(STORAGE_FULL)
    expect(one.locator(".status")).to_contain_text("2 Änderungen warten")
    sent_one, sent_two = sent_changes(one), sent_changes(two)
    connection_back(one)
    expect(one.locator(".status")).to_have_count(0)
    connection_back(two)
    expect(two.locator(".status")).to_have_count(0)
    two.wait_for_load_state("networkidle")
    assert [body["value"] for _, body in sent_one] == [87, 88] and sent_two == []
    assert weights(local) == [(TODAY, 88)]


def wait_for_queue(page, ready):
    """Until ready(tries) for the counted tries of the waiting changes as this page sees them, also what only it has."""
    deadline = time.monotonic() + 10
    while not ready(tries := page.evaluate("async () => (await import('./js/store.js')).queue().map((op) => op.tries || 0)")):
        assert time.monotonic() < deadline, f"still waiting, with these tries: {tries}"
        page.wait_for_timeout(20)


CHANGE_URLS = ("**/api/measurements/**", "**/api/entries/*")


def changes_fail(page, answer):
    for url in CHANGE_URLS:
        page.route(url, answer)


def changes_pass(page):
    for url in CHANGE_URLS:
        page.unroute(url)
    back_online(page)


def count_a_try_in_one_tab_only(one, two, local, kind):
    """The second tab stores a change it can't send; the first one, whose storage takes nothing, sends it and gets a
    server error, so only that page knows of the try."""
    seed_product(local)
    for pg in (one, two):
        pg.reload()
        pg.get_by_role("button", name=CHANGES[kind][0]).click()
        pg.wait_for_load_state("networkidle")
    changes_fail(two, lambda route: route.abort())
    changes_fail(one, lambda route: route.fulfill(status=500, body="Internal Server Error"))
    fill_storage(one)
    if kind == "weight":
        save_weight(two, TODAY, 86)
    else:
        enter_oats(two)
    back_online(one)
    wait_for_queue(one, lambda tries: len(tries) == 1 and tries[0] > 0)
    assert [op.get("tries") for op in stored(one, "queue")] == [None]


@pytest.mark.parametrize("kind", ["weight", "entry"])
def test_a_try_only_one_tab_counted_keeps_the_order_of_both_tabs(two_tabs, local, kind):
    """BUG-105: what the other tab changes later (the same day's value, the entry deleted) goes out after the change
    this tab counted a try for, so the last change counts."""
    one, two = two_tabs
    count_a_try_in_one_tab_only(one, two, local, kind)
    if kind == "weight":
        save_weight(two, TODAY, 88)
        expect(two.locator("#toast")).to_contain_text("Gewicht gespeichert")
    else:
        two.locator(".row.entry").click()
        two.get_by_role("button", name="Löschen").click()
        expect(two.locator("#toast")).to_contain_text("Eintrag gelöscht")
    assert len(stored(two, "queue")) == 2
    sent = sent_changes(one)
    changes_pass(one)
    wait_for_queue(one, lambda tries: not tries)
    if kind == "weight":
        assert [body["value"] for _, body in sent] == [86, 88]
        assert weights(local) == [(TODAY, 88)]
    else:
        assert len(sent) == 2
        assert entries(local) == [], "the deleted entry is back"


def test_the_full_storage_is_not_named_when_nothing_is_only_in_the_page(two_tabs, local):
    """BUG-105: the other tab sent the change this tab counted a try for; without connection the status line then
    doesn't warn of changes that are lost with the page."""
    one, two = two_tabs
    count_a_try_in_one_tab_only(one, two, local, "weight")
    changes_pass(two)
    wait_for_queue(two, lambda tries: not tries)
    assert weights(local) == [(TODAY, 86)]
    no_connection(one)
    one.get_by_role("button", name="Tagebuch").click()
    expect(one.locator(".status")).to_have_text("Offline. Einträge werden auf dem Handy gespeichert.")


def test_a_change_from_a_tab_with_an_older_version_goes_out_in_its_place(two_tabs, local):
    """BUG-105: a tab still running an older version stores its changes without a time. What it changes after the change
    this tab counted a try for goes out after that, so the last value counts."""
    one, two = two_tabs
    count_a_try_in_one_tab_only(one, two, local, "weight")
    two.evaluate("""(day) => {
      const key = 'nutrition_tracker.local.queue';
      const req = { path: 'measurements/weight/' + day, method: 'PUT', body: { value: 88 } };
      const later = { id: 'older-version', req, effects: [], owner: 'local' };
      localStorage[key] = JSON.stringify([...JSON.parse(localStorage[key]), later]);
    }""", TODAY)
    sent = sent_changes(one)
    changes_pass(one)
    wait_for_queue(one, lambda tries: not tries)
    assert [body["value"] for _, body in sent] == [86, 88]
    assert weights(local) == [(TODAY, 88)]


def test_changes_without_an_id_keep_their_order_with_a_full_storage(page, local):
    """BUG-105: a queue an app version without ids left (before 0.15.2). The first change gets a server error, so it
    differs from its stored copy by the counted try: it still goes out before the later one, which counts."""
    page.get_by_role("button", name="Bericht").click()
    page.wait_for_load_state("networkidle")
    page.evaluate("""(day) => {
      localStorage['nutrition_tracker.local.queue'] = JSON.stringify([86, 88].map((value) => (
        { req: { path: 'measurements/weight/' + day, method: 'PUT', body: { value } }, effects: [], owner: 'local' })));
      for (const k of Object.keys(localStorage)) if (/\\.(get:.*|entries|fetched)$/.test(k)) localStorage.removeItem(k);
    }""", TODAY)
    fill_storage(page, 0)  # no copies left to make room; what gets shorter can still be written
    tried = []  # one server error; a sync in between (the 15 s tick) doesn't get through
    changes_fail(page, lambda route: route.abort() if tried else (tried.append(1), route.fulfill(status=500, body="Internal Server Error")))
    sent = sent_changes(page, faked=True)
    back_online(page)
    wait_for_queue(page, lambda tries: sorted(tries) == [0, 1])
    changes_pass(page)
    wait_for_queue(page, lambda tries: not tries)
    assert [body["value"] for _, body in sent] == [86, 86, 88]
    assert weights(local) == [(TODAY, 88)]


def bericht_with_a_value_before_the_period(tabs, local):
    """The day and its value on the server; the undo of a new value there has to wait for the answer (BUG-059)."""
    day = (date.today() - timedelta(days=60)).isoformat()
    local.put(f"/api/measurements/weight/{day}", json={"value": 71})
    for pg in tabs:
        pg.get_by_role("button", name="Bericht").click()
        pg.wait_for_load_state("networkidle")
    return day


@pytest.mark.parametrize("only_here", ["a counted try", "the later edit"])
def test_an_undo_another_tab_queues_stays_before_a_later_edit(two_tabs, local, only_here):
    """BUG-105, BUG-074: the other tab sends the change and stores its undo, but can't send that any more. This tab, which
    has a counted try or the later edit of the same day only in the page, sends the undo first: the last value counts."""
    one, two = two_tabs
    day = bericht_with_a_value_before_the_period(two_tabs, local)
    no_connection(two)
    if only_here == "a counted try":
        changes_fail(one, lambda route: route.fulfill(status=500, body="Internal Server Error"))
    else:
        no_connection(one)
    fill_storage(one)
    save_weight(two, day, 86)
    undo_that_waits(two)
    if only_here == "a counted try":
        save_weight(two, day, 88)
        back_online(one)
        wait_for_queue(one, lambda tries: len(tries) == 2 and tries[0] > 0)
    else:
        save_weight(one, day, 88)
        expect(one.locator("#toast")).to_contain_text(STORAGE_FULL)
    values = []

    def only_the_first(route):
        values.append(route.request.post_data_json["value"])
        route.continue_() if len(values) == 1 else route.abort()
    two.route("**/api/measurements/**", only_the_first)  # before the route that aborts all
    back_online(two)
    wait_for_queue(two, lambda tries: values == [86, 71])
    assert [op["req"]["body"]["value"] for op in stored(two, "queue")] == ([71, 88] if only_here == "a counted try" else [71])
    sent = sent_changes(one)
    one.unroute("**/api/**")
    changes_pass(one)
    wait_for_queue(one, lambda tries: not tries)
    assert [body["value"] for _, body in sent] == [71, 88]
    assert weights(local) == [(day, 88)]


def test_an_undo_another_tab_stored_goes_with_the_change_this_tab_sends(two_tabs, local):
    """BUG-105: this tab has its own copy of the change, with a try it couldn't store; the undo the other tab marks
    meanwhile still takes place when this tab sends the change."""
    one, two = two_tabs
    day = bericht_with_a_value_before_the_period(two_tabs, local)
    no_connection(two)
    changes_fail(one, lambda route: route.fulfill(status=500, body="Internal Server Error"))
    fill_storage(one)
    save_weight(two, day, 86)
    back_online(one)
    wait_for_queue(one, lambda tries: len(tries) == 1 and tries[0] > 0)
    undo_that_waits(two)
    assert [op.get("undo") for op in stored(two, "queue")] == [{"from_value": None}]
    sent = sent_changes(one)
    changes_pass(one)
    wait_for_queue(one, lambda tries: not tries)
    assert [body["value"] for _, body in sent] == [86, 71]
    assert weights(local) == [(day, 71)]


def test_a_change_made_before_the_person_is_known_goes_to_that_person_with_a_full_storage(browser, base_url):
    """BUG-105, SEC-4: the page can't store whose phone it is; the change made meanwhile still goes out, as the person
    Home Assistant names."""
    context = browser.new_context(viewport=PHONE, locale="de-DE", extra_http_headers={
        "X-Remote-User-Id": "u-anna", "X-Remote-User-Name": "anna", "X-Remote-User-Display-Name": "Anna"})
    context.add_init_script(f"({FILL_STORAGE})(null)")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/api/**", lambda route: route.abort())
    page.goto(base_url)
    page.evaluate("""async (day) => {
      (await import('./js/store.js')).change({ path: 'measurements/weight/' + day, method: 'PUT', body: { value: 61.5 } });
      (await import('./js/core.js')).render(); // as the app's own actions do
    }""", TODAY)
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    connection_back(page)
    expect(page.locator(".status")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    anna = TestClient(main.app, headers={"X-Remote-User-Id": "u-anna", "X-Remote-User-Name": "anna"})
    assert anna.get("/api/report?kind=weight").json()["latest"]["value"] == 61.5
    context.close()
    assert errors == []


# --- A first start without a connection: the phone doesn't know any person yet (BUG-132) ---------------

ANNA = {"X-Remote-User-Id": "u-anna", "X-Remote-User-Name": "anna", "X-Remote-User-Display-Name": "Anna"}


@pytest.fixture
def new_phone(browser):
    """Opens a browser context without anything stored, as the person of the headers."""
    contexts, errors = [], []

    def open_phone(headers):
        context = browser.new_context(viewport=PHONE, locale="de-DE", extra_http_headers=headers)
        context.on("page", lambda pg: pg.on("pageerror", lambda e: errors.append(str(e))))
        contexts.append(context)
        return context
    yield open_phone
    for context in contexts:
        context.close()
    assert errors == [], f"JavaScript errors: {errors}"


def start(context, base_url, connected=True):
    """Opens the app in a new page."""
    page = context.new_page()
    if not connected:
        page.route("**/api/**", lambda route: route.abort())
    page.goto(base_url)
    return page


def change_weight(page, value):
    page.evaluate("""async ([day, value]) => {
      (await import('./js/store.js')).change({ path: 'measurements/weight/' + day, method: 'PUT', body: { value } });
    }""", [TODAY, value])


def lists_on_the_phone(page):
    """What waits on the phone, for every person: {"<person>.<queue or parked>": number}, without the empty lists."""
    return page.evaluate("""() => Object.fromEntries(Object.keys(localStorage).filter((k) => /\\.(queue|parked)$/.test(k))
      .map((k) => [k.replace('nutrition_tracker.', ''), JSON.parse(localStorage[k]).length]).filter(([, n]) => n))""")


def wait_until_all_sent(page):
    deadline = time.monotonic() + 10
    while waiting := lists_on_the_phone(page):
        assert time.monotonic() < deadline, f"never sent: {waiting}"
        page.wait_for_timeout(50)


@pytest.mark.parametrize("headers", [ANNA, {}], ids=["anna", "without ingress headers"])
def test_changes_of_first_starts_without_a_connection_are_sent_later(new_phone, base_url, headers):
    """BUG-132: nobody was known on this phone yet and the app was closed before Home Assistant could be reached. The
    changes go to the first person it names, in their order, before that page's own ones."""
    context = new_phone(headers)
    for value in (86, 87):
        page = start(context, base_url, connected=False)
        change_weight(page, value)
        page.close()
    page = start(context, base_url, connected=False)
    change_weight(page, 88)
    assert lists_on_the_phone(page) == {"local.queue": 3}
    sent = sent_changes(page)
    connection_back(page)
    wait_until_all_sent(page)
    assert [body["value"] for _, body in sent] == [86, 87, 88]
    assert weights(TestClient(main.app, headers=headers)) == [(TODAY, 88)]


def test_a_barcode_parked_at_a_first_start_without_a_connection_is_entered_later(new_phone, base_url, monkeypatch):
    """BUG-132: as the changes."""
    stub_milk(monkeypatch)
    context = new_phone(ANNA)
    page = start(context, base_url, connected=False)
    page.get_by_role("button", name="Tagebuch").click()
    scan_unknown(page)
    expect(page.locator("#toast")).to_contain_text("Gemerkt, wird mit Verbindung eingetragen")
    assert lists_on_the_phone(page) == {"local.parked": 1}
    page.close()
    page = start(context, base_url)
    wait_until_all_sent(page)
    expect(page.locator(".row.parked")).to_have_count(0)
    assert entries(TestClient(main.app, headers=ANNA)) == [("Vollmilch", 250)]


def test_two_tabs_starting_at_once_send_the_change_of_a_first_start_once(new_phone, base_url):
    """BUG-132: both get to know the person at the same time."""
    context = new_phone(ANNA)
    page = start(context, base_url, connected=False)
    change_weight(page, 86)
    page.close()
    tabs = [start(context, base_url, connected=False) for _ in range(2)]
    sent = [sent_changes(pg) for pg in tabs]
    for pg in tabs:
        pg.unroute("**/api/**")
    back_online(*tabs)
    for pg in tabs:
        wait_until_all_sent(pg)
        pg.wait_for_load_state("networkidle")
    assert [body["value"] for _, body in sent[0] + sent[1]] == [86]
    assert weights(TestClient(main.app, headers=ANNA)) == [(TODAY, 86)]


def test_a_change_left_from_a_first_start_goes_to_the_person_known_since(new_phone, base_url):
    """BUG-132: the tab didn't know the person yet when another one did. What a person "local" (without ingress headers)
    owns stays theirs."""
    context = new_phone(ANNA)
    one = start(context, base_url, connected=False)
    two = start(context, base_url)
    two.wait_for_load_state("networkidle")
    change_weight(one, 86)
    one.evaluate("""(day) => {
      const key = 'nutrition_tracker.local.queue';
      const req = { path: 'measurements/weight/' + day, method: 'PUT', body: { value: 99 } };
      localStorage[key] = JSON.stringify([...JSON.parse(localStorage[key]), { id: 'x', req, effects: [], owner: 'local' }]);
    }""", TODAY)
    one.close()
    two.close()
    page = start(context, base_url)
    page.wait_for_load_state("networkidle")
    deadline = time.monotonic() + 10
    while lists_on_the_phone(page) != {"local.queue": 1}:
        assert time.monotonic() < deadline, f"waiting: {lists_on_the_phone(page)}"
        page.wait_for_timeout(50)
    assert weights(TestClient(main.app, headers=ANNA)) == [(TODAY, 86)]


@pytest.mark.parametrize("spare, where", [(0, "u-anna.queue"), (None, "local.queue")], ids=["full", "takes nothing"])
def test_with_a_full_storage_the_change_of_a_first_start_stays_stored_until_it_is_sent(new_phone, base_url, spare, where):
    """BUG-132, BUG-105: the person is known now, but the change can't be sent and the app is closed again."""
    context = new_phone(ANNA)
    page = start(context, base_url, connected=False)
    change_weight(page, 86)
    page.close()
    page = context.new_page()
    page.add_init_script(f"({FILL_STORAGE})({json.dumps(spare)})")
    page.route("**/api/measurements/**", lambda route: route.abort())
    page.goto(base_url)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert lists_on_the_phone(page) == {where: 1}
    page.close()
    page = start(context, base_url)
    wait_until_all_sent(page)
    assert weights(TestClient(main.app, headers=ANNA)) == [(TODAY, 86)]


# --- Phase 6: sensors in Home Assistant (decision 0043) ---------------------------------------------

def test_sensors_switched_on_and_off_in_the_profile(browser, base_url, monkeypatch):
    from test_sensors import FakeHa
    from app.ha_sensors import PersonSensors
    fake = FakeHa({"jona": "u-anna"})
    monkeypatch.setattr(state, "sensors", PersonSensors(fake, sensor_feed.sensor_persons, sensor_feed.sensor_day))
    errors = []
    context = browser.new_context(viewport=PHONE, locale="de-DE",
                                  extra_http_headers={"X-Remote-User-Id": "u-anna", "X-Remote-User-Display-Name": "Anna"})
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base_url)
    page.get_by_role("button", name="Profil").click()
    switch = page.get_by_label("Meine Werte als Sensoren")
    expect(switch).not_to_be_checked()
    expect(page.locator("#sensors")).to_contain_text("Sensoren kann jeder Benutzer dieses Home Assistant sehen.")
    switch.check()
    expect(page.locator("#toast")).to_contain_text("Sensoren angelegt")
    expect(page.locator("#sensors")).to_contain_text("sensor.ernaehrung_jona_…")
    state.sensors.publish()
    assert fake.states_["sensor.ernaehrung_jona_kcal_heute"]["state"] == 0
    page.get_by_label("Meine Werte als Sensoren").uncheck()
    expect(page.locator("#toast")).to_contain_text("Sensoren entfernt")
    state.sensors.publish()
    assert "sensor.ernaehrung_jona_kcal_heute" not in fake.states_
    context.close()
    assert errors == []


def test_no_sensor_switch_outside_home_assistant(page):
    page.get_by_role("button", name="Profil").click()
    expect(page.get_by_role("button", name="Speichern")).to_be_visible()
    expect(page.locator("#sensors")).to_have_count(0)


# --- UX quick wins (decision 0048) -------------------------------------------------------------------

def test_a_new_entry_can_be_undone(page, local):
    seed_product(local)
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.locator("#fa").fill("60")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry")).to_have_count(1)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.entry")).to_have_count(0)


def test_fresh_data_doesnt_take_the_filter_away_while_typing(page, local):
    """Decision 0048. BUG-055: also not a redraw that started before the typing and ends during it."""
    for n in range(7):
        seed_product(local, name=f"Produkt {n}")
    page.reload()
    open_products(page)
    page.get_by_role("searchbox", name="Produkte filtern").fill("Produkt 3")
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # syncs and wants to redraw
    page.wait_for_timeout(600)
    expect(page.locator("#pq")).to_be_focused()
    expect(page.locator("#pq")).to_have_value("Produkt 3")
    page.locator("#pq").blur()
    page.evaluate("""() => { const f = window.fetch; window.slow = 0; window.fetch = (url, ...rest) => {
        if (!/api\\/products$/.test(String(url))) return f(url, ...rest);
        window.slow++;  // a slow server: the redraw is still loading when the typing starts
        return new Promise((r) => setTimeout(r, 500)).then(() => f(url, ...rest)).finally(() => window.slow--); }; }""")
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function("() => window.slow > 0")
    page.locator("#pq").fill("Produkt 4")
    page.wait_for_function("() => window.slow === 0")
    expect(page.locator("#pq")).to_be_focused()
    expect(page.locator("#pq")).to_have_value("Produkt 4")
    expect(page.locator("#pl .row.product")).to_have_count(1)


def test_an_error_shows_a_way_to_load_again(page):
    page.route("**/api/report*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".error-state")).to_contain_text("Kaputt")
    page.unroute("**/api/report*")
    page.get_by_role("button", name="Neu laden").click()
    expect(page.locator(".error-state")).to_have_count(0)


def test_a_new_tab_starts_at_the_top(page):
    page.evaluate("document.body.style.minHeight = '4000px'; window.scrollTo(0, 2000)")
    page.get_by_role("button", name="Profil").click()
    expect(page.get_by_role("heading", name="Profil")).to_be_visible()
    assert page.evaluate("window.scrollY") == 0


def test_usage_page_from_profil(page, monkeypatch):
    """KI-Nutzung (decision 0051): a row under Profil, also without an API key, so past costs stay visible
    after the key is removed (BUG-033, as in the Essensplaner); the add-on's calls with their cost."""
    from types import SimpleNamespace

    from app import claude
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    claude.log_call("food", "claude-haiku-5-5", SimpleNamespace(input_tokens=1500, output_tokens=300), True)
    page.get_by_role("button", name="Profil").click()
    page.get_by_role("button", name="KI-Nutzung").click()
    expect(page.locator("h2")).to_have_text("KI-Nutzung")
    expect(page.locator("nav .on")).to_have_text("Profil")
    row = page.locator(".list").nth(1).locator(".row")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("Lebensmittel geschätzt")
    expect(row).to_contain_text("haiku-5-5")
    expect(row).to_contain_text("0,03 ¢")


# --- Back gesture and tabs (review UX-4, FE-7) ------------------------------------------------

def test_the_back_gesture_closes_the_add_dialog_and_subpages(page):
    page.get_by_role("button", name="Frühstück eintragen").click()
    expect(page.locator("#dlg[open]")).to_be_visible()
    page.go_back()
    expect(page.locator("#dlg")).to_be_hidden()
    expect(page.locator("nav .on")).to_have_text("Tagebuch")
    open_products(page)
    expect(page.locator("#app h2")).to_have_text("Produkte")
    page.go_back()  # back to Profil, still in the app
    expect(page.locator("#app h2").first).not_to_have_text("Produkte")
    expect(page.locator("nav .on")).to_have_text("Profil")
    expect(page.get_by_role("button", name="Produkte")).to_be_visible()


def test_the_add_dialog_choice_says_which_is_selected(page):
    page.get_by_role("button", name="Frühstück eintragen").click()
    tabs = page.locator("#dlg [role=group][aria-label=Auswahl] .chip")  # segmented, as everywhere (decision 0083)
    expect(tabs).to_have_count(3)
    expect(tabs.nth(0)).to_have_attribute("aria-pressed", "true")
    tabs.nth(1).click()
    expect(tabs.nth(0)).to_have_attribute("aria-pressed", "false")
    expect(tabs.nth(1)).to_have_attribute("aria-pressed", "true")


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


def test_a_toast_stays_when_its_sheet_is_drawn_again(page):
    """BUG-079: openDialog() on an open sheet keeps the toast in it, with its button; one that has gone stays gone."""
    page.evaluate("""async () => {
        const { openDialog, toast } = await import('./js/ui.js');
        openDialog('<h3>Eins</h3>');
        toast('Kaputt', { action: 'Rückgängig', run: () => { window.undone = true; } });
        openDialog('<h3>Zwei</h3>');
    }""")
    toast = page.locator("#toast")
    expect(page.locator("#dlg h3")).to_have_text("Zwei")
    expect(toast).to_be_visible()
    expect(toast).to_contain_text("Kaputt")
    toast.get_by_role("button", name="Rückgängig").click()
    expect(toast).to_be_hidden()
    assert page.evaluate("window.undone") is True
    page.evaluate("import('./js/ui.js').then((ui) => ui.openDialog('<h3>Drei</h3>'))")
    expect(page.locator("#dlg h3")).to_have_text("Drei")
    expect(toast).to_be_hidden()


def test_a_deletion_can_be_undone_with_a_sheet_open(page, local):
    """BUG-100: „Rückgängig“ of a deleted entry works although another sheet was opened, and after it was closed."""
    seed_entry(local, seed_product(local)["id"])
    page.reload()
    undo = page.locator("#toast").get_by_role("button", name="Rückgängig")
    for close in (False, True):
        page.locator(".row.entry").click()
        page.locator("#dlg").get_by_role("button", name="Löschen").click()
        expect(page.locator(".row.entry")).to_have_count(0)
        page.get_by_role("button", name="Frühstück eintragen").click()
        expect(page.locator("#aq")).to_be_visible()
        if close:
            page.keyboard.press("Escape")
        undo.click(timeout=4000)
        if not close:
            page.keyboard.press("Escape")
        expect(page.locator(".row.entry")).to_have_count(1)


def test_a_toast_moves_into_a_sheet_and_back(page):
    """BUG-100: whatever opens or closes, a toast sits where it can be tapped: in the topmost sheet or question, on the
    page when all are closed. Its time runs on."""
    page.evaluate("""async () => {
        window.ui = await import('./js/ui.js');
        window.undone = 0;
        window.show = (ms) => window.ui.toast('Gelöscht', { action: 'Rückgängig', run: () => { window.undone++; }, ms });
    }""")
    toast = page.locator("#toast")

    def usable_in(host):
        expect(page.locator(f"{host} > #toast")).to_be_visible(timeout=2000)
        toast.get_by_role("button", name="Rückgängig").click(trial=True, timeout=2000)  # nothing covers it, it isn't inert
    page.evaluate("window.show(60000)")
    usable_in("body")
    page.evaluate("window.ui.openDialog('<h3>Blatt</h3>')")
    usable_in("#dlg")
    expect(page.locator("#dlg h3")).to_be_focused()  # as without a toast
    page.evaluate("void window.ui.ask('Sicher?')")
    usable_in("#ask")
    page.locator("#ask").get_by_role("button", name="Abbrechen").click()
    usable_in("#dlg")
    page.keyboard.press("Escape")
    expect(page.locator("#dlg")).to_be_hidden()
    usable_in("body")
    page.evaluate("void window.ui.ask('Sicher?')")
    usable_in("#ask")
    toast.get_by_role("button", name="Rückgängig").click()
    expect(toast).to_be_hidden()
    assert page.evaluate("window.undone") == 1
    page.keyboard.press("Escape")
    expect(page.locator("#ask")).to_be_hidden()
    expect(toast).to_be_hidden()  # one that has gone doesn't come back

    page.evaluate("window.show(1500); window.ui.openDialog('<h3>Blatt</h3>'); window.ui.closeDialog();")
    usable_in("body")
    expect(toast).to_be_hidden(timeout=3000)


@pytest.mark.parametrize("width", [390, 320])
def test_a_toast_leaves_the_buttons_of_a_sheet_free(page, width):
    """BUG-141: it sits above the button bar whatever its height, and moves up when an error line or a wrapped button
    makes the bar higher; without a bar in the way it stays in its usual place."""
    page.set_viewport_size({"width": width, "height": 640})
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
        page.evaluate(show, [buttons, sticky, lines])
        toast, bar = page.evaluate(boxes)
        assert 0 < bar[0] - toast[1] <= 13, (buttons, sticky, lines, toast, bar)
        page.evaluate("document.querySelector('#dlg .err').textContent = 'Bitte einen Namen angeben. '.repeat(4)")
        toast, higher = page.evaluate(boxes)
        assert higher[1] - higher[0] > bar[1] - bar[0] + 20
        assert 0 < higher[0] - toast[1] <= 13, (buttons, sticky, lines, toast, higher)
    page.evaluate(show, [three, False, 40])  # the buttons are at the end of the sheet, out of view
    toast, bar = page.evaluate(boxes)
    assert 640 - 64 - 13 < toast[1] < 640 - 64
    page.evaluate("document.querySelector('#dlg').scrollTop = 1e6")
    toast, bar = page.evaluate(boxes)
    assert 0 < bar[0] - toast[1] <= 13
    page.evaluate("import('./js/ui.js').then((ui) => ui.closeDialog())")
    expect(page.locator("body > #toast")).to_be_visible()
    toast, nav = page.evaluate(boxes)
    assert 0 < nav[0] - toast[1] <= 13  # on the page above the navigation, as before


def test_a_toast_stays_when_its_question_is_replaced(page):
    """BUG-101: a second ask() keeps the toast that shows in the first one, with its button."""
    page.evaluate("""async () => {
        const { ask, toast } = await import('./js/ui.js');
        ask('Eins?');
        toast('Das Add-on wurde aktualisiert.', { action: 'Neu laden', run: () => { window.reloaded = true; }, ms: 60000 });
        ask('Zwei?');
    }""")
    toast = page.locator("#toast")
    expect(page.locator("#ask-text")).to_have_text("Zwei?")
    expect(toast).to_be_visible(timeout=2000)
    toast.get_by_role("button", name="Neu laden").click()
    expect(toast).to_be_hidden()
    assert page.evaluate("window.reloaded") is True
    expect(page.locator("#ask")).to_be_visible()  # the tap on the toast answered nothing


def test_the_focus_stays_in_a_sheet_that_is_replaced(page):
    """BUG-124: another sheet starts on its heading, its [autofocus] field or (without both) its first button, also when a
    disabled button lost the focus before; the same sheet drawn again gives it back to the control that had it. A
    question on top keeps it, and nothing scrolls."""
    got = page.evaluate("""async () => {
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


def test_the_cursor_stays_in_a_sheet_that_is_drawn_again(page):
    """BUG-124: a field that gets the focus back keeps its cursor or selection. If the new content has another text in it,
    the cursor stays behind the text it was behind, else before the text it was before; at the end it stays at the end."""
    got = page.evaluate("""async () => {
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


def test_the_focus_never_goes_to_another_control_of_the_same_name(page):
    """BUG-124: only the control that surely is the one before gets the focus back. Rows are drawn with their index, so after
    a removal another row's button can look the same: then the sheet's heading has it, and a second Enter does nothing."""
    got = page.evaluate("""async () => {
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


@pytest.mark.parametrize("size", [(390, 820), (1280, 720), (390, 400), (320, 640)])
def test_the_focused_field_is_never_behind_the_button_bar(page, local, size):
    """BUG-166: Tab through the product form, down and up again: what has the focus is in view, above the bar."""
    local.post("/api/products", json={"name": "Skyr"})
    page.set_viewport_size({"width": size[0], "height": size[1]})
    open_products(page)
    page.locator(".row.product", has_text="Skyr").click()
    expect(page.locator("#pn")).to_be_visible()
    page.evaluate("document.querySelector('#pm').textContent = 'Bitte einen Namen angeben.'")  # a higher bar
    page.wait_for_function("""() => { // measured with the next frame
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
        page.keyboard.press(key)
        at = page.evaluate(look)
        seen.append(at["id"])
        if not at["inBar"] and not at["none"] and (at["bottom"] > at["bar"] or at["top"] < at["sheet"] - 1):
            hidden.append((key, at["id"], at["top"], at["bottom"], at["sheet"], at["bar"]))
    assert {"pn", "pb", "pq2", "ppg", "pps", "pe", "pv-kcal", "pv-salt", "Speichern"} <= set(seen)
    assert hidden == []


@pytest.mark.parametrize("size", [(390, 820), (390, 400)])
def test_the_buttons_of_a_bar_take_the_focus_without_scrolling(page, size):
    """BUG-166: the room kept for the bar doesn't scroll the sheet when a button in the bar gets the focus."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    got = page.evaluate("""async () => {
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


def test_js_amounts_slots_and_search(js):
    check_table(js, "format.js", "parseAmount", [("1,5", 1.5), ("1/2", 0.5), ("", None), ("viel", "NaN")])
    check_table(js, "format.js", "int", [  # BUG-103: a little below 0 is 0, without a sign
        (-0.3, "0"), (-0.5, "0"), (0, "0"), (-0.7, "-1"), (1850.4, "1.850"), (None, "–")])
    times = {"noon_from": "11:00", "evening_from": "15:00"}
    check_table(js, "format.js", "slotAt", [("07:00", times, "morning"), ("11:00", times, "noon"), ("14:59", times, "noon"),
                                            ("15:00", times, "evening"), ("23:59", times, "evening")])
    products = [{"name": "Haferflocken", "brand": "Kölln"}, {"name": "Hafermilch", "brand": None}, {"name": "Milch", "brand": "Weihenstephan"}]
    check_table(js, "store.js", "searchCopy", [
        (products, "hafer", products[:2]), (products, "MILCH hafer", products[1:2]), (products, "kölln hafer", products[:1]),
        (products, "  ", products), (products, "reis", [])])
    foods = [{"name": "Tomate"}, {"name": "Möhre/Karotte"}, {"name": "Ei"}]
    check_table(js, "store.js", "searchCopy", [  # a plural finds the singular, other names after "/" count (0079)
        (foods, "Tomaten", foods[:1]), (foods, "karotten", foods[1:2]), (foods, "eier", [])])


def test_js_the_default_time_lies_inside_the_meal(js):
    """BUG-077: the fixed time if it lies in the meal, else half an hour after its start; the server gives the same."""
    def times(noon, evening):
        return {"noon_from": noon, "evening_from": evening}
    usual, late, short = times("11:00", "15:00"), times("13:00", "20:00"), times("13:00", "13:20")
    cases = [
        ("morning", usual, "08:00"), ("noon", usual, "12:30"), ("evening", usual, "19:00"),
        ("morning", late, "08:00"), ("noon", late, "13:30"), ("evening", late, "20:30"),
        ("noon", times("12:30", "19:00"), "12:30"), ("evening", times("12:30", "19:00"), "19:00"),  # its first minute
        ("morning", times("08:00", "12:30"), "00:30"), ("noon", times("08:00", "12:30"), "08:30"),
        ("noon", short, "13:00"), ("noon", times("13:00", "13:30"), "13:00"), ("noon", times("13:00", "13:31"), "13:30"),
        ("morning", times("00:20", "15:00"), "00:00"),
        ("evening", times("11:00", "23:29"), "23:59"), ("evening", times("11:00", "23:30"), "23:30"),
        ("evening", times("11:00", "23:59"), "23:59")]
    check_table(js, "views/entry-form.js", "defaultTime", cases)
    assert [profiles.default_time(slot, t) for slot, t, _ in cases] == [want for *_, want in cases]
    assert [profiles.slot_at(want, t) for _, t, want in cases] == [slot for slot, *_ in cases]


WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def test_js_the_day_in_words(js):
    """Decision 0083: Heute, Gestern, Morgen with the date; another day its weekday, the year only when another."""
    def words(d, label=None):
        year = f" {d.year}" if d.year != date.today().year else ""
        return {"label": label or WEEKDAYS[d.weekday()], "sub": f"{d.day}. {MONTHS[d.month - 1]}{year}"}
    t = date.today()
    far = t - timedelta(days=9)
    rows = [(far.isoformat(), words(far)), ("2024-03-05", words(date(2024, 3, 5)))]
    check_table(js, "week.js", "dayWords", rows)
    for d, label in [(t, "Heute"), (t - timedelta(days=1), "Gestern"), (t + timedelta(days=1), "Morgen")]:
        got = js("week.js", "dayWords", d.isoformat())
        assert got["label"] == label and got["sub"].startswith(f"{WEEKDAYS[d.weekday()]}, {d.day}. {MONTHS[d.month - 1]}")


def test_js_values_of_an_entry_as_the_server_computes_them(js):
    """Offline the phone computes an entry's values itself (decision 0041); this is that arithmetic."""
    powder = {"kcal": 380, "protein": 80, "carbs": 6, "fat": 5, "portions": [{"name": "Messlöffel", "grams": 30}],
              "piece_grams": None, "package_grams": 500}
    check_table(js, "store.js", "unitGrams", [
        (powder, "g", None, 1), (powder, "ml", None, 1), (powder, "portion", "Messlöffel", 30), (powder, "portion", "Tasse", None),
        (powder, "piece", None, None), (powder, "package", None, 500), (powder, "dl", None, None)])
    # The same rule as the server's (products.unit_grams) for every unit an entry or recipe item can have (ARCH-5).
    egg = {**powder, "piece_grams": 60, "package_grams": None}
    cases = [(b, unit, portion) for b in (powder, egg) for unit in (*typing.get_args(models.Unit), "dl")
             for portion in (None, "Messlöffel", "Tasse")]
    check_table(js, "store.js", "unitGrams", [(*case, products.unit_grams(*case)) for case in cases])
    entry = js("store.js", "entryOf", "e1", {"day": "2026-12-21", "time": "08:00", "product_id": 7, "amount": 2, "unit": "portion",
                                             "portion": "Messlöffel"}, {"name": "Proteinpulver", "basis": powder})
    assert (entry["slot"], entry["grams"], entry["kcal"], entry["protein"], entry["sugar"]) == ("morning", 60, 228, 48, None)
    quick = js("store.js", "entryOf", "e2", {"day": "2026-12-21", "time": "19:30", "name": "Kuchen", "kcal": 412.36})
    assert (quick["slot"], quick["kcal"], quick["grams"], quick["basis"]) == ("evening", 412.4, None, None)


def test_js_and_the_server_round_an_entrys_values_alike(js, local):
    """BUG-150: every tenth and exact half of an amount, from the app's own entryOf() and from the server's arithmetic
    (and for some of them from the API), so nothing changes once an entry is sent."""
    basis = [{"kcal": k, "protein": 13.5, "carbs": 58.75, "fat": 0.35, "portions": [{"name": "Stück", "grams": 12.5}],
              "piece_grams": 28.7, "package_grams": 125} for k in (0.05, 61.5, 149, 361, 899.9)]
    amounts = [n / 4 for n in range(1, 1200)] + [n / 10 for n in range(1, 400)]
    units = [("g", None), ("portion", "Stück"), ("piece", None), ("package", None)]
    cases = [(b, a, u, p) for b in basis for a in amounts for u, p in units]
    quick = [n / 100 for n in range(5, 100000, 10)] + [n / 1000 for n in range(0, 3000)]
    app = js.page.evaluate("""async ([cases, quick]) => {
      const { entryOf } = await import('./js/store.js');
      const values = (e) => [e.grams, e.kcal, e.protein, e.carbs, e.fat];
      const when = { day: '2026-12-21', time: '08:00' };
      return [cases.map(([basis, amount, unit, portion]) =>
          values(entryOf('e', { ...when, product_id: 1, amount, unit, portion }, { name: 'x', basis }))),
        quick.map((kcal) => entryOf('e', { ...when, name: 'x', kcal }).kcal)];
    }""", [cases, quick])

    def server(b, amount, unit, portion):
        grams = products.tenths(amount * products.unit_grams(b, unit, portion))
        v = products.values_of(b, grams)
        return [grams, *(v[k] for k in ("kcal", "protein", "carbs", "fat"))]
    assert [(c, a) for c, a in zip(cases, app[0], strict=True) if server(*c) != a] == []
    assert [(v, a) for v, a in zip(quick, app[1], strict=True) if products.tenths(v) != a] == []

    made = seed_product(local, "Brot", **{k: v for k, v in basis[2].items() if k != "carbs"}, carbs=58.8)
    for amount in (0.5, 1.5, 2.5, 25, 35, 45, 65):
        for unit, portion in units:
            body = {"day": TODAY, "time": "08:00", "product_id": made["id"], "amount": amount, "unit": unit, "portion": portion}
            sent = local.put("/api/entries/00000000-test", json=body).json()
            shown = js("store.js", "entryOf", "00000000-test", body, {"name": "Brot", "basis": made})
            assert {k: sent[k] for k in ("grams", *products.NUTRIENTS)} == {k: shown[k] for k in ("grams", *products.NUTRIENTS)}, body


def test_the_amount_form_shows_the_kcal_the_entry_will_have(page, local):
    """BUG-163: 132 g of 64 kcal are 84.48, the entry has 84.5 and shows 85: the form said 84. Checked for every
    amount in 5 g steps and for portions whose grams have more than one decimal, against the app's own entryOf()."""
    portions = [{"name": "Stück", "grams": 12.5}, {"name": "Löffel", "grams": 8.33}]
    seed_product(local, "Brot", kcal=64, protein=8.35, carbs=12.45, fat=1.15, portions=portions)
    seed_product(local, "Zwieback", kcal=361, protein=9.95, carbs=64.45, fat=1.45, portions=portions)
    page.reload()
    for name in ("Zwieback", "Brot"):
        page.get_by_role("button", name="Frühstück eintragen").click()
        page.get_by_placeholder("Lebensmittel suchen …").fill(name)
        page.locator("#ar").get_by_role("button", name=name).first.click()
        expect(page.locator("#fu")).to_be_visible()
        wrong = page.evaluate("""async (basis) => {
            const { entryOf } = await import('./js/store.js');
            const { int, num } = await import('./js/format.js');
            const wrong = [];
            for (const key of ['g', 'portion:Stück', 'portion:Löffel']) {
              const [unit, portion] = key.split(':');
              document.querySelector('#fu').value = key;
              for (const n of [...Array(200).keys()].map((i) => (i + 1) * 5).concat(132, 0.35, 1.25, 2.7)) {
                const amount = unit === 'g' ? n : n / 10;
                const el = document.querySelector('#fa');
                el.value = String(amount).replace('.', ',');
                el.dispatchEvent(new Event('input', { bubbles: true }));
                await null; // actions run in a microtask
                const e = entryOf('e', { day: '2026-12-21', time: '08:00', product_id: 1, amount, unit, portion }, { name: 'x', basis });
                const want = `${Math.round(e.kcal)} kcalFett ${num(e.fat)} · KH ${num(e.carbs)} · Eiweiß ${num(e.protein)} g`;
                const got = document.querySelector('#fv').textContent;
                if (got !== want) wrong.push([key, amount, got, want]);
              }
            }
            return wrong; }""", next(p for p in local.get("/api/products").json() if p["name"] == name))
        assert wrong == [], len(wrong)
        page.locator("#fu").select_option("g")
        page.locator("#fa").fill("132")
        shown = page.locator("#fv b").inner_text()
        page.get_by_role("button", name="Eintragen", exact=True).click()
        expect(page.locator(".row.entry", has_text=name).locator(".q")).to_have_text(shown)
    assert shown == "85 kcal"


def test_a_recipes_ingredients_show_the_kcal_their_entries_will_have(page, local):
    """BUG-163: the same in the recipe editor and in „Zutaten einzeln eintragen“, for each row and the sum: a product
    (132 g of 64 kcal), and an item without product (1.32 × 64 kcal)."""
    seed_product(local, "Brot", kcal=64, protein=8, carbs=12, fat=1)
    page.get_by_role("button", name="Rezepte").click()
    page.get_by_role("button", name="Rezept hinzufügen").click()
    page.locator("#rn").fill("Brotzeit")
    page.get_by_role("button", name="Zutat suchen").click()
    page.get_by_placeholder("Produkt suchen …").fill("brot")
    page.locator("#ar").get_by_role("button", name="Brot").first.click()
    item(page, 0, "ia").fill("132")
    expect(item(page, 0, "note")).to_have_text("85 kcal")
    expect(page.locator("#rv")).to_have_text("85 kcal85 kcal pro Portion")
    page.get_by_role("button", name="Ohne Produkt").click()
    item(page, 1, "in").fill("Butter")
    item(page, 1, "ik").fill("64")
    item(page, 1, "ia").fill("1,32")
    expect(item(page, 1, "note")).to_have_text("85 kcal")
    page.locator("#rs").fill("2")
    expect(page.locator("#rv")).to_have_text("169 kcal85 kcal pro Portion")
    page.locator("#rs").fill("1")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator("#dlg .values b")).to_have_text("169 kcal")
    expect(page.locator("#dlg .row.entry .q")).to_have_text(["85 kcal", "85 kcal"])
    page.get_by_role("button", name="Zutaten einzeln eintragen").click()
    expect(page.locator("#ii .row.ingredient .note")).to_have_text(["85 kcal", "85 kcal"])
    expect(page.locator("#iv b")).to_have_text("169 kcal")
    page.locator("#ii").get_by_role("button", name="Butter entfernen").click()
    expect(page.locator("#iv b")).to_have_text("85 kcal")
    page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True).click()
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".row.entry .q")).to_have_text("85 kcal")
    expect(page.locator(".summary")).to_contain_text("85 kcal gegessen")


def test_a_day_keeps_its_kcal_once_an_entry_is_sent(page, local):
    """BUG-150: 370,45 kcal of 370 offline: „1 kcal zu viel“, which must not become „noch 0 kcal“ after sending."""
    local.put("/api/profile", json={"goals": {"kcal": 370}})
    page.reload()
    page.context.set_offline(True)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.locator("#dlg").get_by_role("button", name="Schnelleintrag (nur kcal)").click()
    page.locator("#qn").fill("Kuchen")
    page.locator("#qk").fill("370,45")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#app")).to_contain_text("1 kcal zu viel")
    page.context.set_offline(False)
    expect(page.locator(".status")).to_have_count(0)
    page.reload()
    expect(page.locator("#app")).to_contain_text("1 kcal zu viel")
    assert db.q("SELECT kcal FROM entries") == [{"kcal": 370.5}]


def test_sticky_actions_flush_with_the_bottom(page):
    """Phones with a system bar below the page (theme.js sets --safe-bottom from HA's insets): the buttons
    at the bottom of a sheet sit on its lower edge, with the inset below them inside their own bar."""
    page.evaluate("document.documentElement.style.setProperty('--safe-bottom', '34px')")
    page.get_by_role("button", name="Rezepte").click()
    page.get_by_role("button", name="Rezept hinzufügen").click()
    expect(page.locator("#dlg .actions.sticky")).to_be_visible()
    assert page.evaluate("""() => { const d = document.querySelector('#dlg').getBoundingClientRect();
        return Math.round(d.bottom - document.querySelector('#dlg .actions.sticky').getBoundingClientRect().bottom); }""") == 0


def test_new_recipe_without_a_stand_in_picture_and_an_ingredient_by_barcode(page, local):
    """Decision 0076: no letter tile before a photo is chosen; "Scannen" adds a product by its barcode."""
    seed_product(local, "Skyr", kcal=63, protein=11, carbs=4, fat=0.2, ean="4001234567891")
    page.get_by_role("button", name="Rezepte").click()
    page.get_by_role("button", name="Rezept hinzufügen").click()
    expect(page.locator("#dlg .photo .ph, #dlg .photo img")).to_have_count(0)
    expect(page.locator("#rv")).to_have_text("0 kcalNoch keine Zutaten.")  # not an empty box
    page.locator("#rn").fill("Skyr-Bowl")
    page.get_by_role("button", name="Scannen").click()
    expect(page.locator("#dlg h3")).to_have_text("Zutat scannen")
    # this browser has no BarcodeDetector: the sheet says so instead of just showing no camera
    expect(page.locator("#sh")).to_have_text("Dieses Gerät kann Strichcodes nicht live lesen. "
                                             "Foto vom Strichcode aufnehmen oder Nummer eintippen.")
    page.locator("#se").fill("4001234567891")
    page.locator("#dlg").get_by_role("button", name="Suchen").click()
    expect(page.locator("#dlg h3")).to_have_text("Neues Rezept")
    expect(page.locator("#rn")).to_have_value("Skyr-Bowl")  # the editor kept what was typed
    expect(page.locator("#ri .row.ingredient")).to_contain_text("Skyr")
    expect(page.locator("#rv")).to_contain_text("63 kcal")  # 100 g


def test_a_recipe_of_only_items_without_product_shows_no_grams(page, local):
    """BUG-021: without any weight the sheet and the entry form show no „( g)“ and no „zusammen 0 g“."""
    local.post("/api/recipes", json={"name": "Süßes", "servings": 2, "items": [
        {"quick": {"name": "Honig", "kcal": 40, "carbs": 10}, "amount": 1},
        {"quick": {"name": "Kuchen", "kcal": 260}, "amount": 1}]})
    page.get_by_role("button", name="Rezepte").click()
    page.locator("#rl").get_by_role("button", name=re.compile("Süßes")).click()
    expect(page.locator("#dlg .values")).to_contain_text("150 kcal")
    expect(page.locator("#dlg .values small")).to_have_text(re.compile(r"^pro Portion · Fett"))
    expect(page.locator("#dlg")).to_contain_text("2 Portionen, zusammen 300 kcal.")
    expect(page.locator("#dlg")).not_to_contain_text("( g)")
    expect(page.locator("#dlg")).not_to_contain_text("zusammen 0 g")
    page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#dlg")).to_contain_text("150 kcal pro Portion")
    expect(page.locator("#dlg")).not_to_contain_text("( g)")


def test_a_recipe_sheet_shows_the_portion_and_total_weight(page, local):
    """BUG-021: with a weight the sheet names the grams of a portion and the whole, and says when it was weighed."""
    pasta = seed_product(local, "Nudeln", kcal=350, protein=12, carbs=70, fat=1.5)
    local.post("/api/recipes", json={"name": "Auflauf", "servings": 5, "total_grams": 1500, "items": [
        {"product_id": pasta["id"], "amount": 500}]})
    local.post("/api/recipes", json={"name": "Pasta", "servings": 2, "items": [{"product_id": pasta["id"], "amount": 400}]})
    page.get_by_role("button", name="Rezepte").click()
    page.locator("#rl").get_by_role("button", name=re.compile("Auflauf")).click()
    expect(page.locator("#dlg .values small")).to_have_text(re.compile(r"^pro Portion \(300 g\) · Fett"))
    expect(page.locator("#dlg")).to_contain_text("5 Portionen, zusammen 1500 g (fertig gewogen) und 1.750 kcal.")
    page.locator("#dlg").get_by_text("Schließen", exact=True).click()
    page.locator("#rl").get_by_role("button", name=re.compile("Pasta")).click()
    expect(page.locator("#dlg .values small")).to_have_text(re.compile(r"^pro Portion \(200 g\) · Fett"))
    expect(page.locator("#dlg")).to_contain_text("2 Portionen, zusammen 400 g und 1.400 kcal.")
    expect(page.locator("#dlg")).not_to_contain_text("fertig gewogen")


def test_enter_a_recipes_ingredients_one_by_one(page, local):
    """Decision 0076: the amounts of one portion, changed as eaten this time; each its own entry, the recipe stays."""
    milk = seed_product(local, "Milch", kcal=64, protein=3.4, carbs=4.8, fat=3.5)
    powder = seed_product(local, "Proteinpulver", kcal=380, protein=80, carbs=6, fat=5, portions=[{"name": "Messlöffel", "grams": 30}])
    local.post("/api/recipes", json={"name": "Shake", "servings": 1, "items": [
        {"product_id": milk["id"], "amount": 300, "unit": "ml"},
        {"product_id": powder["id"], "amount": 1, "unit": "portion", "portion": "Messlöffel"},
        {"quick": {"name": "Honig (1 TL)", "kcal": 20, "carbs": 5}, "amount": 1}]})
    page.get_by_role("button", name="Rezepte").click()
    page.locator("#rl").get_by_role("button", name=re.compile("Shake")).click()
    page.get_by_role("button", name="Zutaten einzeln eintragen").click()
    rows = page.locator("#ii .row.ingredient")
    expect(rows).to_have_count(3)
    expect(rows.nth(0).locator(".ia")).to_have_value("300")
    rows.nth(0).locator(".ia").fill("400")
    rows.nth(1).locator(".iu").select_option("g")
    rows.nth(1).locator(".ia").fill("40")
    rows.nth(1).locator(".ia").dispatch_event("input")
    expect(page.locator("#iv")).to_contain_text("428 kcal")  # 256 + 152 + 20
    rows.nth(2).get_by_role("button", name="Honig (1 TL) entfernen").click()  # no honey this time
    expect(page.locator("#iv")).to_contain_text("408 kcal")
    page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#toast")).to_contain_text("2 Zutaten eingetragen")
    page.get_by_role("button", name="Tagebuch").click()
    expect(page.locator(".row.entry")).to_have_count(2)
    entries = local.get(f"/api/diary?day={date.today().isoformat()}").json()["entries"]
    assert sorted((e["name"], e["amount"], e["unit"], round(e["kcal"])) for e in entries) == [
        ("Milch", 400, "ml", 256), ("Proteinpulver", 40, "g", 152)]
    assert [i["amount"] for i in local.get("/api/recipes").json()[0]["items"]] == [300, 1, 1]  # the recipe stays


def test_an_ingredient_without_kcal_is_not_entered_one_by_one(page, local):
    """BUG-020: a recipe item without kcal (a product changed to no kcal before BUG-036 refused that); the list
    says so and sends nothing until the row is left out, then the other ingredients go through."""
    milk = seed_product(local, "Milch", kcal=64)
    bread = seed_product(local, "Brot", kcal=250)
    rid = local.post("/api/recipes", json={"name": "Frühstück", "servings": 1, "items": [
        {"product_id": milk["id"], "amount": 200, "unit": "ml"}, {"product_id": bread["id"], "amount": 50}]}).json()["id"]
    with db.tx() as c:
        basis = json.loads(db.run(c, "SELECT basis FROM recipe_items WHERE recipe_id=? AND pos=1", rid)[0]["basis"])
        db.run(c, "UPDATE recipe_items SET basis=? WHERE recipe_id=? AND pos=1", json.dumps({**basis, "kcal": None}), rid)
    sent = []
    page.on("request", lambda r: sent.append(r.method) if "/api/entries/" in r.url else None)
    page.get_by_role("button", name="Rezepte").click()
    page.locator("#rl").get_by_role("button", name=re.compile("Frühstück")).click()
    page.get_by_role("button", name="Zutaten einzeln eintragen").click()
    rows = page.locator("#ii .row.ingredient")
    expect(rows.nth(1)).to_contain_text("ohne kcal")
    expect(page.locator("#iv")).to_contain_text("128 kcal")
    page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#fm")).to_have_text("Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.")
    page.wait_for_timeout(300)
    assert sent == []
    rows.nth(1).get_by_role("button", name="Brot entfernen").click()
    page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#toast")).to_contain_text("1 Zutat eingetragen")
    page.wait_for_timeout(300)
    assert sent == ["PUT"]
    entries = local.get(f"/api/diary?day={TODAY}").json()["entries"]
    assert [(e["name"], round(e["kcal"])) for e in entries] == [("Milch", 128)]


def test_scanner_says_why_the_camera_is_missing(browser, base_url):
    """A camera another app holds (or one that isn't allowed) shows the reason, not just no picture."""
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    context.add_init_script("""
        window.BarcodeDetector = class { static async getSupportedFormats() { return ['ean_13']; } async detect() { return []; } };
        Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia: async () => {
            throw new DOMException('busy', 'NotReadableError'); } } });""")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base_url)
    page.get_by_role("button", name="Profil").click()
    page.get_by_text("Produkte").first.click()
    page.locator("[data-act=scanProduct]").click()
    expect(page.locator("#sh")).to_have_text("Die Kamera wird gerade von einer anderen App benutzt. "
                                             "Foto vom Strichcode aufnehmen oder Nummer eintippen.")
    expect(page.locator("#scan")).to_have_count(0)
    context.close()
    assert errors == []


def test_general_foods_are_found_and_entered_by_the_piece(page, foods, monkeypatch):
    """Decision 0079: "Lauch" is there without a barcode, also as "Porree"; one piece is the default amount. Few
    results here and in the BLS: Open Food Facts is asked by itself and says it knows nothing more."""
    asked = []
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: asked.append((text, auto)) or [])
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("Porree")
    row = page.locator("#ar .row.product").first
    expect(row).to_contain_text("Lauch/Porree36 kcal / 100 g · allgemein")
    expect(page.locator("#off")).to_contain_text("Open Food Facts kennt dazu nichts")
    assert asked == [("Porree", True)]
    page.get_by_placeholder("Lebensmittel suchen …").fill("Lauch")
    row = page.locator("#ar .row.product").first  # before Lauchzwiebel, Knoblauch and Schnittlauch
    expect(row).to_contain_text("Lauch/Porree")
    expect(page.locator("#bls")).to_contain_text("Lauchcremesuppe")  # enough found: Open Food Facts waits for a tap
    expect(page.get_by_role("button", name="Bei Open Food Facts suchen")).to_be_visible()
    row.locator(".pick").click()
    expect(page.locator("#fa")).to_have_value("1")
    expect(page.locator("#fu")).to_have_value("piece")
    expect(page.locator("#fv")).to_contain_text("72 kcal")  # one stick of 200 g


def test_a_dish_from_the_bls_is_entered_and_then_one_of_the_products(page, monkeypatch):
    """Decision 0080: the Bundeslebensmittelschlüssel comes after the own products; a picked food is a product."""
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: [])
    page.get_by_role("button", name="Mittag eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("Gulasch")
    expect(page.locator("#ar h4").first).to_have_text("Bundeslebensmittelschlüssel")
    page.locator("#bls .row", has_text="Gulasch (mit Rindfleisch)").click()
    page.locator("#fa").fill("300")
    expect(page.locator("#fv")).to_contain_text("372 kcal")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#app")).to_contain_text("Gulasch (mit Rindfleisch)")
    page.get_by_role("button", name="Abend eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("Gulasch")
    expect(page.locator("#ar .row.product").first).to_contain_text("Gulasch (mit Rindfleisch)124 kcal / 100 g · allgemein")
    expect(page.locator("#bls")).not_to_contain_text("Gulasch (mit Rindfleisch)")


def test_open_food_facts_waits_for_a_tap_when_enough_own_products_match(page, local, monkeypatch):
    """Decision 0079: five own products are enough; a tap still searches, and what is already here isn't shown twice."""
    for n in range(5):
        seed_product(local, f"Milch {n}", ean=["40084060", "4006040000006", "96385074", "036000291452", "4006381333931"][n])
    asked = []
    drafts = [{"ean": "40084060", "name": "Milch 0", "kcal": 64}, {"ean": "4000417025005", "name": "Hafermilch", "kcal": 45}]
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: asked.append(auto) or drafts)
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("Milch")
    expect(page.locator("#ar > .list").first.locator(".row.product")).to_have_count(5)
    page.wait_for_timeout(1600)
    assert asked == []
    page.get_by_role("button", name="Bei Open Food Facts suchen").click()
    expect(page.locator("#off .row")).to_have_count(1)
    expect(page.locator("#off")).to_contain_text("Hafermilch")
    assert asked == [False]


def test_the_general_foods_are_folded_on_the_products_page(page, local, foods):
    seed_product(local, "Skyr")
    open_products(page)
    expect(page.locator("#pl")).to_contain_text("Skyr")
    expect(page.locator("#pl")).not_to_contain_text("Banane")
    page.get_by_role("button", name="168 Lebensmittel ohne Strichcode").click()
    expect(page.locator("#pl")).to_contain_text("Banane")
    page.locator("#pq").fill("Banane")
    expect(page.locator("#pl .row.product")).to_have_count(1)


# --- Review 2026-12-22, frontend findings (decision 0086) -------------------------------------------

def test_a_weight_entered_offline_shows_in_the_card_chart_and_list(page, local):
    """FE-7: the waiting value counts at once, marked as not sent yet; it goes out once online."""
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    local.put("/api/profile", json={"height_cm": 180, "start_weight": 90, "target_weight": 80})
    local.put(f"/api/measurements/weight/{week_ago}", json={"value": 86})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".big-value")).to_contain_text("86,0 kg")
    go_offline(page)
    page.locator("#mv").fill("85")
    page.get_by_role("button", name="Eintragen").click()
    expect(page.locator(".big-value")).to_contain_text("85,0 kg")
    expect(page.locator(".target-left")).to_contain_text("noch 5,0 kg bis zum Ziel")
    expect(page.locator(".bmi")).to_contain_text("26,2")
    expect(page.locator(".line-chart circle")).to_have_count(2)
    expect(page.locator(".row.measure").first).to_contain_text("−1,0 kg")
    expect(page.locator(".row.measure").first.locator(".pending")).to_have_count(1)
    expect(page.locator(".row.measure").nth(1).locator(".pending")).to_have_count(0)
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".row.measure .pending")).to_have_count(0)
    assert local.get("/api/report?kind=weight").json()["latest"]["value"] == 85


def test_a_waiting_edit_of_the_first_weight_keeps_the_change_in_the_period(page, local):
    """BUG-122: the first value of the period keeps its change to the last value before the period while an edit of
    an older day waits."""
    first, last, shown = ((date.today() - timedelta(days=n)).isoformat() for n in (90, 60, 5))
    for day, value in ((first, 90), (last, 88), (shown, 86)):
        local.put(f"/api/measurements/weight/{day}", json={"value": value})
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("−2,0 kg")
    go_offline(page)
    save_weight(page, first, 91)
    expect(page.locator(".notice", has_text="Noch nicht übertragen")).to_contain_text("91,0 kg")
    expect(page.locator(".row.measure")).to_contain_text("−2,0 kg")
    save_weight(page, last, 87)  # the last one before the period does count
    expect(page.locator(".row.measure")).to_contain_text("−1,0 kg")


@pytest.mark.parametrize("days, deleted, card, row", [
    ((90, 75, 60, 5), 60, "86,0 kg", "86,0 kg"), ((100, 80, 60, 5), 100, "86,0 kg", "86,0 kg−2,0 kg"),
    ((100, 80, 60), 60, "Der letzte Wert steht hier, sobald die Änderung übertragen ist.", None),
], ids=["the last before the period", "the first", "the latest"])
def test_the_bericht_leaves_out_what_a_waiting_deletion_makes_unknown(page, local, days, deleted, card, row):
    """BUG-162: with a value before the period deleted offline, „1 Monat“ doesn't take another one for it: no wrong
    change, no wrong „seit Start“, no older value as the latest. Once sent, the figures are back."""
    ago = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
    for n, value in zip(days, (92, 90, 88, 86), strict=False):
        local.put(f"/api/measurements/weight/{ago(n)}", json={"value": value})
    page.get_by_role("button", name="Bericht").click()
    page.get_by_role("button", name="6 Monate").click()
    expect(page.locator(".row.measure")).to_have_count(len(days))
    go_offline(page)
    page.locator(f'.row.measure[data-day="{ago(deleted)}"]').click()
    page.locator("#dlg").get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.measure")).to_have_count(len(days) - 1)
    page.get_by_role("button", name="1 Monat").click()
    expect(page.locator("#app .panel").first).to_contain_text(card)
    if deleted != 60 or row is None:
        expect(page.locator("#app .panel").first).not_to_contain_text("seit Start")
    if row:
        expect(page.locator(".row.measure .q")).to_have_text(row)
    page.context.set_offline(False)
    back_online(page)
    expect(page.locator(".notice", has_text="Noch nicht übertragen")).to_have_count(0)
    expect(page.locator("#app .panel").first).to_contain_text("seit Start")
    if row:
        expect(page.locator(".row.measure .q")).to_have_text("86,0 kg−4,0 kg" if deleted == 60 else "86,0 kg−2,0 kg")


def test_a_bericht_copy_from_an_older_version_keeps_the_change_in_the_period(page, local):
    """BUG-122: a report without the last value before the period (a copy stored before that came) still shows the right
    change on the first row while a value waits."""
    for n, value in ((90, 90), (60, 88), (5, 86)):
        local.put(f"/api/measurements/weight/{(date.today() - timedelta(days=n)).isoformat()}", json={"value": value})

    def older(route):
        report = local.get("/api/" + route.request.url.split("/api/")[1]).json()
        route.fulfill(json={k: v for k, v in report.items() if k != "before"})
    page.route("**/api/report?*", older)
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure")).to_contain_text("−2,0 kg")
    go_offline(page)
    save_weight(page, TODAY, 85)
    expect(page.locator(".row.measure")).to_have_count(2)
    expect(page.locator(".row.measure").first).to_contain_text("−1,0 kg")
    expect(page.locator(".row.measure").last).to_contain_text("−2,0 kg")


@pytest.mark.parametrize("day, value", [(90, 96), (60, None), (90, None)], ids=["first edited", "last deleted", "first deleted"])
def test_a_bericht_copy_from_an_older_version_leaves_out_what_an_older_change_makes_unknown(page, local, day, value):
    """BUG-122: without the last value before the period in the copy, no wrong change and no wrong „seit Start“ show
    while a change of a day before the period waits."""
    ago = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
    for n, v in ((90, 95), (60, 88), (5, 86)):
        local.put(f"/api/measurements/weight/{ago(n)}", json={"value": v})

    def older(route):
        report = local.get("/api/" + route.request.url.split("/api/")[1]).json()
        route.fulfill(json={k: v for k, v in report.items() if k != "before"})
    page.route("**/api/report?*", older)
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".row.measure .q")).to_have_text("86,0 kg−2,0 kg")
    page.get_by_role("button", name="6 Monate").click()
    expect(page.locator(".row.measure")).to_have_count(3)
    go_offline(page)
    page.locator(f'.row.measure[data-day="{ago(day)}"]').click()
    if value:
        page.locator("#mx").fill(str(value))
    page.locator("#dlg").get_by_role("button", name="Speichern" if value else "Löschen").click()
    expect(page.locator("#dlg")).not_to_be_visible()
    page.get_by_role("button", name="1 Monat").click()
    expect(page.locator(".row.measure")).to_have_count(1)
    expect(page.locator(".row.measure .q")).to_have_text("86,0 kg")
    expect(page.locator(".big-value")).to_contain_text("86,0 kg")
    expect(page.locator("#app .panel").first).not_to_contain_text("seit Start")


def test_a_shared_phone_sends_no_change_as_another_person(browser, base_url, local):
    """SEC-4: Anna's change queued offline isn't sent with Ben's session, even when his profile is slow, and
    Ben doesn't see Anna's copy; it goes out when Anna opens the app again."""
    anna = {"X-Remote-User-Id": "u-anna", "X-Remote-User-Name": "anna", "X-Remote-User-Display-Name": "Anna"}
    ben = {"X-Remote-User-Id": "u-ben", "X-Remote-User-Name": "ben", "X-Remote-User-Display-Name": "Ben"}
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    context.set_extra_http_headers(anna)
    page = context.new_page()
    page.goto(base_url)
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".quick-measure")).to_be_visible()
    go_offline(page)
    page.locator("#mv").fill("61,5")
    page.locator(".quick-measure").get_by_role("button", name="Eintragen").click()
    expect(page.locator(".big-value")).to_contain_text("61,5 kg")
    page.close()
    context.set_offline(False)

    context.set_extra_http_headers(ben)
    context.add_init_script("""(() => {  // Ben's profile answers late
      const fetch0 = window.fetch;
      window.fetch = (url, opts) => (String(url).endsWith('api/profile')
        ? new Promise((r) => setTimeout(r, 2500)).then(() => fetch0(url, opts)) : fetch0(url, opts));
    })()""")
    page = context.new_page()
    page.goto(base_url)
    page.wait_for_timeout(2000)
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator(".quick-measure")).to_be_visible()
    expect(page.locator("#app")).not_to_contain_text("61,5")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    for who in (anna, ben):
        assert TestClient(main.app, headers=who).get("/api/report?kind=weight").json()["latest"] is None
    stored = page.evaluate("Object.keys(localStorage).filter((k) => k.startsWith('nutrition_tracker.u-anna.'))")
    assert stored == ["nutrition_tracker.u-anna.queue"]  # Anna's copy is gone, her change kept
    page.close()

    context.set_extra_http_headers(anna)
    page = context.new_page()
    page.goto(base_url)
    for _ in range(50):
        if TestClient(main.app, headers=anna).get("/api/report?kind=weight").json()["latest"]:
            break
        page.wait_for_timeout(200)
    assert TestClient(main.app, headers=anna).get("/api/report?kind=weight").json()["latest"]["value"] == 61.5
    context.close()


def test_a_restore_the_server_skipped_leaves_no_entry(page, local):
    """FE-9: the meal was recorded again meanwhile, so the server doesn't bring the entry back."""
    p = seed_product(local)
    seed_entry(local, p["id"])
    page.reload()
    page.locator(".row.entry").click()
    page.get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.entry")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    page.route("**/api/entries/bulk", lambda route: route.fulfill(json={"changed": 1, "entries": []}))
    page.route("**/api/entries?*", lambda route: route.abort())  # only the answer of the restore counts
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".status")).to_have_count(1)  # offline now: the diary comes from the phone's copy
    page.wait_for_timeout(300)
    expect(page.locator(".row.entry")).to_have_count(0)


def test_a_change_sent_while_a_dialog_was_open_shows_once_it_closes(page, local):
    """FE-8: the update skipped under the dialog is drawn when it closes with Abbrechen."""
    p = seed_product(local)
    seed_entry(local, p["id"])
    page.reload()
    go_offline(page)
    page.locator(".row.entry").click()
    page.locator("#fa").fill("80")
    page.get_by_role("button", name="Speichern").click()
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    page.locator(".row.entry").click()
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    page.get_by_role("button", name="Abbrechen").click()
    expect(page.locator(".row.entry .pending")).to_have_count(0)


def test_two_tabs_send_every_change_once(browser, base_url, local):
    """FE-12: two tabs flushing the same queue lose nothing and send nothing twice."""
    p = seed_product(local)
    context = browser.new_context(viewport=PHONE, locale="de-DE")
    one = context.new_page()
    one.goto(base_url)
    two = context.new_page()
    two.goto(base_url)
    one.wait_for_load_state("networkidle")
    two.wait_for_load_state("networkidle")
    context.set_offline(True)
    for n, kcal in enumerate([100, 200, 300]):
        one.get_by_role("button", name="Abend eintragen").click()
        one.get_by_role("button", name="Schnelleintrag (nur kcal)").click()
        one.locator("#qn").fill(f"Snack {n}")
        one.locator("#qk").fill(str(kcal))
        one.get_by_role("button", name="Eintragen", exact=True).click()
        expect(one.locator(".row.entry")).to_have_count(n + 1)
    context.set_offline(False)
    for pg in (one, two):
        pg.evaluate("window.dispatchEvent(new Event('online'))")
    expect(one.locator(".status")).to_have_count(0)
    expect(two.locator(".status")).to_have_count(0)
    assert sorted(e["kcal"] for e in local.get(f"/api/diary?day={TODAY}").json()["entries"]) == [100, 200, 300]
    assert p  # the product only makes the add dialog the usual one
    context.close()


def test_failed_requests_leave_the_heart_and_buttons_as_they_were(page, local):
    """FE-10: a favourite that wasn't saved stays off; Speichern works again after a failed try offline."""
    seed_product(local)
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()
    page.route("**/api/favorites/*", lambda route: route.fulfill(status=500, json={"detail": "Kaputt"}))
    heart = page.get_by_role("button", name="Favorit", exact=True)
    heart.click()
    expect(page.locator("#toast")).to_contain_text("Kaputt")
    expect(heart).to_have_attribute("aria-pressed", "false")
    expect(heart).to_be_enabled()
    page.unroute("**/api/favorites/*")
    heart.click()
    expect(heart).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Abbrechen").click()
    open_products(page)
    page.get_by_role("button", name="Von Hand").click()
    page.locator("#pn").fill("Skyr")
    page.locator("#pv-kcal").fill("63")
    page.context.set_offline(True)
    save = page.locator("#dlg").get_by_role("button", name="Speichern")
    save.click()
    expect(page.locator("#toast")).to_contain_text("Keine Verbindung")
    expect(save).to_be_enabled()
    page.context.set_offline(False)
    save.click()
    expect(page.locator("#pl")).to_contain_text("Skyr")


def test_an_expired_session_offers_to_load_again(page):
    """FE-15: a 401 from the ingress isn't a dead spot that passes: Neu laden."""
    page.wait_for_load_state("networkidle")
    page.route("**/api/**", lambda route: route.fulfill(status=401, body="Unauthorized"))
    page.get_by_role("button", name="Bericht").click()
    expect(page.locator("#toast")).to_contain_text("Die Sitzung ist abgelaufen.")
    page.unroute("**/api/**")
    page.locator("#toast").get_by_role("button", name="Neu laden").click()
    expect(page.locator("nav")).to_be_visible()


def test_a_second_question_replaces_the_first(page):
    """FE-15: ask() while a question is open: the first counts as cancelled, the second gets the answer."""
    page.evaluate("""() => import('./js/ui.js').then((ui) => {
      window.first = ui.ask('Erste Frage?');
      window.second = ui.ask('Zweite Frage?', { ok: 'Ja' });
    })""")
    expect(page.locator("#ask")).to_contain_text("Zweite Frage?")
    assert page.evaluate("() => window.first") is False
    page.locator("#ask").get_by_role("button", name="Ja").click()
    assert page.evaluate("() => window.second") is True
    expect(page.locator("#ask")).not_to_be_visible()


def test_js_measurements_waiting_to_be_sent(js):
    """FE-7: the report with the measurements still in the queue, as the server would answer once they are sent."""
    since = "2026-11-22"
    server = {"kind": "weight", "since": since, "height_cm": 180, "target": 80, "start": 90,
              "first": {"day": "2026-10-01", "value": 92}, "before": {"day": "2026-11-10", "value": 90},
              "latest": {"day": "2026-12-15", "value": 86},
              "values": [{"day": "2026-12-01", "value": 88, "change": -2, "bmi": 27.2},
                         {"day": "2026-12-15", "value": 86, "change": -2, "bmi": 26.5}]}
    put = lambda day, v: {"req": {"path": f"measurements/weight/{day}", "method": "PUT", "body": {"value": v}}}  # noqa: E731
    delete = lambda day: {"req": {"path": f"measurements/weight/{day}", "method": "DELETE"}}  # noqa: E731
    other = {"req": {"path": "measurements/waist/2026-12-20", "method": "PUT", "body": {"value": 90}}}

    assert js("store.js", "withWaiting", server, [other], 90) == server  # nothing of this kind waits
    got = js("store.js", "withWaiting", server, [put("2026-12-20", 85)], 90)
    assert got["latest"] == {"day": "2026-12-20", "value": 85, "pending": True}
    assert got["values"][-1] == {"day": "2026-12-20", "value": 85, "change": -1, "bmi": 26.2, "pending": True}
    assert (got["since_start"], got["to_target"], got["progress"], got["bmi"]) == (-5, 5, 50, 26.2)
    got = js("store.js", "withWaiting", server, [delete("2026-12-15")], 90)  # the latest deleted: the one before
    assert got["latest"] == {"day": "2026-12-01", "value": 88} and [v["day"] for v in got["values"]] == ["2026-12-01"]
    got = js("store.js", "withWaiting", server, [put("2026-12-01", 87.5), delete("2026-12-01")], 90)  # in order
    assert [v["value"] for v in got["values"]] == [86] and got["values"][0]["change"] == -4  # from the 90 before
    got = js("store.js", "withWaiting", {**server, "kind": "waist", "values": [], "first": None, "before": None, "latest": None}, [other])
    assert got["latest"] == {"day": "2026-12-20", "value": 90, "pending": True} and got["values"][0]["change"] is None
    got = js("store.js", "withWaiting", server, [put("2026-10-01", 95), put("2026-10-20", 94)], 90)  # BUG-122: older ones
    assert [v["change"] for v in got["values"]] == [-2, -2] and got["first"]["value"] == 95
    got = js("store.js", "withWaiting", server, [put("2026-11-10", 91)], 90)  # the last one before the period itself
    assert [v["change"] for v in got["values"]] == [-3, -2]
    older = {k: v for k, v in server.items() if k != "before"}  # a copy or an answer from before 0.19
    for ops, changes in [([put("2026-12-20", 85)], [-2, -2, -1]), ([put("2026-12-01", 87)], [-3, -1]), ([delete("2026-12-15")], [-2]),
                         ([put("2026-12-01", 87), delete("2026-12-15")], [-3])]:
        got = js("store.js", "withWaiting", older, ops, None)
        assert [v["change"] for v in got["values"]] == changes and got["first"]["value"] == got["start"] == 92, ops
    # A change of a day before the period: which one the last value there was from isn't known, so what rests on them is left out.
    for op in (put("2026-10-01", 95), put("2026-11-05", 91), delete("2026-11-10"), delete("2026-10-01")):
        got = js("store.js", "withWaiting", older, [op], None)
        assert [v["change"] for v in got["values"]] == [None, -2] and got["latest"]["value"] == 86, op
        assert (got["first"], got["start"], got["since_start"], got["progress"]) == (None, None, None, None), op
        assert js("store.js", "withWaiting", older, [op], 90)["since_start"] == -4, op  # the profile's start weight
    got = js("store.js", "withWaiting", older, [delete("2026-12-01"), delete("2026-12-15")], 90)
    assert got["latest"] is None and got["latestUnknown"] and got["values"] == []  # not the first: there is a later one
    got = js("store.js", "withWaiting", {**older, "values": [], "latest": {"day": "2026-11-10", "value": 90}}, [put("2026-12-20", 85)], 90)
    assert [v["change"] for v in got["values"]] == [-5]
    got = js("store.js", "withWaiting", {**older, "first": server["latest"], "values": [{**server["values"][1], "change": None}]},
             [put("2026-12-20", 85)], 90)
    assert [v["change"] for v in got["values"]] == [None, -1]
    got = js("store.js", "withWaiting", {**server, "start": 86, "first": server["latest"], "before": None, "values": server["values"][1:]},
             [put("2026-11-01", 87)], None)  # before the period, earlier than the first: the new start
    assert got["first"]["value"] == 87 and got["start"] == 87


def test_js_a_waiting_deletion_leaves_out_what_is_not_known(js):
    """BUG-162: the report names only the first and the last value before the period. With one of them deleted or moved,
    the next one isn't known: the figure that rests on it is left out. What is known still counts."""
    at = lambda day, value: {"day": day, "value": value}  # noqa: E731
    in_period = [{**at("2026-12-01", 88), "change": -2, "bmi": None}]
    server = {"kind": "weight", "since": "2026-11-22", "height_cm": None, "target": 80, "first": at("2026-10-01", 92),
              "before": at("2026-11-10", 90), "latest": at("2026-12-01", 88), "values": in_period}
    empty = {**server, "values": [], "latest": server["before"]}  # nothing in the period
    only = {**server, "first": server["before"]}  # one value before the period
    put = lambda day, v: {"req": {"path": f"measurements/weight/{day}", "method": "PUT", "body": {"value": v}}}  # noqa: E731
    delete = lambda day: {"req": {"path": f"measurements/weight/{day}", "method": "DELETE"}}  # noqa: E731
    before, first = delete("2026-11-10"), delete("2026-10-01")
    for report, ops, expected in [  # changes, first, latest, since_start, latestUnknown
        (server, [before], ([None], 92, 88, -4, None)),
        (server, [before, put("2026-11-05", 91)], ([None], 92, 88, -4, None)),  # one between may still be later
        (server, [before, put("2026-11-15", 91)], ([-3], 92, 88, -4, None)),
        (server, [before, put("2026-11-10", 91)], ([-3], 92, 88, -4, None)),  # entered again
        (server, [before, put("2026-12-05", 87)], ([None, -1], 92, 87, -5, None)),  # moved into the period
        (server, [first], ([-2], None, 88, None, None)),
        (server, [first, put("2026-10-05", 91)], ([-2], None, 88, None, None)),
        (server, [first, put("2026-09-01", 95)], ([-2], 95, 88, -7, None)),
        (server, [delete("2026-12-01")], ([], 92, 90, -2, None)),
        (empty, [before], ([], 92, None, None, True)),
        (empty, [before, first], ([], None, None, None, True)),
        (empty, [before, put("2026-12-05", 87)], ([None], 92, 87, -5, None)),
        (only, [before], ([None], 88, 88, 0, None)),  # nothing else before the period: all is known
        ({**empty, "first": server["before"]}, [before], ([], None, None, None, None)),
    ]:
        got = js("store.js", "withWaiting", report, ops, None)
        value = lambda k, got=got: got[k] and got[k]["value"]  # noqa: E731
        assert ([v["change"] for v in got["values"]], value("first"), value("latest"), got["since_start"], got.get("latestUnknown")) == expected, ops


def test_js_an_undone_measurement_is_not_shown_but_waits(js):
    """BUG-074: a waiting change whose undo waits too (marked undo) doesn't count; its day is still marked as
    waiting, and a later change of the day counts."""
    server = {"kind": "waist", "since": "2026-11-22", "height_cm": None, "target": None,
              "first": {"day": "2026-12-01", "value": 88}, "before": None, "latest": {"day": "2026-12-15", "value": 86},
              "values": [{"day": "2026-12-01", "value": 88, "change": None, "bmi": None},
                         {"day": "2026-12-15", "value": 86, "change": -2, "bmi": None}]}
    put = lambda day, v: {"req": {"path": f"measurements/waist/{day}", "method": "PUT", "body": {"value": v}}}  # noqa: E731
    undone = {**put("2026-12-15", 90), "undo": {"from_value": None}}
    got = js("store.js", "withWaiting", server, [undone])
    assert got["values"] == [server["values"][0], {**server["values"][1], "pending": True}]
    assert got["latest"] == {"day": "2026-12-15", "value": 86, "pending": True}
    got = js("store.js", "withWaiting", server, [undone, put("2026-12-15", 87)])
    assert got["latest"] == {"day": "2026-12-15", "value": 87, "pending": True}
    got = js("store.js", "withWaiting", server, [{**put("2026-12-20", 90), "undo": {"from_value": None}}])
    assert got["latest"] == server["latest"] and len(got["values"]) == 2  # a day without a value stays empty


def test_js_undo_of_a_measurement(js):
    """BUG-059: the requests that undo a value's PUT, from the day's earlier value (was) and the old day's value."""
    path = "measurements/weight/2026-10-01"
    at = lambda day: f"measurements/weight/{day}"  # noqa: E731
    check_table(js, "store.js", "measureUndo", [
        ({"path": path, "body": {"value": 86}}, None, None, [{"path": path, "method": "DELETE"}]),
        ({"path": path, "body": {"value": 86}}, 85, None, [{"path": path, "method": "PUT", "body": {"value": 85}}]),
        ({"path": path, "body": {"value": 86, "from_day": "2026-12-20"}}, None, 86,  # moved onto an empty day: moved back
         [{"path": at("2026-12-20"), "method": "PUT", "body": {"value": 86, "from_day": "2026-10-01"}}]),
        ({"path": path, "body": {"value": 87, "from_day": "2026-12-20"}}, 85, 86,  # onto a day with a value: both back
         [{"path": path, "method": "PUT", "body": {"value": 85}}, {"path": at("2026-12-20"), "method": "PUT", "body": {"value": 86}}]),
    ])


def test_js_escaping_covers_single_quotes(js):
    check_table(js, "format.js", "esc", [("it's", "it&#39;s"), ('<a href="x">&', "&lt;a href=&quot;x&quot;&gt;&amp;"), (None, "")])


# --- Feature 0003: swipe left on a diary entry to delete it -----------------------------------------
# Touch gestures are synthesized as in the Essensplaner's Kochmodus test: a context with has_touch, then
# touchstart, ten touchmoves and touchend on the row (Touch needs a touch-enabled context).

SWIPE_ROW = """([selector, index, dx, dy, end, click]) => {
  const row = document.querySelectorAll(selector)[index];
  const target = row.querySelector('span') || row;
  const r = row.getBoundingClientRect();
  const x0 = dx < 0 ? r.right - 20 : r.left + 20;
  const y0 = r.top + r.height / 2;
  const touch = (x, y) => new Touch({ identifier: 1, target, clientX: x, clientY: y, pageX: x + scrollX, pageY: y + scrollY });
  const fire = (type, x, y, down) => target.dispatchEvent(new TouchEvent(type, {
    touches: down ? [touch(x, y)] : [], targetTouches: down ? [touch(x, y)] : [], changedTouches: [touch(x, y)],
    bubbles: true, cancelable: true }));
  fire('touchstart', x0, y0, true);
  for (let i = 1; i <= 10; i++) fire('touchmove', x0 + (dx * i) / 10, y0 + (dy * i) / 10, true);
  if (end) {
    fire('touchend', x0 + dx, y0 + dy, false);
    if (click) target.click(); // some browsers send a click after a short drag
  }
}"""
END_TOUCH = """([selector, index]) => {
  const row = document.querySelectorAll(selector)[index];
  const target = row.querySelector('span') || row;
  const r = row.getBoundingClientRect();
  const t = new Touch({ identifier: 1, target, clientX: r.right - 20, clientY: r.top + r.height / 2 });
  target.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [t], bubbles: true, cancelable: true }));
}"""
# What shows at the right end of the row's place: its background colour (or null), whether it is the error
# colour of the theme, whether „Löschen“ is written there (an element or a ::before/::after) and an icon.
UNDER_THE_ROW = """([selector, index]) => {
  const row = document.querySelectorAll(selector)[index];
  const list = row.closest('.list');
  const probe = document.createElement('div');
  probe.style.backgroundColor = 'var(--error-color)';
  document.body.append(probe);
  const error = getComputedStyle(probe).backgroundColor;
  probe.remove();
  const box = list.getBoundingClientRect();
  const r = row.getBoundingClientRect();
  const hit = document.elementFromPoint(box.right - 30, r.top + r.height / 2);
  const clear = (c) => !c || c === 'transparent' || c === 'rgba(0, 0, 0, 0)';
  let bg = null, text = false, svg = false;
  for (let n = hit; n && n !== list.parentElement; n = n.parentElement) {
    for (const pseudo of ['::before', '::after']) {
      const s = getComputedStyle(n, pseudo);
      if (s.content && s.content.includes('Löschen')) { text = true; if (bg == null && !clear(s.backgroundColor)) bg = s.backgroundColor; }
    }
    if (bg == null && !clear(getComputedStyle(n).backgroundColor)) bg = getComputedStyle(n).backgroundColor;
    if (!text && n !== row && n.textContent.includes('Löschen')) { text = true; svg = svg || !!n.querySelector('svg'); }
    if (n === row) break;
  }
  return { bg, error, isError: bg === error, text, svg };
}"""
NAME_LEFT = "([selector, index]) => document.querySelectorAll(selector)[index].querySelector('span').getBoundingClientRect().left"
ENTRY = ".row.entry:not(.parked)"


@pytest.fixture
def touch(browser, base_url):
    """The page on a phone with a touch screen."""
    errors = []
    context = browser.new_context(viewport=PHONE, locale="de-DE", has_touch=True)
    pg = context.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: "Content Security Policy" in m.text and errors.append(m.text))
    pg.goto(base_url)
    yield pg
    context.close()
    assert errors == [], f"JavaScript errors: {errors}"


def swipe(page, dx, dy=0, index=0, selector=ENTRY, end=True, click=True):
    page.evaluate(SWIPE_ROW, [selector, index, dx, dy, end, click])


def two_breakfast_entries(local, page):
    """Haferflocken 50 g (185 kcal) at 08:00 and 80 g (296 kcal) at 08:30: 481 kcal on the day."""
    p = seed_product(local)
    first = seed_entry(local, p["id"], time_="08:00", amount=50)
    second = seed_entry(local, p["id"], time_="08:30", amount=80)
    page.reload()
    expect(page.locator(ENTRY)).to_have_count(2)
    expect(page.locator(".summary")).to_contain_text("481 kcal gegessen")
    return first, second


def server_entries(local):
    return local.get(f"/api/diary?day={TODAY}").json()["entries"]


def wait_for_server(page, local, n):
    page.wait_for_load_state("networkidle")
    for _ in range(50):
        if len(server_entries(local)) == n:
            return
        page.wait_for_timeout(100)
    assert len(server_entries(local)) == n


def test_a_full_left_swipe_deletes_the_entry_at_once(touch, local):
    """AC-1: 200 px of a 358 px row (more than 40 %), straight left: gone, totals drop, DELETE sent; no sheet,
    no question, also when the browser sends a click after the drag."""
    page = touch
    first, second = two_breakfast_entries(local, page)
    expect(page.locator(ENTRY).nth(1)).to_contain_text("80 g")
    with page.expect_request(lambda r: r.method == "DELETE" and r.url.endswith(f"/api/entries/{second}"), timeout=5000):
        swipe(page, -200, 10, index=1)
    expect(page.locator(ENTRY)).to_have_count(1)
    expect(page.locator(ENTRY)).to_contain_text("50 g")
    expect(page.locator(".summary")).to_contain_text("185 kcal gegessen")
    expect(page.locator(".slot", has_text="Frühstück").locator(".section-hd small")).to_contain_text("185 kcal")
    expect(page.locator("#dlg[open]")).to_have_count(0)
    expect(page.locator("#ask[open]")).to_have_count(0)
    wait_for_server(page, local, 1)
    assert [e["id"] for e in server_entries(local)] == [first]


def test_a_swipe_delete_can_be_undone(touch, local):
    """AC-2: the snackbar „Eintrag gelöscht“ with „Rückgängig“ brings the entry back with its id, values, slot and time."""
    page = touch
    first, second = two_breakfast_entries(local, page)
    before = {e["id"]: e for e in server_entries(local)}[second]
    swipe(page, -200, index=1)
    expect(page.locator(ENTRY)).to_have_count(1)
    expect(page.locator("#toast")).to_contain_text("Eintrag gelöscht")
    wait_for_server(page, local, 1)
    with page.expect_request(lambda r: r.method == "POST" and r.url.endswith("/api/entries/bulk"), timeout=5000) as sent:
        page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    assert sent.value.post_data_json == {"action": "restore", "ids": [second]}
    expect(page.locator(ENTRY)).to_have_count(2)
    expect(page.locator(".slot", has_text="Frühstück").locator(ENTRY, has_text="80 g")).to_contain_text("08:30")
    expect(page.locator(".summary")).to_contain_text("481 kcal gegessen")
    wait_for_server(page, local, 2)
    after = {e["id"]: e for e in server_entries(local)}[second]
    keys = ("day", "slot", "time", "grams", "kcal", "protein", "carbs", "fat", "product_id")
    assert {k: after[k] for k in keys} == {k: before[k] for k in keys}


def test_short_right_and_vertical_drags_delete_and_open_nothing(touch, local):
    """AC-3: 100 px left (over 60 px, under 40 % of the row), a right drag, a diagonal and a vertical drag leave the
    day as it is and open no sheet; the rows keep vertical scrolling to the browser. Then a full swipe does delete."""
    page = touch
    two_breakfast_entries(local, page)
    expect(page.locator(ENTRY).first).to_have_css("touch-action", "pan-y")  # a redraw may replace the row meanwhile (BUG-113)
    for dx, dy, click in [(-100, 0, True), (200, 0, False), (-200, 120, False), (-10, 200, False)]:
        swipe(page, dx, dy, index=0, click=click)
        page.wait_for_timeout(400)
        expect(page.locator(ENTRY)).to_have_count(2)
        expect(page.locator(".summary")).to_contain_text("481 kcal gegessen")
        expect(page.locator("#dlg[open]")).to_have_count(0)
    assert len(server_entries(local)) == 2
    swipe(page, -200, index=0)  # the control: the same row does go with a full swipe
    expect(page.locator(ENTRY)).to_have_count(1)


def test_the_row_follows_the_finger_over_the_delete_layer_and_slides_back(touch, local):
    """AC-4: during a left drag the row moves with the finger and behind it the error colour shows with
    „Löschen“; released below the threshold it returns to its place."""
    page = touch
    two_breakfast_entries(local, page)
    at_rest = page.evaluate(NAME_LEFT, [ENTRY, 0])
    assert not page.evaluate(UNDER_THE_ROW, [ENTRY, 0])["isError"]  # nothing red while untouched
    swipe(page, -100, index=0, end=False)
    page.wait_for_timeout(100)
    moved = page.evaluate(NAME_LEFT, [ENTRY, 0])
    assert moved <= at_rest - 60, (at_rest, moved)  # with the finger, not only a hint
    under = page.evaluate(UNDER_THE_ROW, [ENTRY, 0])
    assert under["isError"], under
    assert under["text"], under
    page.evaluate(END_TOUCH, [ENTRY, 0])
    page.wait_for_function(f"() => Math.abs(({NAME_LEFT})({json.dumps([ENTRY, 0])}) - {at_rest}) < 1", timeout=3000)
    assert not page.evaluate(UNDER_THE_ROW, [ENTRY, 0])["isError"]
    expect(page.locator(ENTRY)).to_have_count(2)


def test_tap_keys_and_selection_stay_and_no_swipe_in_selection_mode_or_under_a_sheet(touch, local):
    """AC-5: tap, Enter and Space still open the entry sheet with „Löschen“; in „Auswählen“ mode, under an open
    sheet or question a swipe deletes nothing; afterwards a swipe works again."""
    page = touch
    two_breakfast_entries(local, page)
    page.locator(ENTRY).first.click()
    expect(page.locator("#dlg[open]").get_by_role("button", name="Löschen")).to_be_visible()
    page.get_by_role("button", name="Abbrechen").click()
    expect(page.locator("#dlg[open]")).to_have_count(0)
    for key in ("Enter", " "):
        page.locator(ENTRY).first.focus()
        page.keyboard.press(key)
        expect(page.locator("#dlg[open]").get_by_role("button", name="Löschen")).to_be_visible()
        page.get_by_role("button", name="Abbrechen").click()
        expect(page.locator("#dlg[open]")).to_have_count(0)

    page.get_by_role("button", name="Auswählen").click()
    swipe(page, -200, index=0, click=False)
    page.wait_for_timeout(400)
    expect(page.locator(ENTRY)).to_have_count(2)
    expect(page.locator(".select-bar span")).to_have_text("Antippen")
    page.get_by_role("button", name="Fertig").click()

    page.get_by_role("button", name="Frühstück eintragen").click()  # the add sheet is open
    expect(page.locator("#dlg[open]")).to_have_count(1)
    swipe(page, -200, index=0, click=False)
    page.wait_for_timeout(400)
    page.keyboard.press("Escape")
    expect(page.locator("#dlg[open]")).to_have_count(0)
    expect(page.locator(ENTRY)).to_have_count(2)

    page.evaluate("import('./js/core.js').then((m) => { m.ask('Wirklich?'); })")  # a question is open
    expect(page.locator("#ask[open]")).to_have_count(1)
    swipe(page, -200, index=0, click=False)
    page.wait_for_timeout(400)
    page.keyboard.press("Escape")
    expect(page.locator("#ask[open]")).to_have_count(0)
    expect(page.locator(ENTRY)).to_have_count(2)
    assert len(server_entries(local)) == 2

    swipe(page, -200, index=0)
    expect(page.locator(ENTRY)).to_have_count(1)


def test_a_waiting_offline_barcode_row_is_not_swiped_away(touch, local):
    """AC-5 (user decision 2): only entries swipe; the „Unbekanntes Produkt“ row stays, an entry next to it goes."""
    page = touch
    p = seed_product(local)
    seed_entry(local, p["id"], time_="08:00")
    page.reload()
    park_barcode(page)
    expect(page.locator(".row.parked")).to_have_count(1)
    swipe(page, -200, selector=".row.parked", click=False)
    page.wait_for_timeout(400)
    expect(page.locator(".row.parked")).to_have_count(1)
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    swipe(page, -200, index=0)
    expect(page.locator(ENTRY)).to_have_count(0)
    expect(page.locator(".row.parked")).to_have_count(1)


def test_a_swipe_delete_offline_waits_and_is_sent_later(touch, local):
    """AC-6: offline the entry leaves the phone's copy at once and counts as one waiting change; online it reaches
    the server; „Rückgängig“ before sending brings it back."""
    page = touch
    first, second = two_breakfast_entries(local, page)
    go_offline(page)
    swipe(page, -200, index=1)
    expect(page.locator(ENTRY)).to_have_count(1)
    expect(page.locator(".summary")).to_contain_text("185 kcal gegessen")
    expect(page.locator(".status")).to_contain_text("Offline")
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    assert len(server_entries(local)) == 2  # not sent yet
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".status")).to_have_count(0)
    assert [e["id"] for e in server_entries(local)] == [first]

    go_offline(page)  # undo while still offline: back on the phone at once, on the server once online
    swipe(page, -200, index=0)
    expect(page.locator(ENTRY)).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(ENTRY)).to_have_count(1)
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".status")).to_have_count(0)
    wait_for_server(page, local, 1)
    assert [e["id"] for e in server_entries(local)] == [first]


def test_a_swipe_delete_offline_can_be_undone_after_it_was_sent(touch, local):
    """AC-6: deleted offline, sent once online, then „Rückgängig“: the entry is back on the server."""
    page = touch
    first, second = two_breakfast_entries(local, page)
    go_offline(page)
    swipe(page, -200, index=1)
    expect(page.locator(".status")).to_contain_text("1 Änderung wartet")
    page.context.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator(".status")).to_have_count(0)
    wait_for_server(page, local, 1)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(ENTRY)).to_have_count(2)
    wait_for_server(page, local, 2)
    assert {e["id"] for e in server_entries(local)} == {first, second}


def test_a_background_redraw_waits_for_the_end_of_a_swipe(touch, local):
    """AC-7: a sync that lands mid-gesture does not replace the row under the finger; it is drawn after the touch."""
    page = touch
    p = seed_product(local)
    seed_entry(local, p["id"], time_="08:00")
    page.reload()
    expect(page.locator(ENTRY)).to_have_count(1)
    page.wait_for_load_state("networkidle")
    page.evaluate(f"document.querySelector({json.dumps(ENTRY)}).dataset.mark = 'held'")
    swipe(page, -100, end=False)
    seed_entry(local, p["id"], time_="08:30", amount=80)  # new data from another device
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # syncs and wants to redraw
    page.wait_for_timeout(800)
    assert page.evaluate("!!document.querySelector('[data-mark=held]')?.isConnected"), "the row was replaced mid-swipe"
    page.evaluate(END_TOUCH, [ENTRY, 0])
    page.wait_for_function("() => !document.querySelector('[data-mark=held]')", timeout=5000)  # drawn after the touch
    expect(page.locator(ENTRY)).to_have_count(2)



def test_a_render_under_way_during_a_swipe_keeps_the_drag(touch, local):
    """Beyond the plan (implementation): a render that started before the touch (a load, a sync) replaces the row
    mid-drag; the drag carries on with the new row (offset and delete layer), and the swipe still deletes."""
    page = touch
    first, second = two_breakfast_entries(local, page)
    page.wait_for_load_state("networkidle")
    page.evaluate(f"document.querySelector({json.dumps(ENTRY)}).dataset.mark = 'old'")
    swipe(page, -100, index=0, end=False)
    page.evaluate("import('./js/core.js').then((m) => m.render())")
    page.wait_for_function("() => !document.querySelector('[data-mark=old]')", timeout=3000)
    row = page.locator(ENTRY).first
    assert row.evaluate("el => el.style.transform") == "translateX(-100px)"
    assert page.evaluate(UNDER_THE_ROW, [ENTRY, 0])["isError"]
    page.evaluate(END_TOUCH, [ENTRY, 0])  # ends 100 px left of the start: below the threshold, slides back
    page.wait_for_function("() => !document.querySelector('.swipe-under')", timeout=3000)
    swipe(page, -200, index=0)
    expect(page.locator(ENTRY)).to_have_count(1)
    wait_for_server(page, local, 1)
    assert [e["id"] for e in server_entries(local)] == [second]


# --- Busy state on slow actions (feature 0006) --------------------------------------------------------
# once() (ui.js) shows a spinner, aria-busy and a "Lädt …" status after 300 ms; the slow places run through it.
# A request is held (not answered) until the test lets it go, so "slow" doesn't depend on timing.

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


ONCE_TIMELINE = """async () => {
  const { once } = await import('./js/ui.js');
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const status = () => [...document.querySelectorAll('[role=status]')].map((s) => s.textContent.trim()).filter(Boolean);
  const snap = (el) => ({ disabled: el.disabled, busy: el.getAttribute('aria-busy'),
    spinners: el.querySelectorAll('.spinner').length, status: status() });
  const button = (text) => { const b = document.createElement('button'); b.textContent = text; document.body.append(b); return b; };
  const out = {};
  const quickEl = button('Schnell');
  const quick = once(quickEl, () => sleep(100).then(() => 'fertig'));
  await sleep(50);
  out.quickRunning = snap(quickEl);
  out.quickResult = await quick;
  await sleep(400);  // the timer must not fire after the end
  out.quickAfter = snap(quickEl);
  const slowEl = button('Langsam');
  let secondRan = false;
  const slow = once(slowEl, () => sleep(900).then(() => 42));
  await sleep(150);
  out.slowEarly = snap(slowEl);
  await sleep(400);
  out.slowBusy = snap(slowEl);
  out.second = (await once(slowEl, () => { secondRan = true; return 'zwei'; })) ?? null;
  out.secondRan = secondRan;
  out.slowResult = await slow;
  out.slowAfter = snap(slowEl);
  const failEl = button('Fehler');
  const failing = once(failEl, () => sleep(700).then(() => { throw new Error('Kaputt'); }));
  await sleep(500);
  out.failBusy = snap(failEl);
  out.failError = await failing.then(() => null, (e) => e.message);
  out.failAfter = snap(failEl);
  return out;
}"""


def test_js_once_shows_the_busy_state_only_after_300_ms_and_clears_it(js):
    """AC-1, AC-2: a quick action never shows it (AC-1 alone is today's behaviour, so it is checked here with
    AC-2); a slow one after about 300 ms: aria-busy, one spinner, "Lädt …" in a status region, all gone when it
    resolves or rejects; a second once() meanwhile returns undefined without running."""
    idle = {"disabled": False, "busy": None, "spinners": 0, "status": []}
    running = {"disabled": True, "busy": None, "spinners": 0, "status": []}
    busy = {"disabled": True, "busy": "true", "spinners": 1, "status": ["Lädt …"]}
    got = js.page.evaluate(ONCE_TIMELINE)
    assert got == {
        "quickRunning": running, "quickResult": "fertig", "quickAfter": idle,
        "slowEarly": running, "slowBusy": busy, "second": None, "secondRan": False, "slowResult": 42, "slowAfter": idle,
        "failBusy": busy, "failError": "Kaputt", "failAfter": idle,
    }


BUSY_LOOK = """async () => {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = 'css/base.css';
  await new Promise((r) => { link.onload = r; document.head.append(link); });
  const { once } = await import('./js/ui.js');
  const { icon } = await import('./js/icons.js');
  const make = (cls, inner) => {
    const b = document.createElement('button');
    b.className = cls;
    b.innerHTML = inner;
    document.body.append(b);
    return b;
  };
  const els = {
    primary: make('btn', String(icon('check')) + 'Speichern'),
    secondary: make('btn secondary', String(icon('upload')) + 'Aus Datei wiederherstellen'),
    iconOnly: make('icon-btn', String(icon('heartOutline'))),
    row: make('row product', '<span>Skyr Vanille – Milbona<small class="note">82 kcal / 100 g</small></span>'),
  };
  els.row.style.width = '390px';
  const widths = Object.fromEntries(Object.entries(els).map(([k, el]) => [k, el.getBoundingClientRect().width]));
  for (const el of Object.values(els)) once(el, () => new Promise((r) => setTimeout(r, 1500)));
  await new Promise((r) => setTimeout(r, 600));
  const out = {};
  for (const [k, el] of Object.entries(els)) {
    const s = el.querySelector('.spinner');
    const cs = getComputedStyle(el);
    const ss = s && getComputedStyle(s);
    const icons = [...el.querySelectorAll('.i')].filter((i) => getComputedStyle(i).display !== 'none').length;
    const r = el.getBoundingClientRect();
    const sr = s?.getBoundingClientRect();
    out[k] = {
      opacity: cs.opacity, color: cs.color, background: cs.backgroundColor,
      borders: ss ? [ss.borderTopColor, ss.borderRightColor, ss.borderBottomColor, ss.borderLeftColor] : null,
      shown: !!sr && sr.width > 0 && sr.height > 0, iconsShown: icons, wider: r.width - widths[k],
      rightHalf: !!sr && sr.left > r.left + r.width / 2,
      duration: ss?.animationDuration ?? null,
    };
  }
  return out;
}"""


def test_js_only_the_second_tap_of_a_double_tap_is_ignored(js):
    """BUG-139: the action redraws its button at once. A second click within 400 ms counts only if it is another action,
    has other arguments at another place, doesn't run through once(), or comes after another action or a failure."""
    got = js.page.evaluate("""async () => {
        const { installActions, on, once } = await import('./js/ui.js');
        let log = [];
        const button = (act, n, left) => `<button data-act="${act}" data-n="${n}" style="position:fixed;top:0;left:${left}px">x</button>`;
        const draw = () => { document.body.innerHTML = button('slow', 1, 0) + button('slow', 2, 100) + button('other', 1, 200)
            + button('fast', 1, 300) + button('turned', log.length, 400) + button('kept', 1, 500)
            + button('failed', 1, 600) + '<div id="toast" popover="manual"></div>'; };
        const run = (name) => (el) => once(el, async () => { log.push(name + el.dataset.n); draw(); });
        ['slow', 'other', 'turned'].forEach((name) => on(name, run(name)));
        on('fast', (el) => { log.push('fast' + el.dataset.n); draw(); });
        on('kept', (el) => once(el, async () => { log.push('kept' + el.dataset.n); }));
        on('failed', (el) => once(el, async () => { log.push('failed' + el.dataset.n); draw(); throw new Error('Kaputt'); }));
        installActions();
        const wait = (ms) => new Promise((r) => setTimeout(r, ms));
        const click = (sel, detail, x) => document.querySelector(sel)
            .dispatchEvent(new MouseEvent('click', { bubbles: true, detail, clientX: x, clientY: 5 }));
        const taps = async (list, pause = 0) => {
            await wait(450);
            log = [];
            draw();
            for (const [sel, detail, x] of list) { click(sel, detail, x); await wait(pause); }
            return log;
        };
        const slow = (n) => `[data-act=slow][data-n="${n}"]`, act = (name) => `[data-act=${name}]`;
        return {
            double: await taps([[slow(1), 1, 5], [slow(1), 2, 8]]),
            keyboard: await taps([[slow(1), 0, 0], [slow(1), 0, 0]]),
            changedArguments: await taps([[act('turned'), 1, 405], [act('turned'), 2, 405]]),
            twoButtons: await taps([[slow(1), 1, 5], [slow(2), 1, 105]]),
            twoByKeyboard: await taps([[slow(1), 0, 0], [slow(2), 0, 0]]),
            twoActions: await taps([[slow(1), 1, 5], [act('other'), 1, 205]]),
            later: await taps([[slow(1), 1, 5], [slow(1), 1, 5]], 450),
            withoutOnce: await taps([[act('fast'), 1, 305], [act('fast'), 2, 305], [act('fast'), 3, 305]]),
            notRedrawn: await taps([[act('kept'), 1, 505], [act('kept'), 2, 505]], 20),
            otherBetween: await taps([[slow(1), 1, 5], [act('other'), 1, 205], [slow(1), 1, 5], [slow(1), 2, 5]]),
            fastBetween: await taps([[slow(1), 1, 5], [act('fast'), 1, 305], [slow(1), 1, 5], [slow(1), 2, 5]]),
            afterAFailure: await taps([[act('failed'), 1, 605], [act('failed'), 1, 605]], 20),
        };
    }""")
    assert got == {
        "double": ["slow1"], "keyboard": ["slow1"], "changedArguments": ["turned0"], "twoButtons": ["slow1", "slow2"],
        "twoByKeyboard": ["slow1", "slow2"], "twoActions": ["slow1", "other1"], "later": ["slow1", "slow1"],
        "withoutOnce": ["fast1", "fast1", "fast1"], "notRedrawn": ["kept1", "kept1"],
        "otherBetween": ["slow1", "other1", "slow1"], "fastBetween": ["slow1", "fast1", "slow1"], "afterAFailure": ["failed1", "failed1"]}


def test_js_a_busy_element_is_shown_at_full_opacity_with_a_visible_spinner(js):
    """AC-3: full opacity while disabled; the spinner's color is currentColor (so it shows on a primary .btn),
    it takes the icon's place on a text or icon button (no wider), and sits at the end of a result row."""
    got = js.page.evaluate(BUSY_LOOK)
    transparent = {"rgba(0, 0, 0, 0)", "transparent"}
    for kind, look in got.items():
        assert look["opacity"] == "1", (kind, look)
        assert look["shown"], (kind, look)
        colors = set(look["borders"]) - transparent
        assert look["color"] in colors, f"{kind}: the spinner is not currentColor: {look}"
        assert look["background"] not in colors, f"{kind}: the spinner disappears on the background: {look}"
    for kind in ("primary", "secondary", "iconOnly"):
        assert got[kind]["iconsShown"] == 0, f"{kind}: the spinner should take the icon's place: {got[kind]}"
        assert got[kind]["wider"] <= 1, f"{kind}: the busy button grew: {got[kind]}"
    assert got["row"]["rightHalf"], f"the row's spinner is not at its end: {got['row']}"


def test_the_text_of_a_menu_row_stays_in_place_while_it_is_busy(page):
    """BUG-142: the icon in front stays; the spinner takes the place of the chevron at the end."""
    got = page.evaluate("""async () => {
        const { menuRow, once, openDialog } = await import('./js/ui.js');
        openDialog(`<h3>Mehr</h3><div class="list menu">${menuRow({ attrs: '', ic: 'report', label: 'Bericht' })}</div>`);
        const row = document.querySelector('#dlg .row');
        const look = () => [row.querySelector('span:not(.spinner)').getBoundingClientRect().x,
            [...row.children].filter((c) => c.getClientRects().length).map((c) => c.classList[0] || c.localName)];
        const before = look();
        let done;
        const run = once(row, () => new Promise((r) => { done = r; }));
        await new Promise((r) => setTimeout(r, 400));
        const busy = look();
        done();
        await run;
        return [before, busy, look()];
    }""")
    x = got[0][0]
    assert got == [[x, ["i", "span", "i"]], [x, ["i", "span", "spinner"]], [x, ["i", "span", "i"]]]


def test_js_the_busy_spinner_turns_slowly_with_reduced_motion(js):
    """AC-3: with prefers-reduced-motion the spinner turns at the slow rate of .spinner (2.4 s)."""
    js.page.emulate_media(reduced_motion="reduce")
    got = js.page.evaluate(BUSY_LOOK)
    assert {k: v["duration"] for k, v in got.items()} == {"primary": "2.4s", "secondary": "2.4s", "iconOnly": "2.4s", "row": "2.4s"}


OFF_DRAFT = {"ean": "40084060", "name": "Vollmilch", "brand": "Weihenstephan", "quantity": "1 l", "package_grams": 1000,
             "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
             **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}


def test_picking_an_open_food_facts_result_shows_that_it_loads(page, monkeypatch):
    """AC-4: the tapped row shows the spinner with aria-busy, at full opacity, until the amount form opens."""
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: [dict(OFF_DRAFT)])
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(OFF_DRAFT))
    held = hold(page, "**/api/products/off")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("weihenstephan")
    row = page.locator("#off").get_by_role("button", name="Vollmilch")
    row.click()
    pick = arrived(page, held)
    expect_busy(row)
    assert row.evaluate("el => getComputedStyle(el).opacity") == "1"
    pick.fallback()
    expect(page.locator("#fa")).to_be_visible()
    expect(page.locator("#dlg .spinner")).to_have_count(0)


def test_picking_with_a_slow_picture_goes_on_with_the_placeholder(page, open_food_facts):
    """Feature 0007, AC-6: the amount form opens within 3 s with the first letter instead of the picture; once the
    picture has arrived, the Tagebuch shows it when it is opened again."""
    page.route("https://images.openfoodfacts.org/**", lambda route: route.abort())  # the search row's own preview
    open_food_facts.hold_pictures()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("weihenstephan")
    row = page.locator("#off").get_by_role("button", name="Vollmilch")
    expect(row).to_be_visible()
    row.click()
    expect(page.locator("#fa")).to_be_visible(timeout=3000)
    expect(page.locator("#dlg .dlg-hd .ph")).to_have_text("V")
    expect(page.locator("#toast")).not_to_contain_text("Keine Verbindung zu Home Assistant")
    with page.expect_response(lambda r: "/api/entries/" in r.url and r.request.method == "PUT") as sent:
        page.get_by_role("button", name="Eintragen", exact=True).click()
    assert sent.value.json()["image"] is None
    entry = page.locator(".row.entry", has_text="Vollmilch")
    expect(entry.locator(".ph")).to_have_text("V")
    open_food_facts.let_pictures_come()
    assert pictures_done()
    open_tab(page, "Übersicht")
    open_tab(page, "Tagebuch")
    expect(entry.locator("img")).to_have_attribute("src", re.compile(r"^thumbs/p\d+\.jpg\?v=\d+$"))
    expect(page.locator("#toast")).not_to_contain_text("Keine Verbindung zu Home Assistant")


def test_the_busy_status_is_inside_the_open_dialog(page, monkeypatch):
    """AC-2 (found by the verification): outside a modal dialog everything is inert, so the „Lädt …“ status sits
    in the open dialog, where screen readers hear it; it is empty again after the pick."""
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: [dict(OFF_DRAFT)])
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(OFF_DRAFT))
    held = hold(page, "**/api/products/off")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("weihenstephan")
    page.locator("#off").get_by_role("button", name="Vollmilch").click()
    pick = arrived(page, held)
    status = page.locator("#dlg [role=status].sr-only")
    expect(status).to_have_text("Lädt …")
    pick.fallback()
    expect(page.locator("#fa")).to_be_visible()
    assert page.evaluate("() => [...document.querySelectorAll('[role=status].sr-only')].map((s) => s.textContent.trim()).filter(Boolean)") == []


def test_a_failed_open_food_facts_pick_leaves_the_row_usable(page, monkeypatch):
    """AC-4: when the pick fails (502 from the add-on), the row is usable again without a spinner and the toast
    shows the error."""
    def unreachable(ean):
        raise RuntimeError("Open Food Facts antwortet nicht.")
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: [dict(OFF_DRAFT)])
    monkeypatch.setattr(products, "lookup_off", unreachable)
    held = hold(page, "**/api/products/off")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("weihenstephan")
    row = page.locator("#off").get_by_role("button", name="Vollmilch")
    row.click()
    pick = arrived(page, held)
    expect_busy(row)
    pick.fallback()
    expect(page.locator("#toast")).to_contain_text("Open Food Facts antwortet nicht.")
    expect_idle(row)


def test_saving_a_product_shows_that_it_works(page):
    """AC-6: "Speichern" in the product form is busy while the save runs; after an error it is usable again
    with the message in #pm; the next try saves."""
    open_products(page)
    page.get_by_role("button", name="Von Hand").click()
    page.locator("#pn").fill("Skyr")
    page.locator("#pv-kcal").fill("63")
    held = hold(page, "**/api/products")
    save = page.locator("#dlg").get_by_role("button", name="Speichern")
    save.click()
    arrived(page, held).fulfill(status=500, json={"detail": "Kaputt"})
    expect(page.locator("#pm")).to_have_text("Kaputt")
    expect_idle(save)
    save.click()
    request = arrived(page, held)
    expect_busy(save)
    request.fallback()
    expect(page.locator("#pl")).to_contain_text("Skyr")


def test_a_restore_shows_that_it_works_and_cannot_start_twice(page, local, tmp_path):
    """AC-7: during the restore the „Aus Datei wiederherstellen“ button shows the spinner and its file input is
    disabled; after an error or the answer both are back to normal, the messages unchanged."""
    p = seed_product(local)
    seed_entry(local, p["id"], amount=100)
    path = tmp_path / "sicherung.json"
    path.write_text(json.dumps(local.get("/api/backup").json()), encoding="utf-8")
    db.q("DELETE FROM entries")
    page.get_by_role("button", name="Profil").click()
    page.get_by_role("button", name="Sichern und wiederherstellen").click()
    button = page.locator("dialog label.btn", has_text="Aus Datei wiederherstellen")
    upload = page.locator("dialog input[type=file]")
    held = hold(page, "**/api/backup")
    upload.set_input_files(str(path))
    request = arrived(page, held)
    expect(button).to_have_attribute("aria-busy", "true")
    expect(button.locator(".spinner")).to_have_count(1)
    expect(upload).to_be_disabled()
    request.fulfill(status=500, json={"detail": "Kaputt"})
    expect(page.locator("#bm")).to_have_text("Kaputt")
    expect(button).not_to_have_attribute("aria-busy", "true")
    expect(button.locator(".spinner")).to_have_count(0)
    expect(upload).to_be_enabled()
    upload.set_input_files(str(path))
    request = arrived(page, held)
    expect(button).to_have_attribute("aria-busy", "true")
    request.fallback()
    expect(page.locator("#toast")).to_contain_text("Wiederhergestellt: 1 Eintrag, 0 Rezepte, 0 Produkte, 0 Messwerte.")


def test_the_open_food_facts_search_shows_the_spinner_while_it_waits(page, monkeypatch):
    """AC-9: „Suche bei Open Food Facts …“ with the spinner instead of the clock; the text stays."""
    monkeypatch.setattr(products, "search_off", lambda text, auto=False: [dict(OFF_DRAFT)])
    held = hold(page, "**/api/products/off?*", method="GET")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("weihenstephan")
    search = arrived(page, held)
    assert waiting_look(page, "Suche bei Open Food Facts …") == {"spinner": 1, "clock": False}
    search.fallback()
    expect(page.locator("#off")).to_contain_text("Vollmilch")


def test_a_barcode_being_looked_up_shows_the_spinner(page, monkeypatch):
    """AC-9: „<EAN> wird gesucht …“ (shared product form) with the spinner in front."""
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(OFF_DRAFT))
    held = hold(page, "**/api/products/lookup?*", method="GET")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    page.locator("#se").fill("40084060")
    page.locator("#dlg").get_by_role("button", name="Suchen").click()
    lookup = arrived(page, held)
    assert waiting_look(page, "40084060 wird gesucht …") == {"spinner": 1, "clock": False}
    lookup.fallback()
    expect(page.locator("#pn")).to_have_value("Vollmilch")  # the product form: the name is the input's value


def test_a_barcode_photo_being_read_shows_the_spinner(page):
    """AC-9: „Strichcode wird gelesen …“ (shared product form) with the spinner in front."""
    held = hold(page, "**/api/products/barcode")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    jpeg = base64.b64decode(page.evaluate(
        "() => { const c = document.createElement('canvas'); c.width = c.height = 8; return c.toDataURL('image/jpeg').split(',')[1]; }"))
    page.locator("#dlg input[data-change=barcodePhoto]").set_input_files({"name": "code.jpg", "mimeType": "image/jpeg", "buffer": jpeg})
    read = arrived(page, held)
    assert waiting_look(page, "Strichcode wird gelesen …") == {"spinner": 1, "clock": False}
    read.fulfill(status=422, json={"detail": "Kein Strichcode erkannt."})
    expect(page.locator("#sm")).to_have_text("Kein Strichcode erkannt.")
    expect(page.locator("#sm .spinner")).to_have_count(0)


def test_package_photos_being_read_show_the_spinner(page):
    """AC-9: „Fotos werden gelesen …“ (shared product form) with the spinner in front."""
    held = hold(page, "**/api/products/read")
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Strichcode scannen").click()
    page.get_by_role("button", name="Kein Strichcode? Packung fotografieren").click()
    jpeg = base64.b64decode(page.evaluate(
        "() => { const c = document.createElement('canvas'); c.width = c.height = 8; return c.toDataURL('image/jpeg').split(',')[1]; }"))
    page.locator("#shot-front input").set_input_files({"name": "front.jpg", "mimeType": "image/jpeg", "buffer": jpeg})
    expect(page.locator("#shot-front")).to_contain_text("Vorderseite aufgenommen")
    page.get_by_role("button", name="Fotos auslesen").click()
    read = arrived(page, held)
    assert waiting_look(page, "Fotos werden gelesen …") == {"spinner": 1, "clock": False}
    read.fulfill(status=422, json={"detail": "Auf den Fotos ist nichts zu erkennen."})
    expect(page.locator("#sm")).to_have_text("Auf den Fotos ist nichts zu erkennen.")


def test_a_food_being_estimated_shows_the_spinner(page, claude_key):
    """AC-9: „Werte werden geschätzt …“ with the spinner in place of the chip's icon."""
    held = hold(page, "**/api/products/estimate")
    page.reload()
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("Zwetschgendatschi")
    page.get_by_role("button", name="„Zwetschgendatschi“ allgemein schätzen").click()
    estimate = arrived(page, held)
    assert waiting_look(page, "Werte werden geschätzt …") == {"spinner": 1, "clock": False}
    expect(page.locator("#dlg .chip", has_text="Werte werden geschätzt …").locator(".i")).to_have_count(0)
    estimate.fulfill(status=500, json={"detail": "Kaputt"})
    expect(page.locator("#toast")).to_contain_text("Kaputt")


# --- A refused change keeps its message (BUG-071) ------------------------------------------------------

def slow_reads(page):
    """Every GET takes 400 ms longer: a refused change is answered before the page is drawn again."""
    page.wait_for_load_state("networkidle")
    page.evaluate("""() => { const f = window.fetch; window.reads = 0; window.lastRead = performance.now();
        window.fetch = (url, opts) => {
            if ((opts?.method || 'GET') !== 'GET') return f(url, opts);
            window.reads++;
            return new Promise((r) => setTimeout(r, 400)).then(() => f(url, opts))
                .finally(() => { window.reads--; window.lastRead = performance.now(); }); }; }""")


def open_oats(page):
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").first.click()


def refused_enter(page):
    open_oats(page)
    return page.get_by_role("button", name="Eintragen", exact=True)


def refused_edit(page):
    page.locator(".row.entry").click()
    page.locator("#fa").fill("80")
    return page.get_by_role("button", name="Speichern")


def refused_enter_again(page):
    page.get_by_role("button", name="Frühstück eintragen").click()
    return page.get_by_role("button", name="Noch einmal eintragen")


def refused_quick_entry(page):
    page.get_by_role("button", name="Frühstück eintragen").click()
    page.get_by_role("button", name="Schnelleintrag (nur kcal)").click()
    page.locator("#qn").fill("Kuchen")
    page.locator("#qk").fill("420")
    return page.get_by_role("button", name="Eintragen", exact=True)


def refused_items(page):
    page.get_by_role("button", name="Rezepte").click()
    page.locator("#rl").get_by_role("button", name=re.compile("Shake")).click()
    page.get_by_role("button", name="Zutaten einzeln eintragen").click()
    return page.locator("#dlg").get_by_role("button", name="Eintragen", exact=True)


def refused_delete(page):
    page.locator(".row.entry").click()
    return page.get_by_role("button", name="Löschen")


def select_entry(page):
    page.get_by_role("button", name="Auswählen").click()
    page.locator(".row.entry").locator("input").check()


def refused_bulk_delete(page):
    select_entry(page)
    return page.locator(".select-bar").get_by_role("button", name="Löschen")


def refused_move(page):
    select_entry(page)
    page.locator(".select-bar").get_by_role("button", name="Verschieben").click()
    page.locator("#bs").select_option("evening")
    return page.locator("#dlg").get_by_role("button", name="Verschieben")


def refused_copy(page):
    select_entry(page)
    page.locator(".select-bar").get_by_role("button", name="Kopieren").click()
    return page.locator("#dlg").get_by_role("button", name="Kopieren")


def refused_copy_from_day(page):
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    return page.locator("#dlg").get_by_role("button", name="Kopieren")


def refused_measure_delete(page):
    page.get_by_role("button", name="Bericht").click()
    page.locator(".row.measure").click()
    return page.locator("#dlg").get_by_role("button", name="Löschen")


@pytest.mark.parametrize("prepare", [
    refused_enter, refused_edit, refused_enter_again, refused_quick_entry, refused_items, refused_delete,
    refused_bulk_delete, refused_move, refused_copy, refused_copy_from_day, refused_measure_delete])
def test_a_refusal_before_the_redraw_is_not_covered_by_success(page, local, prepare):
    """BUG-071: a change refused while the page is still being drawn keeps „Nicht gespeichert“; the success
    toast that follows the redraw covered it. prepare: opens the action and returns its last button."""
    p = seed_product(local)
    seed_entry(local, p["id"])
    seed_entry(local, p["id"], day=(date.today() - timedelta(days=1)).isoformat())
    local.post("/api/recipes", json={"name": "Shake", "servings": 1, "items": [
        {"product_id": p["id"], "amount": 30}, {"quick": {"name": "Honig", "kcal": 20}, "amount": 1}]})
    local.put(f"/api/measurements/weight/{TODAY}", json={"value": 86})
    page.reload()
    for url in ("**/api/entries/**", "**/api/measurements/**"):
        page.route(url, lambda route: route.fulfill(status=400, json={"detail": "Abgelehnt."}))
    button = prepare(page)
    slow_reads(page)
    button.click()
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Abgelehnt.")
    page.wait_for_function("() => window.reads === 0 && performance.now() - window.lastRead > 400")
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Abgelehnt.")


def test_the_refusal_of_an_older_change_comes_before_the_success_of_a_new_one(page, local):
    """BUG-121: an entry made offline is refused while the page is drawn for a new one: the refusal stays for its 8 s, then
    the success shows, and its „Rückgängig“ works."""
    seed_product(local)
    page.reload()
    page.wait_for_load_state("networkidle")
    page.route("**/api/entries/*", lambda route: route.abort() if route.request.method == "PUT" else route.fallback())
    open_oats(page)
    with page.expect_event("requestfailed", predicate=lambda r: r.method == "PUT"):
        page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator("#toast")).to_contain_text("Haferflocken eingetragen")
    expect(page.locator(".row.entry .pending")).to_have_count(1)
    page.unroute("**/api/entries/*")
    answers = []

    def refuse_the_first(route):
        if route.request.method != "PUT":
            return route.fallback()
        answers.append(route.request.url)
        return route.fulfill(status=400, json={"detail": "Abgelehnt."}) if len(answers) == 1 else route.fallback()
    page.route("**/api/entries/*", refuse_the_first)
    open_oats(page)
    slow_reads(page)
    page.get_by_role("button", name="Eintragen", exact=True).click()
    toast = page.locator("#toast")
    expect(toast).to_contain_text("Nicht gespeichert: Abgelehnt.")
    refused_at = time.monotonic()
    page.wait_for_function("() => window.reads === 0 && performance.now() - window.lastRead > 400")
    expect(toast).to_have_text("Nicht gespeichert: Abgelehnt.")
    assert len(local.get(f"/api/diary?day={TODAY}").json()["entries"]) == 1
    expect(toast).to_contain_text("Haferflocken eingetragen", timeout=10000)
    assert time.monotonic() - refused_at > 7
    with page.expect_response(lambda r: r.request.method == "DELETE"):
        toast.get_by_role("button", name="Rückgängig").click()
    assert local.get(f"/api/diary?day={TODAY}").json()["entries"] == []


def test_refusals_and_success_toasts_take_turns(page):
    """BUG-121: what the toast says at once and after each refusal's 8 s: a covered success comes again, also after a
    second refusal; its own refusal or a newer toast ends it."""
    page.wait_for_load_state("networkidle")
    page.clock.install()
    page.clock.pause_at(page.evaluate("Date.now()") + 1000)

    def says(steps):
        page.evaluate("""async (steps) => {
            const core = await import('./js/core.js');
            for (const [fn, ...args] of steps) core[fn](...args);
        }""", steps)
        seen = []
        for _ in range(4):
            page.evaluate("() => Promise.resolve()")
            seen.append(page.evaluate("document.querySelector('#toast:popover-open')?.textContent"))
            page.clock.run_for(8000)
        return [text for text in seen if text]
    refused_a, refused_b = ["toastRefused", "a", "Nein A"], ["toastRefused", "b", "Nein B"]
    ok_a, ok_c, ok_d = [["toastKept", [i], f"Ok {i.upper()}", {}] for i in "acd"]
    assert says([refused_a, ok_c]) == ["Nein A", "Ok C"]
    assert says([ok_c, refused_a]) == ["Nein A", "Ok C"]
    assert says([refused_a, ok_c, refused_b]) == ["Nein B", "Ok C"]
    assert says([refused_a, ok_c, ok_d]) == ["Nein A", "Ok D"]  # as without a refusal: the newer one replaces the older
    assert says([ok_a, refused_a]) == ["Nein A"]
    assert says([refused_b, ok_a, refused_a]) == ["Nein A"]
    assert says([refused_a, ok_c, ["toast", "Neu"]]) == ["Neu"]
    assert says([ok_c]) == ["Ok C"]  # nothing is left of the ones before


def test_success_shows_before_a_slow_answer_and_a_late_refusal_replaces_it(page, local):
    """BUG-071: without an answer yet the success toast comes at once, with „Rückgängig“."""
    seed_product(local)
    page.reload()
    held = hold(page, "**/api/entries/*", "PUT")
    open_oats(page)
    page.get_by_role("button", name="Eintragen", exact=True).click()
    answer = arrived(page, held)
    expect(page.locator("#toast")).to_contain_text("Haferflocken eingetragen")
    expect(page.locator("#toast").get_by_role("button", name="Rückgängig")).to_be_visible()
    answer.fulfill(status=400, json={"detail": "Abgelehnt."})
    expect(page.locator("#toast")).to_contain_text("Nicht gespeichert: Abgelehnt.")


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
def test_a_refused_value_shows_above_the_buttons_of_a_long_sheet(page, local, width):
    """BUG-126: „Speichern“ at the top of the recipe editor or the product form seemed to do nothing: the message
    stood at the end of the sheet."""
    seed_product(local, "Skyr")
    page.set_viewport_size({"width": width, "height": 500})
    page.get_by_role("button", name="Rezepte").click()
    page.get_by_role("button", name="Rezept hinzufügen").click()
    page.locator("#dlg .actions").get_by_role("button", name="Speichern").click()
    shows_above_the_buttons(page, "#rm", "Bitte einen Namen angeben.")
    page.locator("#dlg .actions").get_by_role("button", name="Abbrechen").click()
    page.get_by_role("button", name="Profil").click()
    page.get_by_role("button", name="Produkte und Nährwerte").click()
    page.locator(".row.product", has_text="Skyr").click()
    page.locator("#pn").fill("")
    page.locator("#dlg .actions").get_by_role("button", name="Speichern").click()
    shows_above_the_buttons(page, "#pm", "Bitte einen Namen angeben.")

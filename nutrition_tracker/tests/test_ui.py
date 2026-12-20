"""Browser tests (opt-in: pytest -m ui).

Needs `pip install playwright` and a browser: by default the installed Microsoft Edge
(UI_BROWSER_CHANNEL=msedge); set UI_BROWSER_CHANNEL="" to use Playwright's Chromium
(`playwright install chromium`). The app runs in a background thread against the same
per-test temporary database as the API tests; every test fails on JavaScript errors.
Without ingress headers, the browser is the local person.
"""
import os
import socket
import threading
import time
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import main, products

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
    page.get_by_role("button", name="Morgens eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").click()
    page.locator("#fa").fill("60")
    expect(page.locator("#fv")).to_contain_text("222 kcal")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry")).to_contain_text("Haferflocken")
    expect(page.locator(".row.entry")).to_contain_text("60 g")
    expect(page.locator(".summary")).to_contain_text("222 kcal gegessen")
    # chosen from a search: shown under "Zuletzt gesucht", and under "Kürzlich eingetragen" with "+"
    page.get_by_role("button", name="Morgens eintragen").click()
    expect(page.locator("#ar")).to_contain_text("Zuletzt gesucht")
    page.get_by_role("button", name="Noch einmal eintragen").click()
    expect(page.locator(".row.entry")).to_have_count(2)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.entry")).to_have_count(1)


def test_portions_in_the_amount_form(page, local):
    seed_product(local, "Brot", kcal=250, portions=[{"name": "Scheibe", "grams": 40}])
    page.reload()
    page.get_by_role("button", name="Mittags eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("brot")
    page.locator("#ar").get_by_role("button", name="Brot").click()
    expect(page.locator("#fu")).to_have_value("portion:Scheibe")
    page.locator("#fa").fill("2")
    expect(page.locator("#fv")).to_contain_text("200 kcal")
    page.locator("#fs").select_option("noon")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".slot", has_text="Mittags").locator(".row.entry")).to_contain_text("2 Scheibe (80 g)")


def test_quick_entry_edit_and_delete_with_undo(page):
    page.get_by_role("button", name="Abends eintragen").click()
    page.get_by_role("button", name="Schnelleintrag (nur kcal)").click()
    page.locator("#qn").fill("Kuchen")
    page.locator("#qk").fill("420")
    page.locator("#fs").select_option("evening")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    entry = page.locator(".slot", has_text="Abends").locator(".row.entry")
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
    page.get_by_role("button", name="Morgens eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").click()
    page.locator("#ft").fill("19:30")
    page.locator("#ft").dispatch_event("change")
    expect(page.locator("#fs")).to_have_value("evening")


def test_edit_mode_moves_and_deletes_several(page, local):
    p = seed_product(local)
    seed_entry(local, p["id"], time_="08:00")
    seed_entry(local, p["id"], time_="12:00", amount=80)
    page.reload()
    page.get_by_role("button", name="Auswählen").click()
    page.get_by_role("checkbox", name="Morgens auswählen").check()
    page.locator(".row.entry", has_text="80 g").locator("input").check()
    expect(page.locator(".select-bar")).to_contain_text("2 ausgewählt")
    page.locator(".select-bar").get_by_role("button", name="Verschieben").click()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    page.locator("#bd").fill(tomorrow)
    page.locator("#dlg").get_by_role("button", name="Verschieben").click()
    expect(page.locator(".row.entry")).to_have_count(0)
    page.locator("#toast").get_by_role("button", name="Rückgängig").click()
    expect(page.locator(".row.entry")).to_have_count(2)
    expect(page.locator(".slot", has_text="Mittags").locator(".row.entry")).to_have_count(1)  # back in its own slot
    page.get_by_role("button", name="Auswählen").click()
    page.locator(".row.entry", has_text="80 g").locator("input").check()
    page.get_by_role("button", name="Löschen").click()
    expect(page.locator(".row.entry")).to_have_count(1)


def test_copy_a_slot_from_yesterday(page, local):
    p = seed_product(local)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    seed_entry(local, p["id"], day=yesterday, time_="08:00")
    seed_entry(local, p["id"], day=yesterday, time_="19:00", amount=100)
    page.reload()
    page.get_by_role("button", name="Von einem anderen Tag kopieren").click()
    page.locator("label", has_text="Morgens").locator("input").check()
    page.locator("#dlg").get_by_role("button", name="Kopieren").click()
    expect(page.locator(".row.entry")).to_have_count(1)
    expect(page.locator(".slot", has_text="Morgens").locator(".row.entry")).to_contain_text("50 g")
    page.get_by_role("button", name="Tag davor").click()
    expect(page.locator(".daypicker")).to_contain_text("Gestern")
    expect(page.locator(".row.entry")).to_have_count(2)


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
    expect(page.locator(".summary")).to_contain_text("1630 kcal übrig")
    expect(page.locator(".macros")).to_contain_text("/120")


def test_favorites(page, local):
    seed_product(local)
    page.reload()
    page.get_by_role("button", name="Morgens eintragen").click()
    page.get_by_role("tab", name="Favoriten").click()
    expect(page.locator("#ar")).to_contain_text("Noch keine Favoriten")
    page.get_by_role("tab", name="Suche").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("hafer")
    page.locator("#ar").get_by_role("button", name="Haferflocken").click()
    page.get_by_role("button", name="Favorit").click()
    expect(page.get_by_role("button", name="Favorit")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Abbrechen").click()
    page.get_by_role("button", name="Morgens eintragen").click()
    page.get_by_role("tab", name="Favoriten").click()
    expect(page.locator("#ar")).to_contain_text("Haferflocken")


def test_open_food_facts_search_saves_the_picked_product(page, monkeypatch):
    draft = {"ean": "40084060", "name": "Vollmilch", "brand": "Weihenstephan", "quantity": "1 l", "package_grams": 1000,
             "piece_grams": None, "portions": [], "image_url": None, "thumb_url": None, "source": "openfoodfacts",
             **products.nutrients_of({"kcal": 64, "protein": 3.4, "carbs": 4.8, "fat": 3.5})}
    monkeypatch.setattr(products, "search_off", lambda text: [draft])
    monkeypatch.setattr(products, "lookup_off", lambda ean: dict(draft))
    page.get_by_role("button", name="Morgens eintragen").click()
    page.get_by_placeholder("Lebensmittel suchen …").fill("milch")
    page.get_by_role("button", name="Bei Open Food Facts suchen").click()
    page.locator("#off").get_by_role("button", name="Vollmilch").click()
    page.locator("#fa").fill("200")
    expect(page.locator("#fv")).to_contain_text("128 kcal")
    page.locator("#fu").select_option("ml")
    page.get_by_role("button", name="Eintragen", exact=True).click()
    expect(page.locator(".row.entry")).to_contain_text("200 ml")
    page.get_by_role("button", name="Produkte").click()
    expect(page.locator("#pl")).to_contain_text("Vollmilch")


def test_product_by_hand_with_a_portion(page):
    page.get_by_role("button", name="Produkte").click()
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

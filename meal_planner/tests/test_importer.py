"""Importer tests: routing, web page extraction and LLM-response handling, all offline."""
import base64
import os
import sys
import types
from pathlib import Path

import pytest

from app import importer

LD_JSON_PAGE = """<html><head><title>Linsensuppe</title>
<script type="application/ld+json">
{"@context": "https://schema.org", "@graph": [{"@type": "WebPage", "name": "Seite"},
 {"@type": "Recipe", "name": "Linsensuppe", "recipeYield": "4 Portionen", "image": "/img/suppe.jpg",
  "prepTime": "PT15M", "cookTime": "PT30M", "nutrition": {"@type": "NutritionInformation", "calories": "320 kcal"},
  "recipeIngredient": ["200 g rote Linsen", "1 Zwiebel", "1 l Gemüsebrühe"],
  "recipeInstructions": [{"@type": "HowToStep", "text": "Zwiebel würfeln."}, {"@type": "HowToStep", "text": "Alles kochen."}]}]}
</script></head><body><nav>Menü</nav><p>Blog</p></body></html>"""

PLAIN_PAGE = """<html><head><meta property="og:image" content="https://cdn.example.org/bild.jpg">
<script>var tracking = 1;</script><style>p{}</style></head><body>
<nav>Startseite Rezepte Kontakt</nav>
<h1>Omas Apfelkuchen</h1>
<p>Zutaten: 500 g Äpfel, 200 g Mehl, 100 g Zucker, 100 g Butter, 2 Eier.</p>
<p>Äpfel schälen und schneiden. Teig aus Mehl, Zucker, Butter und Eiern kneten, Äpfel darauf verteilen
und bei 180 Grad etwa 45 Minuten backen. Dazu passt Sahne. Guten Appetit!</p>
<footer>Impressum Datenschutz</footer></body></html>"""


# --- URL handling ---------------------------------------------------------------

@pytest.mark.parametrize("url,expected", [
    ("https://www.instagram.com/reel/abc/", True),
    ("https://instagram.com/p/abc/", True),
    ("https://www.chefkoch.de/rezepte/1/x.html", False),
    ("https://notinstagram.com/p/abc/", False),
])
def test_is_instagram(url, expected):
    assert importer.is_instagram(url) is expected


@pytest.mark.parametrize("url,code", [
    ("https://www.instagram.com/reel/C1a-B2/?igsh=x", "C1a-B2"),
    ("https://www.instagram.com/someuser/p/XYZ/", "XYZ"),
    ("https://www.instagram.com/someuser/", None),
])
def test_shortcode(url, code):
    assert importer.shortcode(url) == code


def test_fetch_page_rejects_non_http():
    with pytest.raises(RuntimeError, match="http"):
        importer.fetch_page("file:///etc/passwd")


# --- Web pages ------------------------------------------------------------------

def test_web_page_with_schema_org(monkeypatch):
    monkeypatch.setattr(importer, "fetch_page", lambda url: (LD_JSON_PAGE, url))
    res = importer.fetch_web("https://rezepte.example.org/linsensuppe")
    assert res["method"] == "schema.org"
    assert "Titel: Linsensuppe" in res["caption"]
    assert "- 200 g rote Linsen" in res["caption"]
    assert "2. Alles kochen." in res["caption"]
    assert "Arbeitszeit: 15 Min." in res["caption"] and "Koch-/Backzeit: 30 Min." in res["caption"]
    assert "calories: 320 kcal" in res["caption"]  # times and nutrition from the page (decision 0033)
    assert res["thumbnail"] == "https://rezepte.example.org/img/suppe.jpg"  # relative URL resolved


def test_web_page_without_schema_uses_visible_text(monkeypatch):
    monkeypatch.setattr(importer, "fetch_page", lambda url: (PLAIN_PAGE, url))
    res = importer.fetch_web("https://blog.example.org/kuchen")
    assert res["method"] == "seitentext"
    assert "Omas Apfelkuchen" in res["caption"] and "500 g Äpfel" in res["caption"]
    for noise in ("tracking", "Startseite", "Impressum"):
        assert noise not in res["caption"]
    assert res["thumbnail"] == "https://cdn.example.org/bild.jpg"


def test_web_page_without_text_fails(monkeypatch):
    monkeypatch.setattr(importer, "fetch_page", lambda url: ("<html><body><div id='app'></div></body></html>", url))
    with pytest.raises(RuntimeError, match="kaum Text"):
        importer.fetch_web("https://spa.example.org/")


def test_page_text_is_truncated(monkeypatch):
    monkeypatch.setattr(importer, "fetch_page", lambda url: ("<p>" + "Wort " * 10000 + "</p>", url))
    assert len(importer.fetch_web("https://x.example.org/")["caption"]) == importer.PAGE_TEXT_LIMIT


# --- import_one routing and validation -----------------------------------------

GOOD = {"recipe_found": True, "title": "T", "servings": 2, "steps": [],
        "ingredients": [{"name": n, "amount": None, "unit": None, "category": "Sonstiges"} for n in "ABC"]}


@pytest.fixture
def seen(monkeypatch):
    calls = {}
    monkeypatch.setattr(importer, "extract_recipe", lambda text, author="", known_names=(): calls.update(text=text, names=known_names) or dict(GOOD))
    monkeypatch.setattr(importer, "fetch_caption", lambda url, cookies=None, note=None: calls.update(route="instagram", cookies=cookies, note=note)
                        or {"caption": "IG", "author": "", "thumbnail": None, "method": "yt-dlp"})
    monkeypatch.setattr(importer, "fetch_web", lambda url: calls.update(route="web")
                        or {"caption": "WEB", "author": "", "thumbnail": None, "method": "schema.org"})
    monkeypatch.setattr(importer, "via_html", lambda url, cookies=None: {"thumbnail": "https://img/x.jpg"})
    return calls


def test_instagram_url_uses_caption_fetch(seen):
    r = importer.import_one("https://www.instagram.com/reel/abc/", cookies="c.txt")
    assert (seen["route"], seen["cookies"], seen["text"], r["fetch_method"]) == ("instagram", "c.txt", "IG", "yt-dlp")


def test_other_url_uses_web_import(seen):
    r = importer.import_one("https://www.chefkoch.de/rezepte/1/x.html")
    assert (seen["route"], seen["text"], r["source_url"]) == ("web", "WEB", "https://www.chefkoch.de/rezepte/1/x.html")


def test_pasted_text_wins_over_link(seen):
    r = importer.import_one("https://www.instagram.com/reel/abc/", "Eingefügter Text")
    assert "route" not in seen
    assert (seen["text"], r["thumbnail"], r["fetch_method"]) == ("Eingefügter Text", "https://img/x.jpg", "text")


def test_known_names_reach_the_model(seen):
    importer.import_one(caption="Text", known_names=["Knoblauch", "Zwiebel"])
    assert seen["names"] == ["Knoblauch", "Zwiebel"]


def test_prompt_lists_known_names():
    text = importer.prompt_text("Rezepttext", "koch123", ["Knoblauch", "Schmelzkäse"])
    assert text.startswith("Quelle: koch123\n\nText:\nRezepttext")
    assert text.endswith("\n\nBereits verwendete Zutatennamen:\nKnoblauch, Schmelzkäse")


def test_prompt_without_known_names_has_no_list():
    assert "Zutatennamen" not in importer.prompt_text("Rezepttext", "", [])


def test_prompt_caps_known_names(monkeypatch):
    monkeypatch.setattr(importer, "KNOWN_NAMES_LIMIT", 2)
    assert importer.prompt_text("x", "", ["A", "B", "C"]).endswith("Zutatennamen:\nA, B")


def test_system_prompt_moves_variants_to_note():
    assert "light" in importer.SYSTEM and "note" in importer.SYSTEM
    assert "Bereits verwendete Zutatennamen" not in importer.SYSTEM  # the list goes into the user message


def test_no_input_fails():
    with pytest.raises(RuntimeError):
        importer.import_one()


@pytest.mark.parametrize("result,message", [
    ({"recipe_found": False, "missing_reason": "steht in den Kommentaren"}, "steht in den Kommentaren"),
    ({"recipe_found": False, "missing_reason": None}, r"kein Rezept im Text: \?"),
    ({**GOOD, "ingredients": []}, "keine Zutaten erkannt"),
])
def test_rejects_unusable_results(monkeypatch, result, message):
    monkeypatch.setattr(importer, "extract_recipe", lambda text, author="", known_names=(): dict(result))
    with pytest.raises(RuntimeError, match=message):
        importer.import_one(caption="irgendwas")


def test_few_ingredients_are_kept_with_a_warning(monkeypatch):
    monkeypatch.setattr(importer, "extract_recipe", lambda text, author="", known_names=(): {**GOOD, "ingredients": GOOD["ingredients"][:2]})
    recipe = importer.import_one(caption="irgendwas")
    assert recipe["warnings"] == ["Nur 2 Zutaten erkannt, bitte prüfen."]


def test_redirect_to_another_page_is_kept_and_reported(monkeypatch):
    monkeypatch.setattr(importer, "fetch_page", lambda url: (LD_JSON_PAGE, "https://example.org/rezepte/anderes"))
    monkeypatch.setattr(importer, "extract_recipe", lambda text, author="", known_names=(): dict(GOOD))
    recipe = importer.import_one("https://example.org/rezepte/suppe")
    assert recipe["source_url"] == "https://example.org/rezepte/anderes"
    assert recipe["warnings"] == ["Der Link wurde weitergeleitet zu https://example.org/rezepte/anderes, "
                                  "bitte prüfen, ob es das gewünschte Rezept ist."]


def test_redirect_to_the_same_page_is_no_warning(monkeypatch):
    monkeypatch.setattr(importer, "fetch_page", lambda url: (LD_JSON_PAGE, "https://www.example.org/rezepte/suppe/?ref=x"))
    monkeypatch.setattr(importer, "extract_recipe", lambda text, author="", known_names=(): dict(GOOD))
    recipe = importer.import_one("http://example.org/rezepte/suppe")
    assert recipe["warnings"] == [] and recipe["source_url"] == "http://example.org/rezepte/suppe"


@pytest.mark.parametrize("a, b", [
    ("https://www.instagram.com/reel/ABC123/?igsh=xyz", "https://instagram.com/p/ABC123/"),
    ("https://www.chefkoch.de/rezepte/123/suppe.html?utm=1#top", "http://chefkoch.de/rezepte/123/suppe.html"),
    ("https://example.org/suppe/", "https://EXAMPLE.org/suppe"),
])
def test_normalize_url(a, b):
    assert importer.normalize_url(a) == importer.normalize_url(b)


def test_normalize_url_keeps_different_pages_apart():
    assert importer.normalize_url("https://example.org/suppe") != importer.normalize_url("https://example.org/salat")
    assert importer.normalize_url(None) == ""


def test_prompt_separates_variant_and_preparation():
    props = importer.RECIPE_TOOL["input_schema"]["properties"]["ingredients"]["items"]["properties"]
    assert {"note", "prep"} <= set(props)
    assert "prep" in importer.SYSTEM


def test_instagram_url_passes_cookie_note(seen):
    importer.import_one("https://www.instagram.com/reel/abc/", cookie_note="Cookie-Datei x nicht gefunden")
    assert (seen["cookies"], seen["note"]) == (None, "Cookie-Datei x nicht gefunden")


# --- Instagram login: session cookie file, expiry check, error messages ----------

ORIGINAL_FETCH_CAPTION = importer.fetch_caption


@pytest.mark.parametrize("pasted", ["abc%3A123", ' "abc%3A123" ', "sessionid=abc%3A123"])
def test_session_cookie_file_for_ytdlp(tmp_path, pasted):
    path = importer.write_session_cookies(pasted, str(tmp_path / "s.txt"))
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# Netscape HTTP Cookie File"
    domain, _, cpath, secure, expires, name, value = lines[1].split("\t")
    assert (domain, cpath, secure, name, value) == (".instagram.com", "/", "TRUE", "sessionid", "abc%3A123")
    assert int(expires) > importer.time.time() + 300 * 24 * 3600


@pytest.mark.parametrize("pasted", ["", "   ", "abc def", "a;b", "sessionid="])
def test_invalid_session_id_is_rejected(tmp_path, pasted):
    with pytest.raises(ValueError, match="Session-ID ungültig"):
        importer.write_session_cookies(pasted, str(tmp_path / "s.txt"))


def fake_instagram(monkeypatch, status, location=None, seen=None):
    def get(url, cookies=None, **kw):
        if seen is not None:
            seen.update(url=url, cookies=cookies, redirects=kw.get("allow_redirects"))
        return types.SimpleNamespace(status_code=status, is_redirect=location is not None,
                                     headers={"Location": location} if location else {})
    monkeypatch.setattr(importer.requests, "get", get)


@pytest.fixture
def session_file(tmp_path):
    return importer.write_session_cookies("abc%3A123", str(tmp_path / "s.txt"))


def test_session_valid_sends_session_cookie(monkeypatch, session_file):
    seen = {}
    fake_instagram(monkeypatch, 200, seen=seen)
    assert importer.session_valid(session_file) is True
    assert seen == {"url": "https://www.instagram.com/accounts/edit/", "cookies": {"sessionid": "abc%3A123"},
                    "redirects": False}


@pytest.mark.parametrize("status,location,expected", [
    (302, "https://www.instagram.com/accounts/login/?next=/accounts/edit/", False),
    (302, "/accounts/login/", False),
    (302, "https://www.instagram.com/", False),
    (302, "https://www.instagram.com/challenge/", None),
    (429, None, None),
])
def test_session_valid_verdicts(monkeypatch, session_file, status, location, expected):
    fake_instagram(monkeypatch, status, location)
    assert importer.session_valid(session_file) is expected


def test_session_valid_unknown_on_network_error(session_file):
    assert importer.session_valid(session_file) is None  # conftest blocks the network


def test_session_valid_unknown_for_unreadable_file(tmp_path):
    (tmp_path / "bad.txt").write_text("kein Cookie-Format")
    assert importer.session_valid(str(tmp_path / "bad.txt")) is None


@pytest.fixture
def all_methods_fail(monkeypatch):
    def fail_with(message):
        def fail(url, cookies=None):
            raise RuntimeError(message)
        for name in ("via_ytdlp", "via_instaloader", "via_html"):
            monkeypatch.setattr(importer, name, fail)
    return fail_with


def caption_error(url="https://www.instagram.com/reel/abc/", cookies=None, note=None):
    with pytest.raises(RuntimeError) as e:
        ORIGINAL_FETCH_CAPTION(url, cookies, note)
    return str(e.value)


def test_expired_login_is_named(monkeypatch, all_methods_fail):
    all_methods_fail("Requested content is not available")
    monkeypatch.setattr(importer, "session_valid", lambda cookies: False)
    assert caption_error(cookies="s.txt") == importer.LOGIN_EXPIRED


def test_valid_login_gives_a_short_message_and_logs_the_tools_errors(monkeypatch, all_methods_fail, caplog):
    """Review SEC-10: the tools' own messages (English, technical) go to the log, not to the user."""
    all_methods_fail("HTTP Error 404: https://i.instagram.com/api/v1/...")
    monkeypatch.setattr(importer, "session_valid", lambda cookies: True)
    assert caption_error(cookies="s.txt") == importer.NOT_FETCHED
    assert "yt-dlp: HTTP Error 404" in caplog.text and "html: HTTP Error 404" in caplog.text


def test_missing_cookie_file_is_named(all_methods_fail):
    all_methods_fail("login required")
    msg = caption_error(note="Cookie-Datei /share/c.txt nicht gefunden")
    assert msg == "Cookie-Datei /share/c.txt nicht gefunden. Abruf ohne Login fehlgeschlagen."


def test_login_wall_without_login_suggests_session_id(all_methods_fail):
    all_methods_fail("Use --cookies to authenticate")
    assert caption_error() == f"Instagram verlangt einen Login. {importer.LOGIN_HINT}"


def test_other_failure_without_login_is_short(all_methods_fail):
    all_methods_fail("timed out")
    assert caption_error() == importer.NOT_FETCHED


def test_a_post_without_caption_is_named(monkeypatch):
    for name in ("via_ytdlp", "via_instaloader", "via_html"):
        monkeypatch.setattr(importer, name, lambda url, cookies=None: {"caption": "kurz", "author": "", "thumbnail": None})
    assert caption_error() == importer.NO_CAPTION


# --- extract_recipe response handling (fake Anthropic SDK) ----------------------

def fake_anthropic(monkeypatch, stop_reason="tool_use", blocks=()):
    """Returns the keyword arguments of the request once extract_recipe ran."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    msg = types.SimpleNamespace(stop_reason=stop_reason, content=list(blocks))
    request = {}
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **kw: request.update(kw) or msg))
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: request.update(client=kw) or client))
    return request


@pytest.fixture
def real_extract(monkeypatch):
    """Undo the conftest stub: these tests exercise extract_recipe itself."""
    monkeypatch.setattr(importer, "extract_recipe", ORIGINAL_EXTRACT)


ORIGINAL_EXTRACT = importer.extract_recipe
ORIGINAL_ESTIMATE = importer.estimate_facts
ORIGINAL_INGREDIENTS = importer.estimate_ingredients


def test_extract_returns_tool_input(monkeypatch, real_extract):
    fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="text"), types.SimpleNamespace(type="tool_use", input={"x": 1})])
    assert importer.extract_recipe("text") == {"x": 1}


def test_extract_does_not_force_the_tool(monkeypatch, real_extract):
    """Models that think reject tool_choice "tool"/"any"; the prompt asks for the call instead."""
    request = fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="tool_use", input={})])
    importer.extract_recipe("text", known_names=["Knoblauch"])
    assert request["tool_choice"]["type"] == "auto"
    assert request["messages"][0]["content"][-1]["text"].endswith("Zutatennamen:\nKnoblauch")
    assert [t["name"] for t in request["tools"]] == ["save_recipe"]
    assert "save_recipe" in request["system"]


def test_extract_skips_thinking_blocks(monkeypatch, real_extract):
    fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="thinking", thinking="..."),
                                        types.SimpleNamespace(type="tool_use", input={"x": 1})])
    assert importer.extract_recipe("text") == {"x": 1}


def test_extract_without_tool_call_fails_clearly(monkeypatch, real_extract):
    fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="text", text="Ich sehe hier kein Rezept.")])
    with pytest.raises(RuntimeError, match="kein Rezept geliefert: Ich sehe hier kein Rezept."):
        importer.extract_recipe("text")


def test_extract_truncated_answer_fails(monkeypatch, real_extract):
    fake_anthropic(monkeypatch, stop_reason="max_tokens", blocks=[types.SimpleNamespace(type="tool_use", input={})])
    with pytest.raises(RuntimeError, match="abgeschnitten"):
        importer.extract_recipe("text")


# --- Live (opt-in: pytest -m live) ----------------------------------------------

@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_english_caption_comes_back_german(real_extract):
    caption = ("Creamy tomato pasta 🍝 Serves 2. You need: 200 g pasta, 1 onion, 2 cloves of garlic, "
               "400 g canned tomatoes, 100 ml cream, salt. Fry onion and garlic, add tomatoes, simmer, "
               "stir in cream and toss with the pasta. #pasta #dinner")
    r = importer.extract_recipe(caption)
    names = " ".join(i["name"] for i in r["ingredients"]).lower()
    assert r["recipe_found"] and r["servings"] == 2
    assert "zwiebel" in names and "knoblauch" in names
    assert all(i["unit"] in importer.UNITS + [None] for i in r["ingredients"])


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_simple_calls_on_the_simple_model(monkeypatch):
    """The API accepts the simple calls as sent (model_simple, low effort, no thinking; decisions 0051, 0052)."""
    from app import claude, db
    monkeypatch.setattr(importer, "estimate_facts", ORIGINAL_ESTIMATE)
    monkeypatch.setattr(importer, "estimate_ingredients", ORIGINAL_INGREDIENTS)
    values = importer.estimate_ingredients([{"name": "Zwiebel", "units": ["Stk."]}])
    assert 20 <= values["zwiebel"]["kcal"] <= 60
    facts = importer.estimate_facts({"title": "Tomatensuppe", "servings": 2, "steps": ["Zwiebel anbraten, Tomaten 20 Min. köcheln."],
                                     "ingredients": [{"name": "Zwiebel", "amount": 1, "unit": "Stk."},
                                                     {"name": "Tomaten, Dose", "amount": 400, "unit": "g"}]})
    assert facts["cook_minutes"] is not None
    logged = db.q("SELECT purpose, model, ok, output_tokens FROM claude_calls ORDER BY id")
    assert [(r["purpose"], r["model"], r["ok"]) for r in logged] == [
        ("ingredients", claude.models()["simple"], 1), ("facts", claude.models()["simple"], 1)]
    assert all(r["output_tokens"] < 2000 for r in logged)  # no thinking first


def test_extract_sends_images_before_the_text(monkeypatch, real_extract):
    request = fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="tool_use", input={})])
    jpeg, png = (base64.b64encode(raw + b"0" * 20).decode() for raw in (b"\xff\xd8\xff\xe0", b"\x89PNG\r\n\x1a\n"))
    importer.extract_recipe("", images=[jpeg, png])
    content = request["messages"][0]["content"]
    assert [b["type"] for b in content] == ["image", "image", "text"]
    assert content[0]["source"] == {"type": "base64", "media_type": "image/jpeg", "data": jpeg}
    assert content[1]["source"]["media_type"] == "image/png"  # the type from the picture itself (review NT-8)
    assert "auf den Bildern" in content[-1]["text"]


def test_import_from_images(monkeypatch):
    seen = {}
    monkeypatch.setattr(importer, "extract_recipe", lambda text, author="", known_names=(), images=():
                        seen.update(text=text, images=images) or dict(GOOD))
    r = importer.import_one("https://example.com/buch", caption="Seite 42", images=["QUJD"])
    assert seen == {"text": "Seite 42", "images": ["QUJD"]}
    assert (r["fetch_method"], r["source_url"], r["thumbnail"]) == ("image", "https://example.com/buch", None)
    with pytest.raises(RuntimeError, match="Höchstens 4 Bilder"):
        importer.import_one(images=["x"] * 5)


def test_categories_follow_the_store_walk():
    order = importer.CATEGORIES
    assert order[0] == "Obst & Gemüse" and order[-2:] == ["Tiefkühl", "Sonstiges"]
    assert order.index("Nudeln, Reis & Getreide") < order.index("Milch, Käse & Eier")


# --- Times and nutrition (decision 0033) ---------------------------------------------------------

def test_facts_of_normalizes_the_models_answer():
    assert importer.facts_of({"prep_minutes": 15.4, "cook_minutes": 30, "times_from_text": True,
                              "nutrition": {"kcal": 512.6, "protein": 31.2, "carbs": None, "fat": -3},
                              "nutrition_from_text": False}) == {
        "prep_minutes": 15, "cook_minutes": 30, "times_estimated": False,
        "nutrition": {"kcal": 513, "protein": 31, "carbs": None, "fat": None}, "nutrition_estimated": True}
    assert importer.facts_of({}) is None  # old answers, stubs: nothing to store
    assert importer.facts_of({"prep_minutes": "zehn", "nutrition": {"kcal": True}}) is None
    assert importer.facts_of({"cook_minutes": 0})["prep_minutes"] is None


def test_recipe_tool_asks_for_times_and_nutrition():
    schema = importer.RECIPE_TOOL["input_schema"]
    assert {"prep_minutes", "cook_minutes", "nutrition", "times_from_text", "nutrition_from_text"} <= set(schema["required"])
    assert "Nährwerte immer pro Portion" in importer.SYSTEM


def test_estimate_facts_sends_the_recipe_and_the_page(monkeypatch):
    monkeypatch.setattr(importer, "estimate_facts", ORIGINAL_ESTIMATE)  # undo the conftest stub
    request = fake_anthropic(monkeypatch, blocks=[types.SimpleNamespace(type="tool_use", input={"prep_minutes": 10})])
    recipe = {"title": "Linsensuppe", "servings": 4, "steps": ["Kochen"],
              "ingredients": [{"name": "Linsen", "amount": 200, "unit": "g", "prep": "gewaschen"}, {"name": "Salz", "amount": None}]}
    assert importer.estimate_facts(recipe, page="Arbeitszeit: 15 Min.") == {"prep_minutes": 10}
    assert request["tools"] == [importer.FACTS_TOOL]
    text = request["messages"][0]["content"][0]["text"]
    assert "Portionen: 4" in text and "- 200 g Linsen (gewaschen)" in text and "- Salz" in text
    assert text.endswith("Angaben der Webseite:\nArbeitszeit: 15 Min.")


# --- The Instagram methods themselves: yt-dlp and instaloader (review TEST-2) -------------------------------

REEL = "https://www.instagram.com/reel/C9xYz12AbCd/"
CAPTION = "Linsensuppe für vier: 200 g rote Linsen, 1 Zwiebel, 1 l Brühe. Alles 20 Minuten kochen."


def fake_ytdlp(monkeypatch, returncode=0, stdout="", stderr=""):
    """subprocess.run as yt-dlp; returns the commands it got."""
    import subprocess
    runs = []

    def run(cmd, **kw):
        runs.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)
    monkeypatch.setattr(importer.subprocess, "run", run)
    return runs


def test_ytdlp_reads_a_reel(monkeypatch):
    import json
    runs = fake_ytdlp(monkeypatch, stdout=json.dumps({  # the fields of yt-dlp's --dump-single-json we read
        "_type": "video", "id": "C9xYz12AbCd", "description": CAPTION, "uploader": "kochkiste",
        "thumbnail": "https://scontent.cdninstagram.com/v/t51/reel.jpg", "duration": 42.5}))
    assert importer.via_ytdlp(REEL, "cookies.txt") == {
        "caption": CAPTION, "author": "kochkiste", "thumbnail": "https://scontent.cdninstagram.com/v/t51/reel.jpg"}
    (cmd, kw), = runs
    assert cmd[0] == "yt-dlp" and cmd[-2:] == ["--", REEL] and cmd[cmd.index("--cookies") + 1] == "cookies.txt"
    assert kw["timeout"] and kw["capture_output"]  # a hanging download gives up


def test_ytdlp_runs_without_the_add_ons_secrets(monkeypatch):
    """Review 2026-12-22 SEC-1: yt-dlp updates itself; a bad release must not get the HA token or the API key."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "t0ken")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("PATH", "/usr/bin")
    runs = fake_ytdlp(monkeypatch, stdout="{}")
    importer.via_ytdlp(REEL)
    env = runs[0][1]["env"]
    assert env["PATH"] == "/usr/bin" and "SUPERVISOR_TOKEN" not in env and "ANTHROPIC_API_KEY" not in env


def test_ytdlp_takes_a_carousel_from_its_first_entry(monkeypatch):
    import json
    fake_ytdlp(monkeypatch, stdout=json.dumps({"_type": "playlist", "entries": [
        {"description": CAPTION, "uploader": "kochkiste", "thumbnail": "https://x.example/1.jpg"}, {"description": "zwei"}]}))
    assert importer.via_ytdlp(REEL) == {"caption": CAPTION, "author": "kochkiste", "thumbnail": "https://x.example/1.jpg"}


def test_ytdlp_without_cookies_sends_none(monkeypatch):
    runs = fake_ytdlp(monkeypatch, stdout='{"description": ""}')
    assert importer.via_ytdlp(REEL) == {"caption": "", "author": "", "thumbnail": None}
    assert "--cookies" not in runs[0][0]


@pytest.mark.parametrize("stderr, message", [
    ("WARNING: x\nERROR: [Instagram] C9xYz12AbCd: Requested content is not available, rate-limit reached or login required",
     "login required"),
    ("", "yt-dlp Fehler"),
])
def test_ytdlp_failing_gives_its_last_line(monkeypatch, stderr, message):
    fake_ytdlp(monkeypatch, returncode=1, stderr=stderr)
    with pytest.raises(RuntimeError, match=message):
        importer.via_ytdlp(REEL)


def test_ytdlp_knows_the_options_we_pass(monkeypatch):
    """The newest yt-dlp accepts our command line (the add-on updates yt-dlp itself, decision 0024). yt-dlp is
    in no requirements file (the image installs it unpinned); CI installs it, locally the test needs it too."""
    if os.environ.get("CI"):  # set by GitHub Actions: there the test must run, not skip
        from yt_dlp.options import parseOpts
    else:
        parseOpts = pytest.importorskip("yt_dlp.options", reason="pip install yt-dlp").parseOpts
    runs = fake_ytdlp(monkeypatch, stdout="{}")
    importer.via_ytdlp(REEL, "cookies.txt")
    _, opts, urls = parseOpts(runs[0][0][1:], ignore_config_files=True)
    assert (opts.dumpjson or getattr(opts, "dump_single_json", False)) and opts.skip_download
    assert opts.cookiefile == "cookies.txt" and urls == [REEL]


def test_instaloader_reads_a_post(monkeypatch):
    import instaloader
    made = []

    class Loader:
        def __init__(self, **kw):
            made.append(kw)
            self.context = "context"

    post = types.SimpleNamespace(caption=CAPTION, owner_username="kochkiste", url="https://x.example/p.jpg")
    monkeypatch.setattr(instaloader, "Instaloader", Loader)
    monkeypatch.setattr(instaloader.Post, "from_shortcode", lambda context, sc: made.append(sc) or post)
    assert importer.via_instaloader(REEL) == {"caption": CAPTION, "author": "kochkiste", "thumbnail": "https://x.example/p.jpg"}
    assert made == [{"quiet": True, "max_connection_attempts": 1, "request_timeout": 20}, "C9xYz12AbCd"]


def test_instaloader_still_has_what_we_use():
    import inspect

    import instaloader
    assert {"quiet", "max_connection_attempts", "request_timeout"} <= set(inspect.signature(instaloader.Instaloader).parameters)
    assert all(isinstance(getattr(instaloader.Post, name), property) for name in ("caption", "owner_username", "url"))
    assert callable(instaloader.Post.from_shortcode)


def test_instaloader_needs_a_shortcode():
    with pytest.raises(RuntimeError, match="kein Shortcode"):
        importer.via_instaloader("https://www.instagram.com/kochkiste/")


def test_instaloader_against_a_login_wall_asks_once_and_the_next_method_runs(monkeypatch):
    """The real instaloader at the transport: Instagram answers anonymous visitors with a page without the
    post; one request, no retries or waiting, and the import goes on with the next method."""
    import requests
    sent = []

    def send(adapter, request, **kw):
        sent.append(request.url)
        r = requests.models.Response()
        r.status_code, r.url, r.request = 200, request.url, request
        r.headers["Content-Type"] = "text/html; charset=utf-8"
        r._content = b"<html><head><title>Instagram</title></head><body>Melde dich an</body></html>"
        return r
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    import instaloader
    with pytest.raises(instaloader.exceptions.InstaloaderException):
        importer.via_instaloader(REEL)
    assert sent == ["https://www.instagram.com/p/C9xYz12AbCd/"]
    fake_ytdlp(monkeypatch, returncode=1, stderr="ERROR: login required")
    monkeypatch.setattr(importer, "via_html", lambda url, cookies=None: {"caption": CAPTION, "author": "", "thumbnail": None})
    assert ORIGINAL_FETCH_CAPTION(REEL)["method"] == "html"

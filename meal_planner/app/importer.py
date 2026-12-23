#!/usr/bin/env python3
"""Recipe import: Instagram link, recipe web page or pasted text -> structured recipe JSON in German.

Used by the add-on (app.main) and runnable standalone for testing.
Error messages raised here are shown in the UI, so they are German.

Setup:
  pip install anthropic requests yt-dlp instaloader
  export ANTHROPIC_API_KEY=sk-ant-...

Usage (from the add-on folder):
  python -m app.importer "https://www.instagram.com/reel/XXXX/"
  python -m app.importer "https://www.chefkoch.de/rezepte/..."  # any recipe web page
  python -m app.importer URL --cookies cookies.txt     # if Instagram blocks
  python -m app.importer --caption-file caption.txt    # test only the LLM step
  python -m app.importer --batch links.txt             # reliability test
"""
import argparse
import html
import ipaddress
import json
import logging
import os
import re
import socket
import subprocess
import sys
import time
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
import urllib3
from requests.adapters import HTTPAdapter

log = logging.getLogger("meal_planner.import")


# Shopping categories in store-walk order; the shopping list is sorted by this.
# User-facing, therefore German.
# In the order of a typical German supermarket walk (the shopping list sorts by it): fresh
# produce and bakery at the entrance, dry goods and drinks in the middle, chilled goods near
# the checkout, frozen last so it stays cold.
CATEGORIES = [
    "Obst & Gemüse", "Brot & Backwaren", "Nudeln, Reis & Getreide", "Konserven & Vorräte",
    "Gewürze, Öle & Soßen", "Getränke", "Fleisch & Fisch", "Milch, Käse & Eier",
    "Tiefkühl", "Sonstiges",
]
UNITS = ["g", "kg", "ml", "l", "EL", "TL", "Stk.", "Prise", "Bund", "Dose", "Packung"]
SEASONS = ["Frühling", "Sommer", "Herbst", "Winter"]  # meteorological: Mar-May, Jun-Aug, Sep-Nov, Dec-Feb (decision 0078)

# Tool schema and system prompt are intentionally German: it steers the model
# towards German output. See .docs/decisions/0002-language.md.

# Working/cooking time and nutrition per serving (decision 0033): taken from the text when it has
# them, estimated otherwise; *_from_text says which.
NUTRIENTS = ("kcal", "protein", "carbs", "fat")
FACTS_PROPERTIES = {
    "prep_minutes": {"type": ["integer", "null"], "description": "Arbeitszeit in Minuten: aktive Zeit (Schneiden, Rühren, Anbraten)."},
    "cook_minutes": {"type": ["integer", "null"], "description": "Koch-, Back- und Ruhezeit in Minuten, in der man nichts tun muss; 0, wenn es keine gibt."},
    "times_from_text": {"type": "boolean", "description": "true, wenn die Zeiten im Text stehen; false, wenn geschätzt."},
    "nutrition": {
        "type": ["object", "null"],
        "description": "Nährwerte pro Portion.",
        "properties": {
            "kcal": {"type": ["number", "null"], "description": "Kilokalorien"},
            "protein": {"type": ["number", "null"], "description": "Eiweiß in g"},
            "carbs": {"type": ["number", "null"], "description": "Kohlenhydrate in g"},
            "fat": {"type": ["number", "null"], "description": "Fett in g"},
        },
    },
    "nutrition_from_text": {"type": "boolean", "description": "true, wenn die Nährwerte im Text stehen; false, wenn geschätzt."},
    "seasons": {"type": "array", "items": {"type": "string", "enum": SEASONS},
                "description": "Jahreszeiten, in die das Gericht in Deutschland passt: nach saisonalen Zutaten (Kürbis: Herbst; "
                               "Spargel, Bärlauch: Frühling; Erdbeeren, Zucchini, Grillen: Sommer) und nach Art des Gerichts "
                               "(Eintopf, Gulasch, Plätzchen: Winter; Gazpacho, kalte Salate: Sommer). Alle vier, wenn es das "
                               "ganze Jahr passt."},
}
FACTS_RULE = ("- Zeiten und Nährwerte: Stehen sie im Text, übernimm sie (times_from_text bzw. nutrition_from_text true; "
              "Nährwerte für das ganze Rezept durch die Portionen teilen). Sonst schätze sie realistisch aus Zutaten, Mengen, "
              "Portionen und Schritten (false). Nährwerte immer pro Portion.")

RECIPE_TOOL = {
    "name": "save_recipe",
    "description": "Speichert das aus dem Text extrahierte Rezept. Immer genau einmal aufrufen, auch wenn kein Rezept gefunden wurde.",
    "input_schema": {
        "type": "object",
        "properties": {
            "recipe_found": {
                "type": "boolean",
                "description": "true nur, wenn der Text eine Zutatenliste oder genug Angaben zum Nachkochen enthält.",
            },
            "missing_reason": {
                "type": "string",
                "description": "Falls recipe_found false: kurzer Grund (z. B. 'Rezept steht laut Text in den Kommentaren').",
            },
            "title": {"type": "string"},
            "servings": {"type": ["integer", "null"], "description": "Portionen laut Text, sonst null."},
            "ingredients": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Grundprodukt ohne Mengen-, Zubereitungs- und Variantenhinweise, z. B. 'Zwiebel', 'Schmelzkäse'."},
                        "amount": {"type": ["number", "null"]},
                        "unit": {"type": ["string", "null"], "enum": UNITS + [None]},
                        "note": {"type": ["string", "null"], "description": "Variante oder Sorte, auf die es beim Einkauf ankommt, z. B. 'light', 'Bio', 'mehligkochend'; sonst null."},
                        "prep": {"type": ["string", "null"], "description": "Zubereitungs- oder Mengenhinweis, z. B. 'gewürfelt', 'zimmerwarm', 'nach Belieben'; sonst null."},
                        "category": {"type": "string", "enum": CATEGORIES},
                    },
                    "required": ["name", "amount", "unit", "category"],
                },
            },
            "steps": {"type": "array", "items": {"type": "string"}},
            **FACTS_PROPERTIES,
        },
        "required": ["recipe_found", "title", "servings", "ingredients", "steps", *FACTS_PROPERTIES],
    },
}

SYSTEM = f"""Du extrahierst Kochrezepte aus Instagram-Beschreibungstexten, aus Rezeptdaten von Webseiten oder aus dem Text von Rezept-Webseiten und gibst sie auf Deutsch strukturiert zurück.
Antworte ausschließlich mit genau einem Aufruf des Werkzeugs save_recipe, ohne weiteren Text.
Regeln:
- Erfinde nichts. Nur Zutaten und Schritte, die im Text stehen oder sich eindeutig daraus ergeben. Fehlt eine Menge, ist amount null.
- Ist der Text auf einer anderen Sprache, übersetze ins Deutsche.
- Ignoriere Hashtags, @-Erwähnungen, Werbung, Kalorien-Marketing und Aufforderungen wie 'Folge mir'.
- Stehen keine Zutaten im Text (z. B. 'Rezept in den Kommentaren', 'Kommentiere REZEPT'), setze recipe_found auf false.
- Mengen metrisch. Stückware als 'Stk.' mit dem Zählwort im Namen (z. B. 3 Stk. 'Knoblauchzehen').
- Mengen beziehen sich auf die im Text genannte Portionszahl.
- Bei Seitentext von Webseiten: nur das Hauptrezept übernehmen; Navigation, Kommentare, Werbung und weitere Rezeptvorschläge ignorieren.
- Zutatennamen sind das Grundprodukt im Singular oder in der üblichen Einkaufsform (z. B. 'Zwiebel', 'Knoblauch', 'Haferflocken').
- Produktvarianten wie light, fettarm, laktosefrei, Bio oder Markennamen gehören in note, nicht in den Namen (z. B. Name 'Schmelzkäse', note 'light'). Zubereitungshinweise wie gewürfelt, gehackt, zimmerwarm oder nach Belieben gehören in prep, nicht in note.
- Steht eine Liste bereits verwendeter Zutatennamen dabei und ist eine Zutat dieselbe wie dort, übernimm diesen Namen exakt (z. B. 'Knoblauch' statt 'Knoblauchzehen', 'Frühlingszwiebel' statt 'Lauchzwiebeln'). Bei Stückangaben wie Zehen gilt dann Stk. mit diesem Namen.
- Kategorie je Zutat aus: {', '.join(CATEGORIES)}.
{FACTS_RULE}"""

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


MIN_INGREDIENTS = 3  # fewer: imported with a warning
PAGE_TEXT_LIMIT = 20000  # chars of visible page text sent to the model in the fallback
CAPTION_LIMIT = 50000  # chars of pasted recipe text the import accepts: a long recipe fits, a whole page pasted by mistake not


def is_instagram(url):
    host = (urlparse(url).hostname or "").lower()
    return host == "instagram.com" or host.endswith(".instagram.com")


def shortcode(url):
    m = re.search(r"instagram\.com/(?:[^/?#]+/)?(?:p|reel|reels|tv)/([\w-]+)", url)
    return m.group(1) if m else None


# --- Step 1: fetch the post caption (several methods, first good one wins) ---

# What yt-dlp may see of the add-on's environment (review 2026-12-22 SEC-1): it updates itself at runtime, so a
# bad release must not find the Supervisor token (the HA API) or the Anthropic key in its environment.
TOOL_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "SSL_CERT_FILE", "SSL_CERT_DIR",
            "REQUESTS_CA_BUNDLE", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
            "SYSTEMROOT")  # SYSTEMROOT: Python on Windows (local development) needs it


def tool_env():
    return {k: v for k, v in os.environ.items() if k in TOOL_ENV}


def via_ytdlp(url, cookies=None):
    cmd = ["yt-dlp", "--dump-single-json", "--skip-download", "--no-warnings"]
    if cookies:
        cmd += ["--cookies", cookies]
    # "--": the URL is never read as an option (is_instagram() already allows only instagram.com links).
    r = subprocess.run([*cmd, "--", url], capture_output=True, text=True, timeout=90, env=tool_env())
    if r.returncode:
        lines = r.stderr.strip().splitlines()
        raise RuntimeError(lines[-1] if lines else "yt-dlp Fehler")
    d = json.loads(r.stdout)
    first = (d.get("entries") or [{}])[0] if d.get("_type") == "playlist" else d
    return {
        "caption": d.get("description") or first.get("description") or "",
        "author": d.get("uploader") or first.get("uploader") or "",
        "thumbnail": d.get("thumbnail") or first.get("thumbnail"),
    }


def via_instaloader(url, cookies=None):
    import instaloader
    sc = shortcode(url)
    if not sc:
        raise RuntimeError("kein Shortcode in der URL")
    # One attempt with a timeout: by default instaloader retries rate limits for minutes.
    loader = instaloader.Instaloader(quiet=True, max_connection_attempts=1, request_timeout=20)
    post = instaloader.Post.from_shortcode(loader.context, sc)
    return {"caption": post.caption or "", "author": post.owner_username, "thumbnail": post.url}


def via_html(url, cookies=None):
    r = safe_get(url, headers={"User-Agent": UA, "Accept-Language": "de-DE,de;q=0.9"}, timeout=30)
    r.raise_for_status()

    def og(name):
        m = re.search(rf'<meta[^>]+property="og:{name}"[^>]+content="([^"]*)"', r.text)
        return html.unescape(m.group(1)) if m else ""

    desc = og("description")
    m = re.search(r':\s*["“](.*)["”]\.?\s*$', desc, re.S)
    return {"caption": m.group(1) if m else desc, "author": "", "thumbnail": og("image") or None}


def fetch_caption(url, cookies=None, cookie_note=None):
    """cookies: Netscape cookie file or None. cookie_note: German note why a configured login is not used."""
    errors, short = [], 0
    for name, fn in (("yt-dlp", via_ytdlp), ("instaloader", via_instaloader), ("html", via_html)):
        try:
            res = fn(url, cookies)
            if len(res["caption"].strip()) >= 40:
                res["method"] = name
                return res
            errors.append(f"{name}: text empty or too short")
            short += 1
        except Exception as e:  # deliberately broad: any method may fail
            errors.append(f"{name}: {e}")
    log.warning("Instagram caption of %s not fetched: %s", url, " | ".join(errors))
    raise RuntimeError(caption_error(errors, cookies, cookie_note, only_short=short == len(errors)))


# --- Instagram login (session cookie) -----------------------------------------

LOGIN_EXPIRED = ("Instagram-Login abgelaufen: Session-ID bzw. Cookies in der Add-on-Konfiguration erneuern "
                 "(siehe Dokumentation) oder den Beschreibungstext einfügen.")
LOGIN_HINT = ("In der Add-on-Konfiguration eine Instagram-Session-ID eintragen (siehe Dokumentation) "
              "oder den Beschreibungstext einfügen.")
LOGIN_WORDS = ("login", "log in", "logged-in", "cookies")  # how yt-dlp/instaloader report a login wall
NO_CAPTION = "Der Beitrag hat keinen Beschreibungstext mit Rezept. Bitte den Text einfügen oder ein Foto des Rezepts nehmen."
NOT_FETCHED = ("Der Instagram-Beitrag konnte nicht abgerufen werden. Bitte später noch einmal versuchen "
               "oder den Beschreibungstext einfügen.")


def caption_error(errors, cookies, cookie_note, only_short=False):
    """German error for a failed Instagram fetch, naming login problems where they are the likely cause. The
    tools' own messages (English, technical) stay in the log (review SEC-10)."""
    detail = " | ".join(errors).lower()
    if cookies and session_valid(cookies) is False:
        return LOGIN_EXPIRED
    if cookie_note:
        return f"{cookie_note}. Abruf ohne Login fehlgeschlagen."
    if not cookies and any(w in detail for w in LOGIN_WORDS):
        return f"Instagram verlangt einen Login. {LOGIN_HINT}"
    return NO_CAPTION if only_short else NOT_FETCHED


def write_session_cookies(sessionid, path):
    """Write Instagram's sessionid cookie as a Netscape cookies.txt (the format yt-dlp reads); returns path."""
    sid = sessionid.strip().strip('"').strip()
    if sid.lower().startswith("sessionid="):  # pasted as name=value
        sid = sid[len("sessionid="):]
    if not sid or any(ch.isspace() or ch in ';,"' for ch in sid):
        raise ValueError("Instagram-Session-ID ungültig")
    expires = int(time.time()) + 365 * 24 * 3600  # Instagram decides validity; the file just must not expire it
    line = "\t".join([".instagram.com", "TRUE", "/", "TRUE", str(expires), "sessionid", sid])
    Path(path).write_text(f"# Netscape HTTP Cookie File\n{line}\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return path


def session_valid(cookies):
    """Whether Instagram still accepts the login in a cookie file: True, False, or None if it can't be told."""
    try:
        jar = MozillaCookieJar(cookies)
        jar.load(ignore_discard=True, ignore_expires=True)
        cookies = {c.name: c.value for c in jar if "instagram.com" in c.domain}
        r = requests.get("https://www.instagram.com/accounts/edit/", cookies=cookies, headers={"User-Agent": UA},
                         allow_redirects=False, timeout=20)
    except Exception:  # unreadable file, network error: no verdict
        return None
    if r.is_redirect:  # logged out: Instagram sends to the login page (or home), like yt-dlp checks
        path = urlparse(urljoin("https://www.instagram.com/", r.headers.get("Location", ""))).path
        return False if path.startswith("/accounts/login") or path == "/" else None
    return True if r.status_code == 200 else None


# --- Step 1b: recipe web pages -------------------------------------------------

def normalize_url(url):
    """Comparable form of a recipe link: host without www, no scheme, query, fragment or trailing
    slash; Instagram /reel/, /reels/, /tv/ and /p/ links of one post are the same."""
    if not url:
        return ""
    p = urlparse(url.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    if host.endswith("instagram.com") and (sc := shortcode(url)):
        return f"instagram.com/p/{sc}"
    return host + p.path.rstrip("/")


PAGE_MAX_BYTES = 5_000_000
IMAGE_MAX_BYTES = 5_000_000
MAX_REDIRECTS = 5
DOWNLOAD_S = 60  # the longest a page or picture may take in all (review SEC-6); timeout= is per read
IMAGE_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a")  # plus RIFF....WEBP


def resolve(host):
    """The IP addresses of a host name, in the order the system prefers them (replaced in tests)."""
    return list(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)))


def check_public(url):
    """Links from a recipe page (or its images) must not lead into Home Assistant's own network: the
    add-on, HA itself and other add-ons are reachable from here (decision 0044). → the checked addresses."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise RuntimeError("Nur http(s)-Links werden unterstützt")
    try:
        addresses = list(resolve(p.hostname))
    except (OSError, UnicodeError) as e:
        raise requests.ConnectionError(f"{p.hostname} nicht gefunden") from e
    if not addresses or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        raise RuntimeError("Der Link zeigt auf eine Adresse im eigenen Netz, die wird nicht abgerufen.")
    return addresses


class PinnedAdapter(HTTPAdapter):
    """Connects only to the addresses check_public() approved, without a second DNS lookup that could answer
    differently (DNS rebinding, review SEC-11). The Host header, SNI and the certificate check keep the host
    name: only the socket's target is swapped, for the moment urllib3 opens it. Through a proxy (HTTPS_PROXY)
    the proxy connects, as before."""

    def __init__(self, addresses):
        self.addresses = addresses
        super().__init__(max_retries=0)

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        manager = self.poolmanager
        manager.pool_classes_by_scheme = {scheme: pinned_pool(cls, self.addresses)
                                          for scheme, cls in manager.pool_classes_by_scheme.items()}


def pinned_pool(pool_cls, addresses):
    """pool_cls whose connections open their socket to the first of addresses that answers."""
    class Connection(pool_cls.ConnectionCls):
        def _new_conn(self):
            name, error = self._dns_host, None
            try:
                for address in addresses:
                    self._dns_host = address  # urllib3 connects to _dns_host; host (SNI, Host header) follows it
                    try:
                        return super()._new_conn()
                    except (OSError, urllib3.exceptions.HTTPError) as e:  # refused, timed out: try the next address
                        error = e
                raise error
            finally:
                self._dns_host = name
    return type(f"Pinned{pool_cls.__name__}", (pool_cls,), {"ConnectionCls": Connection})


def pinned_get(url, addresses, **kwargs):
    """requests.get that connects to one of addresses (see PinnedAdapter)."""
    session = requests.Session()
    adapter = PinnedAdapter(addresses)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session.get(url, **kwargs)


clock = time.monotonic  # replaced in tests


def safe_get(url, *, max_bytes=PAGE_MAX_BYTES, **kwargs):
    """requests.get for links from outside: only public addresses (connected to as checked), each redirect
    checked, at most max_bytes read in at most DOWNLOAD_S. Raises RuntimeError (German) for refused links and
    slow or huge answers, requests' errors otherwise."""
    started = clock()
    for _ in range(MAX_REDIRECTS + 1):
        addresses = check_public(url)
        r = pinned_get(url, addresses, allow_redirects=False, stream=True, **kwargs)
        if not r.is_redirect:
            break
        r.close()
        url = urljoin(url, r.headers["Location"])
    else:
        raise RuntimeError("Zu viele Weiterleitungen")
    data = bytearray()
    for chunk in r.iter_content(65536):
        data += chunk
        if len(data) > max_bytes:
            r.close()
            raise RuntimeError("Die Seite ist zu groß.")
        if clock() - started > DOWNLOAD_S:
            r.close()
            raise RuntimeError("Die Seite lädt zu langsam.")
    r._content, r._content_consumed = bytes(data), True
    return r


def fetch_image(url):
    """The picture behind a link (a recipe's thumbnail), or None if it is none or can't be fetched."""
    try:
        r = safe_get(url, max_bytes=IMAGE_MAX_BYTES, headers={"User-Agent": UA}, timeout=20)
        r.raise_for_status()
    except (RuntimeError, requests.RequestException):
        return None
    data = r.content
    is_webp = data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return data if data.startswith(IMAGE_MAGIC) or is_webp else None


def fetch_page(url):
    """Returns (html, final URL after redirects)."""
    if urlparse(url).scheme not in ("http", "https"):
        raise RuntimeError("Nur http(s)-Links werden unterstützt")
    try:
        r = safe_get(url, headers={"User-Agent": UA, "Accept-Language": "de-DE,de;q=0.9"}, timeout=30)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("page %s not fetched: %s", url, e)
        raise RuntimeError(page_error(e)) from e
    if "charset" not in r.headers.get("Content-Type", "").lower():
        r.encoding = r.apparent_encoding  # requests would assume ISO-8859-1 for text/html
    return r.text, r.url or url


def page_error(e):
    """A short German message for requests' error (its own text names internals; review SEC-10)."""
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"Seite nicht abrufbar: Der Server antwortet mit Fehler {e.response.status_code}."
    if isinstance(e, requests.Timeout):
        return "Seite nicht abrufbar: Der Server antwortet nicht rechtzeitig."
    if isinstance(e, requests.ConnectionError):
        return "Seite nicht abrufbar: Der Server ist nicht erreichbar."
    return "Seite nicht abrufbar."


def via_schema(html_text, url):
    """schema.org Recipe data (JSON-LD/microdata) via recipe-scrapers, rendered as plain text for the model."""
    from recipe_scrapers import scrape_html
    s = scrape_html(html_text, org_url=url, supported_only=False)

    def get(field):
        try:
            return getattr(s, field)()
        except Exception:  # recipe-scrapers raises per missing field
            return None

    ingredients = get("ingredients") or []
    if not ingredients:
        raise RuntimeError("keine Zutaten in den Rezeptdaten")
    lines = [f"Titel: {get('title') or ''}", f"Portionen: {get('yields') or 'unbekannt'}"]
    lines += [f"{label}: {minutes} Min." for label, field in (("Arbeitszeit", "prep_time"), ("Koch-/Backzeit", "cook_time"),
                                                               ("Gesamtzeit", "total_time")) if (minutes := get(field))]
    nutrients = get("nutrients") or {}
    if nutrients:
        lines += ["Nährwerte (laut Seite): " + ", ".join(f"{k}: {v}" for k, v in nutrients.items())]
    lines += ["", "Zutaten:"] + [f"- {i}" for i in ingredients]
    lines += ["", "Zubereitung:"] + [f"{n}. {x}" for n, x in enumerate(get("instructions_list") or [], 1)]
    image = get("image")
    return {"caption": "\n".join(lines), "author": get("site_name") or urlparse(url).hostname or "",
            "thumbnail": urljoin(url, image) if image else None}


def via_page_text(html_text, url):
    """Fallback without structured data: the page's visible text."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html_text, "html.parser")
    og = soup.find("meta", attrs={"property": "og:image"})
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "aside", "form"]):
        tag.decompose()
    lines = (ln.strip() for ln in soup.get_text("\n").splitlines())
    text = "\n".join(ln for ln in lines if ln)
    if len(text) < 200:
        raise RuntimeError("Seite enthält kaum Text (evtl. nur per JavaScript geladen)")
    return {"caption": text[:PAGE_TEXT_LIMIT], "author": urlparse(url).hostname or "",
            "thumbnail": urljoin(url, og["content"]) if og and og.get("content") else None}


def fetch_web(url):
    html_text, final_url = fetch_page(url)
    try:
        res, method = via_schema(html_text, final_url), "schema.org"
    except Exception:  # no or unusable structured data
        res, method = via_page_text(html_text, final_url), "seitentext"
    res["method"] = method
    res["final_url"] = final_url
    return res


# --- Step 2: text -> structured German recipe ---------------------------------

KNOWN_NAMES_LIMIT = 500  # most frequent names sent along; keeps the prompt small


def extract_recipe(caption, author="", known_names=(), images=()):
    """known_names: ingredient names already used in the app; the model reuses them for the same ingredient.
    images: base64 JPEGs (photo of a cookbook page, screenshot), read together with the text."""
    content = [image_part(data) for data in images]
    content.append({"type": "text", "text": prompt_text(caption, author, known_names, bool(images))})
    return call_tool(SYSTEM, RECIPE_TOOL, content, "Modell hat kein Rezept geliefert")


# Room for the answer and the thinking newer models do; a recipe or many ingredients need more (SEC-4, 0050).
MAX_TOKENS = {"save_recipe": 16000, "save_values": 16000, "save_tidy": 16000}


def image_part(data):
    """A base64 picture as a content block, its type from its first bytes (app/claude.py)."""
    from . import claude
    return claude.image_block(data)


def call_tool(system, tool, content, missing):
    """One request that should end in one call of tool; returns its input (app/claude.py)."""
    from . import claude
    return claude.call_tool(system, tool, content, missing, MAX_TOKENS.get(tool["name"], 8000))


def batch_request(key, request):
    """request (system, tool, content, missing) as one request of a batch (decision 0069)."""
    from . import claude
    system, tool, content, _ = request
    return claude.batch_request(key, system, tool, content, MAX_TOKENS.get(tool["name"], 8000))


# --- Tidying the ingredients of a saved recipe with today's rules (decision 0068) ---------------

TIDY_TOOL = {
    "name": "save_tidy",
    "description": "Speichert die überarbeiteten Zutaten. Immer genau einmal aufrufen, mit jeder Nummer genau einmal.",
    "input_schema": {
        "type": "object",
        "properties": {
            "ingredients": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "nr": {"type": "integer"},
                        "name": RECIPE_TOOL["input_schema"]["properties"]["ingredients"]["items"]["properties"]["name"],
                        "note": RECIPE_TOOL["input_schema"]["properties"]["ingredients"]["items"]["properties"]["note"],
                        "prep": RECIPE_TOOL["input_schema"]["properties"]["ingredients"]["items"]["properties"]["prep"],
                        "category": {"type": "string", "enum": CATEGORIES},
                    },
                    "required": ["nr", "name", "note", "prep", "category"],
                },
            },
        },
        "required": ["ingredients"],
    },
}

TIDY_SYSTEM = f"""Du überarbeitest die Zutatenliste eines gespeicherten Kochrezepts nach diesen Regeln und gibst sie mit dem Werkzeug save_tidy zurück, ohne weiteren Text.
Mengen und Einheiten bleiben, wie sie sind; du änderst nur Name, Variante (note), Zubereitung (prep) und Kategorie. Gib jede Nummer genau einmal zurück, nichts dazu, nichts weg.
Regeln:
- Zutatennamen sind das Grundprodukt im Singular oder in der üblichen Einkaufsform (z. B. 'Zwiebel', 'Knoblauch', 'Haferflocken'), auf Deutsch.
- Produktvarianten wie light, fettarm, laktosefrei, Bio oder Markennamen gehören in note, nicht in den Namen (z. B. Name 'Schmelzkäse', note 'light'). Zubereitungshinweise wie gewürfelt, gehackt, zimmerwarm oder nach Belieben gehören in prep, nicht in note oder den Namen.
- Steht eine Liste bereits verwendeter Zutatennamen dabei und ist eine Zutat dieselbe wie dort, übernimm diesen Namen exakt (z. B. 'Knoblauch' statt 'Knoblauchzehen', 'Frühlingszwiebel' statt 'Lauchzwiebeln').
- Ist eine Zutat schon richtig, gib sie unverändert zurück. Erfinde nichts.
- Kategorie je Zutat aus: {', '.join(CATEGORIES)}."""


def tidy_ingredients(ingredients, known_names=()):
    """The model's tidied name, note, prep and category per ingredient, by position: [{name, note, prep,
    category} or None (keep this one)]. Amounts and units go along to help, but are not in the answer."""
    return tidy_answer(ingredients, call_tool(*tidy_request(ingredients, known_names)))


def tidy_request(ingredients, known_names=()):
    rows = [{"nr": n, **{k: i.get(k) for k in ("name", "amount", "unit", "note", "prep", "category")}}
            for n, i in enumerate(ingredients, 1)]
    prompt = "Zutaten:\n" + "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    names = list(known_names)[:KNOWN_NAMES_LIMIT]
    if names:
        prompt += "\n\nBereits verwendete Zutatennamen:\n" + ", ".join(names)
    return TIDY_SYSTEM, TIDY_TOOL, [{"type": "text", "text": prompt}], "Modell hat keine Zutaten geliefert"


def tidy_answer(ingredients, answer):
    out = [None] * len(ingredients)
    for a in answer.get("ingredients") if isinstance(answer, dict) and isinstance(answer.get("ingredients"), list) else []:
        nr = a.get("nr") if isinstance(a, dict) else None
        name = text(a.get("name"), 100) if isinstance(a, dict) else None
        if type(nr) is int and 1 <= nr <= len(out) and out[nr - 1] is None and name:
            category = a.get("category")
            out[nr - 1] = {"name": name, "note": text(a.get("note"), 200), "prep": text(a.get("prep"), 200),
                           "category": category if category in CATEGORIES else ingredients[nr - 1].get("category") or "Sonstiges"}
    return out


# --- Times and nutrition for a saved recipe (decision 0033) -----------------------------------

FACTS_TOOL = {
    "name": "save_facts",
    "description": "Speichert Zeiten, Nährwerte und Jahreszeiten des Rezepts. Immer genau einmal aufrufen.",
    "input_schema": {"type": "object", "properties": FACTS_PROPERTIES, "required": list(FACTS_PROPERTIES)},
}
FACTS_SYSTEM = f"""Du ermittelst für ein Kochrezept die Arbeitszeit, die Koch-/Backzeit, die Nährwerte pro Portion und die Jahreszeiten, in die es passt.
Antworte ausschließlich mit genau einem Aufruf des Werkzeugs save_facts, ohne weiteren Text.
Regeln:
{FACTS_RULE}
- Als Text gelten nur die "Angaben der Webseite"; das Rezept selbst nennt keine Zeiten oder Nährwerte."""


def facts_prompt(recipe, page=None):
    """recipe: {title, servings, ingredients, steps}; page: text of the source page's recipe data, if any."""
    def ingredient(i):
        amount = f"{i['amount']:g} " if isinstance(i.get("amount"), (int, float)) else ""
        unit = f"{i['unit']} " if i.get("unit") and amount else ""
        hint = ", ".join(x for x in (i.get("note"), i.get("prep")) if x)
        return f"- {amount}{unit}{i['name']}" + (f" ({hint})" if hint else "")
    text = "\n".join([f"Rezept: {recipe['title']}", f"Portionen: {recipe['servings']}", "", "Zutaten:",
                      *map(ingredient, recipe["ingredients"]), "", "Zubereitung:",
                      *(f"{n}. {s}" for n, s in enumerate(recipe["steps"], 1))])
    if page:
        text += "\n\nAngaben der Webseite:\n" + page
    return text


def estimate_facts(recipe, page=None):
    """Times and nutrition of a saved recipe: from page (the source's recipe data) if it has them, else estimated."""
    return call_tool(*facts_request(recipe, page))


def facts_request(recipe, page=None):
    return FACTS_SYSTEM, FACTS_TOOL, [{"type": "text", "text": facts_prompt(recipe, page)}], "Modell hat keine Werte geliefert"


def seasons_of(d):
    """The model's seasons (recipe or save_facts input) -> list in calendar order ([]: the whole year), or None
    when it gave none (asked again later)."""
    got = d.get("seasons") if isinstance(d, dict) else None
    return [s for s in SEASONS if s in got] if isinstance(got, list) else None


def facts_of(d):
    """The model's answer (recipe or save_facts input) -> what is stored, or None if it has nothing:
    {prep_minutes, cook_minutes, times_estimated, nutrition: {kcal, protein, carbs, fat} | None, nutrition_estimated}."""
    def number(v, limit):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= limit
        return round(v) if ok else None
    n = d.get("nutrition") if isinstance(d.get("nutrition"), dict) else {}
    nutrition = {k: number(n.get(k), 10000 if k == "kcal" else 1000) for k in NUTRIENTS}
    facts = {"prep_minutes": number(d.get("prep_minutes"), 10000), "cook_minutes": number(d.get("cook_minutes"), 10000),
             "times_estimated": not d.get("times_from_text"),
             "nutrition": nutrition if any(v is not None for v in nutrition.values()) else None,
             "nutrition_estimated": not d.get("nutrition_from_text")}
    has_times = facts["prep_minutes"] is not None or facts["cook_minutes"] is not None
    return facts if has_times or facts["nutrition"] else None


# --- Products and ingredient values (decision 0034) --------------------------------------------

PER_100G = {k: {"type": ["number", "null"]} for k in ("kcal", "protein", "carbs", "fat")}
ESTIMATE_TOOL = {
    "name": "save_values",
    "description": "Speichert typische Nährwerte und Gewichte der Lebensmittel. Immer genau einmal aufrufen.",
    "input_schema": {"type": "object", "required": ["ingredients"], "properties": {"ingredients": {
        "type": "array",
        "items": {"type": "object", "required": ["name", *PER_100G, "grams_per_unit"], "properties": {
            "name": {"type": "string", "description": "Name genau wie angefragt."},
            **{k: dict(v, description=d) for (k, v), d in zip(PER_100G.items(), (
                "kcal pro 100 g", "Eiweiß in g pro 100 g", "Kohlenhydrate in g pro 100 g", "Fett in g pro 100 g"), strict=True)},
            "grams_per_unit": {
                "type": "array", "description": "Typisches Gewicht in g für jede angefragte Einheit.",
                "items": {"type": "object", "required": ["unit", "grams"],
                          "properties": {"unit": {"type": "string"}, "grams": {"type": ["number", "null"]}}},
            },
        }},
    }}},
}
ESTIMATE_SYSTEM = """Du gibst für Lebensmittel typische Nährwerte pro 100 g an, wie sie im Supermarkt gekauft werden (roh bzw. ungekocht, Standardvariante, nicht light), und typische Gewichte für Einheiten wie Stk., Bund, Dose oder Packung (z. B. Zwiebel 1 Stk. = 80 g, Dose Tomaten = 400 g).
Antworte ausschließlich mit genau einem Aufruf des Werkzeugs save_values, ohne weiteren Text. Gib jeden angefragten Namen genau einmal zurück. Unbekanntes ist null."""


def estimate_ingredients(items):
    """items: [{name, units: [unit, ...]}] -> {casefolded name: {name, kcal, protein, carbs, fat, unit_grams}}."""
    return values_answer(items, call_tool(*values_request(items)))


def values_request(items):
    lines = [f"- {i['name']}" + (f" (Einheiten: {', '.join(i['units'])})" if i.get("units") else "") for i in items]
    return (ESTIMATE_SYSTEM, ESTIMATE_TOOL, [{"type": "text", "text": "Lebensmittel:\n" + "\n".join(lines)}],
            "Modell hat keine Werte geliefert")


def values_answer(items, answer):
    from .products import number
    asked = {i["name"].strip().casefold() for i in items}
    out = {}
    for e in answer.get("ingredients") if isinstance(answer.get("ingredients"), list) else []:
        name = text(e.get("name"), 100) if isinstance(e, dict) else None
        if not name or name.casefold() not in asked:
            continue
        key = name.casefold()
        grams = {u["unit"]: g for u in e.get("grams_per_unit") or [] if isinstance(u, dict)
                 and isinstance(u.get("unit"), str) and (g := number(u.get("grams"), 10000))}
        out[key] = {"name": name, **{k: number(e.get(k), 1000 if k == "kcal" else 100) for k in PER_100G},
                    "unit_grams": grams}
    return out


NUTRIENT_PROPS = {k: {"type": ["number", "null"], "description": d} for k, d in (
    ("kcal", "kcal pro 100 g"), ("protein", "Eiweiß g/100 g"), ("carbs", "Kohlenhydrate g/100 g"),
    ("fat", "Fett g/100 g"), ("saturated_fat", "davon gesättigte Fettsäuren g/100 g"), ("sugar", "davon Zucker g/100 g"),
    ("fiber", "Ballaststoffe g/100 g"), ("salt", "Salz g/100 g"))}
PRODUCT_TOOL = {
    "name": "save_product",
    "description": "Speichert das Produkt von den Fotos. Immer genau einmal aufrufen.",
    "input_schema": {"type": "object", "required": ["found", "name", *NUTRIENT_PROPS], "properties": {
        "found": {"type": "boolean", "description": "true, wenn eine Nährwerttabelle oder Verpackung zu erkennen ist."},
        "name": {"type": "string", "description": "Produktname auf Deutsch, ohne Marke, z. B. 'Frischkäse light'."},
        "brand": {"type": ["string", "null"]},
        "quantity": {"type": ["string", "null"], "description": "Füllmenge wie aufgedruckt, z. B. '200 g'."},
        "package_grams": {"type": ["number", "null"], "description": "Füllmenge in g bzw. ml."},
        **NUTRIENT_PROPS,
    }},
}
PRODUCT_SYSTEM = """Du liest Lebensmittelverpackungen: Vorderseite (Name, Marke, Füllmenge) und Nährwerttabelle.
Antworte ausschließlich mit genau einem Aufruf des Werkzeugs save_product, ohne weiteren Text.
Regeln:
- Nährwerte immer pro 100 g bzw. 100 ml. Steht nur ein Wert pro Portion da, rechne mit der Portionsgröße um.
- Energie in kcal; steht nur kJ da, teile durch 4,184.
- Erfinde nichts: was nicht zu lesen ist, ist null."""


def read_product(images):
    """Photos (base64 JPEG) of the front and the nutrition table -> product draft fields (not checked yet)."""
    content = [image_part(d) for d in images]
    content.append({"type": "text", "text": "Fotos eines Produkts: Vorderseite und/oder Nährwerttabelle."})
    return call_tool(PRODUCT_SYSTEM, PRODUCT_TOOL, content, "Modell hat kein Produkt geliefert")


BARCODE_TOOL = {
    "name": "save_barcode",
    "description": "Speichert die Ziffern des Strichcodes. Immer genau einmal aufrufen.",
    "input_schema": {"type": "object", "required": ["code"], "properties": {
        "code": {"type": ["string", "null"], "description": "Nur die Ziffern unter dem Strichcode, ohne Leerzeichen; null, wenn nicht lesbar."}}},
}


def read_barcode(image):
    """Photo of a barcode -> its digits as printed below it, or None (fallback where the browser can't decode)."""
    answer = call_tool("Du liest die Ziffern unter einem EAN-Strichcode ab. Antworte nur mit einem Aufruf von save_barcode.",
                       BARCODE_TOOL, [image_part(image),
                                      {"type": "text", "text": "Welche Ziffern stehen unter dem Strichcode?"}],
                       "Modell hat keinen Strichcode geliefert")
    code = "".join(c for c in str(answer.get("code") or "") if c.isdigit())
    return code or None


def prompt_text(caption, author, known_names, with_images=False):
    if with_images:
        text = "Das Rezept steht auf den Bildern (Foto einer Buchseite oder Screenshot)."
        if caption and caption.strip():
            text += f"\n\nZusätzlicher Text:\n{caption}"
    else:
        text = f"Quelle: {author or 'unbekannt'}\n\nText:\n{caption}"
    names = list(known_names)[:KNOWN_NAMES_LIMIT]
    if names:
        text += "\n\nBereits verwendete Zutatennamen:\n" + ", ".join(names)
    return text


MAX_IMAGES = 4


def text(v, limit):
    """A string from the model's answer, stripped and cut to limit; None for anything else or empty."""
    return v.strip()[:limit] or None if isinstance(v, str) else None


def amount_of(v):
    """A non-negative amount: numbers, and strings like "1,5", "1/2" or "1 1/2"; else None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if 0 <= v < 1e6 else None
    if isinstance(v, str):
        m = re.fullmatch(r"\s*(?:(\d+)\s+)?(\d+)\s*/\s*(\d+)\s*|\s*(\d+(?:[.,]\d+)?)\s*", v)
        if m and m.group(4):
            return float(m.group(4).replace(",", "."))
        if m and int(m.group(3)):
            return int(m.group(1) or 0) + int(m.group(2)) / int(m.group(3))
    return None


def clean_recipe(recipe):
    """The model's answer in the shape the app stores, whatever came back (decision 0044): the tool schema
    is only a hint. Ingredients without a name are dropped (with a warning), other bad fields become
    empty; so one odd answer can't break the shopping list."""
    if not isinstance(recipe, dict):
        raise RuntimeError("Modell hat kein Rezept geliefert")
    ingredients, dropped = [], 0
    for i in recipe.get("ingredients") if isinstance(recipe.get("ingredients"), list) else []:
        name = text(i.get("name"), 100) if isinstance(i, dict) else None
        if not name:
            dropped += 1
            continue
        unit, category = i.get("unit"), i.get("category")
        ingredients.append({"name": name, "amount": amount_of(i.get("amount")),
                            "unit": unit if unit in UNITS else None,
                            "note": text(i.get("note"), 200), "prep": text(i.get("prep"), 200),
                            "category": category if category in CATEGORIES else "Sonstiges"})
    steps = [s for s in (text(s, 5000) for s in recipe.get("steps") or [] if isinstance(recipe.get("steps"), list)) if s]
    servings = recipe.get("servings")
    clean = {**recipe, "title": text(recipe.get("title"), 200) or "Rezept", "ingredients": ingredients, "steps": steps,
             "servings": servings if isinstance(servings, int) and not isinstance(servings, bool) and 1 <= servings <= 100 else None}
    clean["warnings"] = list(recipe.get("warnings") or [])
    if dropped:
        clean["warnings"].append(f"{dropped} Zutat(en) ohne Namen ausgelassen, bitte prüfen.")
    return clean


def import_one(url=None, caption=None, cookies=None, cookie_note=None, known_names=(), images=()):
    if images:
        # Photos/screenshots: the model reads them; a link is only kept as source.
        if len(images) > MAX_IMAGES:
            raise RuntimeError(f"Höchstens {MAX_IMAGES} Bilder auf einmal")
        meta = {"caption": caption or "", "author": "", "thumbnail": None, "method": "image"}
    elif caption and caption.strip():
        # A pasted caption wins (typically the link fetch failed before).
        # The link is then only kept as source and, if possible, for the thumbnail.
        meta = {"caption": caption, "author": "", "thumbnail": None, "method": "text"}
        if url:
            try:
                meta["thumbnail"] = via_html(url).get("thumbnail")
            except Exception:
                pass
    elif url and is_instagram(url):
        meta = fetch_caption(url, cookies, cookie_note)
    elif url:
        meta = fetch_web(url)
    else:
        raise RuntimeError("Link oder Beschreibungstext nötig")
    recipe = clean_recipe(extract_recipe(meta["caption"], meta["author"], known_names, **({"images": list(images)} if images else {})))
    recipe.update(source_url=url, thumbnail=meta["thumbnail"], fetch_method=meta["method"])
    if not recipe.get("recipe_found"):
        raise RuntimeError("kein Rezept im Text: " + (recipe.get("missing_reason") or "?"))
    if not recipe["ingredients"]:
        raise RuntimeError("keine Zutaten erkannt")
    if len(recipe["ingredients"]) < MIN_INGREDIENTS:  # e.g. a teaser text; kept, but worth a look
        recipe["warnings"].append(f"Nur {len(recipe['ingredients'])} Zutaten erkannt, bitte prüfen.")
    final = meta.get("final_url")
    if final and normalize_url(final) != normalize_url(url):
        # A dead link redirected to another page may be another recipe.
        recipe["source_url"] = final
        recipe["warnings"].append(f"Der Link wurde weitergeleitet zu {final}, bitte prüfen, ob es das gewünschte Rezept ist.")
    return recipe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?")
    ap.add_argument("--caption-file")
    ap.add_argument("--batch", help="file with one link per line")
    ap.add_argument("--cookies", help="cookies.txt (Netscape format) from a browser logged in to Instagram")
    ap.add_argument("--out", default="recipes")
    a = ap.parse_args()

    if a.batch:
        urls = [u.strip() for u in Path(a.batch).read_text().splitlines() if u.strip()]
        Path(a.out).mkdir(exist_ok=True)
        ok = 0
        for i, u in enumerate(urls, 1):
            try:
                r = import_one(u, cookies=a.cookies)
                (Path(a.out) / f"{shortcode(u) or i}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2))
                print(f"[{i}/{len(urls)}] OK    {r['fetch_method']:<11} {len(r['ingredients']):>2} ingredients  {r['title']}")
                ok += 1
            except Exception as e:
                print(f"[{i}/{len(urls)}] FAIL  {u}\n          {e}")
            time.sleep(3)  # be gentle with Instagram
        print(f"\nResult: {ok}/{len(urls)} succeeded ({100 * ok // max(len(urls), 1)} %)")
        return

    if not (a.url or a.caption_file):
        ap.error("give a URL, --caption-file or --batch")
    try:
        caption = Path(a.caption_file).read_text() if a.caption_file else None
        r = import_one(a.url, caption, a.cookies)
    except Exception as e:
        sys.exit(f"Import failed: {e}")
    print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""Static checks of the frontend modules (no browser): served correctly, imports resolve,
and every action named in markup has a handler registered with on()."""
import ast
import re
from pathlib import Path

import pytest

from app import off

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
JS = sorted(STATIC.rglob("*.js"))
SOURCES = {p: p.read_text(encoding="utf-8") for p in [*JS, STATIC / "index.html"]}


@pytest.mark.parametrize("path", ["/", "/css/base.css", "/css/app.css", *[f"/{p.relative_to(STATIC).as_posix()}" for p in JS]])
def test_static_files_served_with_type_and_no_cache(client, path):
    r = client.get(path)
    assert r.status_code == 200
    expected = {".js": "text/javascript", ".css": "text/css"}.get(Path(path).suffix, "text/html")
    assert r.headers["content-type"].startswith(expected)
    assert r.headers["cache-control"] == "no-cache"


def test_api_responses_are_not_marked_no_cache(client):
    assert "cache-control" not in client.get("/api/profile").headers


@pytest.mark.parametrize("module", JS, ids=lambda p: p.relative_to(STATIC).as_posix())
def test_relative_imports_resolve(module):
    for target in re.findall(r"""from\s+'(\.[^']+)'|import\s+'(\.[^']+)'""", SOURCES[module]):
        target = next(t for t in target if t)
        assert (module.parent / target).resolve().is_file(), f"{module.name}: {target} not found"


def test_every_action_in_markup_is_registered():
    registered = re.findall(r"""\bon\('([\w]+)'""", "\n".join(SOURCES[p] for p in JS))
    assert len(registered) == len(set(registered)), "action registered twice"
    used = set()
    for text in SOURCES.values():
        used |= set(re.findall(r'data-(?:act|change|input|enter|toggle)="(\w+)"', text))
    assert used, "no actions found - did the markup convention change?"
    assert used <= set(registered), f"actions without handler: {sorted(used - set(registered))}"



def test_inputs_that_act_on_enter_label_the_key():
    """A search field shows "search" on the phone's Enter key, a field saved with Enter "done" (review UX-13)."""
    missing = []
    for path in [*JS, STATIC / "index.html"]:
        for tag in re.findall(r"<input [^>]*>", path.read_text(encoding="utf-8")):
            if ('type="search"' in tag or "data-enter=" in tag) and "enterkeyhint=" not in tag:
                missing.append(f"{path.name}: {tag[:80]}")
    assert not missing, missing

def test_no_inline_event_handlers():
    """ES modules have no globals; inline on...= handlers would silently fail."""
    for path, text in SOURCES.items():
        assert not re.search(r"""\son(click|change|input|keydown|toggle)=""", text), path.name


def test_every_icon_used_exists():
    defined = set(re.findall(r"^  (\w+): \"M", SOURCES[STATIC / "js" / "icons.js"], re.M))
    used = set()
    for text in SOURCES.values():
        used |= set(re.findall(r"""\bicon\('(\w+)'\)""", text)) | set(re.findall(r'data-icon="(\w+)"', text))
        used |= {name for pair in re.findall(r"""\bicon\([^)]*\?\s*'(\w+)'\s*:\s*'(\w+)'\)""", text) for name in pair}
    assert used, "no icons found - did the icon convention change?"
    assert used <= defined, f"unknown icons: {sorted(used - defined)}"


def test_colors_and_safe_areas_come_from_the_theme_block():
    """Decision 0019: rules use theme variables; color values and env() appear only in the
    variable blocks at the top of base.css (HA's defaults, the scrim and the safe-area tokens); app.css has none."""
    base = (STATIC / "css" / "base.css").read_text(encoding="utf-8")
    rules = base.split(":root[data-theme=dark]", 1)[1] + (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|\benv\(", rules)


def test_body_ranges_on_the_phone_match_the_server():
    """report.js checks a body value before queueing it (BUG-015); its ranges and names must be
    the server's (routes/body.py), else the phone refuses values the server takes or queues
    values the server then refuses (BUG-044)."""
    from app.routes.body import MEASURE_NAME, MEASURE_RANGE

    found = re.search(r"^const KINDS = (\[.*\]);$", SOURCES[STATIC / "js" / "views" / "report.js"], re.M)
    assert found, "KINDS not found in views/report.js - did its form change?"
    kinds = ast.literal_eval(found.group(1))
    assert {key: (low, high) for key, _, _, _, low, high in kinds} == MEASURE_RANGE
    assert {key: name for key, name, *_ in kinds} == MEASURE_NAME


def test_diary_entries_swipe_with_a_registered_action():
    """Feature 0003 AC-1/AC-5: the entry rows of the Tagebuch carry data-swipe with an action registered via on();
    the waiting offline-barcode rows (parkedRow) and other lists don't."""
    diary = SOURCES[STATIC / "js" / "views" / "diary.js"]
    used = set()
    for path, text in SOURCES.items():
        found = set(re.findall(r'data-swipe="(\w+)"', text))
        assert not found or path.name == "diary.js", f"{path.name}: only diary entries swipe"
        used |= found
    assert used, "no data-swipe on the diary's entry rows"
    registered = set(re.findall(r"""\bon\('([\w]+)'""", "\n".join(SOURCES[p] for p in JS)))
    assert used <= registered, f"swipe actions without handler: {sorted(used - registered)}"
    parked_row = re.search(r"const parkedRow = .*?</button>`;", diary, re.S).group(0)
    assert "data-swipe" not in parked_row
    assert (STATIC / "js" / "swipe.js").is_file(), "swipe.js (the gesture) is missing"


def test_the_clock_icon_marks_only_what_is_queued():
    """Feature 0006 AC-9: what is in progress shows the busy spinner; the clock (icon('pending')) stays only
    for changes not sent yet: the offline queue line (ui.js), the pending marks in the diary and the report."""
    found = {p.relative_to(STATIC / "js").as_posix(): n for p, text in SOURCES.items()
             if p.suffix == ".js" and (n := text.count("icon('pending')"))}
    assert found == {"ui.js": 1, "views/diary.js": 1, "views/report.js": 2}


def test_a_parked_barcode_is_looked_up_as_long_as_a_scanned_one():
    """BUG-078: store.js can't import LOOKUP_MS (product-form.js imports core.js, which imports store.js), so it
    has the wait itself: the same one, and longer than the server's deadline (else a slow lookup is "Offline").
    15 s more: a busy database."""
    def ms(source, name):
        return int(name if name.isdigit() else re.search(rf"\bconst {name} = (\d+);", source)[1])
    store = SOURCES[STATIC / "js" / "store.js"]
    calls = re.findall(r"api\('products/off', 'POST', [^\n]*\{ timeout: (\w+) \}\)", store)
    assert len(calls) == 1, "the lookup of parked barcodes not found in store.js - did its form change?"
    wait = ms(store, calls[0])
    assert wait == ms(SOURCES[STATIC / "js" / "product-form.js"], "LOOKUP_MS")
    assert wait >= (off.OFF_DEADLINE_S + 15) * 1000


def test_the_error_line_of_a_sheet_with_sticky_buttons_is_in_their_bar():
    """BUG-126: the end of a long sheet is out of view, its button bar isn't. So the line for a refused value is
    the first thing in the bar, in every sheet that has one (role=status, or screen readers don't say it)."""
    in_bar = re.compile(r'<div class="actions sticky">\s*<p class="err" id="\w+" role="status">')
    found, wrong = 0, []
    for path in JS:
        for sheet in re.split(r"\bopenDialog\(", SOURCES[path])[1:]:
            if 'class="actions sticky"' not in sheet:
                continue
            lines, inside = len(re.findall(r'<\w+\b[^>]*class="err"', sheet)), len(in_bar.findall(sheet))
            found += inside
            if lines != inside:
                wrong.append(f"{path.name}: {sheet.strip()[:80]}")
    assert not wrong, wrong
    assert found, "no error line in a sticky bar found - did the markup convention change?"

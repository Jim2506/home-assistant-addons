"""Work that takes a while: imports (decisions 0026, 0030) and times and nutrition of saved recipes
(decision 0033), each also as a background job."""
import json
import logging
import threading

from app import claude, config, duplicates, importer, nutrition, state
from app.db import q, run, tx
from app.models import ImportIn
from app.product_data import write_picture
from app.recipes import facts_json, known_ingredient_names, parse_recipe, seasons_json
from app.schema import DEFAULT_COLLECTION, ensure_collection

DEFAULT_SERVINGS = 2  # assumed when an imported recipe doesn't say


class RecipeImportError(Exception):
    """Fetching or extracting failed; the message is German and meant for the user."""


def spend_for_share():
    """Links shared from the Companion app count as the person "share" (decision 0050). Without an API key
    the listener still runs: refused before counting (BUG-001)."""
    if not claude.available():
        raise RecipeImportError(claude.NO_KEY)
    try:
        claude.spend("share")
    except claude.LimitReached as e:
        raise RecipeImportError(str(e)) from None


def find_duplicate(url):
    """The saved recipe with the same link (normalized: www, Instagram /reel/ vs /p/ ...), or None."""
    key = importer.normalize_url(url)
    if not key:
        return None
    return next((r for r in q("SELECT id,title,source_url FROM recipes WHERE source_url IS NOT NULL ORDER BY id")
                 if importer.normalize_url(r["source_url"]) == key), None)


def import_and_store(url, caption=None, collection=DEFAULT_COLLECTION, images=None):
    """Import a link, pasted text or images and save the recipe; used by the import dialog and the share listener."""
    try:
        cookies, note = config.instagram_login(config.OPTS)
        r = importer.import_one(url, caption, cookies, cookie_note=note, known_names=known_ingredient_names(),
                                **({"images": images} if images else {}))
    except Exception as e:  # any fetch/LLM failure; importer messages are German, others only in the log (SEC-10)
        raise RecipeImportError(claude.error_text(e, "meal_planner.import")) from e
    with tx() as c:
        rid = run(
            c, "INSERT INTO recipes(title,servings,collection,source_url,ingredients,steps,servings_guessed,facts,tidied,seasons) "
               "VALUES(?,?,?,?,?,?,?,?,1,?)",
            r["title"], r["servings"] or DEFAULT_SERVINGS, ensure_collection(c, collection), r.get("source_url") or url,
            json.dumps(r["ingredients"], ensure_ascii=False), json.dumps(r["steps"], ensure_ascii=False),
            int(not r["servings"]), facts_json(importer.facts_of(r)), seasons_json(importer.seasons_of(r)),
        )
    if r.get("thumbnail") and (img := importer.fetch_image(r["thumbnail"])):  # Instagram image URLs expire: keep a copy
        # none for a recipe deleted while it loaded (BUG-148), nor over an own photo saved meanwhile (BUG-164)
        with tx(immediate=True) as c:
            if c.execute("UPDATE recipes SET thumbnail=? WHERE id=? AND thumbnail IS NULL", (f"thumbs/{rid}.jpg", rid)).rowcount:
                write_picture(f"{config.THUMBS}/{rid}.jpg", img)
    try:  # values per ingredient for the calculated nutrition; the bulk fill catches up if this fails
        nutrition.fill_estimates([{"id": rid, "ingredients": r["ingredients"]}])
    except Exception as e:
        logging.getLogger("meal_planner.facts").warning("ingredient values after import failed: %s", e)
    warnings = r.get("warnings") or []
    if dup := duplicates.similar_to(rid):  # decision 0068
        warnings.append(f"Ähnlich wie „{dup['title']}“, vielleicht doppelt.")
    return {"id": rid, "title": r["title"], "warnings": warnings}


class ImportJobs:
    """Imports running in the background (decisions 0026, 0030): the dialog closes at once and the
    UI polls GET api/imports. Stored in import_jobs, so a restart doesn't lose finished results
    (running ones are marked failed at startup); finished jobs stay until dismissed or MAX_KEPT.
    Links shared from the Companion app run as jobs too (source "share")."""
    MAX_KEPT = 20

    def __init__(self):
        self.threads = []

    def create(self, url, source="app"):
        with tx() as c:
            jid = run(c, "INSERT INTO import_jobs(url,source,status) VALUES(?,?,'running')", url, source)
            run(c, "DELETE FROM import_jobs WHERE status<>'running' AND id NOT IN "
                   "(SELECT id FROM import_jobs WHERE status<>'running' ORDER BY id DESC LIMIT ?)", self.MAX_KEPT)
        return jid

    def finish(self, jid, do_import):
        """Run the import and record its outcome; returns the result or raises RecipeImportError."""
        try:
            r = do_import()
        except Exception as e:
            if not isinstance(e, RecipeImportError):
                logging.getLogger("meal_planner.import").exception("import failed")
                e = RecipeImportError(claude.UNEXPECTED)
            q("UPDATE import_jobs SET status='failed', error=? WHERE id=?", str(e), jid)
            raise e from None
        q("UPDATE import_jobs SET status='done', recipe_id=?, title=?, warnings=? WHERE id=?",
          r["id"], r["title"], json.dumps(r["warnings"], ensure_ascii=False), jid)
        return r

    def start(self, b: ImportIn):
        jid = self.create(b.url)

        def work():
            try:
                self.finish(jid, lambda: import_and_store(b.url, b.caption, b.collection, b.images))
            except RecipeImportError:
                pass  # recorded in the job
        t = threading.Thread(target=work, daemon=True)
        self.threads = [x for x in self.threads if x.is_alive()] + [t]  # only running ones (review MP-10)
        t.start()
        return self.get(jid)

    def run_shared(self, url):
        """For the share listener (runs in a worker thread): import now, visible as a job. A link that is
        already saved is not imported again (review MP-9): {"id", "title", "duplicate": True}."""
        if dup := find_duplicate(url):
            return {"id": dup["id"], "title": dup["title"], "duplicate": True}
        return self.finish(self.create(url, "share"), lambda: spend_for_share() or import_and_store(url))

    @staticmethod
    def parse(j):
        j["warnings"] = json.loads(j["warnings"] or "[]")
        return j

    def get(self, jid):
        return self.parse(q("SELECT * FROM import_jobs WHERE id=?", jid)[0])

    def list(self):
        return [self.parse(j) for j in q("SELECT * FROM import_jobs ORDER BY id DESC")]

    def dismiss(self, jid):
        q("DELETE FROM import_jobs WHERE id=? AND status<>'running'", jid)

    def join(self):
        """Wait for all started jobs (tests)."""
        for t in list(self.threads):
            t.join(10)


# --- Times and nutrition for saved recipes (decision 0033) ------------------------------------

def source_page(r):
    """The recipe data of a recipe's web page (schema.org), or None: Instagram isn't fetched again, a page
    without such data or that is gone means estimating from the recipe alone."""
    url = r.get("source_url")
    if url and not importer.is_instagram(url):
        try:
            web = importer.fetch_web(url)
            return web["caption"] if web.get("method") == "schema.org" else None
        except Exception:
            pass
    return None


def determine_facts(r, only_missing=False):
    """Ask the model for a saved recipe's times and nutrition, and its seasons if it has none (decision 0078).
    For a recipe web page its recipe data (often with times and nutrition) goes along; Instagram isn't fetched
    again (slow, often blocked). Seasons already there stay (they may be the household's choice); only_missing
    (the bulk run): times and nutrition already there stay too, the recipe only lacked the seasons."""
    answer = importer.estimate_facts(r, source_page(r))
    facts, seasons = importer.facts_of(answer), importer.seasons_of(answer)
    if r.get("seasons") is None and seasons is not None:
        q("UPDATE recipes SET seasons=? WHERE id=? AND seasons IS NULL", seasons_json(seasons), r["id"])
    if only_missing and r["facts"] is not None:
        facts = r["facts"]
    elif not facts:
        raise RuntimeError("Das Modell hat keine Werte geliefert.")
    else:
        q("UPDATE recipes SET facts=? WHERE id=?", facts_json(facts), r["id"])
    try:
        nutrition.fill_estimates([r])
    except Exception as e:  # the times and the whole-dish values are saved; the bulk fill catches up
        logging.getLogger("meal_planner.facts").warning("ingredient values for recipe %s failed: %s", r["id"], e)
    return facts


class FactsFiller:
    """Fills in times and nutrition for all recipes without, one after the other, in a thread."""
    STOP_AFTER = 3  # failures in a row (no API key, no credit): stop instead of trying every recipe

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "done": 0, "failed": 0, "total": 0, "error": None}
        self.thread = None

    @staticmethod
    def incomplete():
        """Ids of recipes without times/nutrition or seasons (decision 0078), or with ingredients that have no values
        yet, newest first."""
        rows = [parse_recipe(r) for r in q("SELECT * FROM recipes ORDER BY id DESC")]
        values = nutrition.known_values()
        return [r["id"] for r in rows if r["facts"] is None or r["seasons"] is None or nutrition.needs_estimates(r, *values)]

    def status(self):
        """Polled every few seconds during a run: the recipes are scanned only when no run is going (MP-5).
        batch: the run through the Batch API, batch_result: what its latest batch brought (decision 0069)."""
        batch = {"batch": state.batches.status("facts"), "batch_result": state.batches.result("facts")}
        with self.lock:
            if self.state["running"]:
                return {**self.state, "missing": self.state["total"] - self.state["done"], **batch}
        missing = len(self.incomplete())
        with self.lock:
            return {**self.state, "missing": missing, **batch}

    def start(self, batch=False):
        """Fill in now, one recipe after the other, or (batch) through the Batch API; not while either runs."""
        with self.lock:
            if self.state["running"] or state.batches.status("facts"):
                return
            if batch:
                return state.batches.start("facts", self.incomplete())
            ids = self.incomplete()
            self.state = {"running": bool(ids), "done": 0, "failed": 0, "total": len(ids), "error": None}
            if ids:
                self.thread = threading.Thread(target=self.run, args=(ids,), daemon=True)
                self.thread.start()

    def run(self, ids):
        in_a_row = 0
        for rid in ids:
            rows = q("SELECT * FROM recipes WHERE id=?", rid)  # deleted meanwhile
            try:
                if rows:
                    r = parse_recipe(rows[0])
                    if r["facts"] is None or r["seasons"] is None:
                        determine_facts(r, only_missing=True)  # fills the ingredient values too
                    else:
                        nutrition.fill_estimates([r])
                in_a_row = 0
                with self.lock:
                    self.state["done"] += 1
            except Exception as e:
                in_a_row += 1
                logging.getLogger("meal_planner.facts").warning("times/nutrition for recipe %s failed: %s", rid, e)
                with self.lock:
                    self.state["failed"] += 1
                    self.state["error"] = claude.error_text(e, "meal_planner.facts")
                if in_a_row >= self.STOP_AFTER:
                    break
        with self.lock:
            self.state["running"] = False

    def join(self):
        """Wait for the run (tests)."""
        if self.thread:
            self.thread.join(30)

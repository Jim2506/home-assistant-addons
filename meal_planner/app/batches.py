"""The runs over many recipes through the Message Batches API (decision 0069): times and nutrition with
the ingredient values, and tidying older recipes. Half the price of the immediate runs; the answers come
within 24 hours, mostly within minutes.

One batch per kind at a time. It is kept in settings (key "batch:<kind>": id, recipes, what was asked),
so a restart of the add-on keeps waiting for it; check() looks every minute and stores what came back.
What the latest batch of a kind brought is kept too ("batch_result:<kind>", with the time it ended), so every
page and phone can announce it once, not only the one that showed the waiting notice (decision 0075)."""
import json
import logging
import threading
from datetime import datetime

from app import claude, importer, nutrition, tidy
from app.db import q, run, tx
from app.jobs import FactsFiller, source_page
from app.recipes import facts_json, known_ingredient_names, parse_recipe, seasons_json

log = logging.getLogger("meal_planner.batch")
CHECK_S = 60  # how often the add-on asks whether a batch has ended


def recipe(rid):
    rows = q("SELECT * FROM recipes WHERE id=?", rid)
    return parse_recipe(rows[0]) if rows else None


# --- Times and nutrition, with the ingredient values ------------------------------------------------

def facts_requests(ids):
    """Facts for the recipes without, values for every ingredient name of these recipes that lacks them."""
    recipes = [r for r in map(recipe, ids) if r]
    requests, asked = [], []
    for r in recipes:
        if r["facts"] is None or r["seasons"] is None:
            requests.append(importer.batch_request(r["id"], importer.facts_request(r, source_page(r))))
            asked.append(r["id"])
    chunks = nutrition.estimate_batches(nutrition.missing_estimates(recipes))
    requests += [importer.batch_request(n, importer.values_request(chunk)) for n, chunk in enumerate(chunks)]
    return requests, {"facts": asked, "values": chunks}


def facts_apply(ids, context, results):
    errors = []
    for rid in context["facts"]:
        answer = results.get(claude.batch_id(importer.FACTS_TOOL, rid), RuntimeError("keine Antwort"))
        facts = None if isinstance(answer, Exception) else importer.facts_of(answer)
        seasons = None if isinstance(answer, Exception) else importer.seasons_of(answer)
        if seasons is not None:
            q("UPDATE recipes SET seasons=? WHERE id=? AND seasons IS NULL", seasons_json(seasons), rid)
        if isinstance(answer, Exception) or (facts is None and seasons is None):
            errors.append(str(answer) if isinstance(answer, Exception) else "Das Modell hat keine Werte geliefert.")
            continue
        if facts:
            q("UPDATE recipes SET facts=? WHERE id=? AND facts IS NULL", facts_json(facts), rid)  # an edit meanwhile wins
    for n, chunk in enumerate(context["values"]):
        answer = results.get(claude.batch_id(importer.ESTIMATE_TOOL, n), RuntimeError("keine Antwort"))
        if isinstance(answer, Exception):
            errors.append(str(answer))
            continue
        nutrition.store_estimates(chunk, importer.values_answer(chunk, answer))
    missing = set(FactsFiller.incomplete())
    done = sum(rid not in missing for rid in ids)
    return {"done": done, "failed": len(ids) - done, "error": errors[0] if errors else None}


# --- Tidying older recipes ------------------------------------------------------------------------------

def tidy_requests(ids):
    known = known_ingredient_names()
    sent = {str(r["id"]): r["ingredients"] for r in map(recipe, ids) if r}
    return ([importer.batch_request(rid, importer.tidy_request(ings, known)) for rid, ings in sent.items()],
            {"recipes": sent})


def tidy_apply(ids, context, results):
    done = failed = changed = 0
    error = None
    for rid, sent in context["recipes"].items():
        answer = results.get(claude.batch_id(importer.TIDY_TOOL, rid), RuntimeError("keine Antwort"))
        r = recipe(int(rid))
        if isinstance(answer, Exception) or r is None or r["ingredients"] != sent:
            # failed, deleted or edited meanwhile: an edited recipe stays as the household left it
            failed += r is not None
            error = error or (str(answer) if isinstance(answer, Exception) else None)
            continue
        ingredients, n = tidy.merged(sent, importer.tidy_answer(sent, answer))
        if tidy.save(int(rid), ingredients):
            done, changed = done + 1, changed + n
    return {"done": done, "failed": failed, "changed": changed, "error": error}


KINDS = {"facts": (facts_requests, facts_apply), "tidy": (tidy_requests, tidy_apply)}


class Batches:
    def __init__(self):
        self.lock = threading.Lock()
        self.preparing = set()
        self.thread = None

    @staticmethod
    def result(kind):
        """What the latest batch of this kind brought: {done, failed, error, (changed), ended}, or None."""
        rows = q("SELECT value FROM settings WHERE key=?", f"batch_result:{kind}")
        return json.loads(rows[0]["value"]) if rows else None

    @staticmethod
    def _finish(kind, result):
        q("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", f"batch_result:{kind}",
          json.dumps(result | {"ended": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False))

    @staticmethod
    def pending(kind):
        rows = q("SELECT value FROM settings WHERE key=?", f"batch:{kind}")
        return json.loads(rows[0]["value"]) if rows else None

    def status(self, kind):
        """{state: preparing | waiting, total, submitted} while a batch runs, else None."""
        if kind in self.preparing:
            return {"state": "preparing", "total": None, "submitted": None}
        p = self.pending(kind)
        return {"state": "waiting", "total": len(p["ids"]), "submitted": p["submitted"]} if p else None

    def start(self, kind, ids):
        """Prepare and send a batch for these recipes, in a thread (the facts fetch the recipes' web pages)."""
        with self.lock:
            if kind in self.preparing or self.pending(kind) or not ids:
                return
            self.preparing.add(kind)
            q("DELETE FROM settings WHERE key=?", f"batch_result:{kind}")
        self.thread = threading.Thread(target=self.submit, args=(kind, ids), daemon=True)
        self.thread.start()

    def submit(self, kind, ids):
        try:
            requests, context = KINDS[kind][0](ids)
            if requests:
                batch = claude.submit_batch(requests)
                value = {"id": batch, "ids": ids, "submitted": datetime.now().isoformat(timespec="seconds"), "context": context}
                q("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", f"batch:{kind}", json.dumps(value, ensure_ascii=False))
                log.info("%s: batch %s with %d requests for %d recipes", kind, batch, len(requests), len(ids))
        except Exception as e:
            log.warning("%s: sending the batch failed: %s", kind, e)
            self._finish(kind, {"done": 0, "failed": len(ids), "error": claude.error_text(e, "meal_planner.batches")})
        finally:
            self.preparing.discard(kind)

    def check(self):
        """Store the answers of every batch that has ended; called every CHECK_S seconds."""
        for kind, (_, apply) in KINDS.items():
            p = self.pending(kind)
            if not p:
                continue
            try:
                if claude.batch_status(p["id"]) != "ended":
                    continue
                results = claude.batch_results(p["id"], "Modell hat keine Werte geliefert")
            except Exception as e:  # no connection, key changed: try again next time
                log.warning("%s: batch %s not readable: %s", kind, p["id"], e)
                continue
            try:
                result = apply(p["ids"], p["context"], results)
            except Exception as e:
                log.exception("%s: storing batch %s failed", kind, p["id"])
                result = {"done": 0, "failed": len(p["ids"]), "error": claude.error_text(e, "meal_planner.batches")}
            with tx() as c:
                run(c, "DELETE FROM settings WHERE key=?", f"batch:{kind}")
            self._finish(kind, result)
            log.info("%s: batch %s stored: %s", kind, p["id"], result)

    def join(self):
        """Wait until a batch is sent (tests)."""
        if self.thread:
            self.thread.join(30)

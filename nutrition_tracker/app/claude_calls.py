"""The log of Claude calls: tokens and cost of each (decision 0051). The same file in both add-ons
(tests/test_shared.py).

claude.call_tool stores every request the API answered in claude_calls; routes/usage.py shows them on the
KI-Nutzung page. Requests the API never answered cost nothing and are not stored.
"""
from datetime import datetime, timedelta

TABLE = ("CREATE TABLE IF NOT EXISTS claude_calls(id INTEGER PRIMARY KEY, at TEXT NOT NULL, purpose TEXT NOT NULL, "
         "model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, ok INTEGER NOT NULL)")
# Calls through the Message Batches API are stored with this after the model: they cost half (0069).
BATCH = " (Batch)"
KEEP_DAYS = 400  # a year of monthly totals, plus the month it started in
RECENT = 100  # calls listed one by one

# US dollars per million input and output tokens (Anthropic's list prices, December 2026). A model id
# matches its entry or a dated id starting with it; other models are counted without a price.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def tokens(usage):
    """(input, output) tokens of a response's usage; input includes tokens written to or read from the cache."""
    def get(key):
        return int(getattr(usage, key, None) or 0)
    return get("input_tokens") + get("cache_creation_input_tokens") + get("cache_read_input_tokens"), get("output_tokens")


def cost(model, input_tokens, output_tokens):
    """Dollars at list price (half of it for a batch call), or None for a model without a known price."""
    share = 0.5 if model.endswith(BATCH) else 1
    model = model.removesuffix(BATCH)
    key = max((k for k in PRICES if model.startswith(k)), key=len, default=None)
    if key is None:
        return None
    per_input, per_output = PRICES[key]
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000 * share


def record(c, purpose, model, usage, ok, now=None):
    """Store one answered request; c is an open connection. Calls older than KEEP_DAYS go."""
    now = now or datetime.now()
    input_tokens, output_tokens = tokens(usage)
    c.execute("INSERT INTO claude_calls(at, purpose, model, input_tokens, output_tokens, ok) VALUES(?, ?, ?, ?, ?, ?)",
              (now.isoformat(timespec="seconds"), purpose, model, input_tokens, output_tokens, int(bool(ok))))
    c.execute("DELETE FROM claude_calls WHERE at < ?", ((now - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds"),))


def summary(c):
    """{calls: the latest RECENT, newest first; months: totals per month, newest first}. A cost is None when no
    call had a known price; priced is False when some calls had none (the cost then counts only the others)."""
    calls = []
    for r in c.execute("SELECT id, at, purpose, model, input_tokens, output_tokens, ok FROM claude_calls "
                       "ORDER BY id DESC LIMIT ?", (RECENT,)):
        r = dict(zip(("id", "at", "purpose", "model", "input_tokens", "output_tokens", "ok"), r, strict=True))
        calls.append(r | {"ok": bool(r["ok"]), "cost": cost(r["model"], r["input_tokens"], r["output_tokens"])})
    months = {}
    for month, model, n, input_tokens, output_tokens in c.execute(
            "SELECT substr(at, 1, 7), model, count(*), sum(input_tokens), sum(output_tokens) FROM claude_calls "
            "GROUP BY 1, 2 ORDER BY 1 DESC"):
        m = months.setdefault(month, {"month": month, "calls": 0, "input_tokens": 0, "output_tokens": 0,
                                      "cost": None, "priced": True})
        m["calls"] += n
        m["input_tokens"] += input_tokens
        m["output_tokens"] += output_tokens
        price = cost(model, input_tokens, output_tokens)
        if price is None:
            m["priced"] = False
        else:
            m["cost"] = (m["cost"] or 0) + price
    return {"calls": calls, "months": list(months.values())}

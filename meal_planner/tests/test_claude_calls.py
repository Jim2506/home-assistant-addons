"""The log of Claude calls (app/claude_calls.py, decision 0051). The same file in both add-ons
(tests/test_shared.py)."""
import sqlite3
from datetime import datetime
from types import SimpleNamespace

import pytest

from app import claude_calls

NOW = datetime(2026, 12, 20, 18, 30)


@pytest.fixture
def c():
    c = sqlite3.connect(":memory:")
    c.execute(claude_calls.TABLE)
    yield c
    c.close()


def usage(input_tokens, output_tokens, **cache):
    return SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens, **cache)


def test_cost_at_list_price():
    assert claude_calls.cost("claude-sonnet-5-5", 1_000_000, 100_000) == pytest.approx(3.00)
    assert claude_calls.cost("claude-haiku-5-5", 1_000_000, 100_000) == pytest.approx(0.15)
    assert claude_calls.cost("claude-haiku-5-5-20261001", 1_000_000, 0) == pytest.approx(0.10)  # a dated id
    assert claude_calls.cost("claude-sonnet-9", 1000, 1000) is None


def test_tokens_count_the_cache_as_input():
    assert claude_calls.tokens(usage(100, 20, cache_creation_input_tokens=1000, cache_read_input_tokens=50)) == (1150, 20)
    assert claude_calls.tokens(usage(100, 20, cache_creation_input_tokens=None)) == (100, 20)
    assert claude_calls.tokens(None) == (0, 0)


def test_calls_newest_first_with_their_cost(c):
    claude_calls.record(c, "recipe", "claude-sonnet-5-5", usage(4000, 2000), True, now=NOW)
    claude_calls.record(c, "barcode", "claude-haiku-5-5", usage(2000, 100), False, now=NOW)
    calls = claude_calls.summary(c)["calls"]
    assert [(x["purpose"], x["ok"]) for x in calls] == [("barcode", False), ("recipe", True)]
    assert calls[1] | {"id": 0} == {"id": 0, "at": "2026-12-20T18:30:00", "purpose": "recipe", "model": "claude-sonnet-5-5",
                                    "input_tokens": 4000, "output_tokens": 2000, "ok": True, "cost": pytest.approx(0.028)}


def test_months_add_up_across_models(c):
    claude_calls.record(c, "recipe", "claude-sonnet-5-5", usage(4000, 2000), True, now=NOW)
    claude_calls.record(c, "facts", "claude-haiku-5-5", usage(2000, 1000), True, now=NOW)
    claude_calls.record(c, "recipe", "claude-sonnet-5-5", usage(1000, 0), True, now=datetime(2026, 11, 30, 23, 0))
    months = claude_calls.summary(c)["months"]
    assert [(m["month"], m["calls"], m["input_tokens"], m["output_tokens"], m["priced"]) for m in months] == [
        ("2026-12", 2, 6000, 3000, True), ("2026-11", 1, 1000, 0, True)]
    assert months[0]["cost"] == pytest.approx(0.028 + 0.0007)


def test_a_model_without_price_is_counted_but_marked(c):
    claude_calls.record(c, "recipe", "claude-opus-9", usage(1000, 1000), True, now=NOW)
    assert claude_calls.summary(c)["months"][0] == {"month": "2026-12", "calls": 1, "input_tokens": 1000,
                                                      "output_tokens": 1000, "cost": None, "priced": False}
    claude_calls.record(c, "facts", "claude-haiku-5-5", usage(10_000, 0), True, now=NOW)
    month = claude_calls.summary(c)["months"][0]
    assert (month["cost"], month["priced"]) == (pytest.approx(0.001), False)


def test_old_calls_go_and_only_the_latest_are_listed(c, monkeypatch):
    claude_calls.record(c, "recipe", "claude-sonnet-5-5", usage(1, 1), True, now=datetime(2025, 11, 1))
    monkeypatch.setattr(claude_calls, "RECENT", 2)
    for _ in range(3):
        claude_calls.record(c, "food", "claude-haiku-5-5", usage(1, 1), True, now=NOW)
    s = claude_calls.summary(c)
    assert len(s["calls"]) == 2
    assert [m["month"] for m in s["months"]] == ["2026-12"]  # more than KEEP_DAYS before NOW


def test_a_batch_call_costs_half():
    assert claude_calls.cost("claude-haiku-5-5" + claude_calls.BATCH, 1_000_000, 100_000) == pytest.approx(0.075)
    assert claude_calls.cost("claude-sonnet-9" + claude_calls.BATCH, 1000, 1000) is None

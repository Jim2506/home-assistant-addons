# 0050: Limits for Claude calls: per-person budget, calls at once, one client

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0002](0002-language.md) (German prompts), [0034](0034-products-and-ingredient-nutrition.md) (reading package photos), [0044](0044-security-boundaries.md) (only HA users reach the API; the 180 s timeout), [0049](0049-module-split-and-shared-files.md) (shared files), the review of 2026-12-20 (SEC-4)

## Context

Every HA user can make both add-ons call Claude:

- **Essensplaner:** imports, times and nutrition, reading package photos and barcodes.
- **Ernährungstagebuch:** reading package photos and barcodes, estimating generic foods.

Each call costs money on the owner's API key. Since 0044 only HA users reach the API, but there was still no limit:

- **Cost:** a script, a stuck client or someone tapping repeatedly could spend without bound.
- **Threads:** each call holds a worker thread for up to 180 s, so a slow API could take all of FastAPI's threads, and the whole app would stop answering.
- **Wasted resources:** each call created a new client, and every task reserved 16000 output tokens.
- **Duplication:** the planner's `importer.call_tool` and the tracker's `llm.call_tool` were near copies.

## Decision

**One shared module, `app/claude.py`.** It is the same file in both add-ons, listed in `tests/test_shared.py`, and its tests in `tests/test_claude.py` are shared too.

- **`call_tool(system, tool, content, missing, max_tokens)`:**
  - uses one client for all calls, made again only when the key changes;
  - keeps the 180 s timeout;
  - reads the model at call time;
  - allows at most 4 calls at once (`RUNNING`). A call waits up to 60 s for a free place, then fails with "Claude ist gerade ausgelastet". The thread pool keeps free threads for everything else.
- **`max_tokens` per task:**
  - a recipe, and the values of many ingredients: 16000;
  - everything else: 8000.

  `importer.call_tool` and `llm.call_tool` stay as thin wrappers, so tests can still replace them.
- **A budget per person, counted in actions, not calls:**
  - One action is what the user started: an import (with its estimates), filling in one recipe's values, a whole "Zeiten und Nährwerte ermitteln" run (it asks before it starts), reading a package, a barcode, or an estimate.
  - Limits: at most 10 actions a minute (in memory) and `claude_daily_limit` a day (an add-on option; default 50, 0 = no limit).
  - The daily count lives in the new table `claude_usage(person, day, actions)`. It is new in `SCHEMA`, so no migration is needed, and only today's rows are kept.
  - Actions are counted before Claude is asked. A refused one is not counted. A failed one is.
- **Who the person is:**
  - in the tracker: the HA user (`Person`);
  - in the Essensplaner: the HA user from the ingress header `X-Remote-User-Id`, or "local" without one (local dev);
  - links shared from the Companion app: the person "share". The share event doesn't say reliably who shared, and those imports run without a request.
- **Refusing:**
  - routes answer 429 with a German message, through a dependency (`claude_action`, built on `claude.spend_or_429`);
  - a refused shared link becomes a failed job with the same message.

## Consequences

- A household can spend at most `persons × claude_daily_limit` actions a day.
- Normal use stays far below the limits: a few imports and scans a day.
- Someone importing a whole collection by hand runs into the limit after 10 actions a minute.
- The bulk fill of times and nutrition counts as one action even when it asks Claude about many recipes. It only works on recipes that lack values, and it asks first how many requests it will make.
- The minute count is lost on a restart. The daily count is not.
- Tests: the conftests reset the minute per test, since the in-memory count would otherwise carry over to the next test.

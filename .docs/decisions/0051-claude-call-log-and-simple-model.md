# 0051: Log the tokens of every Claude call; a cheaper model for the simple calls

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0049](0049-module-split-and-shared-files.md) (shared files), [0050](0050-claude-limits.md) (limits per person)

## Context

Both add-ons call Claude with the household's own API key, and every call costs money. 0050 limits how many actions each person may start, but neither add-on showed what a call costs or how much was spent. The only place to find out was the Anthropic Console, which doesn't say which feature made a call.

All calls went to one model, `claude-sonnet-5-5` by default ($2 per million input tokens, $10 per million output tokens). Most of them are simple: estimating times and nutrition, looking up generic values for ingredient names, reading the digits of a barcode, estimating a generic food. `claude-haiku-5-5` costs $0.10 and $0.50, about a twentieth of Sonnet, and does these as well. Reading a recipe from a caption, a web page or a cookbook photo, and reading a nutrition table from a package photo, need the stronger model.

## Decision

- **The tool's name gives the purpose.** `claude.PURPOSES` maps `save_recipe` → `recipe`, `save_product` → `product`, `save_facts` → `facts`, `save_values` → `ingredients`, `save_barcode` → `barcode`, `save_food` → `food`. The callers (`importer.py`, `llm.py`) stay as they were.
- **Every answered request is logged.** `claude.call_tool` stores a row in `claude_calls`: time, purpose, model, input tokens (including cache reads and writes), output tokens, and `ok`. The row is written even when the answer is unusable (no tool call, cut off), because it was paid for. Requests the API never answered aren't logged; they cost nothing. A failing write is logged as an error and never costs the user the answer.
- **Shared module `app/claude_calls.py`**: the table, recording, list prices and the summary. Like `claude.py`, the same file in both add-ons, checked by `tests/test_shared.py`.
- **Cost at list price.** `PRICES` holds dollars per million tokens for Sonnet 5.5 and Haiku 5.5. A dated model id matches by prefix. A call to a model without a price is counted without a cost, and a month with such calls is marked as incomplete. Prices change, so the page says it is an estimate and points to the Anthropic Console for the bill.
- **Kept for 400 days** (`KEEP_DAYS`), pruned on every insert: a year of monthly totals.
- **`GET api/claude/usage`** (shared `routes/usage.py`) → `{calls, months, models}`: the latest 100 calls newest first with their cost, totals per month, and the two models in use. In the tracker this covers the whole add-on, not one person: the key and the bill belong to the installation, and a row holds no personal data. `claude_usage` (0050) keeps counting actions per person for the limits; the two tables answer different questions.
- **Page "KI-Nutzung"**: in the Essensplaner a button in the collections overview, in the tracker a row under Profil (shown only with an API key).
- **New option `model_simple`**, default `claude-haiku-5-5`, for the purposes in `claude.SIMPLE` (`facts`, `ingredients`, `barcode`, `food`). Empty sends them to `model`. `config.py` passes it as `ANTHROPIC_MODEL_SIMPLE`; if the option is missing from `options.json`, the default applies.

## Not done

- **No tokens in the toast** after an action: background calls (shared links, filling in all recipes) have no toast, and the page shows every call.
- **Batch API** for filling in all recipes at once: half the price for that one call, but results arrive later. In the backlog.

## Consequences

- Installations that set `model` to another model now use Haiku for the simple calls. The changelog says so, and clearing `model_simple` restores the old behaviour.
- Answers of the simple calls may differ slightly from Sonnet's. The values are estimates that can be corrected in the editor anyway.

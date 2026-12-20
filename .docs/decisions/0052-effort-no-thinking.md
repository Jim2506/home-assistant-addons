# 0052: Effort per purpose, no thinking before the answer (strict tools tried and dropped)

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0050](0050-claude-limits.md) (`max_tokens` per task), [0051](0051-claude-call-log-and-simple-model.md) (purposes, call log)

## Context

Sonnet 5.5 and Haiku 5.5 think before answering by default. Thinking is billed at the output price, and it made up most of the output tokens. 0050 sized `max_tokens` per task, with room for that thinking (16,000 for a recipe and for ingredient values). The add-ons' calls copy data out of a caption, a web page or a photo, or give typical values for a food. They don't need to reason first.

From the API docs (December 2026):

- **Effort:** `output_config.effort` (`low`, `medium`, `high`, `xhigh`, `max`). Sonnet 5.5 defaults to `high`, Haiku 5.5 to `medium`.
- **Thinking:** Sonnet 5.5 rejects `thinking: {"type": "disabled"}`. Its lowest setting is `{"type": "between_tools"}`, which skips thinking before the first answer, at effort `high` or below. Haiku 5.5 accepts `disabled` at effort `high` or below.
- **Strict tools:** `"strict": true` on a tool makes the answer match its schema. Every object must have `additionalProperties: false`, with limits on optional and union-typed parameters.
- **Forced tool choice:** Sonnet 5.5 still rejects `tool_choice` `any` and `tool`, so the prompt asks for the call as before.

## Decision

- **In `claude.py`**, `request_options(model, purpose, max_tokens)` adds the model-dependent part of each request.
- **No thinking before the answer:** `between_tools` for `claude-sonnet-5-5`, `disabled` for `claude-haiku-5-5` (`THINKING_OFF`), matched by prefix (dated ids).
- **Effort per purpose** (`EFFORT`): `medium` for `recipe` and `product`, which read a whole recipe or nutrition table and must not skip anything. `low` for everything else.
- **`max_tokens` at most 8,000 for these two models** (`MAX_TOKENS_WITHOUT_THINKING`). Without thinking a short recipe takes about 600 tokens; the cap limits what a runaway answer can cost.
- **Other models get none of these settings.** A model set in the options that isn't in `THINKING_OFF` is sent the request as before, with the `max_tokens` of 0050. Unknown models may not accept these values, and a wrong value would fail every call.
- **No strict tools.** They were tried with the opt-in live tests (on the branch before this one was rebuilt on the module split) and dropped:
  - The API refused the recipe tool in strict mode: an `enum` on a field with a list of types (`"type": ["string", "null"]`, the unit) is an error there, which the docs don't mention. Rewriting it as `anyOf` got the request accepted.
  - Then Sonnet 5.5 ran the recipe tool to `max_tokens` in strict mode: the visible answer stopped before the nullable `nutrition` object, and the rest of the output (16,000 tokens in the test) never appeared. A diagnosis with three variants showed strict alone causes it. With the thinking and effort settings and without strict, the same recipe took 632 tokens.
  - Haiku 5.5 answered the facts tool, which has the same `nutrition` object, correctly in strict mode twice, then ran away the third time.
  - The code already checks every field of an answer, so strict would only have saved a rare lost value. It isn't worth calls that hang for a minute and cost the cap.

## Consequences

- Output tokens drop sharply: the live test's recipe took 632 output tokens without thinking first, and the live run took 11 s instead of 85 s. The call log (0051) shows the real figures.
- A recipe read without thinking could miss an ingredient in a messy caption. If that shows up, `recipe` can go to `high` effort, or back to adaptive thinking, in `claude.py` alone.
- Neither the offline tests nor CI call the real API. The opt-in live tests (`pytest -m live` in the Essensplaner) send a recipe import to `model` and the simple calls to `model_simple`, for a few cents. `conftest.py` lets tests marked `live` open sockets; before, its network block failed them. Run them before a release that changes how requests are sent.

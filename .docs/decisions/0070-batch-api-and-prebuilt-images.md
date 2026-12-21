# 0070: Bulk runs through the Batch API, prebuilt images on GHCR

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0033](0033-times-nutrition-cooking-fixes.md) (filling all recipes), [0051](0051-claude-call-log-and-simple-model.md) (call log and prices), [0056](0056-ha-base-image-and-apparmor.md) (HA's base image, built on the device), [0068](0068-tidy-older-recipes-and-duplicates.md) (tidying older recipes); backlog ideas "Batch API for fill in all recipes" and "Prebuilt multi-arch images on GHCR"

## Context

- **Bulk runs:** "Ermitteln" for all recipes and "Ältere Rezepte aufräumen" send one request per recipe, one after the other. Nobody waits for the answers, yet they cost the full price. Anthropic's Message Batches API takes the same requests at half the price and answers within 24 hours, mostly within minutes.
- **Images:** HA builds each add-on on the device (0056). On a Raspberry Pi that takes minutes for every update, and a failing build (a package index down) fails the update.

## Decision

### Batch API

- **The household chooses** before a run: **Jetzt** (as before) or **Im Batch** (half the price; the app need not stay open). The question says both. The same choice for both bulk runs; `POST api/facts` and `POST api/tidy` take `{batch: true}`. Still one Claude action per run (0050).
- **Shared code** (`claude.py`, so the tracker gets it too): `batch_request` builds the same request as `call_tool` (model, thinking, effort, max_tokens per purpose). Its `custom_id` is `<tool name>-<key>`, so the answer's purpose is known for the log. `submit_batch`, `batch_status` and `batch_results` follow, with the API's errors in German. `answer_of` reads the tool's input from an answer for both paths.
- **The log** stores a batch call with `" (Batch)"` after the model (`claude_calls.BATCH`), and `cost()` halves it. No new column, so no migration in either add-on. Requests that failed or expired cost nothing and are not logged.
- **The importer** splits each bulk call into its request (`facts_request`, `values_request`, `tidy_request`) and the reading of its answer (`facts_of`, `values_answer`, `tidy_answer`). The immediate and the batch path share them.
- **`app/batches.py`** (Essensplaner):
  - `start(kind, ids)` prepares the requests in a thread (the facts fetch the recipes' web pages, as before), sends them as one batch and stores it in `settings` (`batch:facts`, `batch:tidy`: the batch id, the recipes and what was asked). So a restart of the add-on keeps waiting for it.
  - **Facts:** one batch holds the facts of the recipes without them and the values of every ingredient name these recipes lack (in the usual portions of 40 names).
  - **Tidying:** the batch keeps the ingredients it sent. A recipe edited or deleted before the answer comes is left as it is now, so the household's edit wins.
  - `check()` runs every minute from the lifespan and asks Anthropic only while a batch waits. When the batch has ended it stores the answers, with the same functions as the immediate runs, and notes the result.
  - The status of both runs gains `batch` (`{state: preparing | waiting, total, submitted}` or null) and `batch_result` (`{done, failed, error}`, plus `changed` for tidying).
  - While a batch waits, neither run starts again; the same recipes would be paid for twice.
- **The page** shows "… im Batch angefragt (seit 14:05 Uhr)". It asks every 30 s while the notice is shown, and toasts the result when the notice goes.

### Prebuilt images

- `.github/workflows/publish.yml` builds each add-on for every architecture on a push to `main`, natively (`ubuntu-24.04` and `ubuntu-24.04-arm`, no emulation). It uses the base image of `build.yaml` and the version of `config.yaml`, checks that the image imports the app, and pushes `ghcr.io/jim2506/{arch}-addon-{slug}:{version}` and `:latest`.
  - A version that is published already is skipped, so pushes without a version bump cost little.
  - Only `actions/checkout` is used, pinned as in the other workflows; login, build and push are the plain docker CLI.
- `config.yaml` names the image (`image:`), so HA downloads it instead of building. `tests/test_published_image.py` checks that the image name, the slug and the architectures match the workflow and `build.yaml`.

## Consequences

- A batch result can arrive while nobody looks; the next page that opens sees the values. The toast with the result appears only on a page that showed the waiting notice.
- After a version bump is merged, HA can offer the update a few minutes before its images are pushed. An update in that time fails and works when retried.
- **One-time step:** GHCR packages pushed from a workflow start private. Each of the four packages (`amd64-addon-meal_planner`, `aarch64-addon-meal_planner`, and the same for `nutrition_tracker`) must be set to public once in the package settings on GitHub, or HA cannot download them.
- The image test in `tests.yml` (build, health check) still runs on every push; the publishing workflow builds again on `main`.

---
name: addon-review
description: Full read-only review of both add-ons (Essensplaner and Ernährungstagebuch) by parallel reviewers - security, backend and architecture, frontend code, UI/UX consistency, HA packaging and tests - with the top findings checked by hand, written to .review/YYYY-MM-DD-review.md for a later fixing session. Use when the user asks for a (full) review of the apps or add-ons, or types /addon-review. Optional args narrow the areas, e.g. "security ux".
---

# Review of both add-ons

Produces `.review/<today>-review.md`: a list of findings with IDs, status and severity that a later session works through. **This skill changes no code.** The only file it writes is the review file.

Args (optional): area keys from the table in step 2 (`security backend frontend ux packaging`). Without args, run all of them.

## 1. Baseline

Run these first:

- `git rev-parse --short HEAD`, `git status --short`. If the tree is dirty, say so in the scope line: the review covers the working tree.
- The `version:` of `meal_planner/config.yaml` and `nutrition_tracker/config.yaml`.
- Read the earlier files in `.review/`, newest first. Collect:
  - findings that are still open (not in a "Resolved" line), with their IDs;
  - decisions that close a topic on purpose, such as "decided as no change" or "accepted in 00xx".

  Reviewers must not report those again as new findings. An open finding that still holds is carried over: give it the new file's ID and add `(was <old file> <old ID>)`.
- Check whether `pytest` and `ruff` can run (`python -m pytest --version`, `ruff --version`). If they can, the backend and packaging reviewers run them. If not, the scope line says they were not run. Don't install anything.

## 2. Reviewers in parallel

Start one `general-purpose` agent per area, **all in one message**, so they run in parallel. Each prompt begins with the common part and then adds the brief of its area.

**Common part of every prompt:**

> Read-only review of the Home Assistant add-on repository at `<repo root>`. Do NOT edit any file. There are two FastAPI + SQLite + vanilla-JS add-ons: `meal_planner/` (Essensplaner: imports recipes from Instagram links, web pages or pasted text via Claude; weekly planner; shopping list; cooking mode) and `nutrition_tracker/` (Ernährungstagebuch: food diary per HA user; Open Food Facts; BLS; photos to Claude). Both are phone-first, German UI, behind HA ingress.
>
> Read `CLAUDE.md` first, then `.docs/architecture.md` and the decisions in `.docs/decisions/` that your area names. Code that is copied byte-identical between the add-ons is listed under "Shared files" in CLAUDE.md. Review such a file once and say that both copies are affected.
>
> Already known, don't report again unless it got worse: `<open IDs with one-line titles, and closed-on-purpose topics, from step 1>`.
>
> Check every finding in the actual code. For each one, give:
> - file:line;
> - a concrete failure or exploit scenario;
> - severity: high (security issue or data loss), medium (wrong behaviour users will hit), low (edge case or robustness gap) or nit;
> - a concrete fix.
>
> Leave out theoretical issues you can't tie to code, and style points ruff would catch. List briefly what is done well. Report as a concise list, most severe first. Your final message is the report.

| Key | Area brief |
|---|---|
| `security` | Decisions 0044, 0050, 0057. Cover: <br>• access control: the ingress-IP middleware, the `api/link/*` partner check, the tracker's per-person isolation on **every** route in `nutrition_tracker/app/routes/` (diary, recipes, products, body, backups, thumbs/photos) <br>• SSRF: importer, `share.py`, thumbnails, `off.py`; redirects, internal hosts, size and time limits <br>• injection: SQL built with f-strings, path traversal in file serving and backup restore, subprocess calls (yt-dlp, `updater.py`) and their environment, XSS where the `html` tag is bypassed or `raw()`/`innerHTML`/`href` take data, prompt-injection consequences <br>• secrets: API key, `SUPERVISOR_TOKEN`, logging, error text <br>• DoS and cost: body sizes, the Claude budget, background jobs <br>• container: Dockerfile, `apparmor.txt`, `config.yaml` permissions and maps <br>Note that ingress pages run under the HA origin, so XSS reaches the viewer's HA session. |
| `backend` | Decisions 0025, 0042, 0045, 0049–0055, 0063, 0070. Cover: <br>• architecture: routes → services → db layering, business logic or SQL in routes, the `state.py` singletons, import side effects <br>• code copied between the add-ons **outside** the shared list (compare `models.py`, `main.py`, `config.py`, `routes/backup.py`, `ha_sensors.py`, `product_store.py`/`catalog.py`) <br>• correctness: `db.tx()` nesting and transactions, locks held during HTTP or Claude calls, blocking calls in async routes, threads in `jobs.py`/`batches.py`/`timers.py`/`todo_sync.py`, swallowed exceptions, time zones, nutrition and unit math <br>• migrations: released migrations that changed or that read live code or data files (compare `git log` of `schema.py` with released versions in `config.yaml`) <br>• data model: foreign keys, indexes, `REFERENCES` <br>• test gaps for important logic <br>Run `pytest -q` in each add-on and `ruff check .` from the root if available, and report failures. |
| `frontend` | Decisions 0012, 0058, 0063, 0076. JavaScript in both `app/static/js/`. Cover: <br>• the state/render model, view registration, the `on()` delegation, the shared/per-app split, duplicated code across the two apps' non-shared files (`core.js`, `products.js`, `usage.js`, number parsing, name keys) <br>• correctness: out-of-order fetch responses, double submits (buttons not disabled), client timeouts shorter than Claude calls, focus/scroll lost on re-render, listeners and timers not cleaned up, error handling in `api.js` <br>• offline queues (`store.js`, `shopping-store.js`): which errors drop an op, ordering, two tabs, replay, ids, person switch <br>• a page left open overnight (day/week rollover), local dates, German decimal comma <br>• very large view files and natural seams |
| `ux` | Decisions 0012, 0019, 0020, 0048, 0058, 0076. **Requirement: both apps must look and feel the same.** Read the PNGs in `screenshots/`. Compare: <br>• the two `index.html` shells, `css/base.css` against each `css/app.css`: the same component built twice or styled in only one app (period navigator, section headers, cards, chips/segmented controls, steppers, sheets and their close buttons, FAB, menus/settings, offline and status display, empty, loading and error states, product thumbnails) <br>• interaction patterns: delete (undo vs `ask()`), form errors, search, create buttons, recipe detail <br>• wording: the same word for the same thing in both apps (meal names, labels, verbs, form of address) <br>• CLAUDE.md conventions: colours, icons, `aria-label`, no `confirm()` <br>• accessibility: keyboard reach of clickable cards, nested interactive elements, contrast of theme colours used as text, touch targets under 44 px, focus styles, `role=status` <br>• flows with too many taps <br>Give file:line in both apps and prefer fixes of the form "move X into `base.css`/`ui.js`". |
| `packaging` | Decisions 0046, 0047, 0054–0056, 0060, 0061, 0070. Cover: <br>• both `config.yaml` (permissions with reasons, ingress, watchdog, backup, options schema against `translations/*.yaml`) <br>• `Dockerfile`, `build.yaml`, `apparmor.txt`, s6 start <br>• `DOCS.md` and `CHANGELOG.md` against what the code does (a CHANGELOG claim that isn't true for upgraded installs counts) <br>• lock files against `requirements*.in` <br>• `.github/workflows/` (CI, audit, publish) <br>• blueprints <br>• tests: what is covered, flaky patterns, coverage gaps <br>Run `pytest -q` and coverage if available. |

## 3. Check by hand

After all reports are in, read the code yourself for:

- every high and medium finding;
- every finding that contradicts another reviewer or an earlier decision.

For each one, trace the path, for example with `sed -n`/`grep` on the cited lines. Mark it **verified** if it holds. Drop it if it doesn't, and mention that in your reply. A finding you didn't re-check stays **reported**. Merge findings that several reviewers raised into one.

## 4. Write `.review/<YYYY-MM-DD>-review.md`

If the file exists already, add `-2`. Use the same format as the earlier files in `.review/`:

```markdown
# Review of both add-ons, <date>

Scope: Essensplaner (`meal_planner` <version>) and Ernährungstagebuch (`nutrition_tracker` <version>) at commit `<sha>`.
Standpoints: <areas run>. Read-only review; no code was changed. <pytest/ruff run or not, with results>

**Method.** <N> reviewers each read one area in full: ... The top findings were then checked against the code by hand.

**Status of each finding:**
- **verified**: confirmed by reading the code, with the failure path traced.
- **reported**: found by a reviewer and consistent with the code, but not re-checked by hand.

**Severity:** high (security issue or data loss), medium (wrong behaviour users will hit), low (edge case or robustness gap), nit (style or polish).

Line numbers refer to `<sha>`. Paths under `static/` are given as `MP` (`meal_planner/app/static/`) and `NT` (`nutrition_tracker/app/static/`).

When a finding is fixed, remove it here and add a **Resolved** line at the top naming the versions and the decision.

## Summary
<what is solid; what the open points are, in one paragraph>

### Top findings
| ID | Severity | Finding |

---

## 1. Security        (SEC-n)
## 2. Backend         (BE-n)
## 3. Architecture    (ARCH-n)
## 4. Frontend code   (FE-n)
## 5. UI/UX           (UX-n; start with what is already consistent)
## 6. Packaging and tests (HA-n, TEST-n)
## 7. Tests to add
## Suggested order
```

Rules for each finding:
- Give it a heading `### <ID> <short claim> (<severity>, <verified|reported>)`.
- Under the heading, write the paths with line numbers, the failure scenario, then `Fix:`.
- Number IDs from 1 in each file, and order them by severity within each section.
- Leave out the sections of areas that were not run.
- Write in English, and keep UI labels in German as they appear in the app (CLAUDE.md language convention).

## 5. Finish

- Commit only the review file, on the current branch: `Review of both add-ons, <date>`, with the attribution line. No push.
- Reply with:
  - the file path;
  - the counts per severity;
  - the top findings table;
  - findings you dropped in step 3, with the reason;
  - the suggested first fixing batch.

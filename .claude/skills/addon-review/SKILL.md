---
name: addon-review
description: Full read-only review of both add-ons (Essensplaner and Ernährungstagebuch) by parallel reviewers - security, backend and architecture, frontend code, UI/UX consistency, HA packaging and tests - with the findings checked by hand and written as bug files into .bugs/ or as proposed feature requests into .features/. Read-only: changes no code, starts nothing. Use when the user asks for a (full) review of the apps or add-ons, or types /addon-review. Optional args narrow the areas, e.g. "security ux".
---

# Review of both add-ons

Files every confirmed finding where the later work picks it up:

- a **bug** (something is wrong today) becomes `.bugs/BUG-NNN-slug.md`, indexed in `.bugs/README.md`;
- an **improvement** (nothing is wrong, but it could be better: new behaviour, a refactoring, a consistency or UX upgrade, a test gap without a bug behind it) becomes a proposed feature `.features/NNNN-slug/request.md`, listed in `.features/README.md`.

There is no review file any more. **This skill is read-only:** it changes no code and starts no other skill or workflow (no `/bugfix`, no `/feature`). The only files it writes are the new bug files, the new `request.md` files and the two index files. What happens with them later is the user's call.

**It works in its own worktree** `../home-assistant-addon-meal-review-<date>` on its own branch `review/<date>` from `main`, never in the main checkout ("Parallel sessions" in CLAUDE.md, [0097](../../../.docs/decisions/0097-own-worktree-per-session.md)): other sessions work at the same time, and files left in the main checkout would land on whatever branch they have there. It reviews `main` as that worktree has it and commits its files on that branch only; nothing reaches `main` until the user has looked through the branch and merges it.

Args (optional): area keys from the table in step 2 (`security backend frontend ux packaging`). Without args, run all of them.

## 1. Baseline

Run these first:

- **The worktree:** `git worktree add -b review/<date> ../home-assistant-addon-meal-review-<date> main` (date `YYYY-MM-DD`; add `-2` for a second run that day). Don't switch or write into the main checkout. Everything below happens in this worktree, and it is the `<repo root>` given to the reviewers. Note `git rev-parse --short HEAD` there.
- The `version:` of `meal_planner/config.yaml` and `nutrition_tracker/config.yaml`.
- Collect what is **already known**, so reviewers don't report it again:
  - every bug in `.bugs/` (read `.bugs/README.md`, and the bug files where the title isn't enough): its ID, title and status (`open`, `not a bug?` with the reason, `fixed in …`);
  - every feature in `.features/` (the table in `.features/README.md` and each `request.md`): number, title, status; `parked` and `rejected` ones close a topic on purpose;
  - `.docs/backlog.md`: ideas and "Considered and dropped";
  - the older review files in `.review/`, if any: findings still open, and decisions that close a topic on purpose ("decided as no change", "accepted in 00xx").
- The next free numbers: `python tools/next_number.py bug` and `python tools/next_number.py feature` (they count every branch and worktree, so parallel sessions don't take the same number).
- Check whether `pytest` and `ruff` can run (`python -m pytest --version`, `ruff --version`). If they can, the backend and packaging reviewers run them. If not, the reply says they were not run. Don't install anything.

## 2. Reviewers in parallel

Start one `general-purpose` agent per area, **all in one message**, so they run in parallel. Each prompt begins with the common part and then adds the brief of its area.

**Common part of every prompt:**

> Read-only review of the Home Assistant add-on repository at `<repo root>`. Do NOT edit any file. There are two FastAPI + SQLite + vanilla-JS add-ons: `meal_planner/` (Essensplaner: imports recipes from Instagram links, web pages or pasted text via Claude; weekly planner; shopping list; cooking mode) and `nutrition_tracker/` (Ernährungstagebuch: food diary per HA user; Open Food Facts; BLS; photos to Claude). Both are phone-first, German UI, behind HA ingress.
>
> Read `CLAUDE.md` first, then `.docs/architecture.md` and the decisions in `.docs/decisions/` that your area names. Code that is copied byte-identical between the add-ons is listed under "Shared files" in CLAUDE.md. Review such a file once and say that both copies are affected.
>
> Already known, don't report again unless it got worse: `<bug IDs, feature numbers and backlog items with one-line titles, and the topics closed on purpose, from step 1>`. A bug marked `fixed in …` that is back counts as new: say which one.
>
> Check every finding in the actual code. For each one, give:
> - kind: **bug** (wrong behaviour, a security gap, data loss, a doc or CHANGELOG claim that isn't true) or **improvement** (it works as intended and documented, but could be better);
> - file:line;
> - for a bug: a concrete failure or exploit scenario (steps a user or caller would take), expected vs. actual; for an improvement: what is lacking today and who gains from the change;
> - severity of a bug: high (security issue, data loss or wrong stored data), medium (a feature misbehaves, a message is missing or wrong), low (text, polish, rare cases);
> - a concrete fix or proposal, and the test that would show it.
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

After all reports are in, read the code yourself. Only checked findings are filed (`open` in `.bugs/` means confirmed in the code):

- every high and medium bug, and every finding that contradicts another reviewer or an earlier decision: trace the failure path, for example with `sed -n`/`grep` on the cited lines and the callers;
- every low bug and every improvement: at least confirm that the cited lines say what the reviewer claims.

Drop a finding that doesn't hold, or that step 1 already knows, and mention it in your reply. Merge findings that several reviewers raised into one. Decide the kind yourself, the reviewer's label is a proposal:

- **Bug:** the code does something other than what the UI, `DOCS.md`, the CHANGELOG or an accepted decision says, or what a user would reasonably expect; a security gap; data loss. A wrong text is a low bug.
- **Improvement:** behaviour that is intended (or decided in `.docs/decisions/`) but could be better; refactoring, duplicated code, files to split; making the two apps look and work the same where both work correctly; test gaps for code that works; accessibility upgrades where nothing is broken.
- **Unsure** (it may be intended): file it as a bug with status `not a bug?` and the reason, as `.bugs/README.md` describes, so the user decides.

## 4. File the bugs in `.bugs/`

One file per bug, `.bugs/BUG-NNN-<english-kebab-slug>.md`, numbered on from step 1, high severity first, by the rules of "Filing a bug" in `.bugs/README.md` (committed in step 6 on this skill's branch). Bugs a reviewer mentions only in passing, outside its area, are filed too once checked. Follow the format of the existing bug files exactly:

```markdown
# BUG-NNN — <short claim>

- **Add-on:** Essensplaner | Ernährungstagebuch | both (shared)
- **Severity:** high | medium | low
- **Status:** open | not a bug? (<reason>)
- **Found:** <YYYY-MM-DD>, in the add-on review (<area>) at commit `<sha>` (Essensplaner <version>, Ernährungstagebuch <version>)
- **Test cases:** <IDs from `.tests/` that show it, or "none yet">

## What happens
<the failure scenario, in user terms; UI labels in German as in the app>

## Steps to reproduce
1. …

## Expected
<what should happen, and which doc or decision says so>

## Cause
<paths with line numbers at the sha, with the relevant code quoted briefly>

## Fix idea
- <the fix; options if they differ in what the user sees, the recommended one first>
- Tests: <test file and what the test asserts>
- Release: <patch bump of which add-on(s), CHANGELOG; shared files edited in `shared/` and synced, both add-ons bumped>
```

Then update `.bugs/README.md`:

- add a row per new bug to the table of its severity (or to "Not a bug?" with the reason), keeping each table ordered by number;
- extend "Suggested fix batches" with the new bugs: group them by the files they touch so batches can run in parallel, and say when a batch must wait for another (same source file);
- a bug that comes back after `fixed in …`: a new bug file that links the old one.

## 5. File the improvements in `.features/`

One folder per improvement, `.features/NNNN-<english-kebab-slug>/`, numbered on from step 1. Merge improvements on the same topic into one folder (e.g. "one period navigator for both apps" rather than one folder per screen). Create only `request.md`, from `.claude/skills/feature/templates/request.md`:

- **Status:** `proposed` (from the review, not analysed). **Branch**, **Base commit**, **QA commit**, **Decision record:** "(not yet)".
- **Requested:** today's date.
- **Request:** "Proposed by the add-on review on <date> (<area>) at commit `<sha>`." Then what is lacking today, with paths and line numbers, who gains from the change, the reviewer's proposal, and the related decisions. Write it as input for the `feature-analyst`, not as a decision: the acceptance criteria come from the analysis.
- **Decisions by the user:** "(none yet)".
- **Log:** "<date>: proposed by the add-on review."

Add a row per folder to the table in `.features/README.md` (status `proposed`, the add-on(s), no decision). Don't create feature branches and don't start the feature workflow.

Write everything in English, and keep UI labels in German as they appear in the app (CLAUDE.md language convention).

## 6. Finish

- Check the numbers once more with `python tools/next_number.py` (another session may have filed meanwhile); renumber a clash (file, index row, links).
- Commit the new and changed files in `.bugs/` and `.features/` on `review/<date>`: `Review <date>: <n> bugs, <m> proposed features`, with the attribution line. Then remove the worktree (`git worktree remove`); the branch stays for the user. Don't merge and don't push.
- Reply with:
  - the scope: areas run, commit, versions, whether pytest/ruff ran and with what result, and the branch `review/<date>` with how to look through it (`git diff main...review/<date>`) and merge it;
  - what is solid, in two or three sentences;
  - the new bugs as a table (ID, severity, add-on, title), with links;
  - the proposed features as a table (number, add-on(s), title), with links;
  - findings you dropped in step 3, with the reason;
  - the suggested first fixing batch, and the proposed feature that looks most worthwhile, as suggestions only.

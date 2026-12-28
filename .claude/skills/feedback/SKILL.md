---
name: feedback
description: Takes a batch of user feedback on the add-ons (Essensplaner, Ernährungstagebuch) - bugs, ideas, feature wishes and improvements mixed together, as pasted text, notes, a file or screenshots - splits it into single items, checks each against the code and what is already known, and files it - bugs as .bugs/BUG-NNN-slug.md, ideas, features and improvements as proposed features .features/NNNN-slug/request.md. Analysis and filing only - fixes nothing, implements nothing, starts no other skill. Use when the user hands over feedback, a list of observations or wishes from using the app, or types /feedback. Args, the feedback text or a path to a file holding it.
---

# Sorting user feedback

Turns raw feedback into filed work items, where the later workflows pick them up:

- a **bug** (something is wrong today) becomes `.bugs/BUG-NNN-slug.md`, indexed in `.bugs/README.md`, and is fixed later with `/bugfix`;
- an **idea**, a **feature** wish or an **improvement** (nothing is wrong, but it could be different or better) becomes a proposed feature `.features/NNNN-slug/request.md`, listed in `.features/README.md`, and is analysed later with `/feature NNNN`.

**Nothing is fixed or implemented.** This skill changes no code, tests, docs, versions or CHANGELOGs, and starts no other skill or workflow (no `/bugfix`, no `/feature`, no `bug-fixer` or `feature-*` agent), even for a one-line fix and even if the feedback asks for it. The only files it writes are new bug files, new `request.md` files, notes added to existing ones, and the two index files. What happens with them is the user's call.

**It works in its own worktree** `../home-assistant-addon-meal-feedback-<date>` on its own branch `feedback/<date>` from `main`, never in the main checkout ("Parallel sessions" in CLAUDE.md, [0097](../../../.docs/decisions/0097-own-worktree-per-session.md)): other sessions work at the same time, and files left in the main checkout would land on whatever branch they have there. It commits its files on that branch only; nothing reaches `main` until the user has looked through the branch and merges it.

## 1. Collect

- **The feedback:** the args (text, or a path to a file: read it whole), plus anything pasted or attached in the conversation (screenshots: read them). If there is none, ask the user for it and stop.
- **The worktree:** `git worktree add -b feedback/<date> ../home-assistant-addon-meal-feedback-<date> main` (date `YYYY-MM-DD`; add `-2` for a second run that day). Don't switch or write into the main checkout. Everything below, reading included, happens in this worktree, so the items are checked against `main`. Note `git rev-parse --short HEAD` there.
- The `version:` of `meal_planner/config.yaml` and `nutrition_tracker/config.yaml`.
- What is **already known**: every bug in `.bugs/` (`.bugs/README.md`, the files where the title isn't enough) with its status; every feature in `.features/` (the table and each `request.md`) with its status, `parked` and `rejected` ones close a topic on purpose; `.docs/backlog.md` with "Considered and dropped"; decisions in `.docs/decisions/` that settle the behaviour in question.
- The next free numbers: `python tools/next_number.py bug` and `python tools/next_number.py feature` (they count every branch and worktree, so parallel sessions don't take the same number).

## 2. Split into items

Break the feedback into single items: one observation or one wish each. A sentence with two wishes is two items; three remarks about the same thing are one item. Keep the user's original words for each item (German stays German, quoted).

For each item note what it is about: the add-on (Essensplaner, Ernährungstagebuch, both), the screen or flow, and the German UI labels as they appear in the app (read `app/static/` to get them right).

## 3. Check each item in the code

Read the code (and the screenshots in `screenshots/` for how a screen looks) for every item: find the view, route or service it concerns and work out what the app really does today. With more than about six items, start `Explore` agents (read-only), one per add-on or area, **all in one message**, each with its items and the question "where is this in the code, what does it do today, file:line"; check their answers at the cited lines before using them.

Then decide the **kind** of each item yourself, by these rules:

| Kind | When | Filed as |
|---|---|---|
| **bug** | the app does something other than what the UI, `DOCS.md`, the CHANGELOG or an accepted decision says, or what a user would reasonably expect; wrong or lost data; a wrong or misleading text; a crash or error message; something the user can't reach | `.bugs/` |
| **feature** | a new capability the app doesn't have (a new screen, action, option, integration) | `.features/` |
| **improvement** | something that works as intended and documented but could be better: fewer taps, clearer wording where nothing is wrong, layout, speed, the two apps looking and working the same | `.features/` |
| **idea** | a loose or open-ended thought without a clear shape yet ("what if…", "maybe one day…") | `.features/` |
| **question** | the user asks how something works, or the app already does what they want | no file: answer in the reply, with where to find it in the app |
| **known** | already filed as a bug or feature, or settled in the backlog or a decision | no new file: see step 4 |

When the code shows the behaviour is intended (a decision, DOCS.md) but the user experiences it as wrong, it is an **improvement**, not a bug; when it's unclear whether it is intended, file it as a bug with status `not a bug?` and the reason, as `.bugs/README.md` describes.

**Ask before filing** when an item is too vague to file (you can't tell which screen or what should happen), or when its kind changes what gets filed and you can't decide it from the code. Ask with `AskUserQuestion` (up to four questions per call, each standing on its own: quote the item, name the screen), with your best guess as the first, recommended option. Items you can file without asking don't wait: ask all questions in one round, then file everything.

## 4. Known items

An item that is already filed doesn't get a second file:

- **open bug or proposed/open feature:** add the new detail to the existing file only if it adds something (new steps, another screen, how often, a screenshot description): a line under `## What happens` of the bug, or under `## Request` of the feature, starting "Also reported in feedback on <date>: …", plus a log line in a feature. Otherwise leave the file as it is.
- **bug `fixed in …` that is back:** a new bug file that links the old one ("Filing a bug" in `.bugs/README.md`).
- **feature `parked` or `rejected`, or "Considered and dropped" in the backlog:** no file. Name it in the reply with the reason it was closed, so the user can decide to reopen it.

## 5. File the bugs in `.bugs/`

One file per bug, `.bugs/BUG-NNN-<english-kebab-slug>.md`, numbered on from step 1, high severity first, by the rules of "Filing a bug" in `.bugs/README.md` (committed in step 7 on this skill's branch). Severity: high = data loss, wrong stored data, privacy or security; medium = a feature misbehaves, a message is missing or wrong; low = text, polish, rare cases. Use the format of the existing bug files:

```markdown
# BUG-NNN — <short claim>

- **Add-on:** Essensplaner | Ernährungstagebuch | both (shared)
- **Severity:** high | medium | low
- **Status:** open (confirmed in code) | open (product decision) | not a bug? (<reason>)
- **Found:** <YYYY-MM-DD>, from user feedback at commit `<sha>` (Essensplaner <version>, Ernährungstagebuch <version>)
- **Test cases:** <IDs from `.tests/` that show it, or "none yet">

## What happens
<the failure in user terms, UI labels in German as in the app; then the user's words, quoted>

## Steps to reproduce
1. …

## Expected
<what should happen, and which doc or decision says so>

## Cause
<paths with line numbers at the sha, with the relevant code quoted briefly; "not found yet" with where you looked, if the code doesn't show it>

## Fix idea
- <the fix; options if they differ in what the user sees, the recommended one first>
- Tests: <test file and what the test asserts>
- Release: <patch bump of which add-on(s), CHANGELOG; shared files edited in `shared/` and synced, both add-ons bumped>
```

A bug you can't reproduce from the code is still filed if the user saw it: status `open (not confirmed in code)` with what you checked, so `/bugfix` starts by reproducing it.

Then update `.bugs/README.md`: a row per new bug in the table of its severity under "Open" (or under "Not a bug?" with the reason), ordered by number. If it has a "Suggested fix batches" section, add the new bugs there, grouped by the files they touch.

## 6. File ideas, features and improvements in `.features/`

One folder per item, `.features/NNNN-<english-kebab-slug>/`, numbered on from step 1. Merge items on the same topic into one folder. Create only `request.md`, from `.claude/skills/feature/templates/request.md`, with:

- **Status:** `proposed`. **Branch**, **Base commit**, **QA commit**, **Decision record:** "(not yet)". **Requested:** today's date.
- Below the status lines, one more line: `- **Kind:** feature | improvement | idea`.
- **Request:** "From user feedback on <date> at commit `<sha>`." Then the user's words, quoted (translated to English, the German original below it, as the template says). Then what the app does today, with paths and line numbers, who gains from the change, and the related decisions, backlog entries and features. Write it as input for the `feature-analyst`, not as a decision: no acceptance criteria, no chosen solution. For an **idea**, also list the open questions that the analysis would have to answer.
- **Decisions by the user:** whatever the user answered in step 3, with the date; otherwise "(none yet)".
- **Log:** "<date>: proposed from user feedback."

Add a row per folder to the table in `.features/README.md` (status `proposed`, the add-on(s), no decision). Don't create feature branches.

Write everything in English and keep UI labels and the user's quotes in German as they appear (CLAUDE.md language convention).

## 7. Finish

- Check the numbers once more with `python tools/next_number.py` (another session may have filed meanwhile); renumber a clash (file, index row, links).
- Commit the new and changed files in `.bugs/` and `.features/` on `feedback/<date>`: `Feedback <date>: <n> bugs, <m> proposed features`, with the attribution line. Then remove the worktree (`git worktree remove`); the branch stays for the user. Don't merge and don't push.
- Reply with:
  - the scope: how many items the feedback held, the commit and versions, and the branch `feedback/<date>` with how to look through it (`git diff main...feedback/<date>`) and merge it;
  - the new bugs as a table (ID, severity, add-on, title), with links;
  - the proposed features as a table (number, kind, add-on(s), title), with links;
  - the known items: which existing bug or feature each one went to, and whether a note was added; closed topics with the reason;
  - the questions, each with its short answer;
  - as suggestions only: which bug looks most urgent (`/bugfix BUG-NNN`) and which proposal looks most worthwhile (`/feature NNNN`).

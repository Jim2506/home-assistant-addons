# Known bugs

Open bugs of both add-ons, one file per bug. Each file gives the add-on, severity, status, the test case in [.tests/](../.tests/) that shows it, steps to reproduce, the cause with file and line, and a fix idea. They were found while writing the manual test cases (2026-12-22) and checked against the code on `main` (Essensplaner 0.42.4, Ernährungstagebuch 0.15.4) on 2026-12-23. The 502-shown-as-offline bug from the same review is already fixed ([0089](../.docs/decisions/0089-add-on-errors-are-not-offline.md)).

**Severity:** high = data loss, wrong stored data, privacy or security; medium = a feature misbehaves, or a message is missing or wrong; low = text, polish, rare cases.
**Status:** `open` = confirmed in the code; `rare case` = real, but too rare or special to work on ("Rare cases" below); `not a bug?` = the code shows it is intended or no user sees it. Read the reason before closing or fixing it.

## Filing a bug

**Every bug that is discovered is filed here**, whoever finds it and whatever they were doing: a review, a feature, a fix, a test run, a question from the user. That includes bugs outside the current task, doc claims that aren't true, and flaky tests. Nothing found stays only in a chat or an agent's report. An improvement where nothing is wrong today is not a bug: it becomes a proposed feature in `.features/` (see `/feature`).

- **Who writes the file:** the session that runs the task (the main conversation or the skill). A subagent (`bug-fixer`, `feature-analyst`, `feature-qa`, `feature-verifier`, a reviewer) does not write to `.bugs/`, because agents run in parallel and in worktrees and would take the same number. It reports each bug under `New bugs:` in its final message, with everything the file needs, and the session files it as soon as the report arrives.
- **Check first:** confirm it in the code (`open` means confirmed), and make sure it isn't already in this index. A bug marked `fixed in …` that is back gets a new file that links the old one. When unsure whether it is intended, file it as `not a bug?` with the reason.
- **Rare or not:** the usual use is one person on a phone, few users in all, and usually not both apps at the same time (the user, 2026-12-31). a case that needs an unusual combination (two tabs or phones at the same moment, a tap within the split second an answer takes, full phone storage, names over 100 characters, an uninstall followed by a restore, …) is no open bug. File it with the status `rare case` and a row under "Rare cases", or leave a very special corner case out. It is an open bug all the same if it can happen in everyday use, or if it damages or reveals data without such a combination.
- **Number:** `python tools/next_number.py bug`. It counts the bugs on every local branch and in every worktree: sessions work in parallel on their own branches, so the highest number in one folder may already be taken elsewhere. Before a branch lands on `main`, check again and renumber a clash (file, index row, links).
- **File:** `.bugs/BUG-NNN-<english-kebab-slug>.md`, in English, with German UI text quoted as it appears, in this format (see [BUG-035](BUG-035-days-older-than-62-days-show-empty.md)):
  - `# BUG-NNN — <short claim>`
  - `- **Add-on:**`, `- **Severity:**`, `- **Status:**` (`open (confirmed in code)`, `open (product decision)`, `not a bug?` with the reason), `- **Found:**` (date and how), `- **Test cases:**` (a case in `.tests/`, or "none yet")
  - sections `## What happens`, `## Steps to reproduce`, `## Expected`, `## Cause` (file:line and a short quote), `## Fix idea` (with the tests to add and the release: which add-on's shipped files change)
- **Index:** a row in the table of its severity under "Open" (or under "Not a bug?" with the reason), ordered by number.
- **Commit** the bug file and the index row on the task's own branch, in its worktree ("Parallel sessions" in CLAUDE.md): with the feature on `feature/NNNN-slug`, on `bugfix/<date>` in a `/bugfix` run, on `review/<date>` or `feedback/<date>` for `/addon-review` and `/feedback` (the user looks through those branches before merging). A bug found outside any skill goes on a branch of its own (`bug/BUG-NNN-slug` in its own worktree) with the message `Bug: <title> (BUG-NNN)`, never by committing in the main checkout. Don't fix it on the side: it is fixed with `/bugfix`, or, if it blocks the current task, fixed in that task with its own test and then marked `fixed, unreleased (<add-on>)`.
- **Tell the user** the new bug numbers and titles in the reply.

## Fixing

Fix them with the `/bugfix` skill (`.claude/skills/bugfix/SKILL.md`): one branch `fix/BUG-NNN-slug` and worktree per bug, a test that fails first, merged into the run's branch `bugfix/<date>` (its own worktree), then `main` fast-forwarded to it. When a bug is fixed, its status becomes `fixed, unreleased (<add-on>)` and its row moves to the "Fixed" section of this index with `unreleased` as the version; the next `/release` writes the version into both ([0099](../.docs/decisions/0099-one-release-for-all-changes.md)). A fix changes no `version` and no `CHANGELOG.md`: its commit message carries a `Changelog-Fix(<add-on>):` line, with `both` when a shipped file in `shared/` changes.

## Open

New bugs go into a severity table here (High, Medium, Low).

### High

| Bug | Add-on | Title |
|---|---|---|

### Medium

| Bug | Add-on | Title |
|---|---|---|

### Low

| Bug | Add-on | Title |
|---|---|---|
| [BUG-178](BUG-178-status-line-sending-while-barcode-waits-for-person.md) | Ernährungstagebuch | „1 Änderung wird übertragen …“ stays as long as a barcode waits for a tap |
| [BUG-179](BUG-179-sheet-from-scrolled-sheet-starts-scrolled.md) | both (shared) | A sheet opened from a scrolled sheet starts scrolled, with its title out of view |
| [BUG-180](BUG-180-double-tap-on-plan-skips-confirmation.md) | Essensplaner | A double tap on „Einplanen“ in a recipe jumps to the Planer, and the confirmation goes unseen |
| [BUG-181](BUG-181-diary-asks-without-end-with-half-a-connection.md) | Ernährungstagebuch | The page redraws and asks again without end while one request loses its connection and another is answered |
| [BUG-183](BUG-183-recipe-kcal-per-portion-one-lower-than-editor.md) | Ernährungstagebuch | A recipe's kcal per portion can be 1 kcal lower than the recipe editor showed |
| [BUG-184](BUG-184-ingredient-details-touch-their-frame.md) | Essensplaner | In the recipe editor, „Sorte, Zubereitung, Kategorie“ sticks to the edge of its frame |
| [BUG-190](BUG-190-scanned-product-linked-after-closing.md) | both (shared) | A scanned product is used although the scan sheet was closed during the lookup |
| [BUG-192](BUG-192-shopping-list-vanishes-behind-loading.md) | Essensplaner | On a slow connection the Einkaufsliste appears, vanishes behind „Lädt …“ and comes back |
| [BUG-199](BUG-199-error-covers-swap-button-in-meal-sheet.md) | Essensplaner | When „Anderes Rezept“ fails, the message covers the button for 8 seconds |
| [BUG-205](BUG-205-bericht-locked-by-period-not-on-phone.md) | Ernährungstagebuch | Offline, choosing a period that isn't on the phone locks the whole Bericht |
| [BUG-207](BUG-207-diary-kcal-without-thousands-separator.md) | Ernährungstagebuch | The Tagebuch shows 1000 kcal and more without the thousands separator |
| [BUG-212](BUG-212-focus-lost-in-ingredient-row-after-tidying.md) | Essensplaner | Typing in an ingredient row stops when the answer of „Aufräumen“ arrives |
| [BUG-213](BUG-213-field-behind-button-bar-while-typing-on-small-screen.md) | both (shared) | When the phone's keyboard opens, a single-line field can stay hidden behind the buttons while you type |
| [BUG-214](BUG-214-editor-message-gone-after-redraw.md) | Essensplaner | The message in the recipe editor disappears when the editor is drawn again |
| [BUG-217](BUG-217-more-tracker-ui-tests-with-timing-gaps.md) | Ernährungstagebuch (tests) | Four more UI tests can fail because of their timing |
| [BUG-222](BUG-222-scanner-still-searching-after-failed-lookup.md) | both (shared) | After a failed barcode search, the scan sheet still says it is searching |

## Rare cases

Real, but so rare or special that nobody works on them (the user's rule of 2026-12-31). They don't count as open bugs, `/bugfix` skips them, and they are fixed only if the user names them or someone really runs into one.

| Bug | Add-on | Title |
|---|---|---|
| [BUG-072](BUG-072-two-flaky-ui-tests-not-reproduced.md) | both (tests) | Two UI tests failed now and then, but couldn't be reproduced |
| [BUG-133](BUG-133-two-tabs-over-http-older-value-back.md) | Ernährungstagebuch | Two tabs over plain HTTP can bring back an older value (parked by the user) |
| [BUG-134](BUG-134-full-phone-storage-two-tabs-gaps.md) | Ernährungstagebuch | With the phone's storage full, rare cases with two tabs or a closed page still go wrong (parked by the user) |
| [BUG-169](BUG-169-full-storage-changes-out-of-order-on-leaving.md) | Essensplaner | With the phone's storage full, the last changes to the shopping list can end up wrong when the page is left |
| [BUG-175](BUG-175-undo-clearing-ticks-item-unticked-elsewhere.md) | Essensplaner | „Rückgängig“ after „Erledigte entfernen“ can tick a recipe's item again that another phone has just unticked |
| [BUG-177](BUG-177-refusal-covered-by-removal-toast.md) | Essensplaner | A refused change is covered by the toast of „Liste leeren“ or „Von der Liste nehmen“ |
| [BUG-185](BUG-185-shopping-choice-of-old-recipe-after-swap.md) | Essensplaner | „Was brauchst du?“ opened while „Anderes Rezept“ runs keeps the old recipe's ingredients |
| [BUG-186](BUG-186-freezer-marks-of-old-recipe-after-swap.md) | Essensplaner | „Speichern“ tapped while „Anderes Rezept“ is still on its way can store the old recipe's freezer marks |
| [BUG-187](BUG-187-undo-loses-tick-of-umlaut-in-other-case.md) | Essensplaner | An undo doesn't bring back the tick of an item whose umlaut is spelled in another case |
| [BUG-188](BUG-188-dialog-opens-after-recipe-was-closed.md) | Essensplaner | „Einkaufsliste“, an ingredient or the pencil opens its dialog although the recipe was closed meanwhile |
| [BUG-189](BUG-189-imported-recipe-missing-while-searching.md) | Essensplaner | A recipe imported while someone types in the search doesn't appear until the page is drawn again |
| [BUG-191](BUG-191-long-name-from-ha-list-blocks-clearing.md) | Essensplaner | An item with a name over 200 characters from the HA to-do list can't be ticked in the app and blocks „Erledigte entfernen“ |
| [BUG-197](BUG-197-quick-item-kcal-unreadable-at-320.md) | Ernährungstagebuch | At 320 px, the kcal of an ingredient „Ohne Produkt“ can't be read in the recipe editor |
| [BUG-201](BUG-201-linking-product-closes-other-dialog.md) | Essensplaner | On „Produkte und Nährwerte“, linking a product closes another dialog opened meanwhile |
| [BUG-202](BUG-202-huge-amount-makes-restore-fail.md) | Essensplaner | A backup can't be restored when the list needs more than 1,000,000 g or ml of an item |
| [BUG-203](BUG-203-long-ingredient-name-cannot-be-left-off.md) | Essensplaner | „Was brauchst du?“ is refused when an unticked ingredient has a name over 100 characters |
| [BUG-206](BUG-206-parked-barcode-discarded-in-other-tab-still-entered.md) | Ernährungstagebuch | A barcode discarded in another tab is still entered when its product is found |
| [BUG-209](BUG-209-import-toast-view-inside-suggestions-does-nothing.md) | Essensplaner | „Ansehen“ in the import message can do nothing while „Was kochen wir?“ is open |
| [BUG-210](BUG-210-long-word-in-ingredient-or-chip-widens-sheet.md) | Essensplaner | A very long word in an ingredient or a collection makes a sheet scroll sideways |
| [BUG-218](BUG-218-undo-of-filled-week-that-fails-halfway-not-redrawn.md) | Essensplaner | When „Rückgängig“ of „Woche füllen“ fails halfway, the Planer still shows meals that are gone |
| [BUG-221](BUG-221-product-ids-reused-after-delete.md) | Essensplaner | Saving a product that was deleted elsewhere can overwrite a different product |

## Not a bug?

| Bug | Add-on | Title | Why |
|---|---|---|---|
| [BUG-011](BUG-011-tick-undo-toast-short-and-replaced.md) | Essensplaner | The undo after ticking lasts 5 s; only the last tick can be undone | Intended by decision 0067 |
| [BUG-026](BUG-026-recipe-search-umlauts.md) | Ernährungstagebuch | Recipe search doesn't match „kase“ to „Käsespätzle“ | No search in the tracker folds umlauts; a feature, if wanted |
| [BUG-027](BUG-027-off-busy-message-says-10-searches.md) | both (shared) | „10 Suchen pro Minute“ when the automatic cap of 6 is hit | The text is wrong, but no user sees it |
| [BUG-066](BUG-066-remembered-portion-deleted-becomes-grams.md) | Ernährungstagebuch | A remembered or entered portion that was deleted from the product turns the amount into grams | No user gets there: the form never starts from the last amount, and an entry keeps its own portions; the real bug is BUG-083 |

## Fixed

Fixed with `/bugfix` on 2026-12-23: each with a test that failed first (docs-only fixes without), merged into `main`, released as Essensplaner 0.42.5 and Ernährungstagebuch 0.15.5. The second run the same day released Essensplaner 0.42.6 and Ernährungstagebuch 0.15.6 (BUG-035 to BUG-054 and BUG-056; BUG-044 and BUG-053 are tests only). The run on 2026-12-28 released Essensplaner 0.43.1 and Ernährungstagebuch 0.16.1 (BUG-055, BUG-057 to BUG-062, BUG-064, BUG-065; BUG-068 is tests only).

| Bug | Add-on | Title | Version |
|---|---|---|---|
| [BUG-001](BUG-001-claude-limit-counts-refused-requests.md) | both (mainly Essensplaner) | Requests that are refused still use up the daily Claude limit (also 422s, attempts without a key; a confirmed duplicate import costs two) | both Essensplaner 0.42.5 / Ernährungstagebuch 0.15.5 |
| [BUG-002](BUG-002-item-edit-drops-category-pending.md) | Essensplaner | Editing the quantity of a waiting hand-added item stops it from being sorted in | Essensplaner 0.42.5 |
| [BUG-003](BUG-003-plan-sensors-off-keeps-mqtt-entities.md) | Essensplaner | Switching `plan_sensors` off leaves stale sensors in Home Assistant | Essensplaner 0.42.5 |
| [BUG-004](BUG-004-undo-cook-day-removal-loses-leftover-link.md) | Essensplaner | Undoing the removal of a meal-prep cook day doesn't relink its leftover days | Essensplaner 0.42.5 |
| [BUG-005](BUG-005-plan-sensors-not-woken-by-other-changes.md) | Essensplaner | Plan sensors lag up to 10 minutes after changes outside `api/plan` and `api/recipes` (also bulk tidy and batch results) | Essensplaner 0.42.5 |
| [BUG-006](BUG-006-bulk-tidy-refusal-not-shown.md) | Essensplaner | Starting the bulk tidy shows nothing when it is refused (daily limit) | Essensplaner 0.42.5 |
| [BUG-007](BUG-007-pasted-text-has-no-length-limit.md) | Essensplaner | Pasted recipe text has no length limit and goes to Claude uncut | Essensplaner 0.42.5 |
| [BUG-008](BUG-008-import-result-lost-after-app-closed.md) | Essensplaner | An in-app import that ends after the app was closed is never announced (shared links are: HA notification) | Essensplaner 0.42.5 |
| [BUG-009](BUG-009-link-without-scheme-refused.md) | Essensplaner | A link pasted without https:// is refused with „Ungültige Eingabe: Link“ | Essensplaner 0.42.5 |
| [BUG-010](BUG-010-list-recipe-servings-unbounded.md) | Essensplaner | `ListRecipeIn.servings` has no upper bound | Essensplaner 0.42.5 |
| [BUG-012](BUG-012-tidy-question-wrong-case.md) | Essensplaner | „Die Zutaten von 5 Rezepte aufräumen?“ uses the wrong case | Essensplaner 0.42.5 |
| [BUG-013](BUG-013-check-dialog-1-portionen.md) | Essensplaner | „Was brauchst du?“ shows „1 Portionen“ | Essensplaner 0.42.5 |
| [BUG-014](BUG-014-ean-hint-wrong-lengths.md) | both (shared) | The EAN hint says „8 oder 13 Stellen“, but 12 and 14 digits are accepted | both Essensplaner 0.42.5 / Ernährungstagebuch 0.15.5 |
| [BUG-015](BUG-015-body-value-move-deletes-original.md) | Ernährungstagebuch | Moving a body value with an out-of-range value deletes the original | Ernährungstagebuch 0.15.5 |
| [BUG-016](BUG-016-body-move-undo-outside-period.md) | Ernährungstagebuch | Undo of a body-value move deletes the target day's value when it lies outside the shown period | Ernährungstagebuch 0.15.5 |
| [BUG-017](BUG-017-offline-entry-of-deleted-product-dropped.md) | Ernährungstagebuch | Offline entry is dropped when its product was deleted on another device before the sync | Ernährungstagebuch 0.15.5 |
| [BUG-018](BUG-018-parked-barcode-not-found-on-429.md) | Ernährungstagebuch | A barcode parked offline is marked „Nicht gefunden“ on a 429 (or a 500) | Ernährungstagebuch 0.15.5 |
| [BUG-019](BUG-019-overview-day-not-on-phone-no-notice.md) | Ernährungstagebuch | Übersicht shows 0 kcal for a day that isn't on the phone, without a notice | Ernährungstagebuch 0.15.5 |
| [BUG-020](BUG-020-entry-of-product-without-kcal-vanishes.md) | Ernährungstagebuch | „Eintragen“ of a product without kcal is accepted by the form, then refused and removed | Ernährungstagebuch 0.15.5 |
| [BUG-021](BUG-021-recipe-without-weight-shows-empty-grams.md) | Ernährungstagebuch | A recipe of only items without a product shows „pro Portion ( g)“ and „zusammen 0 g“ | Ernährungstagebuch 0.15.5 |
| [BUG-022](BUG-022-kcal-goal-zero-refused-without-hint.md) | Ernährungstagebuch | kcal goal 0 is refused with an unclear message; macro goal 0 is accepted as "no goal" | Ernährungstagebuch 0.15.5 |
| [BUG-023](BUG-023-move-with-empty-date-does-nothing.md) | Ernährungstagebuch | „Verschieben“ with a cleared date silently does nothing; „Kopieren“ with a cleared „Von“ copies the day shown before | Ernährungstagebuch 0.15.5 |
| [BUG-024](BUG-024-copy-from-same-day-duplicates.md) | Ernährungstagebuch | „Von einem anderen Tag kopieren“ accepts the same day and duplicates it (product decision) | Ernährungstagebuch 0.15.5 |
| [BUG-025](BUG-025-product-routes-without-person-check.md) | Ernährungstagebuch | Some routes skip the `Person` check (worst: `DELETE api/products/{pid}`); only the ingress guard protects them | Ernährungstagebuch 0.15.5 |
| [BUG-028](BUG-028-claude-daily-limit-doc-incomplete.md) | Essensplaner | DOCS.md: `claude_daily_limit` doesn't list tidying, categories and hand-added items | Essensplaner 0.42.5 |
| [BUG-029](BUG-029-offline-shopping-doc-incomplete.md) | Essensplaner | DOCS.md: „Einkaufen ohne Empfang“ misses three actions that need the server | Essensplaner 0.42.5 |
| [BUG-030](BUG-030-restore-with-tracker-stopped.md) | both | Restoring an Essensplaner backup while the tracker is stopped puts its products into the old table, where they are lost (code bug, found as a docs mismatch) | Essensplaner 0.42.5 |
| [BUG-031](BUG-031-offline-measurements-shown-at-once.md) | Ernährungstagebuch | DOCS.md: offline body values show in the Bericht at once, not only once sent | Ernährungstagebuch 0.15.5 |
| [BUG-032](BUG-032-decision-0043-sensor-details-outdated.md) | Ernährungstagebuch | Decision 0043 still states `measurement` and a 10-minute return (superseded by 0046/0054; needs a pointer) | (docs) |
| [BUG-033](BUG-033-ki-nutzung-row-only-with-key.md) | Ernährungstagebuch | DOCS.md: „KI-Nutzung und Kosten“ in Profil only appears with an API key | Ernährungstagebuch 0.15.5 |
| [BUG-034](BUG-034-restore-other-persons-file-adds-no-entries.md) | Ernährungstagebuch | DOCS.md: restoring another person's diary file on the same installation adds no entries (intended; the doc must say so) | Ernährungstagebuch 0.15.5 |
| [BUG-035](BUG-035-days-older-than-62-days-show-empty.md) | Ernährungstagebuch | Days older than 62 days show empty in the Tagebuch and the Übersicht, even online | Ernährungstagebuch 0.15.6 |
| [BUG-036](BUG-036-product-kcal-removed-breaks-recipes.md) | Ernährungstagebuch | Removing a product's kcal silently lowers the kcal of the own recipes that use it | Ernährungstagebuch 0.15.6 |
| [BUG-037](BUG-037-parked-barcode-unusable-off-data-waits-forever.md) | Ernährungstagebuch | A parked barcode whose Open Food Facts data is unusable waits forever and blocks the ones after it | Ernährungstagebuch 0.15.6 |
| [BUG-038](BUG-038-offline-list-servings-shown-not-saved.md) | Essensplaner | Offline, the servings stepper on the shopping list keeps showing a count that was not saved | Essensplaner 0.42.6 |
| [BUG-039](BUG-039-facts-question-bis-zu-eine-anfrage.md) | Essensplaner | „Das sind bis zu eine Anfrage“ in the question of „Zeiten, Nährwerte und Saison ermitteln“ for one recipe | Essensplaner 0.42.6 |
| [BUG-040](BUG-040-recipe-card-1-zutaten.md) | both | A recipe card with one ingredient reads „1 Zutaten“ | both Essensplaner 0.42.6 / Ernährungstagebuch 0.15.6 |
| [BUG-041](BUG-041-restore-dialog-other-persons-file.md) | Ernährungstagebuch | The restore dialog doesn't say that another person's file adds no entries on the same installation | Ernährungstagebuch 0.15.6 |
| [BUG-042](BUG-042-plan-title-ignores-leftover-of.md) | Essensplaner | `POST api/plan` with a `title` silently ignores `leftover_of` (and `servings`, `meal_prep`) | Essensplaner 0.42.6 |
| [BUG-043](BUG-043-offline-entry-of-deleted-essensplaner-recipe-dropped.md) | Ernährungstagebuch | Offline entry of an Essensplaner recipe is dropped when that recipe was deleted before the sync | Ernährungstagebuch 0.15.6 |
| [BUG-044](BUG-044-body-ranges-written-twice.md) | Ernährungstagebuch | The ranges of body measurements are written twice, on the phone and on the server, with no test that they match | (tests) |
| [BUG-045](BUG-045-body-move-undo-offline-and-retried.md) | Ernährungstagebuch | Undo of a body value offline gives no feedback; after a retried move it puts back the wrong value | Ernährungstagebuch 0.15.6 |
| [BUG-046](BUG-046-week-chart-days-not-on-phone-unmarked.md) | Ernährungstagebuch | Offline, the week chart and week strip show days that aren't on the phone like days with 0 kcal | Ernährungstagebuch 0.15.6 |
| [BUG-047](BUG-047-fix-product-from-entry-form-loose-ends.md) | Ernährungstagebuch | „Produkt bearbeiten“ in the amount form: typed amount lost, no double-tap guard, text wrong for a deleted product | Ernährungstagebuch 0.15.6 |
| [BUG-048](BUG-048-pasted-text-cut-without-hint.md) | Essensplaner | Pasted recipe text over 50 000 characters is cut without a hint | Essensplaner 0.42.6 |
| [BUG-049](BUG-049-plan-sensors-publish-per-change.md) | Essensplaner | The plan sensors publish once per change, back to back during a bulk run | both Essensplaner 0.42.6 / Ernährungstagebuch 0.15.6 |
| [BUG-050](BUG-050-sensors-off-mqtt-left-when-supervisor-errs.md) | Essensplaner | Switching the plan sensors off leaves the MQTT entities when the Supervisor's MQTT service errs at start | both Essensplaner 0.42.6 / Ernährungstagebuch 0.15.6 |
| [BUG-051](BUG-051-ingredients-own-recipe-count.md) | Essensplaner | The ingredients page keeps its own `recipeCount` beside the shared one | Essensplaner 0.42.6 |
| [BUG-052](BUG-052-tidy-ui-test-flaky.md) | Essensplaner | UI test `test_older_recipes_are_tidied_from_the_ingredients_page` is flaky | Essensplaner 0.42.6 |
| [BUG-053](BUG-053-missing-tests-after-fixes.md) | both | Missing tests for four fixed bugs (BUG-009, BUG-021, BUG-025, BUG-015/016) | (tests) |
| [BUG-054](BUG-054-typed-item-lost-after-server-action.md) | Essensplaner | Text typed into „Artikel hinzufügen“ is lost when a server-only list action finishes | Essensplaner 0.42.6 |
| [BUG-056](BUG-056-load-error-shown-as-not-on-phone.md) | Ernährungstagebuch | A server error while loading a week shows the offline notice „nicht auf dem Handy gespeichert“ | Ernährungstagebuch 0.15.6 |
| [BUG-063](BUG-063-start-fails-after-0-13-0-no-bls-code.md) | Ernährungstagebuch | The add-on doesn't start on an installation that ran 0.12.0 or 0.13.0: „no such column: bls_code“ | Ernährungstagebuch 0.15.7 |
| [BUG-055](BUG-055-three-flaky-ui-tests.md) | both | Three UI tests fail now and then in full runs | both Essensplaner 0.43.1 / Ernährungstagebuch 0.16.1 |
| [BUG-057](BUG-057-queue-sent-late-after-offline-reload.md) | Ernährungstagebuch | After a reload without connection, waiting changes go out up to 15 s late | Ernährungstagebuch 0.16.1 |
| [BUG-058](BUG-058-kept-portion-unit-deleted-becomes-grams.md) | Ernährungstagebuch | A kept portion that was deleted in „Produkt bearbeiten“ turns the amount into grams | Ernährungstagebuch 0.16.1 |
| [BUG-059](BUG-059-promised-body-undo-lost-on-reload.md) | Ernährungstagebuch | The promised undo of a body value before the shown period is lost on a reload | Ernährungstagebuch 0.16.1 |
| [BUG-060](BUG-060-check-off-closes-keyboard-while-typing.md) | Essensplaner | A check-off sent while typing in „Artikel hinzufügen“ closes the keyboard | Essensplaner 0.43.1 |
| [BUG-061](BUG-061-background-refresh-error-unhandled.md) | Ernährungstagebuch | A server error in a background refresh ends as an unhandled rejection and a stray toast | Ernährungstagebuch 0.16.1 |
| [BUG-062](BUG-062-week-texts-say-offline-after-load-error.md) | Ernährungstagebuch | After a load error, the week texts still say the days aren't on the phone | Ernährungstagebuch 0.16.1 |
| [BUG-064](BUG-064-cooking-mode-ingredients-clipped.md) | Essensplaner | In cooking mode, the open ingredient list is cut off and cannot be scrolled when the step is long | Essensplaner 0.43.1 |
| [BUG-065](BUG-065-select-bar-zero-ausgewaehlt.md) | Ernährungstagebuch | The diary's selection bar says „0 ausgewählt“ and wraps it onto two lines | Ernährungstagebuch 0.16.1 |
| [BUG-068](BUG-068-select-bar-one-line-test-flaky.md) | Ernährungstagebuch (tests) | UI test `test_select_bar_names_the_count_on_one_line` failed once in a full run | (tests) |
| [BUG-093](BUG-093-day-just-over-goal-red-only-in-week.md) | Ernährungstagebuch | A day less than half a kcal over the goal is red in the week but not in „Dein Tag“ | Ernährungstagebuch 0.19.0 |
| [BUG-067](BUG-067-server-error-read-as-offline-in-store.md) | Ernährungstagebuch | A server error from the profile, or right after an offline spell, is still shown as "not on the phone" | Ernährungstagebuch 0.19.0 |
| [BUG-069](BUG-069-fill-times-ui-test-flaky.md) | Essensplaner | The UI test of filling times and nutrition for all recipes failed once | Essensplaner 0.44.0 |
| [BUG-070](BUG-070-parallel-off-save-same-ean-500.md) | Ernährungstagebuch | Two saves of the same Open Food Facts product at once end in a server error | Ernährungstagebuch 0.19.0 |
| [BUG-071](BUG-071-success-toast-covers-refusal.md) | Ernährungstagebuch | A quickly refused change in the Ernährungstagebuch is covered by a success toast | Ernährungstagebuch 0.19.0 |
| [BUG-073](BUG-073-body-undo-silent-when-other-tab-sent.md) | Ernährungstagebuch | Rückgängig on a body value before the period does nothing when another tab sent the change | Ernährungstagebuch 0.19.0 |
| [BUG-074](BUG-074-waiting-body-undo-overwrites-later-edit.md) | Ernährungstagebuch | An undo that waited for the answer goes out after later changes and can overwrite them | Ernährungstagebuch 0.19.0 |
| [BUG-075](BUG-075-parked-barcodes-resolved-twice-at-once.md) | Ernährungstagebuch | Two syncs at once look up the same parked barcode twice | Ernährungstagebuch 0.19.0 |
| [BUG-076](BUG-076-stale-profile-test-scenarios.md) | Ernährungstagebuch (test cases) | Two manual profile scenarios still describe behaviour that later fixes changed | (docs) |
| [BUG-077](BUG-077-default-time-outside-meal.md) | Ernährungstagebuch | An entry for another day gets a fixed time that can fall outside its meal | Ernährungstagebuch 0.19.0 |
| [BUG-078](BUG-078-slow-off-pick-reported-as-no-connection.md) | both | A slow Open Food Facts pick or product save is reported as „Keine Verbindung zu Home Assistant“ | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-079](BUG-079-toast-lost-when-sheet-redrawn.md) | both (shared) | A toast shown while a sheet is open is lost when the sheet is drawn again | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-080](BUG-080-select-bar-hint-cut-off.md) | Ernährungstagebuch | The selection bar cuts „Einträge antippen“ off on narrow phones and with wider fonts (CI's UI job fails every run) | Ernährungstagebuch 0.19.0 |
| [BUG-081](BUG-081-tracker-check-ui-test-flaky.md) | Essensplaner | The UI test of asking the tracker again after a failed check fails often under load | (tests) |
| [BUG-082](BUG-082-import-ui-tests-time-out-on-slow-sdk-import.md) | Essensplaner | UI tests of failed imports time out where importing the Anthropic SDK is slow | (tests) |
| [BUG-083](BUG-083-enter-again-deleted-portion-refused.md) | Ernährungstagebuch | „+“ on a recent item whose portion was deleted is refused and shows an entry with 0 kcal | Ernährungstagebuch 0.19.0 |
| [BUG-084](BUG-084-parallel-bls-pick-saved-twice.md) | Ernährungstagebuch | Two picks of the same BLS food at once save it twice | Ernährungstagebuch 0.19.0 |
| [BUG-085](BUG-085-product-import-races-with-save.md) | Ernährungstagebuch | Moving products over or restoring a backup can fail when the same product is saved at that moment | Ernährungstagebuch 0.19.0 |
| [BUG-086](BUG-086-cook-day-lacks-meal-prep-across-weeks.md) | Essensplaner | A Sunday cook day lacks „Meal Prep“ when its leftovers are in the next week | Essensplaner 0.44.0 |
| [BUG-087](BUG-087-missing-portions-sheet-omits-list-note.md) | Essensplaner | The „Portionen fehlen“ sheet doesn't say the shopping list changes when the cook day is in the previous week | Essensplaner 0.44.0 |
| [BUG-088](BUG-088-undo-plan-removal-loses-list-servings.md) | Essensplaner | Undoing the removal of a planned meal loses the portions set on the shopping list | Essensplaner 0.44.0 |
| [BUG-089](BUG-089-decision-0078-broken-link.md) | Essensplaner (docs) | Decision 0078 links a file that doesn't exist | (docs) |
| [BUG-090](BUG-090-page-without-copy-says-offline-on-profile-error.md) | Ernährungstagebuch | A page without a copy on the phone says „Keine Verbindung“ when the profile answers with a server error | Ernährungstagebuch 0.19.0 |
| [BUG-091](BUG-091-queued-change-server-error-stays-offline.md) | Ernährungstagebuch | After an offline spell, a waiting change answered with a server error leaves the app on „Offline“ | Ernährungstagebuch 0.19.0 |
| [BUG-092](BUG-092-parallel-manual-product-save-same-ean-500.md) | both | Two manual saves of a product with the same EAN at once can end in a server error | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-094](BUG-094-stale-overview-offline-scenario.md) | Ernährungstagebuch (test cases) | The manual scenario NT-OVW-025 still describes a fixed bug as open | (docs) |
| [BUG-095](BUG-095-closed-recipe-reopens-after-facts.md) | Essensplaner | A recipe closed while „Zeiten und Nährwerte ermitteln“ runs opens again by itself | Essensplaner 0.44.0 |
| [BUG-096](BUG-096-enter-again-without-kcal-lost.md) | Ernährungstagebuch | „+“ on a recent product that no longer has kcal says „eingetragen“, but nothing is saved | Ernährungstagebuch 0.19.0 |
| [BUG-097](BUG-097-double-tap-remove-breaks-cook-day-undo.md) | Essensplaner | A double tap on „Entfernen“ breaks the undo of a cook day | Essensplaner 0.44.0 |
| [BUG-098](BUG-098-toggle-chips-stacked-in-sheets.md) | both (shared CSS) | Chips with a checkbox are stacked in sheets instead of on one line | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-099](BUG-099-connection-lost-while-reading-answer.md) | both (shared) | A connection lost while an answer is being read shows English browser text instead of „offline“ | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-100](BUG-100-page-toast-covered-by-new-sheet.md) | both (shared) | A toast on the page is covered and can't be tapped once a sheet opens | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-101](BUG-101-toast-lost-when-question-replaced.md) | both (shared) | A question that replaces an open question drops the toast in it | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-102](BUG-102-enter-again-recipe-in-grams-without-weight.md) | Ernährungstagebuch | „+“ on an own recipe last entered in grams is refused once the recipe has no weight any more | Ernährungstagebuch 0.19.0 |
| [BUG-103](BUG-103-minus-zero-left.md) | both (shared) | „noch -0 kcal“ or „noch -0 g“ when a value is up to half a unit over its goal | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-104](BUG-104-cook-day-undo-ui-test-flaky.md) | Essensplaner | The UI test of undoing the removal of a cook day failed once under load | (tests) |
| [BUG-105](BUG-105-full-phone-storage-loses-change.md) | Ernährungstagebuch | With the phone's storage full, a change is lost while the app says it was saved | Ernährungstagebuch 0.19.0 |
| [BUG-106](BUG-106-restore-accepts-evening-before-noon.md) | Ernährungstagebuch | Restoring a backup accepts „Abend ab“ before „Mittag ab“ | Ernährungstagebuch 0.19.0 |
| [BUG-107](BUG-107-slow-product-save-reports-tracker-unreachable.md) | Essensplaner | A product save can report the Ernährungstagebuch as unreachable although it saves the product | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-108](BUG-108-clear-checked-undo-replaced-by-tick.md) | Essensplaner | „Rückgängig“ after „Erledigte entfernen“ can undo the wrong thing | Essensplaner 0.44.0 |
| [BUG-109](BUG-109-swap-drops-unsaved-meal-changes.md) | Essensplaner | „Anderes Rezept“ drops unsaved changes in the ⋮ dialog of a meal | Essensplaner 0.44.0 |
| [BUG-110](BUG-110-double-tap-swap-swaps-twice.md) | Essensplaner | A double tap on „Anderes Rezept“ swaps twice | Essensplaner 0.44.0 |
| [BUG-111](BUG-111-fill-week-undo-ui-test-flaky.md) | Essensplaner (tests) | The UI test of filling a week with a leftover day failed once under load | (tests) |
| [BUG-112](BUG-112-publisher-wake-test-flaky.md) | both (shared test) | The test of the sensor publisher waking on a change fails under load | (tests) |
| [BUG-113](BUG-113-swipe-touch-action-test-flaky.md) | Ernährungstagebuch (tests) | The UI test of short and vertical drags sometimes reads an empty `touchAction` | (tests) |
| [BUG-114](BUG-114-undo-of-a-move-test-flaky.md) | Ernährungstagebuch (tests) | The UI test of undoing a moved weight sometimes reads the server before the undo has arrived | (tests) |
| [BUG-115](BUG-115-cooking-mode-broken-after-failed-finish.md) | Essensplaner | After a failed „Fertig“ in the cooking mode, „Zurück“ shows an English error and does nothing | Essensplaner 0.44.0 |
| [BUG-116](BUG-116-hint-dot-back-after-early-menu.md) | Essensplaner | Opening the ⋮ menu before the hints have loaded brings the dot back | Essensplaner 0.44.0 |
| [BUG-117](BUG-117-more-stale-manual-test-cases.md) | both (manual test cases) | More manual test cases still describe bugs that are already fixed | (docs) |
| [BUG-118](BUG-118-eaten-hidden-after-tracker-was-away.md) | Essensplaner | „Gegessen“ in the cooking mode stays hidden until a reload if the Ernährungstagebuch wasn't running at the first check | Essensplaner 0.44.0 |
| [BUG-119](BUG-119-batch-failing-at-once-says-nothing.md) | Essensplaner | A batch run that fails at once says nothing | Essensplaner 0.44.0 |
| [BUG-120](BUG-120-body-value-save-database-locked.md) | Ernährungstagebuch | Saving a body value can fail with a 500 (`database is locked`) when something else writes at the same moment | Ernährungstagebuch 0.19.0 |
| [BUG-121](BUG-121-older-refusal-covered-by-new-success.md) | Ernährungstagebuch | The refusal of an older waiting change is covered by the success toast of a new one | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-122](BUG-122-waiting-edit-of-first-value-wrong-change.md) | Ernährungstagebuch | A waiting edit of the very first body value shows a wrong change on the first row of the period | Ernährungstagebuch 0.19.0 |
| [BUG-123](BUG-123-invalid-portions-replaced-silently.md) | Essensplaner | An invalid number in „Portionen“ is replaced without a word when a meal is planned or changed | Essensplaner 0.44.0 |
| [BUG-124](BUG-124-focus-lost-when-sheet-replaces-sheet.md) | both (shared) | Keyboard focus is lost when one sheet replaces another | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-125](BUG-125-undone-body-value-back-after-lost-answer.md) | Ernährungstagebuch | After a lost answer, an undone body value shows again and can become the "earlier value" of the next undo | Ernährungstagebuch 0.19.0 |
| [BUG-126](BUG-126-error-line-hidden-below-sticky-buttons.md) | both (shared) | In long sheets an error message stands below the visible part, so „Speichern“ seems to do nothing | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-127](BUG-127-week-sum-and-macros-red-by-fractions.md) | Ernährungstagebuch | The week's sum and the macro bars are red when over by less than half a unit | Ernährungstagebuch 0.19.0 |
| [BUG-128](BUG-128-sensors-round-half-kcal-down.md) | Ernährungstagebuch | At exactly half a kcal the HA sensors differ from the app by 1 kcal | Ernährungstagebuch 0.19.0 |
| [BUG-129](BUG-129-test-case-counts-outdated.md) | both (test cases) | The case counts in `.tests/README.md` don't match the files | (docs) |
| [BUG-130](BUG-130-full-phone-storage-loses-shopping-changes.md) | Essensplaner | With the phone's storage full, items added to the shopping list and ticks are lost | Essensplaner 0.44.0 |
| [BUG-131](BUG-131-offline-line-one-change-warten.md) | both (shared) | The offline status line says „1 Änderung warten“ | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-132](BUG-132-change-before-person-known-goes-to-last-person.md) | Ernährungstagebuch | On a shared phone, a change made before the person is known can land in another person's diary | Ernährungstagebuch 0.19.0 |
| [BUG-135](BUG-135-two-tabs-over-http-send-shopping-change-twice.md) | Essensplaner | Over plain HTTP, two open tabs send the same waiting shopping list change twice | Essensplaner 0.44.0 |
| [BUG-136](BUG-136-double-tap-cook-more-adds-twice.md) | Essensplaner | A double tap on „N mehr kochen“ adds the missing portions twice | Essensplaner 0.44.0 |
| [BUG-137](BUG-137-double-taps-in-planner-lose-undo.md) | Essensplaner | A double tap on three more buttons of the Planer loses „Rückgängig“ | Essensplaner 0.44.0 |
| [BUG-138](BUG-138-tick-before-leaving-sent-at-next-opening.md) | Essensplaner | A tick made right before switching to another Home Assistant page is only sent at the next opening | Essensplaner 0.44.0 |
| [BUG-139](BUG-139-second-tap-hits-redrawn-button.md) | both (shared) | With a fast server, the second tap of a double tap hits the button that was just redrawn | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-140](BUG-140-meal-sheet-reopens-after-swap.md) | Essensplaner | The ⋮ sheet of a meal opens again by itself after „Anderes Rezept“ | Essensplaner 0.44.0 |
| [BUG-141](BUG-141-error-toast-covers-sheet-buttons.md) | both (shared) | An error toast covers the buttons of a sheet for 8 seconds | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-142](BUG-142-menu-row-text-jumps-while-busy.md) | both (shared) | The text of a menu row jumps to the left while it is busy | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-143](BUG-143-read-then-write-collisions.md) | Essensplaner | Changes that read first and then write can collide with another change at the same moment | Essensplaner 0.44.0 |
| [BUG-144](BUG-144-product-change-while-deleted-500.md) | Ernährungstagebuch | Changing a product that someone deletes at the same moment ends in a server error | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-145](BUG-145-recipe-saved-with-deleted-product.md) | Ernährungstagebuch | A recipe saved while one of its products is deleted keeps pointing to the deleted product | Ernährungstagebuch 0.19.0 |
| [BUG-146](BUG-146-copy-of-recipe-deleted-meanwhile-is-empty.md) | Ernährungstagebuch | Copying a shared recipe while its owner deletes it makes an empty copy | Ernährungstagebuch 0.19.0 |
| [BUG-147](BUG-147-entry-save-asks-essensplaner-under-lock.md) | Ernährungstagebuch | Saving an entry can ask the Essensplaner while it holds the write lock | Ernährungstagebuch 0.19.0 |
| [BUG-148](BUG-148-photo-for-deleted-recipe-left-behind.md) | Essensplaner | Saving a photo for a recipe that is deleted meanwhile answers "saved" and leaves the picture behind | Essensplaner 0.44.0 |
| [BUG-149](BUG-149-mark-or-share-deleted-item-leaves-row.md) | Ernährungstagebuch | Marking or sharing something that is deleted at the same moment leaves a row pointing nowhere | Ernährungstagebuch 0.19.0 |
| [BUG-150](BUG-150-tenths-rounded-differently-on-server.md) | Ernährungstagebuch | A value at exactly x,x5 changes by up to 1 kcal once it is sent | Ernährungstagebuch 0.19.0 |
| [BUG-151](BUG-151-removing-photo-deletes-newer-one.md) | Essensplaner | Removing a recipe's photo while another device saves a new one deletes the new picture | Essensplaner 0.44.0 |
| [BUG-152](BUG-152-backup-with-tracker-stopped-has-old-products.md) | Essensplaner | An Essensplaner backup made while the Ernährungstagebuch is stopped holds old products and doesn't say so | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-153](BUG-153-parked-barcode-lost-when-product-has-no-kcal.md) | Ernährungstagebuch | A barcode scanned offline is lost when its product has no kcal | Ernährungstagebuch 0.19.0 |
| [BUG-154](BUG-154-own-recipe-without-weight-says-essensplaner.md) | Ernährungstagebuch | Changing an entry of an own recipe without weight says „Aus dem Essensplaner“ | Ernährungstagebuch 0.19.0 |
| [BUG-155](BUG-155-flaky-test-change-only-one-tab-has.md) | Ernährungstagebuch (tests) | The UI test of a change only one tab has sometimes fails | (tests) |
| [BUG-156](BUG-156-weight-progress-rounded-differently-on-server.md) | Ernährungstagebuch | The weight progress can change by 1 % once a value is sent | Ernährungstagebuch 0.19.0 |
| [BUG-157](BUG-157-flaky-test-background-import-job.md) | Essensplaner (tests) | The test of a background import sometimes finds it already finished | (tests) |
| [BUG-158](BUG-158-long-word-in-sheet-title-under-button.md) | both (shared) | A long word in a sheet's title runs under the button beside it | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-159](BUG-159-rename-ingredient-error-not-announced.md) | Essensplaner | The error in „Zutat umbenennen“ and „Zutaten zusammenführen“ isn't announced to screen readers | Essensplaner 0.44.0 |
| [BUG-160](BUG-160-sent-change-shown-undone-until-list-fetched.md) | Essensplaner | A shopping list change just sent is shown as undone until the list is fetched again | Essensplaner 0.44.0 |
| [BUG-161](BUG-161-flaky-test-tick-waiting-for-its-moment.md) | Essensplaner (tests) | The UI test of a tick waiting for its moment sometimes finds it already done | (tests) |
| [BUG-162](BUG-162-first-row-change-after-waiting-deletion.md) | Ernährungstagebuch | A waiting deletion of the last value before the period gives the first row of the Bericht a wrong change | Ernährungstagebuch 0.19.0 |
| [BUG-163](BUG-163-form-shows-one-kcal-less-than-entry.md) | Ernährungstagebuch | The amount form can show 1 kcal less than the entry it saves | Ernährungstagebuch 0.19.0 |
| [BUG-164](BUG-164-import-picture-replaces-own-photo.md) | Essensplaner | An import's picture replaces an own photo saved while it was loading | Essensplaner 0.44.0 |
| [BUG-165](BUG-165-shopping-item-amount-field-too-narrow.md) | Essensplaner | The „Menge“ field in a shopping item's sheet is 26 px wide and shows nothing | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-166](BUG-166-focused-field-hidden-behind-sticky-bar.md) | both (shared) | In a sheet with a sticky button bar, the focused field can lie hidden behind the bar | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-167](BUG-167-clear-checked-removes-others-ticks-without-undo.md) | Essensplaner | „Erledigte entfernen“ also removes what another phone has just ticked, without undo | Essensplaner 0.44.0 |
| [BUG-168](BUG-168-undo-of-removal-drops-waiting-mark.md) | Essensplaner | After „Rückgängig“, a removed item that was still waiting for its category is never sorted in | Essensplaner 0.44.0 |
| [BUG-170](BUG-170-closed-recipe-reopens-after-short-load.md) | Essensplaner | A recipe sheet closed while the recipe is still loading opens again by itself | Essensplaner 0.44.0 |
| [BUG-171](BUG-171-undoing-meal-removal-loses-list-ticks.md) | Essensplaner | Undoing the removal of a planned meal loses the ticks on the shopping list | Essensplaner 0.44.0 |
| [BUG-172](BUG-172-cooking-mode-opens-after-recipe-was-closed.md) | Essensplaner | The Kochmodus opens by itself after the recipe was closed while it was loading | Essensplaner 0.44.0 |
| [BUG-173](BUG-173-cooking-mode-cannot-be-left-without-connection.md) | Essensplaner | ✕ can't leave the Kochmodus without a connection or when the recipe was deleted | Essensplaner 0.44.0 |
| [BUG-174](BUG-174-search-loses-focus-when-facts-arrive.md) | Essensplaner | The keyboard closes while typing when „Zeiten und Nährwerte ermitteln“ or a bulk run ends | Essensplaner 0.44.0 |
| [BUG-176](BUG-176-item-added-before-closing-sent-twice-full-storage.md) | Essensplaner | With the phone's storage full, an item added right before the app is closed can be added twice | Essensplaner 0.44.0 |
| [BUG-182](BUG-182-undo-only-in-page-test-misses-first-change.md) | Ernährungstagebuch (tests) | The UI test of an undo that only the page has sometimes misses the first change sent | (tests) |
| [BUG-193](BUG-193-list-does-not-follow-while-field-has-focus.md) | Essensplaner | After an item was added, the Einkaufsliste no longer follows the other phones | Essensplaner 0.44.0 |
| [BUG-194](BUG-194-long-joined-notes-make-restore-fail.md) | Essensplaner | A backup can't be restored and „Liste leeren“ can't be undone when an item's joined notes are longer than 200 characters | Essensplaner 0.44.0 |
| [BUG-195](BUG-195-shared-recipe-entry-says-own-recipe.md) | Ernährungstagebuch | Changing an entry of a recipe shared by someone else says „Eigenes Rezept“ | Ernährungstagebuch 0.19.0 |
| [BUG-196](BUG-196-long-word-runs-out-of-plain-sheet-title.md) | both (shared) | A long word in the title of a sheet without buttons beside it runs out of the sheet | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-198](BUG-198-typing-lost-while-tidying-in-editor.md) | Essensplaner | What is typed in the recipe editor while „Aufräumen“ runs is lost | Essensplaner 0.44.0 |
| [BUG-200](BUG-200-new-recipe-saved-twice-after-redraw.md) | Essensplaner | A new recipe is saved twice when the editor is redrawn during the save | Essensplaner 0.44.0 |
| [BUG-204](BUG-204-undo-order-test-misses-request-under-way.md) | Ernährungstagebuch (tests) | The UI test of an undo that another tab queued sometimes misses the first change | (tests) |
| [BUG-208](BUG-208-typing-lost-while-recipe-is-saved.md) | Essensplaner | What is typed in the recipe editor while the recipe is being saved is lost | Essensplaner 0.44.0 |
| [BUG-211](BUG-211-removed-ingredient-passes-its-product-to-the-next.md) | Essensplaner | After an ingredient is removed, the next one can take over its product and marks | Essensplaner 0.44.0 |
| [BUG-215](BUG-215-sensor-change-lost-at-end-of-check.md) | both (shared) | A change can be missing from the HA sensors for up to 10 minutes | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-216](BUG-216-undo-of-removed-meal-plans-it-twice.md) | Essensplaner | „Rückgängig“ after removing a meal can plan it twice when the answer is slow | Essensplaner 0.44.0 |
| [BUG-219](BUG-219-restore-impossible-after-tracker-uninstalled.md) | Essensplaner | After the Ernährungstagebuch is uninstalled for good, a backup with products can never be restored | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |
| [BUG-220](BUG-220-products-added-while-tracker-stopped-vanish.md) | Essensplaner | Products added in the Essensplaner while the Ernährungstagebuch is stopped disappear once it runs again | both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0 |

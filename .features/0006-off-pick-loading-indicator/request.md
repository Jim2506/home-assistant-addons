# 0006: A visible „lädt“ state while an Open Food Facts product is added

- **Status:** done
- **Kind:** improvement
- **Requested:** 2026-12-28
- **Branch:** feature/0006-off-pick-loading-indicator
- **Base commit:** `f18aeff`
- **QA commit:** `f0ba603`
- **Decision record:** [0098](../../.docs/decisions/0098-busy-state-on-slow-actions.md)

## Request

From user feedback on 2026-12-28 at commit `1161d5b` (Essensplaner 0.43.0, Ernährungstagebuch 0.15.8).

> when adding a product of Open Food Facts, the UI got stuck for several seconds, I think that something was loaded in the background which took longer than expected, is it possible to add an loading indicator ?

**What the app does today.** In „Eintragen“ (Ernährungstagebuch), the search shows Open Food Facts results below the own products (`nutrition_tracker/app/static/js/views/add.js:218-230`). Tapping one (`pickOff`, `add.js:241-245`) sends `POST api/products/off` with a timeout of `LOOKUP_MS` = 20 s (`shared/app/static/js/product-form.js:12`). The server (`nutrition_tracker/app/routes/products.py:74-93`) then makes up to two calls to the outside, one after the other:

1. the product by EAN from Open Food Facts (`lookup_off`, `shared/app/off.py:156`, request timeout 15 s), and
2. its picture, downloaded while saving (`insert_product` → `jpeg_of` in `nutrition_tracker/app/catalog.py:135`, `off_image` in `shared/app/product_data.py:95`, timeout 20 s).

Only then does the amount form open. Meanwhile the one visible change is that `once()` (`shared/app/static/js/ui.js:182`) disables the tapped row, which `button:disabled { opacity: .5 }` (`shared/app/static/css/base.css:80`) makes paler. There is no spinner and no text, so the dialog seems frozen. The user's reading of the cause is right: the server is waiting on Open Food Facts.

Other places in the same flows do say that they are waiting, so the pick stands out:

- the Open Food Facts search shows „Suche bei Open Food Facts …“ (`add.js:221`);
- the scan shows „… wird gesucht …“ with the barcode (`product-form.js:188`);
- the whole page shows „Lädt …“ with `.spinner` (`ui.js:237`, `base.css:325`).

Related cases with the same pattern, for the analysis to include or leave out:

- „Speichern“ in the product form (`saveProduct`, `product-form.js:351-369`, shared by both add-ons) also only disables the button. For a draft from Open Food Facts (after a scan) the server downloads the picture during that save as well.
- „Lebensmittel“ picks from the Bundeslebensmittelschlüssel (`pickBls`, `add.js:248`) use the same `once()` but are local and fast.

**Other slow actions without an indicator** (the user asked the same day whether other places get stuck too; checked at `1161d5b`). Each of these waits on an outside service or a large upload, and while it waits it only disables its button:

| Where | Add-on | What the server waits for | Up to |
|---|---|---|---|
| „Speichern“ in the recipe editor (`saveRecipe`, `meal_planner/app/static/js/views/recipe-editor.js:344`) | Essensplaner | Claude sorts new ingredient names into categories (`categories.fill`, `meal_planner/app/routes/recipes.py:33,46`; decision 0076) | 90 s (`MODEL_MS`) |
| „Speichern“ in the product form (`saveProduct`, `shared/app/static/js/product-form.js:351`) | both | the picture download from Open Food Facts for a draft from a scan or search (`jpeg_of`, `meal_planner/app/routes/products.py:104`, `nutrition_tracker/app/routes/products.py:157`) | 20 s |
| restoring a backup (`meal_planner/app/static/js/views/collections.js:409`, `nutrition_tracker/app/static/js/views/profile.js:96`) | both | a large upload; in the Essensplaner also product pictures from the tracker (`meal_planner/app/backup.py:138`) | 120 s |
| „Importieren“ (`meal_planner/app/static/js/views/import.js:76`) | Essensplaner | only the upload of the photos: the import itself runs as a job with its own progress | 60 s |

These already show that they are waiting, and need nothing: the Open Food Facts search, the scan („wird gesucht …“, „Strichcode wird gelesen …“), „Fotos werden gelesen …“, „Werte werden geschätzt …“ (`add.js:256`), „Claude räumt die Zutaten auf …“ (`recipe-editor.js:223`), „Wird ermittelt …“ for nutrition values (`meal_planner/app/static/js/views/recipe.js:155`) and the page loads („Lädt …“). Calls between the two add-ons („Gegessen?“, the plan in the tracker) stay inside Home Assistant and are normally quick. They have a 10–30 s timeout (`shared/app/link.py:124`, `nutrition_tracker/app/planner.py:66`) and would only be slow if the other add-on hangs.

The analysis decides whether the indicator covers all of these in one go, e.g. in `once()` or a shared busy state on a button, or only the Open Food Facts pick.

**Who gains:** anyone who adds a product from Open Food Facts in the diary or a recipe (pick mode, `add.js:238`). They see that the app is working and don't tap again or close the dialog. That matters most on a slow connection or when Open Food Facts is slow.

**Related:** 0079 (Open Food Facts search below the own products), 0044 (picture download only from Open Food Facts hosts), 0076 (shared UI parts: an indicator should come from `ui.js`/`base.css` so both apps look alike), 0058 (accessibility: a `role="status"` / `aria-busy` text for screen readers). Open points for the analysis:

- What the indicator looks like: a spinner in the tapped row, the row's text replaced by „Wird geladen …“, or a busy state on the button that `once()` gives every button, shared by both apps.
- Whether `once()` itself should show it, so that every slow action gets it.
- Whether to make the pick faster too, e.g. by opening the amount form first and loading the picture afterwards. That is a different change from an indicator.

## Decisions by the user

- 2026-12-28: approved. All slow places get the busy state, through the shared `once()`.
- 2026-12-28: the existing waiting texts use the same spinner instead of the clock icon (AC-9); the clock stays only for queued, not-yet-sent things.
- 2026-12-28: patch release for both (planned as 0.43.1 / 0.16.1; released as Essensplaner 0.43.2, Ernährungstagebuch 0.18.1, since main had taken those versions).
- 2026-12-28: speeding up the Open Food Facts pick itself is filed as a separate proposed feature (0007), not part of this one.

## Log

- 2026-12-28: proposed from user feedback.
- 2026-12-28: the other slow actions without an indicator added, from the user's follow-up question.
- 2026-12-28: analysis started on branch feature/0006-off-pick-loading-indicator (worktree ../home-assistant-addon-meal-0006), base `f18aeff` (Essensplaner 0.43.0, Ernährungstagebuch 0.16.0).
- 2026-12-28: analysed (analysis.md); BUG-078 filed from the analysis.
- 2026-12-28: approved with AC-9 added (spinner for the existing waiting texts).
- 2026-12-28: tests written (QA commit `f0ba603`): 26 cases, all failing for the planned reasons, the rest of both suites green.
- 2026-12-28: tests approved; implementing.
- 2026-12-28: implemented (`e9eba37`), BUG-079 filed; verifying.
- 2026-12-28: main merged into the branch; renumbered (0.43.2 / 0.18.1, decision 0098, BUG-078/079, NT-ADD-032).
- 2026-12-29: verification failed (AC-2 status region outside the dialog; decision number taken); fixed, decision renamed to 0098.
- 2026-12-29: main merged again (1e2a815); verifying again.
- 2026-12-29: verified (second round passed); done.

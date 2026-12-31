# 0007: A faster Open Food Facts pick

- **Status:** done
- **Kind:** improvement
- **Requested:** 2026-12-28
- **Branch:** feature/0007-faster-off-pick
- **Worktree:** ../home-assistant-addon-meal-0007
- **Base commit:** e94467e (main merged on 2026-12-31; the analysis was made at 4616df0)
- **QA commit:** dfe81c3
- **Decision record:** [0106](../../.docs/decisions/0106-a-faster-open-food-facts-pick.md)

## Request

From the user's decision at Gate A of feature [0006](../0006-off-pick-loading-indicator/) on 2026-12-28, at commit `f18aeff` (Essensplaner 0.43.0, Ernährungstagebuch 0.16.0). It started from user feedback:

> when adding a product of Open Food Facts, the UI got stuck for several seconds, I think that something was loaded in the background which took longer than expected, is it possible to add an loading indicator ?

Feature 0006 adds a busy indicator. This one is about making the wait itself shorter.

**What the app does today.** Tapping an Open Food Facts result in „Eintragen“ (`pickOff`, `nutrition_tracker/app/static/js/views/add.js:241`) sends `POST api/products/off` (`nutrition_tracker/app/routes/products.py:74`). The server then works one step after the other:

1. It looks the product up by EAN again (`lookup_off`, `shared/app/off.py:156`, 15 s timeout), although the search a moment before already returned its data.
2. It downloads the picture (`off_image`, `shared/app/product_data.py:95`, 20 s per read) before it answers.

„Speichern“ of a draft from Open Food Facts (`saveProduct`, `shared/app/static/js/product-form.js:351`) also waits for the picture download.

**Who gains:** anyone adding Open Food Facts products, most of all on a slow connection or when Open Food Facts is slow.

**Related:** 0006 (busy indicator), [BUG-078](../../.bugs/BUG-078-slow-off-pick-reported-as-no-connection.md) (a pick slower than the app's 20 s is reported as „Keine Verbindung“), 0079 (Open Food Facts search), 0044 (pictures only from Open Food Facts hosts), 0085 (`write_picture`), the Open Food Facts rate limits (BUG-027, `products.Busy`).

Open points for the analysis:
- Save from the search result's data (kept on the server for a short time, or sent back by the app and checked again), or keep the second lookup?
- Load the picture after the answer (in the background, with the product saved without a picture first), and how the picture then reaches the phone and its offline copy (0041)?
- Does this also fix BUG-078, or is that fixed on its own first?

## Decisions by the user

2026-12-30, approved as the analysis proposed, criteria AC-1 to AC-7 unchanged:

1. The answer waits at most 1.5 s for the picture; a later one is added in the background.
2. A picture still loading when the add-on restarts may be lost.
3. Tests and implementation start only once the `/bugfix` run with BUG-078 is on `main`; `main` is merged into this branch first.

## Log

- 2026-12-28: proposed at Gate A of feature 0006.
- 2026-12-30: branch created from main at 4616df0, analysis started.
- 2026-12-30: analysed (feature-analyst); recommendation: go, implemented only after the /bugfix run with BUG-078 is on main. No new bugs.
- 2026-12-30: approved by the user with the proposed defaults; waiting for BUG-078 on main before the tests.
- 2026-12-31: the user asked to start; the /bugfix runs with BUG-078 are on main, main (646dc21) merged into this branch. Tests first.
- 2026-12-31: tests and test plan written (feature-qa), QA commit dfe81c3; checked: only the new tests fail. BUG-221 (product ids reused in the Essensplaner) found and filed on bugfix/2026-12-31-4; waiting for the user's approval (Gate B).
- 2026-12-31: paused by the user until the running work is finished. BUG-221 (product ids reused in the Essensplaner) is a rare case and stays unfixed: no migration. The implementation itself must keep a late picture off another product, e.g. deleting a product ends its download (`test_a_product_deleted_meanwhile_stays_deleted[another-saved-after-it]`).
- 2026-12-31: test plan approved by the user (Gate B); main (e94467e) merged, implemented in 4da5727; verification started.
- 2026-12-31: verified (feature-verifier, PASS on AC-1 to AC-7, see verification.md); merged into main at the user's request.

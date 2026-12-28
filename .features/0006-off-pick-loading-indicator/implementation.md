# Implementation: A visible „lädt“ state while an Open Food Facts product is added (and other slow actions)

## Commits

- `e9eba37` Feature 0006: slow actions show a spinner (once() busy state), waiting texts use it instead of the clock

## Deviations from the analysis

- None in what users see. Details the analysis left open:
  - The status region is one hidden `div.sr-only[role=status]` placed in the topmost open dialog (or `body`) each time something is busy (since the first verification; see below), shared by all busy elements and emptied when the last one ends.
  - `.sr-only` is new in `base.css`.
  - The spinner is a `.spinner.small` (20 px, 24 px in an `.icon-btn`, 18 px in a chip). In `.notice` it takes the primary color, as the clock did.
- `spinner()` is exported from `ui.js` and re-exported by both `core.js`. `product-form.js` and the views take it from there.
- The estimate chip („Werte werden geschätzt …“) keeps its own handling, because the chip is removed on an error. It swaps its icon for the spinner by hand.
- `fillFacts` (`recipe.js`) keeps its own handling, because it replaces the button's markup. Only the clock became the spinner.
- One line in the frontend conventions of `CLAUDE.md`: requests go through `once()`, `spinner()` marks what is in progress, the clock what is queued.

## Tests changed after QA

- `nutrition_tracker/tests/test_ui.py::test_a_barcode_being_looked_up_shows_the_spinner`: the last line expected „Vollmilch“ in the dialog's text. After the lookup the product form shows the name as the value of `#pn`, which `to_contain_text` doesn't see. It now expects `#pn` to have the value „Vollmilch“. The AC-9 check of the test is unchanged.
- `meal_planner/tests/test_ui.py::test_finding_times_and_nutrition_shows_the_spinner`: the last line expected the error toast „Kaputt“. That toast is lost by an older bug: `openDialog()` replaces the sheet's contents, and with them the toast that `toast()` had moved into the sheet. This is filed as [BUG-079](../../.bugs/BUG-079-toast-lost-when-sheet-redrawn.md) and not fixed here. The test now checks that the recipe is drawn again with „Zeiten und Nährwerte ermitteln“ and no spinner. The AC-9 check is unchanged.

Neither line reached the code in the QA run, because both tests failed earlier, at their AC-9 check.

## Notes for the verifier

- The busy logic is `once()`, `showBusy()` and `hideBusy()` in `shared/app/static/js/ui.js`. The CSS is the block before the reduced-motion rule in `shared/app/static/css/base.css`.
- The restores call `once(input, fn, { busy: label })` (`meal_planner/.../views/collections.js`, `nutrition_tracker/.../views/profile.js`).
- The runs at `e9eba37` all passed:
  - `ruff check .` and `tools/sync_shared.py --check`;
  - tracker: `pytest` 445, `-m ui` 115;
  - Essensplaner: `pytest` 896 (1 skipped), `-m ui` 133.

## Merge of main (2026-12-28)

`main` moved on while this was built: features 0004 and 0005 and a fix release came in. Merged into the branch with these renumberings:
- versions: Essensplaner 0.43.1 → **0.43.2**, Ernährungstagebuch 0.16.1 → **0.18.1**;
- decision 0095 → **0098**;
- BUG-073 → **BUG-078**, BUG-074 → **BUG-079**;
- manual case NT-ADD-031 → **NT-ADD-032**.

The changelog conflicts were resolved by keeping main's sections and putting this feature's bullets in the new top sections.

## Fixes after the first verification (2026-12-29)

1. **AC-2, screen readers:** `showBusy()` put the „Lädt …“ status region in `document.body`. That is inert while a modal dialog is open, and every slow action runs in one. It now goes into the topmost open dialog each time it shows, as `toast()` does (`shared/app/static/js/ui.js`). New test: `nutrition_tracker/tests/test_ui.py::test_the_busy_status_is_inside_the_open_dialog`. It failed before the fix and passes after it.
2. **Decision number:** 0097 was taken on main again (`0097-own-worktree-per-session.md`). The decision is renamed to **0098**, with its file, title, `.docs/README.md` row, the `CLAUDE.md` link and the request. Main is merged into the branch again.

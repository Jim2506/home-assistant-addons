# Analysis: A visible busy state on slow actions (Open Food Facts pick first)

## Need

**Problem.** In „Eintragen“ (Ernährungstagebuch), tapping an Open Food Facts result makes the server ask Open Food Facts for the product and then download its picture before it answers. That takes seconds, and on a slow connection or a slow Open Food Facts up to the client timeout of 20 s. Meanwhile the one visible change is that the tapped row turns pale: `once()` disables it (`shared/app/static/js/ui.js:182-190`), and `button:disabled { opacity: .5 }` (`shared/app/static/css/base.css:80`) dims it. There is no spinner, no text and no screen reader announcement, so the dialog seems frozen. People tap again (that does nothing) or close the dialog.

**Who and how often.** Each person who adds a product from Open Food Facts, in the diary or in a recipe's ingredient picker (pick mode, `nutrition_tracker/app/static/js/views/add.js:237-238`). This happens every time a product isn't on the phone yet, so often in the first weeks of use and less after that. The other slow actions in the request's table happen less often: a recipe save that meets new ingredient names, a product saved from a scan, a restore, an import with photos.

**What covers it today.** Partly covered:
- Page changes show „Lädt …“ with `.spinner` after 300 ms (`ui.js:236-237`, decision 0048).
- Several slow actions already change their own button or a text while they wait. All use the static clock icon `icon('pending')` (`shared/app/static/js/icons.js:30`, mdi-clock-outline), not a spinner:
  - „Suche bei Open Food Facts …“ (`add.js:221`)
  - „<EAN> wird gesucht …“ (`shared/app/static/js/product-form.js:188`)
  - „Fotos werden gelesen …“ (`product-form.js:248`)
  - „Werte werden geschätzt …“ (`add.js:256`)
  - „Claude räumt die Zutaten auf …“ (`meal_planner/app/static/js/views/recipe-editor.js:223`)
  - „Wird ermittelt …“ (`meal_planner/app/static/js/views/recipe.js:154`)
- The Open Food Facts pick and the following actions show nothing beyond a disabled button:
  - Recipe „Speichern“ in the Essensplaner (`recipe-editor.js:344-364`): Claude categories, up to 90 s.
  - Product „Speichern“ in both add-ons (`product-form.js:351-369`): picture download.
  - „Importieren“ (`meal_planner/app/static/js/views/import.js:70-88`): photo upload.
- **Correction to the request's table:** restoring a backup doesn't disable anything (`meal_planner/app/static/js/views/collections.js:397-418`, `nutrition_tracker/app/static/js/views/profile.js:92-114`). The file input sits in a `label.btn`, which stays usable. The only feedback comes when the answer arrives, after up to 120 s. A second file picked during a restore starts a second restore. The server takes both one after the other in `tx(immediate=True)` (`meal_planner/app/routes/backup.py:37`), so the only harm is confusion.

**Earlier decisions.** 0048 introduced the delayed page spinner. 0081 and 0086 introduced `once()` against double taps (FE-4, FE-10). No decision or backlog entry rules out a busy state, and "Considered and dropped" in `.docs/backlog.md:29` says nothing about one.

## Where it fits

Both add-ons. The busy state belongs in the shared frontend: `once()` in `shared/app/static/js/ui.js` and one rule set in `shared/app/static/css/base.css`. Every action that already runs through `once()` then gets it without further code, in both apps alike (decision 0076):

| Action | Where | Add-on |
|---|---|---|
| Open Food Facts pick | `add.js:241` | Ernährungstagebuch |
| BLS pick | `add.js:248` | Ernährungstagebuch |
| Hearts | `entry-form.js:243`, `recipes.js:102` | Ernährungstagebuch |
| „Produkt korrigieren“ | `entry-form.js:225` | Ernährungstagebuch |
| „Gegessen?“ | `eaten.js:71`, `cook.js:337` | Essensplaner |
| Planning | `plan-form.js:111` | Essensplaner |
| Copying a week | `planner.js:382` | Essensplaner |

The slow places that disable their button by hand move to `once()`, so they get the same look:
- recipe „Speichern“
- product „Speichern“
- „Importieren“
- the two restores

**Look.** The busy state appears only when an action takes longer than 300 ms. That is the same threshold as the page's „Lädt …“ (`LOADING_MS`, `ui.js:236`), so a fast heart or BLS pick never flashes. The element then:
- gets `aria-busy="true"`;
- keeps full opacity instead of the 0.5 of `:disabled`, because a pale spinner looks broken;
- shows a small spinner. The spinner reuses `.spinner` and its `spin` keyframes (`base.css:325-327`), so the reduced-motion rule there (2.4 s per turn) also applies. Its color is `currentColor`, so it shows on a primary `.btn`, a `.secondary` one, a row and an `.icon-btn`. The current `.spinner` uses `--primary-color` for its moving part, which would be invisible on a primary button.

Where the spinner goes:
- **Row** (Open Food Facts or BLS result): at the right end of the row, where the „+“ sits in other rows.
- **Text button** („Speichern“, „Importieren“, „Aus Datei wiederherstellen“): in place of the button's leading icon, so the width doesn't change. A button without an icon gets it before its text.
- **Icon-only button** (hearts): in place of the icon.

Sketch, „Frühstück eintragen“ with the Open Food Facts section, the second hit tapped:

```
Open Food Facts
[img] Skyr Natur – Milbona            
      63 kcal / 100 g · 500 g
[img] Skyr Vanille – Milbona        ◌      <- spinner, row at full opacity, aria-busy
      82 kcal / 100 g · 450 g
```

Recipe editor, sticky actions while Claude sorts new ingredients:

```
[ Abbrechen ]  [ ◌ Speichern ]
```

**Screen readers (0058).** `aria-busy` alone is announced unreliably. When the busy state appears, `once()` also writes „Lädt …“ into a visually hidden live region (`role="status"`). That is the same text as the page loading state (`ui.js:237`). The region is created by `ui.js` itself, so neither `index.html` changes. It is cleared when the action ends. The toast (`#toast`, `role="status"`, `nutrition_tracker/app/static/index.html:25`, `meal_planner/app/static/index.html:23`) is not used: it would cover the dialog's buttons and fight with the toast the action shows when it ends.

**Existing waiting texts stay.** They say what is happening („Fotos werden gelesen …“), which is more than a spinner can. They keep their clock icon (see open question 2).

## Architecture

Frontend only. No route, service, schema, link or HA change. No Claude calls.

**Shared (edit in `shared/`, then `python tools/sync_shared.py`):**

- `shared/app/static/js/ui.js:180-190`: `once(el, fn, { busy = el } = {})` keeps its contract: disabled while running, re-enabled in `finally`, a second call while disabled returns `undefined`. In addition:
  - A timer of `LOADING_MS` (move the constant above `once()` or share it) sets `aria-busy="true"` on `busy`, adds `<span class="spinner" aria-hidden="true">` to it and writes „Lädt …“ into the live region.
  - `finally` clears the timer and removes exactly that span and the attribute. Removing the span is harmless when the element was replaced or detached by a re-render, as in `pickOff`, where the amount form replaces the dialog.
  - The `busy` option exists for the restore. There the element that is disabled (the file `<input>`) is not the one that is seen (its `label.btn`).
- `shared/app/static/css/base.css` (next to `.spinner`, around line 325): about five rules:
  - `[aria-busy=true]:disabled { opacity: 1 }`
  - a small busy spinner (18 px, 2 px border, `currentColor` with a transparent moving part, `flex: none`)
  - `.row > .spinner` at the end
  - `.btn[aria-busy=true] > .i, .icon-btn[aria-busy=true] > .i { display: none }`, so the spinner takes the icon's place
  - a visually hidden class for the live region

  No hard-coded colors (0019).
- `shared/app/static/js/product-form.js:351-369` (`saveProduct`): the manual `el.disabled` becomes `once(el, …)`. Error handling stays as it is: the offline error is re-thrown, other errors go into `#pm`. Re-enabling on success is harmless, because `then`, `hooks.created` or `closeDialog` replace the sheet.

**Per add-on:**

- `meal_planner/app/static/js/views/recipe-editor.js:344-364` (`saveRecipe`): through `once()`.
- `meal_planner/app/static/js/views/import.js:70-88` (`importRecipe`): through `once($('#ib'), …)`.
- `meal_planner/app/static/js/views/collections.js:397-418` and `nutrition_tracker/app/static/js/views/profile.js:92-114` (`restoreBackup`): the upload part through `once(el, …, { busy: el.closest('label') })`. This also stops a second restore while one runs.
- `nutrition_tracker/app/static/js/views/add.js:241`: no change. `pickOff` already uses `once()`.

Left as they are, since they are not slow or already show a text:
- `fillFacts`, `tidyIngredients`, `estimateFood`, `readShots`, the Open Food Facts search, the scan;
- the tracker's own recipe save (`recipes.js:315`), which has no outside call;
- `check.js:62`, `toggleSensors`, `saveProfile`.

Tests the QA agent can lean on:
- the `js` fixture (`nutrition_tracker/tests/test_ui.py:1550`, the same in the Essensplaner) for `once()` itself;
- `test_open_food_facts_search_saves_the_picked_product` (`nutrition_tracker/tests/test_ui.py:452`) as the model for a pick with a slow stub;
- a new case in the shared `tests/test_shared.py`, or each app's `test_ui.py`.

### Data and upgrade

None. No table, column, migration, backup or `REFERENCES` change. Existing installs see the new behaviour after the update. No setting is added.

## Options considered

1. **Delayed busy state inside `once()`, slow places moved onto `once()` (chosen).** One shared place. Both apps look the same, and every current and future `once()` action gets it, including ones that are only slow at times, such as „Gegessen?“ when the other add-on hangs or a heart on a weak connection. The delay keeps fast actions calm. The change is small: two shared files and five call sites.
2. **Only the Open Food Facts row (e.g. its note replaced by „Wird geladen …“).** It fixes the reported case but leaves recipe „Speichern“ (up to 90 s) and the restore (up to 120 s, with no feedback at all) as they are. The user asked about those explicitly. A row-specific text also wouldn't fit buttons.
3. **A separate `busy(el, fn)` helper next to `once()`.** Every slow place would have to choose between two helpers. `once()` already marks "this request is running", and the busy state is just that made visible.
4. **A global indicator (a bar at the top while any request runs, hooked into `api.js`).** It would also fire for background syncs and polls in the tracker (`store.js`) and the shopping list. That is noise, and it doesn't show *which* tap is being worked on.
5. **Make the pick faster instead.** Either save the product first and load the picture in the background, or let the server keep the drafts of its last Open Food Facts search for a few minutes, so a pick needn't ask Open Food Facts again (`nutrition_tracker/app/routes/products.py:79`). This would cut the typical wait by about half. It is still a wait, it changes the server and the picture's lifecycle (`product_data.write_picture`, decision 0085), and it is worth its own feature. The busy state is needed anyway for the remaining second or two, and for the other places.

Left out on purpose:
- The existing waiting texts and their clock icon (open question 2).
- Any change to timeouts or error texts. A slow Open Food Facts ending in „Keine Verbindung zu Home Assistant“ is reported as a bug below, not part of this feature.
- Cancel buttons.
- The parked-barcode resolution in the background (`store.js`), which has no button.

## Acceptance criteria

- **AC-1** `once(el, fn)` from `ui.js`, with an `fn` that resolves within 300 ms: `el` never gets `aria-busy` and never contains a `.spinner`. It is disabled while `fn` runs and enabled afterwards (existing behaviour).
- **AC-2** `once(el, fn)` with an `fn` that takes longer than 300 ms: after about 300 ms `el` has `aria-busy="true"` and contains exactly one `.spinner`, and a `role="status"` element in the page reads „Lädt …“. When `fn` resolves *or rejects*, the attribute and the spinner are gone, the status text is empty and `el` is enabled again. A second `once(el, …)` while the first runs returns `undefined` without calling its `fn`.
- **AC-3** A busy element is shown at full opacity (computed `opacity` 1, also while `:disabled`). Its spinner is visible: its border color comes from `currentColor`, not `--primary-color`, so it differs from the background of a primary `.btn`. With `prefers-reduced-motion: reduce` the spinner turns at the slow rate of `.spinner` (`animation-duration` 2.4 s).
- **AC-4** Ernährungstagebuch, „Eintragen“: with `POST api/products/off` answering after 2 s, tapping an Open Food Facts result shows a spinner in that row with `aria-busy="true"` until the amount form opens. If the request fails (e.g. 502), the row is usable again without a spinner and the error toast shows.
- **AC-5** Essensplaner, recipe editor: with `POST/PUT api/recipes…` answering after 2 s, „Speichern“ is disabled, shows the spinner and has `aria-busy="true"` until the recipe opens. On an error the button is enabled without a spinner and the message is in `#em`.
- **AC-6** Both add-ons, product form: with `POST api/products` answering after 2 s, „Speichern“ (or „Speichern und weiter“) shows the busy state as in AC-5. On an error it is enabled again and the message is in `#pm`.
- **AC-7** Essensplaner „Importieren“ (`#ib`) and „Aus Datei wiederherstellen“ in both add-ons: while the request takes longer than 300 ms, the button (for the restore: the `label.btn`) shows the spinner with `aria-busy="true"`. During the restore its file input is disabled, so a second restore can't start. After the answer or an error both are back to normal and the existing messages (`#m`, `#bm`, toast) are unchanged.
- **AC-8** `shared/app/static/js/ui.js` and `shared/app/static/css/base.css` are byte-identical in both add-ons (`tests/test_shared.py`, `tools/sync_shared.py --check`), and no new hard-coded color appears in `base.css`.

- **AC-9** (user decision 2026-12-28) Everything that is *in progress now* shows the same spinner instead of the clock icon, or in front of its text where it had no icon: „Suche bei Open Food Facts …“ (`nutrition_tracker/.../views/add.js:221`), „Wird ermittelt …“ (`meal_planner/.../views/recipe.js:154`), the import and batch progress notices (`meal_planner/.../views/collections.js:139,154,156`, `views/ingredients.js:61,65`), and the texts „Strichcode wird gelesen …“, „… wird gesucht …“, „Fotos werden gelesen …“ (`shared/.../product-form.js:168,188,248`), „Werte werden geschätzt …“ (`add.js:256`) and „Claude räumt die Zutaten auf …“ (`recipe-editor.js:223`). The texts themselves don't change. Things that are *queued, not yet sent* keep the clock icon (`icon('pending')`): the offline queue bar (`ui.js:308`), the pending marks in the diary, report and shopping list (`diary.js:76`, `report.js:113,123`, `shopping.js:62`).

## Release

- Essensplaner: 0.43.0 → 0.43.1 (patch, polish). Ernährungstagebuch: 0.16.0 → 0.16.1 (patch). Shared files changed: yes (`ui.js`, `base.css`, `product-form.js`, all shipped under `app/static`), so both are bumped. If the user counts this as a feature, both get a minor bump (0.44.0 / 0.17.0; open question 3).
- `CHANGELOG.md` of both: e.g. "Slow actions show that they are working: a spinner after a moment on the tapped row or button (picking an Open Food Facts product, „Speichern“, restoring a backup, …)."
- Docs:
  - a new decision record "busy state on slow actions" that extends 0048 and links `.features/0006-…/`;
  - `architecture.md`: one sentence in the frontend section, if it describes `once()` (it doesn't today), else none;
  - `DOCS.md`: no;
  - translations: no;
  - backlog: no item;
  - `.tests/cross-cutting/07-shared-ui-and-accessibility.md` X-UI-018 could mention the busy state.

## Risks

- **Security:** none. There is no new input, and the markup is built with the `html` tag or `createElement`, with no user data.
- **Data loss:** none. The restore gains protection against a second parallel start.
- **Cost:** none. No Claude or outside calls are added.
- **Performance on a phone:** one timer per `once()` call and one spinner element while busy. This is negligible, and the animation is the existing CSS one.
- **Regressions:** moving `saveProduct` and `saveRecipe` onto `once()` changes when the button is re-enabled: now also after success, in `finally`. Both flows replace the sheet on success, so nothing is tappable twice. The QA tests should cover "saved once" (X-UI-018).
  - `once()` on an element that the action itself rewrites (`fillFacts` does that, but doesn't use `once()`) would lose the spinner span. `finally` must tolerate that.
  - The hearts are 44 px icon buttons: the spinner must take the icon's place, not add width.

## Open questions

Answered by the user on 2026-12-28 (see request.md): 1 all places; 2 **yes, the spinner** for everything in progress (AC-9), the clock stays for queued things; 3 patch; 4 file the speed-up as a proposed feature.

1. **Which places.** Should the busy state cover all slow actions in one go (the `once()` actions, recipe and product „Speichern“, „Importieren“, restore) or only the Open Food Facts pick? Proposed default: all of them, as above.
2. **The existing waiting texts.** Should the texts like „Fotos werden gelesen …“ and „Suche bei Open Food Facts …“ swap their clock icon for the same spinner, for one look while waiting? Proposed default: no, not in this feature. The clock also marks queued, not-yet-sent things (`ui.js:308`, shopping list), and changing it there would be a separate decision.
3. **Release type.** Patch (polish) or minor (feature)? Proposed default: patch for both (0.43.1 / 0.16.1).
4. **Making the pick faster** (keep the last search's drafts on the server, or load the picture in the background) as a follow-up feature? Proposed default: file it as a `proposed` feature after this one, not part of it.

## Recommendation

**go**: The busy state belongs in the shared `once()`. Both apps already route their double-tap protection through it, so a delayed spinner plus `aria-busy` and a „Lädt …“ status there fixes the reported Open Food Facts pick without touching `add.js`. Moving the four or five slow places that disable their buttons by hand onto `once()` covers the user's follow-up list, including the restore, which today gives no feedback at all. The work is small, frontend only, with no data or cost risk, and it reuses `.spinner`, its reduced-motion rule and the 300 ms threshold of the page loading state. Speeding up the pick is worthwhile but separate.

# 0083: One look for both apps: shared page parts, the same words, du

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0076](0076-shared-ui-and-recipe-editor.md) (shared UI and recipe editor), [0049](0049-module-split-and-shared-files.md) (shared files), [0019](0019-visual-system.md) (visual system), [0048](0048-ux-quick-wins.md) (loading, touch targets), [0041](0041-tracker-offline.md) (tracker offline); review [2026-12-22](../../.review/2026-12-22-review.md) findings UX-1 … UX-16 and FE-17

## Context

0076 asked that what both apps do looks and works the same, built from shared parts. The review found many places where they still built the same thing twice, differently:

- **Navigation and headers.** The planner's week and the diary's day had their own navigators with the hierarchy reversed (date bold vs. "Heute" bold), only the tracker had a date picker, only the planner a way back (UX-1). A day in the planner and a meal in the diary had different section headers, the "+" grey in one and blue in the other (UX-3). Header actions mixed icons with a red text button ("Liste leeren"), and a pencil meant "Auswählen" (UX-13).
- **Words.** The shared `SLOTS` said Morgens / Mittags / Abends, the planner Frühstück / Mittag / Abend, for the same thing, linked by "Gegessen?" (UX-2). The Essensplaner said "ihr/eure", the tracker "du" (UX-15). The menu entries had different names ("Produkte und Nährwerte" vs. "Produkte", "KI-Nutzung und Kosten" vs. "KI-Nutzung", UX-8).
- **Styles in one app only.** The shared product form's portion rows, `label.chip.toggle`, `.card` and the focus outline of cards lived in one `app.css`; product pictures were 48 px in one app and 44 px in the other (UX-4). One card container had four names (UX-5), chip rows three classes and two ARIA models (UX-6), the stepper existed only in the Essensplaner (UX-7).
- **Recipe sheet.** Edit on top in one app, in the body in the other; delete in the editor ("Rezept löschen") vs. in the body ("Löschen"); the star a 1–5 rating in one app, a favourite in the other (UX-9). The Essensplaner's ✕ scrolled away with the photo (UX-10).
- **Offline.** A status line on every tracker page, a notice only on the Essensplaner's list, worded differently; the tracker's "Keine Verbindung" page had no way out (UX-11).
- **Create.** A floating "+" that hides on scroll in the tracker, a fixed one in the Essensplaner; a recipe was created with a floating "Rezept hinzufügen" in one app and a "Neues Rezept" button in the other (UX-12).
- **Forms.** Errors in toasts in some forms; delete in three places; the recipe search always shown in one app and from 7 recipes in the other; a quick entry without undo (UX-14).
- **Accessibility.** Cards with `role=button` that hold buttons, a list item without `role`, warning text at about 2:1 contrast, small controls without the 44 px tap area (UX-16).
- **Code.** The two `core.js` were 90 % the same, `views/usage.js` identical except one constant, the products pages had drifted, and `nameKey` was copied three times while the shopping list grouped with plain `toLowerCase()` (FE-17).

## Decision

**User decisions:** meals are **Frühstück / Mittag / Abend** everywhere; both apps say **du**; the tracker's favourite is a **heart**, the Essensplaner's star stays the rating.

### Shared parts

- **`ui.js`** gets the page renderer and the parts both apps build screens from:
  - `createRenderer({ state, pageOf, isRoot, onBack, onTab, wrap, offline })` returns `registerView` and `render`; it owns the loading and error states, the back gesture of subpages, and the `tab` and `reload` actions. `core.js` of each app keeps only its state and passes what differs.
  - `data-act="back"` on a subpage does what the back gesture does.
  - `offlineNotice(text, extra)`: "Keine Verbindung" with "Neu laden" in both apps.
  - `statusLine({ online, waiting, offlineText })`: the offline line on top of the pages that work offline (every tracker page, the Essensplaner's shopping list), the same wording.
  - `periodNav(...)`: ‹ period ›, the relative word bold ("Heute", "Diese Woche", "Nächste Woche", "Gestern"), the date under it, a date picker under both, and a link back ("Zu heute", "Zu dieser Woche") when another period is shown.
  - `segmented(items, { act, selected, label })` and `choose(el)`: a choice of one as chips, always `role=group` with `aria-pressed` (the add sheet's tabs, the report's kind and period, the plan form's "Rezept / Ohne Rezept").
  - `menuRow(...)`: a row of the ⋮ "Mehr" sheet and of Profil (icon, label, a line under it, chevron).
  - `sheetHeader(...)`: the top of a sheet (picture or back, title, the app's buttons, ✕).
  - `fab(...)`: the floating "+"; it leaves while the page scrolls down and comes back on the way up, in both apps.
- **`base.css`** gets `.section-hd`, `.periodnav`, `.panel`, `.chip-row`, `.stepper`, `label.chip.toggle`, `.card`, `.list.menu`, `.dlg-hd`, `.off.status`, `.input-row.portion`, the 44 px product picture in rows, the card focus outline, `.fab.away`, and `--warning-text-color` (the warning color mixed half with the text color: readable on light and dark cards). Form labels and toggle rows look the same in a sheet and on the tracker's Profil page (`:is(dialog, .form-page)`).
- **`product-form.js`** builds the products page (`productListPage`): the same header, intro, scan buttons, filter, "Eigene Produkte" and the folded "Allgemeine Lebensmittel" in both; each app passes its intro, notice, the line under a product and (Essensplaner) the ingredients without product.
- **`views/usage.js`** is shared: it exports `usagePage`, and each app registers it under its own tab.
- **`format.js`** exports `nameKey()`, the server's name_key; the shopping list groups and hides frequent items with it ("Weißwein" and "Weisswein" are one row, as on the server).
- **`icons.js`** gets `heart`, `heartOutline` and `select` (checkbox-multiple-marked) from MDI.

### Rules both apps follow

- **Words:** Frühstück / Mittag / Abend (the shared `SLOTS`; the Essensplaner's `MEALS` are its labels). Only labels changed: the tracker's slot keys (`morning`, `noon`, `evening`), its API and the HA sensors are as before. Profil says "Mittag ab", "Abend ab". The same menu entries have the same names: "Produkte und Nährwerte", "KI-Nutzung und Kosten", "Sichern und wiederherstellen"; back is "Zurück".
- **Address:** du, in the UI and in both `DOCS.md`.
- **Headers:** icons only. "Liste leeren" is a red button at the end of the list (it has undo). "Auswählen" in the diary is the select icon.
- **Section header:** title, a value at the end, "+" in the primary color (planner day, diary meal, report entries).
- **Recipe sheet:** ✕ and edit at the top, in both. In the Essensplaner they sit on the photo and stay at the top while the sheet scrolls (`.sheet-top`, sticky). The tracker's heart is next to them.
- **Delete:** in the form's action bar, first, a red "Löschen" (recipe editors of both apps, the product form, an entry, a measurement). The tracker's recipe sheet no longer has "Löschen"; its editor has.
- **Schließen** is always a secondary button.
- **Create:** the page's main "create" is the floating "+": "Rezept hinzufügen" in both apps' recipe lists, "Mahlzeit eintragen" in the diary. A section's "+" adds to that section. The planner has no floating button: every add belongs to a day. The tracker's diary keeps both its floating "+" (by the time of day, in reach of the thumb) and the meals' "+".
- **Errors in forms** are inline (`.err`, `role=status`): the household size, "Woche füllen", a meal without text, the report's quick entry.
- **Recipe search:** "Rezepte durchsuchen …" always on top of the recipe list in both apps; product filters from 7 products in both.
- **Undo** after every new entry, the quick entry included.
- **Offline:** the status line on top; a tracker day that is not on the phone is marked in the offline style, not as a hint.
- **Accessibility:** a card that holds buttons (the planner's meals) is not a button itself; its title is a button, and a tap anywhere on the card still opens it. The recipe's ingredient rows have `role=button`. `.link`, the remove button of a chip and the shopping list's quantity button get the 44 px tap area. The backup message has `role=status`.

### Skipped or partly done

- **UX-7, amount form:** no stepper. Amounts are mostly grams, where a fixed step doesn't help; the report's quick entry uses the shared stepper.
- **UX-12, the diary's four "+"** stay (see Create).
- **UX-6, the Essensplaner's sort bar** is a `.chip-row` (`role=group`) of filters and a sort select, not a choice of one, so it keeps `aria-pressed` toggles without `segmented`.
- **UX-10, other long sheets** ("Was kochen wir?", the add sheet's results) keep their buttons at the end; only the recipe sheets got a header ✕ that stays.
- **FE-16** (one number parser) came with the code-health release before this one ([0084](0084-code-health.md)).

## Consequences

- Something both apps show is now built once; a change to the week navigator, a menu row or the products page reaches both. `tests/test_shared.py` also compares `js/views/usage.js`.
- The two `core.js` are a few lines each; a new page in either app goes through the same renderer.
- Users see new words in the tracker (Frühstück / Mittag / Abend), the heart instead of the star, and the Essensplaner's du. HA automations are not affected: entity ids and attributes keep their keys.
- Screenshots in `screenshots/` were taken again.

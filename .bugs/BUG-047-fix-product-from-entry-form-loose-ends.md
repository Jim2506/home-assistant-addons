# BUG-047 — „Produkt bearbeiten“ in the amount form: typed amount lost, no double-tap guard, text wrong for a deleted product

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-020, which added the button)
- **Test cases:** NT-ADD-005 in .tests/ernaehrungstagebuch/04-adding-food.md (its Expected and Note still describe the behaviour before BUG-020)

## What happens
Picking a product without kcal opens the amount form with „Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“, a disabled **Eintragen** and a button **Produkt bearbeiten**. Three loose ends:

1. **The typed amount is lost.** After **Produkt bearbeiten** → **Speichern** (or **Abbrechen**) the amount form opens anew: Menge, Einheit, Mahlzeit and Uhrzeit are back at their defaults (the product's last amount or 100 g), not what the user had typed.
2. **A double tap opens it twice.** The handler is not wrapped in `once()`, unlike other buttons that wait for a request: two taps load the product twice and render the product form twice; if the user has started typing after the first, the second render wipes it.
3. **Text and button don't fit a deleted product.** If the product was deleted meanwhile (on another device), the form still says „Bitte im Produkt ergänzen.“ and offers **Produkt bearbeiten**; the tap then only shows „Produkt nicht gefunden“, and the user is left in a form that can't be sent.

## Steps to reproduce
1. Have a product „Brot“ without kcal. Tagebuch → **Frühstück eintragen**, search „brot“, pick it.
2. Menge 50, Einheit as wished, Uhrzeit changed. **Produkt bearbeiten**, enter kcal 250, **Speichern**: Menge, Einheit and Uhrzeit are back at the defaults.
3. Pick it again, double-tap **Produkt bearbeiten** quickly: two `GET api/products/{id}` requests, the product form rendered twice.
4. Pick it again; delete „Brot“ on another device (or via the API); tap **Produkt bearbeiten**: toast „Produkt nicht gefunden“, the form stays as it was.

## Expected
1. Back in the amount form, what was typed (Menge, Einheit, Mahlzeit, Uhrzeit) is kept.
2. A second tap while the first runs does nothing (`once()`).
3. When the product is gone, the form says so (e.g. „„Brot“ gibt es nicht mehr.“) and offers no **Produkt bearbeiten**.

## Cause
`nutrition_tracker/app/static/js/views/entry-form.js:221-226`:
```js
on('fixProduct', async () => {
  const { product } = form;
  // Offline the product as it was chosen (saving it then says it needs a connection).
  const current = await api('products/' + product.id).catch((e) => { if (e.offline) return product; throw e; });
  productForm(current, { onSaved: (saved) => amountForm({ product: saved }), onCancel: () => amountForm({ product }) });
});
```
1. `amountForm({ product })` (`entry-form.js:149-157`) builds `current` from `entry || last || defaults`; nothing of the open form (`readAmount()`, `#fs`, `#ft`) is passed on. The BUG-020 UI test (`tests/test_ui.py`, `test_a_product_without_kcal_is_not_entered_until_completed`) fills „50“ again after coming back, so it doesn't notice.
2. No `once(el, …)` (`ui.js:182`), as used by `toggleFavorite` (`entry-form.js:229`), `pickOff`/`pickBls` (`views/add.js:241,248`). `openDialog()` (`ui.js:87-92`) just replaces the open dialog's content, so the second answer redraws the form.
3. The text is fixed in `entry-form.js:169` (`… Bitte im Produkt ergänzen.`) and the button shows whenever `form.refused && isNew && product?.id != null` (`entry-form.js:170`); a 404 from `GET api/products/{pid}` (`catalog.py:55`, „Produkt nicht gefunden“) is only thrown to the generic error toast.

## Fix idea
1. Pass what was typed to the amount form on the way back: e.g. `amountForm({ product: saved, keep: { ...readAmount(), slot: $('#fs').value, time: $('#ft').value } })`, read before `productForm()` replaces the dialog, and let `amountForm` prefer `keep` over `last`/defaults.
2. `on('fixProduct', (el) => once(el, async () => { … }))`.
3. On a 404, show a fitting text in `#fm` (e.g. „„Brot“ gibt es nicht mehr. Bitte ein anderes Lebensmittel wählen.“) and remove the button.
- Tests: `nutrition_tracker/tests/test_ui.py`, extend the BUG-020 test (Menge 50 and the chosen Einheit/Uhrzeit still there after **Speichern**, without filling again); a double click sends one `GET api/products/{id}`; a product deleted via the API before the tap shows the new text and no button. Update NT-ADD-005 in `.tests/` to the current behaviour.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.

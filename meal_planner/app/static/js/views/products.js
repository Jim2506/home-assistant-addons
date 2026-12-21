// Products (decision 0034): the household's own products with their values per 100 g, linked to
// recipe ingredients, so recipes count with the Frischkäse light that is really bought. Scanner and
// product form are shared with the Ernährungstagebuch (js/product-form.js, decision 0076); this page
// adds the links. Opened from the ⋮ menu; the recipe view opens the link dialog of an ingredient.
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, registerView, render, toast } from '../core.js';
import { html } from '../format.js';
import { trackerLinked } from '../eaten.js';
import { icon } from '../icons.js';
import { kcalText, productLabel, productThumb, scanDialog, setProductHooks } from '../product-form.js';

let products = [];
let filter = '';
// Set while the sheets are open for one ingredient of a recipe: the product found or saved is linked
// to it, then after() shows the recipe again. null when opened from the products page.
let target = null;

setProductHooks({
  created: (product) => linkDialog(product), // a new product: for which ingredients?
  formExtras: (p) => ({
    note: p.ingredients?.length ? html`<p class="mut small-print">Verknüpft mit: ${p.ingredients.join(', ')}</p>` : '',
    actions: html`<button class="btn secondary" data-act="linkProduct" data-id="${p.id}">${icon('link')}Zutaten verknüpfen</button>`,
  }),
  deleteQuestion: (name) => `„${name}“ löschen? Verknüpfte Zutaten rechnen dann wieder mit allgemeinen Werten.`,
});

// --- Products page ------------------------------------------------------------------------------
registerView('prod', async () => {
  target = null;
  const [list, tracker] = await Promise.all([api('products'), trackerLinked()]);
  products = list;
  return html`
    <div class="hd"><button class="icon-btn" data-act="tab" data-tab="rec" title="Zurück" aria-label="Zurück">${icon('back')}</button><h2>Produkte</h2></div>
    <p class="row mut">Eure Produkte mit den Nährwerten von der Packung. Mit einer Zutat verknüpft, rechnen die Rezepte mit diesen Werten statt mit allgemeinen Schätzungen.</p>
    ${tracker ? html`<p class="notice">${icon('nutrition')}<span>Die Produkte liegen im Ernährungstagebuch: Änderungen hier gelten auch dort, und dort gescannte Produkte stehen hier zur Auswahl.</span></p>` : ''}
    <div class="pad-actions">
      <button class="btn" data-act="scanProduct">${icon('barcode')}Produkt scannen</button>
      <button class="btn secondary" data-act="newProduct">${icon('plus')}Von Hand</button>
    </div>
    ${products.length > 6 ? html`<div class="search">${icon('search')}<input enterkeyhint="search" id="pq" type="search" aria-label="Produkte filtern" placeholder="Produkte filtern …" value="${filter}" data-input="filterProducts"></div>` : ''}
    <div id="pl">${productRows()}</div>`;
}, 'rec');

function productRows() {
  if (!products.length) return html`<p class="empty">Noch keine Produkte. Scanne den Strichcode eines Produkts, das ihr oft kauft, z. B. Frischkäse oder Hackfleisch.</p>`;
  const q = filter.trim().toLowerCase();
  const shown = q ? products.filter((p) => `${p.name} ${p.brand || ''}`.toLowerCase().includes(q)) : products;
  if (!shown.length) return html`<p class="empty">Kein Produkt gefunden.</p>`;
  return html`<div class="list">${shown.map((p) => html`
    <button class="row product" data-act="editProduct" data-id="${p.id}">
      ${productThumb(p)}
      <span>${productLabel(p)}
        <small class="note">${kcalText(p)} · ${p.ingredients.length ? `für ${p.ingredients.join(', ')}` : 'mit keiner Zutat verknüpft'}</small></span>
    </button>`)}</div>`;
}

on('filterProducts', (el) => {
  filter = el.value;
  $('#pl').innerHTML = String(productRows());
});

// --- Linking ------------------------------------------------------------------------------------
async function linkTo(product) {
  const { name, after } = target;
  await api('ingredients/product', 'PUT', { name, product_id: product.id });
  target = null;
  await after(); // replaces the dialog content, so the snackbar comes after it
  toast(`„${name}“ rechnet jetzt mit ${product.brand ? `${product.brand} ` : ''}${product.name}.`);
}

function backToRecipe() {
  const { after } = target;
  target = null;
  return after();
}
on('backToRecipe', backToRecipe);

// Ingredient names to link a product to: the ones whose words appear in the product name first.
let linking = null; // { product, names: all ingredient names, linked: Set of names }
let linkFilter = '';

async function linkDialog(product) {
  const all = await api('ingredients');
  const words = product.name.toLowerCase().split(/[\s,.-]+/).filter((w) => w.length > 2);
  const score = (n) => words.filter((w) => n.toLowerCase().includes(w) || w.includes(n.toLowerCase())).length;
  linking = {
    product,
    names: all.map((i) => i.name).sort((a, b) => score(b) - score(a) || a.localeCompare(b, 'de')),
    linked: new Set((product.ingredients || []).map((n) => n.toLowerCase())),
  };
  linkFilter = '';
  openDialog(html`
    <h3>Für welche Zutaten?</h3>
    <p class="mut">Rezepte mit diesen Zutaten rechnen dann mit „${product.name}“.</p>
    <div class="search">${icon('search')}<input enterkeyhint="search" type="search" aria-label="Zutaten filtern" placeholder="Zutaten filtern …" data-input="filterLinks"></div>
    <div id="ll">${linkRows()}</div>
    <div class="actions sticky"><button class="btn" data-act="linksDone">Fertig</button></div>`);
}
on('linkProduct', async (el) => linkDialog(await api('products/' + el.dataset.id)));

function linkRows() {
  const q = linkFilter.trim().toLowerCase();
  const shown = linking.names.filter((n) => !q || n.toLowerCase().includes(q)).slice(0, 30);
  if (!shown.length) return html`<p class="empty">Keine Zutat gefunden.</p>`;
  return html`<div class="list">${shown.map((n) => html`
    <label class="row"><input type="checkbox" data-change="toggleLink" data-name="${n}" ${linking.linked.has(n.toLowerCase()) ? html`checked` : ''}><span>${n}</span></label>`)}</div>`;
}
on('filterLinks', (el) => {
  linkFilter = el.value;
  $('#ll').innerHTML = String(linkRows());
});
on('toggleLink', async (el) => {
  const name = el.dataset.name;
  await api('ingredients/product', 'PUT', { name, product_id: el.checked ? linking.product.id : null });
  linking.linked[el.checked ? 'add' : 'delete'](name.toLowerCase());
});
on('linksDone', () => {
  closeDialog();
  return render();
});

// --- From a recipe: the product of one ingredient ----------------------------------------------
// after(): shows the recipe again (with the new values).
export async function ingredientProductDialog(name, current, after) {
  target = { name, after };
  const own = await api('products');
  openDialog(html`
    <h3>${name}</h3>
    <p class="mut">${current ? 'Die Rezepte rechnen mit diesem Produkt:' : 'Mit welchem Produkt rechnen? Ohne Produkt werden allgemeine Werte geschätzt.'}</p>
    ${current ? html`<div class="list"><div class="row product">${productThumb(current)}
      <span>${productLabel(current)}</span>
      <button class="btn secondary" data-act="unlinkIngredient">Lösen</button></div></div>` : ''}
    <div class="pad-actions"><button class="btn" data-act="scanForIngredient">${icon('barcode')}Produkt scannen</button></div>
    ${own.filter((p) => p.id !== current?.id).length ? html`
      <h4>Eigene Produkte</h4>
      <div class="list">${own.filter((p) => p.id !== current?.id).map((p) => html`
        <button class="row product" data-act="pickProduct" data-id="${p.id}">${productThumb(p)}
          <span>${productLabel(p)}<small class="note">${kcalText(p)}</small></span></button>`)}</div>` : ''}
    <div class="actions"><button class="btn secondary" data-act="backToRecipe">Zurück</button></div>`);
}
on('scanForIngredient', () => scanDialog({ title: `Produkt für „${target.name}“`, onProduct: linkTo, onCancel: backToRecipe }));
on('pickProduct', async (el) => linkTo(await api('products/' + el.dataset.id)));
on('unlinkIngredient', async () => {
  const { name, after } = target;
  await api('ingredients/product', 'PUT', { name, product_id: null });
  target = null;
  return after();
});

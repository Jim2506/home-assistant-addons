// Products (decision 0034): the household's own products with their values per 100 g, linked to
// recipe ingredients, so recipes count with the Frischkäse light that is really bought. Scanner and
// product form are shared with the Ernährungstagebuch (js/product-form.js, decision 0076); this page
// adds the links. Opened from the ⋮ menu; the recipe view opens the link dialog of an ingredient.
// "Zutaten ohne Produkt" (decision 0079) lists what isn't linked yet, the most used first; each opens the same
// link dialog, which also offers the general food of that name (from the Ernährungstagebuch) and "Kein Produkt nötig".
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, registerView, render, toast } from '../core.js';
import { html } from '../format.js';
import { trackerLinked } from '../eaten.js';
import { icon } from '../icons.js';
import { kcalText, productLabel, productThumb, scanDialog, setProductHooks } from '../product-form.js';

let products = [];
let filter = '';
let unlinked = { missing: [], loose: [] };
let allUnlinked = false; // "Alle zeigen" in "Zutaten ohne Produkt"
let showGeneric = false; // the general foods are folded away unless asked for or filtered
const UNLINKED_SHOWN = 8;
const nameKey = (name) => name.trim().toLowerCase().replaceAll('ß', 'ss'); // the server's name_key (0063)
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
  const [list, tracker, open] = await Promise.all([api('products'), trackerLinked(), api('ingredients/unlinked')]);
  products = list;
  unlinked = open;
  return html`
    <div class="hd"><button class="icon-btn" data-act="tab" data-tab="rec" title="Zurück" aria-label="Zurück">${icon('back')}</button><h2>Produkte</h2></div>
    <p class="row mut">Eure Produkte mit den Nährwerten von der Packung. Mit einer Zutat verknüpft, rechnen die Rezepte mit diesen Werten statt mit allgemeinen Schätzungen.</p>
    ${tracker ? html`<p class="notice">${icon('nutrition')}<span>Die Produkte liegen im Ernährungstagebuch: Änderungen hier gelten auch dort, und dort gescannte Produkte stehen hier zur Auswahl.</span></p>` : ''}
    <div class="pad-actions">
      <button class="btn" data-act="scanProduct">${icon('barcode')}Produkt scannen</button>
      <button class="btn secondary" data-act="newProduct">${icon('plus')}Von Hand</button>
    </div>
    <div id="ul">${unlinkedRows()}</div>
    ${products.length ? html`<h4>Eure Produkte</h4>` : ''}
    ${products.length > 6 ? html`<div class="search">${icon('search')}<input enterkeyhint="search" id="pq" type="search" aria-label="Produkte filtern" placeholder="Produkte filtern …" value="${filter}" data-input="filterProducts"></div>` : ''}
    <div id="pl">${productRows()}</div>`;
}, 'rec');

// "Zutaten ohne Produkt": the recipes count with general estimates for them until a product is linked.
function unlinkedRows() {
  const { missing, loose } = unlinked;
  if (!missing.length) return '';
  const shown = allUnlinked ? missing : missing.slice(0, UNLINKED_SHOWN);
  return html`
    <h4>Zutaten ohne Produkt</h4>
    <p class="mut small-print">Die Rezepte rechnen hier mit allgemeinen Schätzungen. Antippen, um ein Produkt zu scannen oder zu wählen, oder: kein Produkt nötig.</p>
    <div class="list">${shown.map((i) => html`
      <button class="row product" data-act="unlinkedIngredient" data-name="${i.name}">${icon('food')}
        <span>${i.name}<small class="note">in ${i.recipes} ${i.recipes === 1 ? 'Rezept' : 'Rezepten'} · ${i.category}</small></span>${icon('next')}</button>`)}
    ${missing.length > shown.length ? html`<button class="row product" data-act="allUnlinked">${icon('plus')}<span>Alle ${missing.length} zeigen</span></button>` : ''}</div>
    ${loose.length ? html`<p class="mut small-print">Kein Produkt nötig: ${loose.join(', ')}</p>` : ''}`;
}
on('allUnlinked', () => {
  allUnlinked = true;
  $('#ul').innerHTML = String(unlinkedRows());
});
on('unlinkedIngredient', (el) => ingredientProductDialog(el.dataset.name, null, async () => {
  closeDialog();
  await render();
}));

const productRow = (p) => html`
  <button class="row product" data-act="editProduct" data-id="${p.id}">
    ${productThumb(p)}
    <span>${productLabel(p)}
      <small class="note">${kcalText(p)} · ${p.ingredients.length ? `für ${p.ingredients.join(', ')}` : 'mit keiner Zutat verknüpft'}</small></span>
  </button>`;

function productRows() {
  if (!products.length) return html`<p class="empty">Noch keine Produkte. Scanne den Strichcode eines Produkts, das ihr oft kauft, z. B. Frischkäse oder Hackfleisch.</p>`;
  const q = filter.trim().toLowerCase();
  if (q) {
    const shown = products.filter((p) => `${p.name} ${p.brand || ''}`.toLowerCase().includes(q));
    return shown.length ? html`<div class="list">${shown.map(productRow)}</div>` : html`<p class="empty">Kein Produkt gefunden.</p>`;
  }
  // The Ernährungstagebuch's general foods (decision 0079): folded away, except those linked to an ingredient.
  const folded = products.filter((p) => p.source === 'generic' && !p.ingredients.length);
  const own = products.filter((p) => !folded.includes(p));
  return html`
    <div class="list">${own.map(productRow)}
    ${folded.length ? html`<button class="row product" data-act="toggleGeneric" aria-expanded="${showGeneric}">${icon('food')}
      <span>${showGeneric ? 'Allgemeine Lebensmittel' : `${folded.length} allgemeine Lebensmittel`}<small class="note">Ohne Strichcode, aus dem Ernährungstagebuch · Werte: Bundeslebensmittelschlüssel</small></span>${showGeneric ? '' : icon('next')}</button>
      ${showGeneric ? folded.map(productRow) : ''}` : ''}</div>`;
}
on('toggleGeneric', () => {
  showGeneric = !showGeneric;
  $('#pl').innerHTML = String(productRows());
});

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
// The general food for an ingredient name: the same name, a plural ("Möhren" / "Möhre") or the name with more after a
// comma, space or bracket ("Paprika" / "Paprika, rot"), at least four letters; not a compound ("Tomatenmark"). Each
// of the food's names counts ("Karotten" / "Möhre/Karotte").
const extends_ = (long, short) => short.length >= 4 && long.startsWith(short)
  && (long.length - short.length <= 2 || /^[\s,(]/.test(long.slice(short.length)));
export function sameFood(ingredient, food) {
  const a = nameKey(ingredient);
  return food.split('/').map(nameKey).some((b) => a === b || extends_(a, b) || extends_(b, a));
}

let choices = []; // the products the link dialog offers
export async function ingredientProductDialog(name, current, after) {
  target = { name, after };
  const [all, open] = await Promise.all([api('products'), api('ingredients/unlinked')]);
  choices = all.filter((p) => p.id !== current?.id);
  const loose = open.loose.some((n) => nameKey(n) === nameKey(name));
  const general = choices.filter((p) => p.source === 'generic' && sameFood(name, p.name));
  openDialog(html`
    <h3>${name}</h3>
    <p class="mut">${current ? 'Die Rezepte rechnen mit diesem Produkt:'
      : loose ? 'Kein Produkt nötig: die Rezepte rechnen mit allgemeinen Werten.' : 'Mit welchem Produkt rechnen? Ohne Produkt werden allgemeine Werte geschätzt.'}</p>
    ${current ? html`<div class="list"><div class="row product">${productThumb(current)}
      <span>${productLabel(current)}</span>
      <button class="btn secondary" data-act="unlinkIngredient">Lösen</button></div></div>` : ''}
    <div class="pad-actions"><button class="btn" data-act="scanForIngredient">${icon('barcode')}Produkt scannen</button>
      ${current ? '' : html`<button class="btn secondary" data-act="looseIngredient" data-loose="${loose ? '' : '1'}">${loose ? 'Doch ein Produkt' : 'Kein Produkt nötig'}</button>`}</div>
    ${general.length ? html`<h4>Allgemeines Lebensmittel</h4><div class="list">${general.map(choiceRow)}</div>` : ''}
    ${choices.length ? html`
      <h4>Eigene Produkte</h4>
      ${choices.length > 6 ? html`<div class="search">${icon('search')}<input enterkeyhint="search" type="search" aria-label="Produkte filtern" placeholder="Produkte filtern …" data-input="filterChoices"></div>` : ''}
      <div id="pc">${choiceRows('')}</div>` : ''}
    <div class="actions"><button class="btn secondary" data-act="backToRecipe">Zurück</button></div>`);
}
const choiceRow = (p) => html`
  <button class="row product" data-act="pickProduct" data-id="${p.id}">${productThumb(p)}
    <span>${productLabel(p)}<small class="note">${kcalText(p)}${p.source === 'generic' ? ' · allgemein' : ''}</small></span></button>`;
// Without a filter the own products; typing finds the general foods too.
function choiceRows(text) {
  const q = text.trim().toLowerCase();
  const shown = q ? choices.filter((p) => `${p.name} ${p.brand || ''}`.toLowerCase().includes(q)) : choices.filter((p) => p.source !== 'generic');
  if (!shown.length) return html`<p class="empty">${q ? 'Kein Produkt gefunden.' : 'Noch keine eigenen Produkte; tippe oben, um ein allgemeines zu finden.'}</p>`;
  return html`<div class="list">${shown.slice(0, 40).map(choiceRow)}</div>`;
}
on('filterChoices', (el) => { $('#pc').innerHTML = String(choiceRows(el.value)); });
on('looseIngredient', async (el) => {
  const { name, after } = target;
  const loose = !!el.dataset.loose;
  await api('ingredients/loose', 'PUT', { name, loose });
  target = null;
  await after();
  if (loose) toast(`„${name}“ rechnet mit allgemeinen Werten.`);
});
on('scanForIngredient', () => scanDialog({ title: `Produkt für „${target.name}“`, onProduct: linkTo, onCancel: backToRecipe }));
on('pickProduct', async (el) => linkTo(await api('products/' + el.dataset.id)));
on('unlinkIngredient', async () => {
  const { name, after } = target;
  await api('ingredients/product', 'PUT', { name, product_id: null });
  target = null;
  return after();
});

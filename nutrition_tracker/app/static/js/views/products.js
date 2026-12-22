// Products (shared by all persons): scanning the barcode (Open Food Facts), photos of the package read
// by the model, generic foods with estimated values, typed in. Scanner and product form are shared with
// the Essensplaner (js/product-form.js, decision 0076); the add dialog opens them with a callback that
// gets the saved product, to enter it right away.
import { $, on, registerView } from '../core.js';
import { html } from '../format.js';
import { icon } from '../icons.js';
import { SOURCE_NOTE, kcalText, productLabel, productThumb, setProductHooks } from '../product-form.js';
import { cached, copyOf } from '../store.js';

export { LOOKUP_MS, MODEL_MS, SOURCE_NOTE, kcalText, productForm, productLabel, productThumb, scanDialog, unknownProduct } from '../product-form.js';

let products = [];
let filter = '';
let showGeneric = false; // the general foods (decision 0079) are folded away unless asked for or filtered

setProductHooks({
  offlineProduct: (ean) => copyOf('products', []).find((p) => p.ean === ean) || null,
  saved: () => { cached('products').catch(() => {}); }, // the copy on the phone, for offline search
  deleteQuestion: (name) => `„${name}“ für alle löschen? Bereits Eingetragenes bleibt im Tagebuch.`,
});

// --- Products page (opened from Profil, decision 0040) ---------------------------------------------
registerView('prod', async () => {
  products = await cached('products');
  products.sort((a, b) => a.name.localeCompare(b.name, 'de'));
  return html`
    <div class="hd"><button class="icon-btn" data-act="tab" data-tab="profile" aria-label="Zurück zum Profil">${icon('back')}</button><h2>Produkte</h2></div>
    <p class="row mut">Produkte mit ihren Nährwerten, für alle in diesem Home Assistant. Änderungen wirken auf neue Einträge; das Tagebuch behält die Werte, mit denen eingetragen wurde.</p>
    <div class="pad-actions">
      <button class="btn" data-act="scanProduct">${icon('barcode')}Produkt scannen</button>
      <button class="btn secondary" data-act="newProduct">${icon('plus')}Von Hand</button>
    </div>
    ${products.length > 6 ? html`<div class="search">${icon('search')}<input enterkeyhint="search" id="pq" type="search" aria-label="Produkte filtern" placeholder="Produkte filtern …" value="${filter}" data-input="filterProducts"></div>` : ''}
    <div id="pl">${productRows()}</div>`;
}, 'profile');

const productRow = (p) => html`
  <button class="row product" data-act="editProduct" data-id="${p.id}">
    ${productThumb(p)}
    <span>${productLabel(p)}<small class="note">${kcalText(p)} · ${SOURCE_NOTE[p.source] || ''}</small></span>
  </button>`;

function productRows() {
  if (!products.length) return html`<p class="empty">Noch keine Produkte. Scanne den Strichcode eines Produkts oder trage im Tagebuch etwas ein.</p>`;
  const q = filter.trim().toLowerCase();
  if (q) {
    const shown = products.filter((p) => `${p.name} ${p.brand || ''}`.toLowerCase().includes(q));
    return shown.length ? html`<div class="list">${shown.map(productRow)}</div>` : html`<p class="empty">Kein Produkt gefunden.</p>`;
  }
  const own = products.filter((p) => p.source !== 'generic');
  const generic = products.filter((p) => p.source === 'generic');
  return html`
    ${own.length ? html`<div class="list">${own.map(productRow)}</div>` : html`<p class="empty">Noch keine eigenen Produkte. Scanne den Strichcode eines Produkts oder trage im Tagebuch etwas ein.</p>`}
    ${generic.length ? html`
      <h4>Allgemeine Lebensmittel</h4>
      <div class="list"><button class="row product" data-act="toggleGeneric" aria-expanded="${showGeneric}">${icon('food')}
        <span>${showGeneric ? 'Weniger anzeigen' : `${generic.length} Lebensmittel ohne Strichcode`}<small class="note">Obst, Gemüse, Brot, Fleisch und mehr · Werte: Bundeslebensmittelschlüssel 4.0, Max Rubner-Institut (CC BY 4.0)</small></span>${showGeneric ? '' : icon('next')}</button>
      ${showGeneric ? generic.map(productRow) : ''}</div>` : ''}`;
}
on('toggleGeneric', () => {
  showGeneric = !showGeneric;
  $('#pl').innerHTML = String(productRows());
});

on('filterProducts', (el) => {
  filter = el.value;
  $('#pl').innerHTML = String(productRows());
});

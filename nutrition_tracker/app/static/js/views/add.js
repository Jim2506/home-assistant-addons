// "Eintragen": the add dialog (Suche with recent items, Favoriten), the amount form for a product and
// the quick entry. The amount form also edits an existing entry (opened from the diary).
// Entries get their id here (decision 0038), so sending one twice changes nothing.
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, render, toast } from '../core.js';
import { SLOTS, html, newId, num, nowTime, round, slotAt, slotName, today } from '../format.js';
import { icon } from '../icons.js';
import { LOOKUP_MS, MODEL_MS, SOURCE_NOTE, kcalText, productForm, productLabel, productThumb, scanDialog } from './products.js';

const SEARCH_DELAY = 250;
const MACRO_LABELS = [['fat', 'Fett'], ['carbs', 'KH'], ['protein', 'Eiweiß']];

// Where new entries go: the diary's day, the slot the dialog was opened for, the person's slot times.
let ctx = { day: today(), slot: 'morning', times: { noon_from: '11:00', evening_from: '15:00' }, llm: false };
let tab = 'search';
let query = '';
let searchTimer = null;
let offResults = null; // Open Food Facts results for the current query, null = not searched there
let recent = {}; // product id -> recently entered product with its last amount, for "+"

const macroLine = (v) => html`${MACRO_LABELS.map(([k, label], i) => html`${i ? ' · ' : ''}${label} ${v[k] == null ? '–' : num(Math.round(v[k] * 10) / 10)}`)}`;
// "150 g", "2 Scheibe (80 g)"; without grams when they aren't known (recent items).
export const amountText = (e) => {
  if (e.amount == null) return 'Schnelleintrag';
  const unit = { g: 'g', ml: 'ml', piece: 'Stück', package: 'Packung', portion: e.portion }[e.unit];
  return `${num(e.amount)} ${unit}${e.unit === 'g' || e.unit === 'ml' || e.grams == null ? '' : ` (${num(Math.round(e.grams))} g)`}`;
};

// --- Add dialog ---------------------------------------------------------------------------------
// times: { noon_from, evening_from } of the person; slot: null = by the current time.
export async function addDialog({ day, slot, times }) {
  const profile = await api('profile');
  ctx = { day, slot: slot || slotAt(day === today() ? nowTime() : '12:00', times), times, llm: profile.llm };
  tab = 'search';
  query = '';
  offResults = null;
  openDialog(html`
    <div class="dlg-hd"><h3>${slotName(ctx.slot)} eintragen</h3>
      <button class="icon-btn" data-act="closeDialog" aria-label="Schließen">${icon('close')}</button></div>
    <div class="chips tabs" role="tablist">
      <button class="chip on" role="tab" data-act="addTab" data-tab="search">${icon('search')}Suche</button>
      <button class="chip" role="tab" data-act="addTab" data-tab="fav">${icon('star')}Favoriten</button>
    </div>
    <div class="input-row add-search">
      <div class="search">${icon('search')}<input id="aq" type="search" placeholder="Lebensmittel suchen …" autocomplete="off" data-input="addSearch" data-enter="addSearchNow"></div>
      <button class="icon-btn" data-act="addScan" title="Strichcode scannen" aria-label="Strichcode scannen">${icon('barcode')}</button>
    </div>
    <div id="ar"></div>
    <div class="pad-actions"><button class="btn secondary" data-act="quickEntry">${icon('quick')}Schnelleintrag (nur kcal)</button></div>`, { cls: 'add' });
  return showResults();
}

on('addTab', (el) => {
  tab = el.dataset.tab;
  document.querySelectorAll('.tabs .chip').forEach((b) => b.classList.toggle('on', b === el));
  return showResults();
});

on('addSearch', (el) => {
  query = el.value;
  offResults = null;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(showResults, SEARCH_DELAY);
});
on('addSearchNow', () => { clearTimeout(searchTimer); return showResults(); });

const productRow = (p, { act = 'pickProduct', extra = '', again = null } = {}) => {
  if (again) recent[p.id] = p;
  return html`
  <div class="row product">
    <button class="pick" data-act="${act}" data-id="${p.id}">${productThumb(p)}
      <span>${productLabel(p)}<small class="note">${extra || kcalText(p)}${p.source === 'estimate' ? ' · geschätzt' : ''}</small></span></button>
    ${again ? html`<button class="icon-btn" data-act="enterAgain" data-id="${p.id}" title="${again}" aria-label="${again}">${icon('plus')}</button>` : ''}
  </div>`;
};

async function showResults() {
  const box = $('#ar');
  if (!box) return;
  recent = {};
  const words = query.trim();
  if (tab === 'fav') {
    const favs = (await api('favorites')).filter((p) => !words || `${p.name} ${p.brand || ''}`.toLowerCase().includes(words.toLowerCase()));
    box.innerHTML = String(favs.length ? html`<div class="list">${favs.map((p) => productRow(p))}</div>`
      : html`<p class="empty">${words ? 'Kein Favorit gefunden.' : 'Noch keine Favoriten. Beim Eintragen mit dem Stern merken.'}</p>`);
    return;
  }
  if (!words) {
    const { entered, searched } = await api('recent?slot=' + ctx.slot);
    box.innerHTML = String(html`
      ${entered.length ? html`<h4>Kürzlich eingetragen · ${slotName(ctx.slot)}</h4><div class="list">${entered.map((p) => productRow(p, {
        extra: amountText({ amount: p.last_amount, unit: p.last_unit, portion: p.last_portion }),
        again: 'Noch einmal eintragen' }))}</div>` : ''}
      ${searched.length ? html`<h4>Zuletzt gesucht</h4><div class="list">${searched.map((p) => productRow(p))}</div>` : ''}
      ${!entered.length && !searched.length ? html`<p class="empty">Suche ein Lebensmittel oder scanne einen Strichcode.</p>` : ''}`);
    return;
  }
  const own = await api('products?q=' + encodeURIComponent(words));
  if (query.trim() !== words) return; // typed on meanwhile
  box.innerHTML = String(html`
    ${own.length ? html`<div class="list">${own.map((p) => productRow(p, { act: 'pickSearched' }))}</div>` : html`<p class="empty">Nichts Eigenes gefunden.</p>`}
    <div class="search-more">
      <button class="chip" data-act="searchOff">${icon('search')}Bei Open Food Facts suchen</button>
      ${ctx.llm ? html`<button class="chip" data-act="estimateFood">${icon('idea')}„${words}“ allgemein schätzen</button>` : ''}
    </div>
    <div id="off">${offRows()}</div>`);
}

function offRows() {
  if (offResults == null) return '';
  if (!offResults.length) return html`<p class="empty">Open Food Facts kennt dazu nichts mit Nährwerten.</p>`;
  return html`<h4>Open Food Facts</h4><div class="list">${offResults.map((d) => html`
    <button class="row product" data-act="pickOff" data-ean="${d.ean}">
      ${d.thumb_url ? html`<img src="${d.thumb_url}" alt="" loading="lazy">` : productThumb(d)}
      <span>${productLabel(d)}<small class="note">${kcalText(d)}${d.quantity ? ` · ${d.quantity}` : ''}</small></span></button>`)}</div>`;
}

on('searchOff', async (el) => {
  el.disabled = true;
  el.lastChild.textContent = 'Suche bei Open Food Facts …';
  try {
    offResults = await api('products/off?text=' + encodeURIComponent(query.trim()), 'GET', undefined, { timeout: LOOKUP_MS });
  } finally {
    el.remove();
  }
  $('#off').innerHTML = String(offRows());
});

on('pickOff', async (el) => {
  el.disabled = true;
  const product = await api('products/off', 'POST', { ean: el.dataset.ean }, { timeout: LOOKUP_MS });
  await api('searched', 'POST', { product_id: product.id });
  return amountForm({ product });
});

on('estimateFood', async (el) => {
  el.disabled = true;
  el.lastChild.textContent = 'Werte werden geschätzt …';
  try {
    const { draft } = await api('products/estimate', 'POST', { name: query.trim() }, { timeout: MODEL_MS });
    productForm(draft, null, (product) => amountForm({ product }));
  } catch (e) {
    el.remove();
    throw e;
  }
});

on('pickProduct', async (el) => amountForm({ product: await api('products/' + el.dataset.id) }));
on('pickSearched', async (el) => {
  await api('searched', 'POST', { product_id: Number(el.dataset.id) });
  return amountForm({ product: await api('products/' + el.dataset.id) });
});
on('addScan', () => scanDialog((product) => amountForm({ product })));

// "+" on a recent item: the same amount again, now, without a dialog.
on('enterAgain', async (el) => {
  const p = recent[el.dataset.id];
  const id = newId();
  const time = ctx.day === today() ? nowTime() : defaultTime(ctx.slot);
  await api('entries/' + id, 'PUT', { day: ctx.day, time, slot: ctx.slot, product_id: p.id, amount: p.last_amount, unit: p.last_unit, portion: p.last_portion });
  el.disabled = true;
  await render();
  toast(`${p.name} eingetragen`, { action: 'Rückgängig', run: () => api('entries/' + id, 'DELETE').then(render) });
});

// A time inside the slot, for entries on other days than today.
const defaultTime = (slot) => ({ morning: '08:00', noon: '12:30', evening: '19:00' })[slot];

// --- Amount form --------------------------------------------------------------------------------
// New entry: { product }. Existing entry: { entry } (values from its copy, entry.basis).
let form = null; // { id, basis, name, entry, productId, favorite }

function unitOptions(basis) {
  const opts = [['g', 'g', 1], ['ml', 'ml', 1]];
  for (const x of basis.portions || []) opts.push([`portion:${x.name}`, `${x.name} (${num(x.grams)} g)`, x.grams]);
  if (basis.piece_grams) opts.push(['piece', `Stück (${num(basis.piece_grams)} g)`, basis.piece_grams]);
  if (basis.package_grams) opts.push(['package', `Packung (${num(basis.package_grams)} g)`, basis.package_grams]);
  return opts;
}

export function amountForm({ product = null, entry = null }) {
  const basis = entry ? entry.basis : product;
  const isNew = !entry;
  const last = product && product.last_amount != null ? { amount: product.last_amount, unit: product.last_unit, portion: product.last_portion } : null;
  const current = entry || last || { amount: basis.portions?.length ? 1 : 100, unit: basis.portions?.length ? 'portion' : 'g', portion: basis.portions?.[0]?.name };
  const unitKey = current.unit === 'portion' ? `portion:${current.portion}` : current.unit;
  const time = entry ? entry.time : ctx.day === today() ? nowTime() : defaultTime(ctx.slot);
  form = { id: entry ? entry.id : newId(), basis, entry, productId: entry ? entry.product_id : product.id, favorite: !!product?.favorite };
  const p = entry ? { name: entry.name, brand: entry.brand, image: entry.image } : product;
  openDialog(html`
    <div class="dlg-hd">${productThumb(p)}<h3>${productLabel(p)}</h3>
      ${form.productId ? html`<button class="icon-btn ${form.favorite ? 'on' : ''}" id="fav" data-act="toggleFavorite" aria-pressed="${form.favorite}"
        title="Favorit" aria-label="Favorit">${icon(form.favorite ? 'star' : 'starOutline')}</button>` : ''}</div>
    <small class="mut">${kcalText(basis)}${basis.source ? ` · ${SOURCE_NOTE[basis.source] || ''}` : ''}</small>
    <div class="two amount">
      <label>Menge<input id="fa" inputmode="decimal" autocomplete="off" value="${num(current.amount)}" data-input="amountChanged" data-enter="saveEntry"></label>
      <label>Einheit<select id="fu" data-change="amountChanged">${unitOptions(basis).map(([k, label]) => html`<option value="${k}" ${k === unitKey ? html`selected` : ''}>${label}</option>`)}</select></label>
    </div>
    <div class="values" id="fv"></div>
    ${whenFields(entry ? entry.slot : ctx.slot, time)}
    <p class="err" id="fm" role="status"></p>
    <div class="actions sticky">
      ${entry ? html`<button class="btn danger" data-act="deleteEntry" data-id="${entry.id}">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveEntry">${isNew ? 'Eintragen' : 'Speichern'}</button>
    </div>`);
  showValues();
  if (isNew) $('#fa').select();
}

const whenFields = (slot, time) => html`
  <div class="two">
    <label>Mahlzeit<select id="fs">${SLOTS.map(([k, label]) => html`<option value="${k}" ${k === slot ? html`selected` : ''}>${label}</option>`)}</select></label>
    <label>Uhrzeit<input id="ft" type="time" value="${time}" data-change="timeChanged"></label>
  </div>`;

// Changing the time moves the entry to the slot of that time (the slot can still be chosen after).
on('timeChanged', (el) => { if (el.value) $('#fs').value = slotAt(el.value, ctx.times); });

function readAmount() {
  const amount = Number($('#fa').value.trim().replace(',', '.'));
  const [unit, portion] = $('#fu').value.split(/:(.*)/s);
  const per = unitOptions(form.basis).find(([k]) => k === $('#fu').value)?.[2];
  return { amount, unit, portion: portion || null, grams: amount > 0 && per ? amount * per : null };
}

function showValues() {
  const { grams } = readAmount();
  const v = grams == null ? {} : Object.fromEntries(['kcal', 'protein', 'carbs', 'fat'].map((k) => [k, form.basis[k] == null ? null : (form.basis[k] * grams) / 100]));
  $('#fv').innerHTML = String(grams == null ? html`<span class="mut">Bitte eine Menge eingeben.</span>`
    : html`<b>${round(v.kcal) ?? '–'} kcal</b><small>${macroLine(v)} g</small>`);
}
on('amountChanged', showValues);

on('toggleFavorite', async (el) => {
  form.favorite = !form.favorite;
  await api('favorites/' + form.productId, form.favorite ? 'PUT' : 'DELETE');
  el.classList.toggle('on', form.favorite);
  el.setAttribute('aria-pressed', form.favorite);
  el.innerHTML = String(icon(form.favorite ? 'star' : 'starOutline'));
  toast(form.favorite ? 'Zu den Favoriten hinzugefügt' : 'Aus den Favoriten entfernt');
});

on('saveEntry', async () => {
  const { amount, unit, portion, grams } = readAmount();
  if (!(amount > 0) || grams == null) return ($('#fm').textContent = 'Bitte eine Menge eingeben.');
  const time = $('#ft').value;
  if (!time) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  const day = form.entry ? form.entry.day : ctx.day;
  await api('entries/' + form.id, 'PUT', { day, time, slot: $('#fs').value, product_id: form.productId, amount, unit, portion });
  closeDialog();
  await render();
  toast(form.entry ? 'Gespeichert' : `${form.basis.name} eingetragen`);
});

// --- Quick entry: name and kcal, macros optional --------------------------------------------------
export function quickForm(entry = null) {
  form = { id: entry ? entry.id : newId(), entry, quick: true };
  const field = (id, label, value) => html`<label>${label}<input id="${id}" inputmode="decimal" autocomplete="off" value="${value == null ? '' : num(value)}"></label>`;
  openDialog(html`
    <h3>Schnelleintrag</h3>
    <label>Was?<input id="qn" maxlength="200" value="${entry?.name || ''}" placeholder="z. B. Stück Kuchen beim Bäcker"></label>
    <div class="grid2">${field('qk', 'kcal', entry?.kcal)}${field('qf', 'Fett (g)', entry?.fat)}${field('qc', 'Kohlenhydrate (g)', entry?.carbs)}${field('qp', 'Eiweiß (g)', entry?.protein)}</div>
    ${whenFields(entry ? entry.slot : ctx.slot, entry ? entry.time : ctx.day === today() ? nowTime() : defaultTime(ctx.slot))}
    <p class="err" id="fm" role="status"></p>
    <div class="actions sticky">
      ${entry ? html`<button class="btn danger" data-act="deleteEntry" data-id="${entry.id}">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveQuick">${entry ? 'Speichern' : 'Eintragen'}</button>
    </div>`);
  $('#qn').focus();
}
on('quickEntry', () => quickForm());

on('saveQuick', async () => {
  const value = (id) => { const v = $('#' + id).value.trim().replace(',', '.'); return v === '' ? null : Number(v); };
  const body = { name: $('#qn').value.trim(), kcal: value('qk'), fat: value('qf'), carbs: value('qc'), protein: value('qp') };
  if (!body.name || body.kcal == null) return ($('#fm').textContent = 'Bitte angeben, was es war, und die kcal.');
  if (Object.values(body).some((v) => Number.isNaN(v) || v < 0)) return ($('#fm').textContent = 'kcal und Nährwerte müssen Zahlen sein.');
  if (!$('#ft').value) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  await api('entries/' + form.id, 'PUT', { ...body, day: form.entry ? form.entry.day : ctx.day, time: $('#ft').value, slot: $('#fs').value });
  closeDialog();
  await render();
  toast(form.entry ? 'Gespeichert' : `${body.name} eingetragen`);
});

// Editing an entry from the diary; times: the person's slot times (for the time → slot rule).
export function editEntry(entry, times) {
  ctx = { ...ctx, day: entry.day, slot: entry.slot, times };
  return entry.basis ? amountForm({ entry }) : quickForm(entry);
}

on('deleteEntry', async (el) => {
  const id = el.dataset.id;
  await api('entries/' + id, 'DELETE');
  closeDialog();
  await render();
  toast('Eintrag gelöscht', { action: 'Rückgängig', run: () => api('entries/bulk', 'POST', { action: 'restore', ids: [id] }).then(render) });
});

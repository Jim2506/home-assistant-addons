// "Eintragen": the add dialog (Suche with recent items, Favoriten, Rezepte), the amount form for a product
// or an own recipe, and the quick entry. The amount form also edits an existing entry (opened from the
// diary). Entries get their id here (decision 0038), so sending one twice changes nothing.
// The recipe editor opens the same dialog to pick an ingredient (pick mode: no recipes, no quick entry).
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, render, state, toast } from '../core.js';
import { SLOTS, dayLabel, html, int, newId, num, nowTime, round, slotAt, slotName, today } from '../format.js';
import { icon } from '../icons.js';
import { LOOKUP_MS, MODEL_MS, SOURCE_NOTE, kcalText, productForm, productLabel, productThumb, scanDialog } from './products.js';

const SEARCH_DELAY = 250;
const MACRO_LABELS = [['fat', 'Fett'], ['carbs', 'KH'], ['protein', 'Eiweiß']];

// Where new entries go: the diary's day, the slot the dialog was opened for, the person's slot times.
// pick: in pick mode, gets the chosen product instead of the amount form; back: returns from pick mode.
let ctx = { day: today(), slot: 'morning', times: { noon_from: '11:00', evening_from: '15:00' }, llm: false, pick: null, back: null };
let tab = 'search';
let query = '';
let searchTimer = null;
let offResults = null; // Open Food Facts results for the current query, null = not searched there
let recent = {}; // "p<id>" / "r<id>" -> recently entered product or recipe with its last amount, for "+"

const macroLine = (v) => html`${MACRO_LABELS.map(([k, label], i) => html`${i ? ' · ' : ''}${label} ${v[k] == null ? '–' : num(Math.round(v[k] * 10) / 10)}`)}`;
// "150 g", "2 Scheibe (80 g)"; without grams when they aren't known (recent items).
export const amountText = (e) => {
  if (e.amount == null) return 'Schnelleintrag';
  const unit = { g: 'g', ml: 'ml', piece: 'Stück', package: 'Packung', portion: e.portion }[e.unit];
  return `${num(e.amount)} ${unit}${e.unit === 'g' || e.unit === 'ml' || e.grams == null ? '' : ` (${num(Math.round(e.grams))} g)`}`;
};
export const recipeNote = (r) => `${int(r.per_portion.kcal)} kcal / Portion${r.mine ? '' : ` · von ${r.owner.name}`}`;

// --- Add dialog ---------------------------------------------------------------------------------
// times: { noon_from, evening_from } of the person; slot: null = by the current time.
export async function addDialog({ day, slot, times, pick = null, back = null }) {
  const profile = await api('profile');
  ctx = { day, slot: slot || slotAt(day === today() ? nowTime() : '12:00', times), times, llm: profile.llm, pick, back };
  tab = 'search';
  query = '';
  offResults = null;
  openDialog(html`
    <div class="dlg-hd">
      ${pick ? html`<button class="icon-btn" data-act="pickBack" aria-label="Zurück">${icon('back')}</button><h3>Zutat hinzufügen</h3>`
        : html`<h3>${slotName(ctx.slot)} eintragen</h3>`}
      ${pick ? '' : html`<button class="icon-btn" data-act="closeDialog" aria-label="Schließen">${icon('close')}</button>`}</div>
    <div class="chips tabs" role="tablist">
      <button class="chip on" role="tab" data-act="addTab" data-tab="search">${icon('search')}Suche</button>
      <button class="chip" role="tab" data-act="addTab" data-tab="fav">${icon('star')}Favoriten</button>
      ${pick ? '' : html`<button class="chip" role="tab" data-act="addTab" data-tab="recipes">${icon('cook')}Rezepte</button>`}
    </div>
    <div class="input-row add-search">
      <div class="search">${icon('search')}<input id="aq" type="search" placeholder="${pick ? 'Produkt suchen …' : 'Lebensmittel suchen …'}" autocomplete="off" data-input="addSearch" data-enter="addSearchNow"></div>
      <button class="icon-btn" data-act="addScan" title="Strichcode scannen" aria-label="Strichcode scannen">${icon('barcode')}</button>
    </div>
    <div id="ar"></div>
    ${pick ? '' : html`<div class="pad-actions"><button class="btn secondary" data-act="quickEntry">${icon('quick')}Schnelleintrag (nur kcal)</button></div>`}`, { cls: 'add' });
  return showResults();
}

on('pickBack', () => ctx.back());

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

// A product or (with recipe: true) an own recipe; again: label of the "+" that enters it again.
const itemRow = (p, { act = 'pickProduct', extra = '', again = null } = {}) => {
  const key = (p.recipe ? 'r' : 'p') + p.id;
  if (again) recent[key] = p;
  const note = extra || (p.recipe ? recipeNote(p) : `${kcalText(p)}${p.source === 'estimate' ? ' · geschätzt' : ''}`);
  return html`
  <div class="row product">
    <button class="pick" data-act="${p.recipe ? 'pickRecipe' : act}" data-id="${p.id}">${productThumb(p)}
      <span>${productLabel(p)}<small class="note">${note}</small></span></button>
    ${again ? html`<button class="icon-btn" data-act="enterAgain" data-key="${key}" title="${again}" aria-label="${again}">${icon('plus')}</button>` : ''}
  </div>`;
};

const matches = (words, ...texts) => texts.join(' ').toLowerCase().includes(words.toLowerCase());

async function showResults() {
  const box = $('#ar');
  if (!box) return;
  recent = {};
  const words = query.trim();
  if (tab === 'fav') {
    const [favs, recipes] = await Promise.all([api('favorites'), ctx.pick ? [] : api('recipes')]);
    const shown = [...recipes.filter((r) => r.favorite), ...favs].filter((p) => !words || matches(words, p.name, p.brand || ''));
    box.innerHTML = String(shown.length ? html`<div class="list">${shown.map((p) => itemRow(p))}</div>`
      : html`<p class="empty">${words ? 'Kein Favorit gefunden.' : 'Noch keine Favoriten. Beim Eintragen mit dem Stern merken.'}</p>`);
    return;
  }
  if (tab === 'recipes') {
    const recipes = await api('recipes?q=' + encodeURIComponent(words));
    box.innerHTML = String(recipes.length ? html`<div class="list">${recipes.map((r) => itemRow(r))}</div>`
      : html`<p class="empty">${words ? 'Kein Rezept gefunden.' : 'Noch keine Rezepte. Unter „Rezepte“ lassen sich eigene anlegen, z. B. „Milch mit Proteinpulver“.'}</p>`);
    return;
  }
  if (!words) {
    const { entered, searched } = await api('recent?slot=' + ctx.slot);
    const again = ctx.pick ? [] : entered;
    box.innerHTML = String(html`
      ${again.length ? html`<h4>Kürzlich eingetragen · ${slotName(ctx.slot)}</h4><div class="list">${again.map((p) => itemRow(p, {
        extra: amountText({ amount: p.last_amount, unit: p.last_unit, portion: p.last_portion }),
        again: 'Noch einmal eintragen' }))}</div>` : ''}
      ${searched.length ? html`<h4>Zuletzt gesucht</h4><div class="list">${searched.map((p) => itemRow(p))}</div>` : ''}
      ${!again.length && !searched.length ? html`<p class="empty">Suche ein Lebensmittel oder scanne einen Strichcode.</p>` : ''}`);
    return;
  }
  const [own, recipes] = await Promise.all([api('products?q=' + encodeURIComponent(words)),
    ctx.pick ? [] : api('recipes?q=' + encodeURIComponent(words))]);
  if (query.trim() !== words) return; // typed on meanwhile
  const found = [...recipes, ...own];
  box.innerHTML = String(html`
    ${found.length ? html`<div class="list">${found.map((p) => itemRow(p, { act: 'pickSearched' }))}</div>` : html`<p class="empty">Nichts Eigenes gefunden.</p>`}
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

// A product was chosen: the amount form, or in pick mode back to the recipe editor.
const chosen = (product) => (ctx.pick ? ctx.pick(product) : amountForm({ product }));

on('pickOff', async (el) => {
  el.disabled = true;
  const product = await api('products/off', 'POST', { ean: el.dataset.ean }, { timeout: LOOKUP_MS });
  await api('searched', 'POST', { product_id: product.id });
  return chosen(product);
});

on('estimateFood', async (el) => {
  el.disabled = true;
  el.lastChild.textContent = 'Werte werden geschätzt …';
  try {
    const { draft } = await api('products/estimate', 'POST', { name: query.trim() }, { timeout: MODEL_MS });
    productForm(draft, null, chosen);
  } catch (e) {
    el.remove();
    throw e;
  }
});

on('pickProduct', async (el) => chosen(await api('products/' + el.dataset.id)));
on('pickSearched', async (el) => {
  await api('searched', 'POST', { product_id: Number(el.dataset.id) });
  return chosen(await api('products/' + el.dataset.id));
});
on('pickRecipe', async (el) => amountForm({ recipe: await api('recipes/' + el.dataset.id) }));
on('addScan', () => scanDialog(chosen));

// "+" on a recent item: the same amount again, now, without a dialog.
on('enterAgain', async (el) => {
  const p = recent[el.dataset.key];
  const id = newId();
  const time = ctx.day === today() ? nowTime() : defaultTime(ctx.slot);
  await api('entries/' + id, 'PUT', { day: ctx.day, time, slot: ctx.slot, [p.recipe ? 'recipe_id' : 'product_id']: p.id,
    amount: p.last_amount, unit: p.last_unit, portion: p.last_portion });
  el.disabled = true;
  await render();
  toast(`${p.name} eingetragen`, { action: 'Rückgängig', run: () => api('entries/' + id, 'DELETE').then(render) });
});

// A time inside the slot, for entries on other days than today.
const defaultTime = (slot) => ({ morning: '08:00', noon: '12:30', evening: '19:00' })[slot];

// --- Amount form --------------------------------------------------------------------------------
// New entry: { product } or { recipe }. Existing entry: { entry } (values from its copy, entry.basis).
let form = null; // { id, basis, entry, productId, recipeId, favorite }

// [key, label, grams per unit]; recipes have g and their portion, no ml.
export function unitOptions(basis, recipe = false) {
  const opts = recipe ? [['g', 'g', 1]] : [['g', 'g', 1], ['ml', 'ml', 1]];
  for (const x of basis.portions || []) opts.push([`portion:${x.name}`, `${x.name} (${num(x.grams)} g)`, x.grams]);
  if (basis.piece_grams) opts.push(['piece', `Stück (${num(basis.piece_grams)} g)`, basis.piece_grams]);
  if (basis.package_grams) opts.push(['package', `Packung (${num(basis.package_grams)} g)`, basis.package_grams]);
  return opts;
}

// Entering a recipe from the Rezepte page: into the day shown in the diary, the slot by the time.
export async function enterRecipe(recipe) {
  const profile = await api('profile');
  ctx = { ...ctx, day: state.day, slot: slotAt(state.day === today() ? nowTime() : '12:00', profile), times: profile, pick: null, back: null };
  return amountForm({ recipe });
}

export function amountForm({ product = null, recipe = null, entry = null }) {
  const item = product || recipe;
  const basis = entry ? entry.basis : recipe ? recipe.basis : product;
  const isRecipe = entry ? !!entry.recipe_id : !!recipe;
  const isNew = !entry;
  const last = item && item.last_amount != null ? { amount: item.last_amount, unit: item.last_unit, portion: item.last_portion } : null;
  const current = entry || last || { amount: basis.portions?.length ? 1 : 100, unit: basis.portions?.length ? 'portion' : 'g', portion: basis.portions?.[0]?.name };
  const unitKey = current.unit === 'portion' ? `portion:${current.portion}` : current.unit;
  const time = entry ? entry.time : ctx.day === today() ? nowTime() : defaultTime(ctx.slot);
  form = {
    id: entry ? entry.id : newId(), basis, entry, isRecipe, favorite: !!item?.favorite,
    productId: entry ? entry.product_id : product?.id ?? null, recipeId: entry ? entry.recipe_id : recipe?.id ?? null,
  };
  const p = entry ? { name: entry.name, brand: entry.brand, image: entry.image } : item;
  form.name = p.name;
  const favId = form.productId ?? form.recipeId;
  const about = recipe ? html`${int(recipe.per_portion.kcal)} kcal pro Portion (${num(recipe.portion_grams)} g)${recipe.mine ? '' : ` · von ${recipe.owner.name}`}`
    : isRecipe ? 'Eigenes Rezept' : html`${kcalText(basis)}${basis.source ? ` · ${SOURCE_NOTE[basis.source] || ''}` : ''}`;
  openDialog(html`
    <div class="dlg-hd">${productThumb(p)}<h3>${productLabel(p)}</h3>
      ${favId != null && !entry ? html`<button class="icon-btn ${form.favorite ? 'on' : ''}" id="fav" data-act="toggleFavorite" aria-pressed="${form.favorite}"
        title="Favorit" aria-label="Favorit">${icon(form.favorite ? 'star' : 'starOutline')}</button>` : ''}</div>
    <small class="mut">${about}</small>
    ${isNew && ctx.day !== today() ? html`<p class="mut small-print">Für ${dayLabel(ctx.day)}</p>` : ''}
    <div class="two amount">
      <label>Menge<input id="fa" inputmode="decimal" autocomplete="off" value="${num(current.amount)}" data-input="amountChanged" data-enter="saveEntry"></label>
      <label>Einheit<select id="fu" data-change="amountChanged">${unitOptions(basis, isRecipe).map(([k, label]) => html`<option value="${k}" ${k === unitKey ? html`selected` : ''}>${label}</option>`)}</select></label>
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
  const per = unitOptions(form.basis, form.isRecipe).find(([k]) => k === $('#fu').value)?.[2];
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
  await api(form.recipeId != null ? `recipes/${form.recipeId}/favorite` : 'favorites/' + form.productId, form.favorite ? 'PUT' : 'DELETE');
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
  await api('entries/' + form.id, 'PUT', { day, time, slot: $('#fs').value, product_id: form.productId, recipe_id: form.recipeId, amount, unit, portion });
  closeDialog();
  await render();
  toast(form.entry ? 'Gespeichert' : `${form.name} eingetragen${state.tab === 'diary' ? '' : ` · ${dayLabel(day)}`}`);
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
  ctx = { ...ctx, day: entry.day, slot: entry.slot, times, pick: null, back: null };
  return entry.basis ? amountForm({ entry }) : quickForm(entry);
}

on('deleteEntry', async (el) => {
  const id = el.dataset.id;
  await api('entries/' + id, 'DELETE');
  closeDialog();
  await render();
  toast('Eintrag gelöscht', { action: 'Rückgängig', run: () => api('entries/bulk', 'POST', { action: 'restore', ids: [id] }).then(render) });
});

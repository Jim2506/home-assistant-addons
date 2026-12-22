// "Eintragen": the add dialog (Suche with recent items, Favoriten, Rezepte), the amount form for a product
// or an own recipe, and the quick entry. The amount form also edits an existing entry (opened from the
// diary). Entries get their id here (decision 0038), so sending one twice changes nothing.
// The recipe editor opens the same dialog to pick an ingredient (pick mode: no recipes, no quick entry).
// Offline (decision 0041) search, favourites, recipes and recent items come from the copy on the phone,
// entries are queued, and an unknown barcode is parked with its amount.
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, render, state, toast } from '../core.js';
import { SLOTS, dayLabel, html, int, newId, num, nowTime, round, slotAt, slotName, today } from '../format.js';
import { icon } from '../icons.js';
import { basisOf, cached, change, copyOf, entry as entryNow, entryOf, isOnline, park, profile, searchCopy } from '../store.js';
import { LOOKUP_MS, MODEL_MS, SOURCE_NOTE, kcalText, productForm, productLabel, productThumb, scanDialog } from './products.js';
import { decimal, ingredientRow, rowField } from '../recipe-form.js';

const SEARCH_DELAY = 250;
// Open Food Facts is searched by itself (decision 0079) once typing has paused this long, when fewer than OFF_FEW
// own products and BLS foods match and the words have at least OFF_MIN_CHARS letters; its limits allow only a few
// searches a minute.
const OFF_DELAY = 1200;
const OFF_FEW = 5;
const OFF_MIN_CHARS = 3;
const MACRO_LABELS = [['fat', 'Fett'], ['carbs', 'KH'], ['protein', 'Eiweiß']];

// Where new entries go: the diary's day, the slot the dialog was opened for, the person's slot times.
// pick: in pick mode, gets the chosen product instead of the amount form; back: returns from pick mode.
let ctx = { day: today(), slot: 'morning', times: { noon_from: '11:00', evening_from: '15:00' }, llm: false, pick: null, back: null };
let tab = 'search';
let query = '';
let searchTimer = null;
let offTimer = null;
let offResults = null; // Open Food Facts results for the current query, null = not searched there
let offState = ''; // '' | 'waiting' (searching by itself soon or now) | 'failed' (with the reason in offError)
let offError = '';
let ownEans = new Set(); // EANs of the own products shown: Open Food Facts doesn't show them twice
let recent = {}; // "p<id>" / "r<id>" -> recently entered product or recipe with its last amount, for "+"

const macroLine = (v) => html`${MACRO_LABELS.map(([k, label], i) => html`${i ? ' · ' : ''}${label} ${v[k] == null ? '–' : num(Math.round(v[k] * 10) / 10)}`)}`;
// "150 g", "2 Packungen", "2 × Scheibe (80 g)" (a portion's name has no plural); without grams when they
// aren't known (recent items).
export const amountText = (e) => {
  if (e.amount == null) return 'Schnelleintrag';
  const amount = e.unit === 'portion' ? `${num(e.amount)} × ${e.portion}`
    : `${num(e.amount)} ${{ g: 'g', ml: 'ml', piece: 'Stück', package: e.amount === 1 ? 'Packung' : 'Packungen' }[e.unit]}`;
  return `${amount}${e.unit === 'g' || e.unit === 'ml' || e.grams == null ? '' : ` (${num(Math.round(e.grams))} g)`}`;
};
export const recipeNote = (r) => `${int(r.per_portion.kcal)} kcal / Portion${r.planner ? ' · aus dem Essensplaner' : r.mine ? '' : ` · von ${r.owner.name}`}`;

// --- Add dialog ---------------------------------------------------------------------------------
// times: { noon_from, evening_from } of the person; slot: null = by the current time.
export async function addDialog({ day, slot, times, pick = null, back = null }) {
  const me = await profile().catch(() => copyOf('profile', {}));
  ctx = { day, slot: slot || slotAt(day === today() ? nowTime() : '12:00', times), times, llm: !!me.llm, pick, back };
  tab = 'search';
  query = '';
  offResults = null;
  offState = '';
  clearTimeout(offTimer);
  openDialog(html`
    <div class="dlg-hd">
      ${pick ? html`<button class="icon-btn" data-act="pickBack" aria-label="Zurück">${icon('back')}</button><h3>Zutat hinzufügen</h3>`
        : html`<h3>${slotName(ctx.slot)} eintragen</h3>`}
      ${pick ? '' : html`<button class="icon-btn" data-act="closeDialog" aria-label="Schließen">${icon('close')}</button>`}</div>
    <div class="chips tabs" role="tablist" aria-label="Auswahl">
      <button class="chip on" role="tab" aria-selected="true" aria-controls="ar" data-act="addTab" data-tab="search">${icon('search')}Suche</button>
      <button class="chip" role="tab" aria-selected="false" aria-controls="ar" data-act="addTab" data-tab="fav">${icon('star')}Favoriten</button>
      ${pick ? '' : html`<button class="chip" role="tab" aria-selected="false" aria-controls="ar" data-act="addTab" data-tab="recipes">${icon('cook')}Rezepte</button>`}
    </div>
    <div class="input-row add-search">
      <div class="search">${icon('search')}<input id="aq" type="search" aria-label="${pick ? 'Produkt suchen' : 'Lebensmittel suchen'}" placeholder="${pick ? 'Produkt suchen …' : 'Lebensmittel suchen …'}" enterkeyhint="search" autocomplete="off" data-input="addSearch" data-enter="addSearchNow"></div>
      <button class="icon-btn" data-act="addScan" title="Strichcode scannen" aria-label="Strichcode scannen">${icon('barcode')}</button>
    </div>
    <div id="ar" role="tabpanel"></div>
    ${pick ? '' : html`<div class="pad-actions"><button class="btn secondary" data-act="quickEntry">${icon('quick')}Schnelleintrag (nur kcal)</button></div>`}`, { cls: 'add' });
  return showResults();
}

on('pickBack', () => ctx.back());

on('addTab', (el) => {
  tab = el.dataset.tab;
  document.querySelectorAll('.tabs .chip').forEach((b) => {
    b.classList.toggle('on', b === el);
    b.setAttribute('aria-selected', String(b === el)); // review FE-7
  });
  return showResults();
});

on('addSearch', (el) => {
  query = el.value;
  offResults = null;
  offState = '';
  clearTimeout(offTimer);
  clearTimeout(searchTimer);
  searchTimer = setTimeout(showResults, SEARCH_DELAY);
});
on('addSearchNow', () => { clearTimeout(searchTimer); return showResults(); });

// A product, an own recipe (recipe: true) or an Essensplaner recipe (planner: true); again: label of the
// "+" that enters it again.
const itemRow = (p, { act = 'pickProduct', extra = '', again = null } = {}) => {
  const key = (p.planner ? 'e' : p.recipe ? 'r' : 'p') + p.id;
  if (again) recent[key] = p;
  const note = extra || (p.recipe || p.planner ? recipeNote(p)
    : `${kcalText(p)}${p.source === 'estimate' ? ' · geschätzt' : p.source === 'generic' ? ' · allgemein' : ''}`);
  return html`
  <div class="row product">
    <button class="pick" data-act="${p.planner ? 'pickPlanner' : p.recipe ? 'pickRecipe' : act}" data-id="${p.id}">${productThumb(p)}
      <span>${productLabel(p)}<small class="note">${note}</small></span></button>
    ${again ? html`<button class="icon-btn" data-act="enterAgain" data-key="${key}" title="${again}" aria-label="${again}">${icon('plus')}</button>` : ''}
  </div>`;
};

const matches = (words, ...texts) => texts.join(' ').toLowerCase().includes(words.toLowerCase());

// Own products matching words: from Home Assistant, offline from the copy on the phone.
async function searchProducts(words) {
  if (isOnline()) {
    try {
      return await api('products?q=' + encodeURIComponent(words));
    } catch (e) {
      if (!e.offline) throw e;
    }
  }
  return searchCopy(copyOf('products', []), words).slice(0, 30);
}
// Foods of the Bundeslebensmittelschlüssel (decision 0080): searched in Home Assistant when fewer than OFF_FEW own
// products match (else more words narrow the search), none without connection.
async function searchBls(words, own) {
  if (!isOnline() || words.length < 2 || own.length >= OFF_FEW) return [];
  try {
    return await api('products/bls?text=' + encodeURIComponent(words));
  } catch (e) {
    if (!e.offline) throw e;
    return [];
  }
}
const recipesMatching = async (words) => (await cached('recipes')).filter((r) => !words || searchCopy([r], words).length);
// The Essensplaner's recipes (decision 0042); none without it.
const plannerMatching = async (words) => (await cached('planner/recipes').catch(() => [])).filter((r) => !words || searchCopy([r], words).length);
// A product or recipe by id: from Home Assistant, offline from the copy.
async function fetchOr(path, list, id) {
  const copy = () => copyOf(list, []).find((x) => String(x.id) === String(id));
  if (!isOnline() && copy()) return copy();
  try {
    return await api(path);
  } catch (e) {
    if (!e.offline || !copy()) throw e;
    return copy();
  }
}
const remember = (id) => api('searched', 'POST', { product_id: Number(id) }).catch(() => {}); // only a convenience

// Each showResults() call counts; an answer for an older one (another tab tapped, typed on) is dropped,
// so a slow answer can't fill the list under the wrong tab (review 2026-12-22 FE-6).
let shownSeq = 0;

async function showResults() {
  const box = $('#ar');
  if (!box) return;
  recent = {};
  const words = query.trim();
  const seq = ++shownSeq;
  const stale = () => seq !== shownSeq;
  if (tab === 'fav') {
    const [favs, recipes] = await Promise.all([cached('favorites'), ctx.pick ? [] : cached('recipes')]);
    if (stale()) return;
    const shown = [...recipes.filter((r) => r.favorite), ...favs].filter((p) => !words || matches(words, p.name, p.brand || ''));
    box.innerHTML = String(shown.length ? html`<div class="list">${shown.map((p) => itemRow(p))}</div>`
      : html`<p class="empty">${words ? 'Kein Favorit gefunden.' : 'Noch keine Favoriten. Beim Eintragen mit dem Stern merken.'}</p>`);
    return;
  }
  if (tab === 'recipes') {
    const [recipes, planner] = await Promise.all([recipesMatching(words), plannerMatching(words)]);
    if (stale()) return;
    if (planner.length) {
      box.innerHTML = String(html`${recipes.length ? html`<div class="list">${recipes.map((r) => itemRow(r))}</div>` : ''}
        <h4>Aus dem Essensplaner</h4><div class="list">${planner.map((r) => itemRow(r))}</div>`);
      return;
    }
    box.innerHTML = String(recipes.length ? html`<div class="list">${recipes.map((r) => itemRow(r))}</div>`
      : html`<p class="empty">${words ? 'Kein Rezept gefunden.' : 'Noch keine Rezepte. Unter „Rezepte“ lassen sich eigene anlegen, z. B. „Milch mit Proteinpulver“.'}</p>`);
    return;
  }
  if (!words) {
    const { entered, searched } = await cached('recent?slot=' + ctx.slot);
    if (stale()) return;
    const again = ctx.pick ? [] : entered;
    box.innerHTML = String(html`
      ${again.length ? html`<h4>Kürzlich eingetragen · ${slotName(ctx.slot)}</h4><div class="list">${again.map((p) => itemRow(p, {
        extra: amountText({ amount: p.last_amount, unit: p.last_unit, portion: p.last_portion }),
        again: 'Noch einmal eintragen' }))}</div>` : ''}
      ${searched.length ? html`<h4>Zuletzt gesucht</h4><div class="list">${searched.map((p) => itemRow(p))}</div>` : ''}
      ${!again.length && !searched.length ? html`<p class="empty">Suche ein Lebensmittel oder scanne einen Strichcode.</p>` : ''}`);
    return;
  }
  const [own, recipes, planner] = await Promise.all([searchProducts(words), ctx.pick ? [] : recipesMatching(words),
    ctx.pick ? [] : plannerMatching(words)]);
  const bls = await searchBls(words, own);
  if (stale() || query.trim() !== words) return; // typed on or another tab meanwhile
  const found = [...recipes, ...planner, ...own];
  ownEans = new Set(own.map((p) => p.ean).filter(Boolean));
  const auto = isOnline() && offResults == null && own.length + bls.length < OFF_FEW && words.replace(/\s/g, '').length >= OFF_MIN_CHARS;
  if (auto) {
    offState = 'waiting';
    offTimer = setTimeout(() => searchOff(words, true), OFF_DELAY);
  }
  box.innerHTML = String(html`
    ${found.length ? html`<div class="list">${found.map((p) => itemRow(p, { act: 'pickSearched' }))}</div>`
      : auto || bls.length ? '' : html`<p class="empty">Nichts Eigenes gefunden.</p>`}
    ${bls.length ? html`<h4>Bundeslebensmittelschlüssel</h4><div class="list" id="bls">${bls.map((d) => html`
      <button class="row product" data-act="pickBls" data-code="${d.bls_code}">${productThumb(d)}
        <span>${productLabel(d)}<small class="note">${kcalText(d)} · allgemein</small></span></button>`)}</div>` : ''}
    ${isOnline() ? '' : html`<p class="mut small-print">Ohne Verbindung: nur Produkte und Rezepte, die schon auf dem Handy sind.</p>`}
    <div id="off">${offRows()}</div>
    ${ctx.llm ? html`<div class="search-more"><button class="chip" data-act="estimateFood">${icon('idea')}„${words}“ allgemein schätzen</button></div>` : ''}`);
}

// Open Food Facts below the own products (decision 0079): searched by itself after a pause, else on a tap.
async function searchOff(words, auto = false) {
  if (query.trim() !== words || (auto && !$('#off'))) return; // typed on, or the dialog is closed
  offState = 'waiting';
  if ($('#off')) $('#off').innerHTML = String(offRows());
  try {
    const found = await api(`products/off?text=${encodeURIComponent(words)}${auto ? '&auto=1' : ''}`, 'GET', undefined, { timeout: LOOKUP_MS });
    if (query.trim() !== words) return;
    offResults = found.filter((d) => !ownEans.has(d.ean));
    offState = '';
  } catch (e) {
    if (query.trim() !== words) return;
    if (e.offline) {
      offState = ''; // no endless "Suche …" (review FE-10); offRows() shows nothing offline
      if ($('#off')) $('#off').innerHTML = String(offRows());
      throw e;
    }
    offState = 'failed';
    offError = e.status === 429 ? 'Open Food Facts: gerade zu viele Suchen.' : e.message;
  }
  if ($('#off')) $('#off').innerHTML = String(offRows());
}

function offRows() {
  if (!isOnline()) return '';
  if (offState === 'waiting') return html`<p class="mut small-print off-wait">${icon('pending')}Suche bei Open Food Facts …</p>`;
  const again = html`<div class="search-more"><button class="chip" data-act="searchOff">${icon('search')}Bei Open Food Facts suchen</button></div>`;
  if (offState === 'failed') return html`<p class="mut small-print">${offError}</p>${again}`;
  if (offResults == null) return again;
  if (!offResults.length) return html`<p class="empty">Open Food Facts kennt dazu nichts mit Nährwerten.</p>`;
  return html`<h4>Open Food Facts</h4><div class="list">${offResults.map((d) => html`
    <button class="row product" data-act="pickOff" data-ean="${d.ean}">
      ${d.thumb_url ? html`<img src="${d.thumb_url}" alt="" loading="lazy">` : productThumb(d)}
      <span>${productLabel(d)}<small class="note">${kcalText(d)}${d.quantity ? ` · ${d.quantity}` : ''}</small></span></button>`)}</div>`;
}

on('searchOff', () => {
  clearTimeout(offTimer);
  return searchOff(query.trim());
});

// A product was chosen: the amount form, or in pick mode back to the recipe editor.
const chosen = (product) => (ctx.pick ? ctx.pick(product) : amountForm({ product }));

on('pickOff', async (el) => {
  el.disabled = true;
  const product = await api('products/off', 'POST', { ean: el.dataset.ean }, { timeout: LOOKUP_MS });
  remember(product.id);
  return chosen(product);
});

// A food of the Bundeslebensmittelschlüssel becomes a product (decision 0080), then as any product.
on('pickBls', async (el) => {
  el.disabled = true;
  const product = await api('products/bls', 'POST', { code: el.dataset.code });
  remember(product.id);
  return chosen(product);
});

on('estimateFood', async (el) => {
  el.disabled = true;
  el.lastChild.textContent = 'Werte werden geschätzt …';
  try {
    const { draft } = await api('products/estimate', 'POST', { name: query.trim() }, { timeout: MODEL_MS });
    productForm(draft, { onSaved: chosen });
  } catch (e) {
    el.remove();
    throw e;
  }
});

on('pickProduct', async (el) => chosen(await fetchOr('products/' + el.dataset.id, 'products', el.dataset.id)));
on('pickSearched', async (el) => {
  remember(el.dataset.id);
  return chosen(await fetchOr('products/' + el.dataset.id, 'products', el.dataset.id));
});
on('pickRecipe', async (el) => amountForm({ recipe: await fetchOr('recipes/' + el.dataset.id, 'recipes', el.dataset.id) }));
on('pickPlanner', async (el) => amountForm({ recipe: await fetchOr('planner/recipes/' + el.dataset.id, 'planner/recipes', el.dataset.id) }));
on('addScan', () => scanDialog({ onProduct: chosen, onUnknownOffline: ctx.pick ? null : parkDialog }));

// --- Unknown barcode while offline ----------------------------------------------------------------
let parkEan = null;
function parkDialog(ean) {
  parkEan = ean;
  openDialog(html`
    <h3>Unbekanntes Produkt</h3>
    <p class="mut">EAN ${ean} ist nicht auf dem Handy, und ohne Verbindung lässt es sich nicht nachschlagen. Die Menge wird gemerkt; sobald Home Assistant erreichbar ist, wird das Produkt bei Open Food Facts gesucht und eingetragen.</p>
    <label>Menge (g)<input enterkeyhint="done" id="pa" inputmode="decimal" autocomplete="off" value="100" data-enter="parkEntry"></label>
    ${whenFields(ctx.slot, ctx.day === today() ? nowTime() : defaultTime(ctx.slot))}
    <p class="err" id="fm" role="status"></p>
    <div class="actions sticky">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="parkEntry">Merken</button>
    </div>`);
  $('#pa').select();
}
on('parkEntry', async () => {
  const amount = Number($('#pa').value.trim().replace(',', '.'));
  if (!(amount > 0)) return ($('#fm').textContent = 'Bitte eine Menge eingeben.');
  if (!$('#ft').value) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  park({ id: newId(), ean: parkEan, day: ctx.day, time: $('#ft').value, slot: $('#fs').value, amount, unknown: false });
  closeDialog();
  await render();
  toast('Gemerkt, wird mit Verbindung eingetragen');
});

// An entry (PUT), queued with its effect on the copy on the phone; undo deletes it.
function saveEntryOf(id, body, from) {
  change({ path: 'entries/' + id, method: 'PUT', body }, [{ set: entryOf(id, body, from) }]);
}
const deleteEntryNow = (id) => change({ path: 'entries/' + id, method: 'DELETE' }, [{ remove: id }]);

// "+" on a recent item: the same amount again, now, without a dialog.
on('enterAgain', async (el) => {
  const p = recent[el.dataset.key];
  const id = newId();
  const time = ctx.day === today() ? nowTime() : defaultTime(ctx.slot);
  const kind = p.planner ? 'planner_recipe_id' : p.recipe ? 'recipe_id' : 'product_id';
  saveEntryOf(id, { day: ctx.day, time, slot: ctx.slot, [kind]: p.id,
    amount: p.last_amount, unit: p.last_unit, portion: p.last_portion }, { ...p, basis: p.recipe || p.planner ? p.basis : basisOf(p) });
  el.disabled = true;
  await render();
  toast(`${p.name} eingetragen`, { action: 'Rückgängig', run: () => { deleteEntryNow(id); return render(); } });
});

// A time inside the slot, for entries on other days than today.
const defaultTime = (slot) => ({ morning: '08:00', noon: '12:30', evening: '19:00' })[slot];

// --- Amount form --------------------------------------------------------------------------------
// New entry: { product } or { recipe }. Existing entry: { entry } (values from its copy, entry.basis).
let form = null; // { id, basis, entry, productId, recipeId, favorite }

// [key, label, grams per unit]; recipes have g and their portion, no ml; an Essensplaner recipe only portions.
export function unitOptions(basis, recipe = false) {
  if (basis.per_portion) return [['portion:' + basis.portions[0].name, basis.portions[0].name, basis.portions[0].grams]];
  const opts = recipe ? [['g', 'g', 1]] : [['g', 'g', 1], ['ml', 'ml', 1]];
  for (const x of basis.portions || []) opts.push([`portion:${x.name}`, `${x.name} (${num(x.grams)} g)`, x.grams]);
  if (basis.piece_grams) opts.push(['piece', `Stück (${num(basis.piece_grams)} g)`, basis.piece_grams]);
  if (basis.package_grams) opts.push(['package', `Packung (${num(basis.package_grams)} g)`, basis.package_grams]);
  return opts;
}

// Entering a recipe from the Rezepte page: into the day shown in the diary, the slot by the time.
async function fromRecipes() {
  const me = await profile().catch(() => copyOf('profile', { noon_from: '11:00', evening_from: '15:00' }));
  ctx = { ...ctx, day: state.day, slot: slotAt(state.day === today() ? nowTime() : '12:00', me), times: me, pick: null, back: null };
}
export async function enterRecipe(recipe) {
  await fromRecipes();
  return amountForm({ recipe });
}

// --- A recipe's ingredients one by one (decision 0076) ----------------------------------------------
// Each product becomes its own entry, with the amount as eaten this time (400 ml instead of 300); an
// item without product, or whose product was deleted, a quick entry with its values. The recipe stays.
let items = null; // the recipe's items, amounts for one portion

export async function enterItems(recipe) {
  await fromRecipes();
  const per = recipe.servings > 0 ? 1 / recipe.servings : 1;
  items = recipe.items.map((i) => ({ ...i, amount: Math.round(i.amount * per * 100) / 100 }));
  openDialog(html`
    <h3>${recipe.name}</h3>
    <p class="mut small-print">Die Zutaten für eine Portion, jede als eigener Eintrag. Ändere die Mengen, wie du es diesmal gegessen hast; das Rezept bleibt, wie es ist.</p>
    <div class="list" id="ii">${items.map((i, n) => ingredientRow({
      n, image: i.image, title: i.name, label: productLabel(i), amount: i.amount, acts: { input: 'itemsChanged', remove: 'leaveOutItem' },
      ...(i.quick ? { extra: html`<span class="mut">×</span>` } : { units: unitOptions(i.basis).map(([k, label]) => [k, label]), unit: i.unit === 'portion' ? `portion:${i.portion}` : i.unit }),
    }))}</div>
    <div class="values" id="iv"></div>
    ${whenFields(ctx.slot, ctx.day === today() ? nowTime() : defaultTime(ctx.slot))}
    <p class="err" id="fm" role="status"></p>
    <div class="actions sticky">
      <button class="btn secondary" data-act="backToRecipe">Abbrechen</button>
      <button class="btn" data-act="saveItems">Eintragen</button>
    </div>`);
  showItems();
}

// Values of each row still there: { i, row, amount, unit, portion, values } (values null without a valid amount).
function readItems() {
  return [...document.querySelectorAll('#ii .row.ingredient')].map((row) => {
    const i = items[Number(row.dataset.i)];
    const amount = decimal(rowField(row, 'ia'));
    if (i.quick) return { i, row, amount, values: amount > 0 ? Object.fromEntries(['kcal', 'protein', 'carbs', 'fat'].map((k) => [k, i.basis[k] == null ? null : i.basis[k] * amount])) : null };
    const key = rowField(row, 'iu');
    const [unit, portion] = key.split(/:(.*)/s);
    const per = unitOptions(i.basis).find(([k]) => k === key)?.[2];
    const grams = amount > 0 && per ? amount * per : null;
    return { i, row, amount, unit, portion: portion || null,
      values: grams == null ? null : Object.fromEntries(['kcal', 'protein', 'carbs', 'fat'].map((k) => [k, i.basis[k] == null ? null : (i.basis[k] * grams) / 100])) };
  });
}

function showItems() {
  const rows = readItems();
  for (const { row, values } of rows) row.querySelector('.note').textContent = values ? `${int(values.kcal)} kcal` : 'Bitte eine Menge eingeben.';
  const sum = Object.fromEntries(['kcal', 'protein', 'carbs', 'fat'].map((k) => [k, rows.reduce((s, r) => s + (r.values?.[k] || 0), 0)]));
  $('#iv').innerHTML = String(rows.length ? html`<b>${round(sum.kcal)} kcal</b><small>${macroLine(sum)} g</small>` : html`<span class="mut">Keine Zutat mehr übrig.</span>`);
}
on('itemsChanged', showItems);
on('leaveOutItem', (el) => {
  el.closest('.row').remove();
  showItems();
});

on('saveItems', async () => {
  const rows = readItems();
  if (!rows.length) return ($('#fm').textContent = 'Keine Zutat mehr übrig.');
  if (rows.some((r) => !r.values)) return ($('#fm').textContent = 'Bitte bei jeder Zutat eine Menge eingeben.');
  const time = $('#ft').value;
  if (!time) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  const when = { day: ctx.day, time, slot: $('#fs').value };
  const ids = rows.map(({ i, amount, unit, portion, values }) => {
    const id = newId();
    if (i.product_id != null && !i.quick) {
      saveEntryOf(id, { ...when, product_id: i.product_id, amount, unit, portion }, { name: i.name, brand: i.brand, image: i.image, basis: basisOf(i.basis) });
    } else {
      saveEntryOf(id, { ...when, name: i.quick ? `${i.name}${amount === 1 ? '' : ` (${num(amount)} ×)`}` : i.name,
        ...Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v == null ? null : Math.round(v * 10) / 10])) }, null);
    }
    return id;
  });
  closeDialog();
  await render();
  toast(`${ids.length === 1 ? '1 Zutat' : `${ids.length} Zutaten`} eingetragen${state.tab === 'diary' ? '' : ` · ${dayLabel(ctx.day)}`}`, {
    action: 'Rückgängig', run: () => { ids.forEach(deleteEntryNow); return render(); },
  });
});

export function amountForm({ product = null, recipe = null, entry = null }) {
  const item = product || recipe;
  const basis = entry ? entry.basis : recipe ? recipe.basis : product;
  const isRecipe = entry ? !!entry.recipe_id : !!recipe;
  const isNew = !entry;
  const last = item && item.last_amount != null ? { amount: item.last_amount, unit: item.last_unit, portion: item.last_portion } : null;
  const current = entry || last || (basis.source === 'generic' && basis.piece_grams ? { amount: 1, unit: 'piece' } // "1 Apfel"
    : { amount: basis.portions?.length ? 1 : 100, unit: basis.portions?.length ? 'portion' : 'g', portion: basis.portions?.[0]?.name });
  const unitKey = current.unit === 'portion' ? `portion:${current.portion}` : current.unit;
  const time = entry ? entry.time : ctx.day === today() ? nowTime() : defaultTime(ctx.slot);
  form = {
    id: entry ? entry.id : newId(), basis, entry, isRecipe, favorite: !!item?.favorite,
    productId: entry ? entry.product_id : product?.id ?? null, recipeId: entry ? entry.recipe_id : recipe && !recipe.planner ? recipe.id : null,
    plannerId: entry ? entry.planner_recipe_id ?? null : recipe?.planner ? recipe.id : null,
  };
  const p = entry ? { name: entry.name, brand: entry.brand, image: entry.image } : item;
  form.name = p.name;
  form.from = { name: p.name, brand: p.brand, image: p.image, basis: basisOf(basis) };
  const favId = form.productId ?? form.recipeId;
  const about = recipe?.planner ? `${int(recipe.per_portion.kcal)} kcal pro Portion · aus dem Essensplaner${recipe.estimated ? ' (geschätzt)' : ''}`
    : recipe ? html`${int(recipe.per_portion.kcal)} kcal pro Portion${recipe.portion_grams ? ` (${num(recipe.portion_grams)} g)` : ''}${recipe.mine ? '' : ` · von ${recipe.owner.name}`}`
    : form.plannerId != null || basis.per_portion ? 'Aus dem Essensplaner' : isRecipe ? 'Eigenes Rezept' : html`${kcalText(basis)}${basis.source ? ` · ${SOURCE_NOTE[basis.source] || ''}` : ''}`;
  openDialog(html`
    <div class="dlg-hd">${productThumb(p)}<h3>${productLabel(p)}</h3>
      ${favId != null && !entry ? html`<button class="icon-btn ${form.favorite ? 'on' : ''}" id="fav" data-act="toggleFavorite" aria-pressed="${form.favorite}"
        title="Favorit" aria-label="Favorit">${icon(form.favorite ? 'star' : 'starOutline')}</button>` : ''}</div>
    <small class="mut">${about}</small>
    ${isNew && ctx.day !== today() ? html`<p class="mut small-print">Für ${dayLabel(ctx.day)}</p>` : ''}
    <div class="two amount">
      <label>Menge<input enterkeyhint="done" id="fa" inputmode="decimal" autocomplete="off" value="${num(current.amount)}" data-input="amountChanged" data-enter="saveEntry"></label>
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
  const { id, entry } = form;
  saveEntryOf(form.id, { day, time, slot: $('#fs').value, product_id: form.productId, recipe_id: form.recipeId,
    planner_recipe_id: form.plannerId, amount, unit, portion }, form.from);
  closeDialog();
  await render();
  if (entry) return toast('Gespeichert');
  toast(`${form.name} eingetragen${state.tab === 'diary' ? '' : ` · ${dayLabel(day)}`}`, {
    action: 'Rückgängig', run: () => { deleteEntryNow(id); return render(); },
  });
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
  saveEntryOf(form.id, { ...body, day: form.entry ? form.entry.day : ctx.day, time: $('#ft').value, slot: $('#fs').value }, null);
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
  const before = entryNow(id);
  deleteEntryNow(id);
  closeDialog();
  await render();
  toast('Eintrag gelöscht', { action: 'Rückgängig', run: () => {
    change({ path: 'entries/bulk', method: 'POST', body: { action: 'restore', ids: [id] } }, before ? [{ set: before }] : []);
    return render();
  } });
});

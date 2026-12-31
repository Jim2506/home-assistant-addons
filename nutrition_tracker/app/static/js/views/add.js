// "Eintragen": the add dialog (Suche with recent items, Favoriten, Rezepte), its search over own products, the
// Bundeslebensmittelschlüssel and Open Food Facts, and the unknown barcode parked offline. A pick opens the amount
// form (views/entry-form.js). The recipe editor opens the same dialog to pick an ingredient (pick mode: no recipes,
// no quick entry). Offline (decision 0041) search, favourites, recipes and recent items come from the copy on the
// phone, and an unknown barcode is parked with its amount.
import { api } from '../api.js';
import { $, choose, closeDialog, on, once, openDialog, render, renderChanged, segmented, sheetHeader, spinner, toastKept } from '../core.js';
import { html, newId, nowTime, slotAt, slotName, today } from '../format.js';
import { icon } from '../icons.js';
import { basisOf, cached, copyOf, isOnline, park, profile, searchCopy } from '../store.js';
import { LOOKUP_MS, MODEL_MS, kcalText, productForm, productLabel, productThumb, scanDialog } from './products.js';
import { decimal } from '../recipe-form.js';
import { amountForm, amountText, ctx, defaultTime, deleteEntryNow, recipeNote, saveEntryOf, unitOptions, whenFields } from './entry-form.js';

const SEARCH_DELAY = 250;
// Open Food Facts is searched by itself (decision 0079) once typing has paused this long, when fewer than OFF_FEW
// own products and BLS foods match and the words have at least OFF_MIN_CHARS letters; its limits allow only a few
// searches a minute.
const OFF_DELAY = 1200;
const OFF_FEW = 5;
const OFF_MIN_CHARS = 3;

let tab = 'search';
let query = '';
let searchTimer = null;
let offTimer = null;
let offResults = null; // Open Food Facts results for the current query, null = not searched there
let offState = ''; // '' | 'waiting' (searching by itself soon or now) | 'failed' (with the reason in offError)
let offError = '';
let ownEans = new Set(); // EANs of the own products shown: Open Food Facts doesn't show them twice
let recent = {}; // "p<id>" / "r<id>" -> recently entered product or recipe with its last amount, for "+"

// --- Add dialog ---------------------------------------------------------------------------------
// times: { noon_from, evening_from } of the person; slot: null = by the current time.
export async function addDialog({ day, slot, times, pick = null, back = null }) {
  const me = await profile().catch(() => copyOf('profile', {}));
  Object.assign(ctx, { day, slot: slot || slotAt(day === today() ? nowTime() : '12:00', times), times, llm: !!me.llm, pick, back });
  tab = 'search';
  query = '';
  offResults = null;
  offState = '';
  clearTimeout(offTimer);
  const tabs = [{ value: 'search', label: 'Suche', icon: 'search' }, { value: 'fav', label: 'Favoriten', icon: 'heart' },
    ...(pick ? [] : [{ value: 'recipes', label: 'Rezepte', icon: 'cook' }])];
  openDialog(html`
    ${pick ? sheetHeader({ title: 'Zutat hinzufügen', lead: html`<button class="icon-btn" data-act="pickBack" title="Zurück" aria-label="Zurück">${icon('back')}</button>`, close: false })
      : sheetHeader({ title: `${slotName(ctx.slot)} eintragen` })}
    ${segmented(tabs, { act: 'addTab', selected: 'search', label: 'Auswahl' })}
    <div class="input-row add-search">
      <div class="search">${icon('search')}<input id="aq" type="search" aria-label="${pick ? 'Produkt suchen' : 'Lebensmittel suchen'}" placeholder="${pick ? 'Produkt suchen …' : 'Lebensmittel suchen …'}" enterkeyhint="search" autocomplete="off" data-input="addSearch" data-enter="addSearchNow"></div>
      <button class="icon-btn" data-act="addScan" title="Strichcode scannen" aria-label="Strichcode scannen">${icon('barcode')}</button>
    </div>
    <div id="ar"></div>
    ${pick ? '' : html`<div class="pad-actions"><button class="btn secondary" data-act="quickEntry">${icon('quick')}Schnelleintrag (nur kcal)</button></div>`}`, { cls: 'add' });
  return showResults();
}

on('pickBack', () => ctx.back());

on('addTab', (el) => {
  tab = el.dataset.value;
  choose(el);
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
      : html`<p class="empty">${words ? 'Kein Favorit gefunden.' : 'Noch keine Favoriten. Beim Eintragen mit dem Herz merken.'}</p>`);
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
    // others: what was entered at the other meals (decision 0095); a copy saved by an older version has none.
    const { entered, others = [], searched } = await cached('recent?slot=' + ctx.slot);
    if (stale()) return;
    const againRow = (p) => itemRow(p, { extra: amountText({ amount: p.last_amount, unit: p.last_unit, portion: p.last_portion }),
      again: 'Noch einmal eintragen' });
    // Picking an ingredient: the products of both lists in one, without "+"; tapping one returns it.
    const picked = ctx.pick ? [...entered, ...others].filter((p) => !p.recipe && !p.planner) : [];
    const own = ctx.pick ? [] : entered;
    const rest = ctx.pick ? [] : others;
    box.innerHTML = String(html`
      ${picked.length ? html`<h4>Kürzlich eingetragen</h4><div class="list">${picked.map((p) => itemRow(p))}</div>` : ''}
      ${own.length ? html`<h4>Kürzlich eingetragen · ${slotName(ctx.slot)}</h4><div class="list">${own.map(againRow)}</div>` : ''}
      ${rest.length ? html`<h4>Kürzlich eingetragen · andere Mahlzeiten</h4><div class="list">${rest.map(againRow)}</div>` : ''}
      ${searched.length ? html`<h4>Zuletzt gesucht</h4><div class="list">${searched.map((p) => itemRow(p))}</div>` : ''}
      ${!picked.length && !own.length && !rest.length && !searched.length
        ? html`<p class="empty">Suche ein Lebensmittel oder scanne einen Strichcode.</p>` : ''}`);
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
  if (offState === 'waiting') return html`<p class="mut small-print off-wait">${spinner()}Suche bei Open Food Facts …</p>`;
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

// The row stays usable when the lookup fails (offline, an error): once() enables it again (review FE-10).
on('pickOff', (el) => once(el, async () => {
  const product = await api('products/off', 'POST', { ean: el.dataset.ean }, { timeout: LOOKUP_MS });
  remember(product.id);
  return chosen(product);
}));

// A food of the Bundeslebensmittelschlüssel becomes a product (decision 0080), then as any product.
on('pickBls', (el) => once(el, async () => {
  const product = await api('products/bls', 'POST', { code: el.dataset.code });
  remember(product.id);
  return chosen(product);
}));

on('estimateFood', async (el) => {
  el.disabled = true;
  el.querySelector('.i')?.replaceWith(document.createRange().createContextualFragment(String(spinner())));
  el.lastChild.textContent = 'Werte werden geschätzt …';
  try {
    const { draft } = await api('products/estimate', 'POST', { name: query.trim() }, { timeout: MODEL_MS });
    productForm(draft, { onSaved: chosen });
  } catch (e) {
    el.remove();
    throw e;
  }
});

const pickProduct = async (id) => chosen(await fetchOr('products/' + id, 'products', id));
const pickRecipe = async (id) => amountForm({ recipe: await fetchOr('recipes/' + id, 'recipes', id) });
on('pickProduct', (el) => pickProduct(el.dataset.id));
on('pickSearched', async (el) => {
  remember(el.dataset.id);
  return pickProduct(el.dataset.id);
});
on('pickRecipe', (el) => pickRecipe(el.dataset.id));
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
    ${whenFields(ctx.slot, ctx.day === today() ? nowTime() : defaultTime(ctx.slot, ctx.times))}
    <div class="actions sticky">
      <p class="err" id="fm" role="status"></p>
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="parkEntry">Merken</button>
    </div>`);
  $('#pa').select();
}
on('parkEntry', async () => {
  const amount = decimal($('#pa').value);
  if (!(amount > 0)) return ($('#fm').textContent = 'Bitte eine Menge eingeben.');
  if (!$('#ft').value) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  const id = newId();
  park({ id, ean: parkEan, day: ctx.day, time: $('#ft').value, slot: $('#fs').value, amount, unknown: false });
  closeDialog();
  await render();
  toastKept([id], 'Gemerkt, wird mit Verbindung eingetragen');
});

// "+" on a recent item: the same amount again, now, without a dialog. When the server would refuse that, the amount
// form opens as on a tap on the item: the item no longer has that unit (its portion deleted, its piece or package
// weight removed, BUG-083; a recipe in g that has no weight any more, BUG-102) or no kcal (BUG-096). An Essensplaner
// recipe always has both, its values come from that entry.
on('enterAgain', async (el) => {
  const p = recent[el.dataset.key];
  const basis = p.recipe || p.planner ? p.basis : basisOf(p);
  const unit = p.last_unit === 'portion' ? `portion:${p.last_portion}` : p.last_unit;
  if (basis.kcal == null || !unitOptions(basis, p.recipe).some(([k]) => k === unit)) {
    return once(el, () => (p.recipe ? pickRecipe(p.id) : pickProduct(p.id)));
  }
  const id = newId();
  const time = ctx.day === today() ? nowTime() : defaultTime(ctx.slot, ctx.times);
  const kind = p.planner ? 'planner_recipe_id' : p.recipe ? 'recipe_id' : 'product_id';
  const saved = saveEntryOf(id, { day: ctx.day, time, slot: ctx.slot, [kind]: p.id,
    amount: p.last_amount, unit: p.last_unit, portion: p.last_portion }, { ...p, basis });
  el.disabled = true;
  return renderChanged(saved, `${p.name} eingetragen`, { action: 'Rückgängig', run: () => { deleteEntryNow(id); return render(); } });
});

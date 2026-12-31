// The entry forms: the amount form for a product or an own recipe (also editing an existing entry, opened from
// the diary), a recipe's ingredients one by one, and the quick entry. Entries get their id here (decision 0038),
// so sending one twice changes nothing; offline (decision 0041) they are queued.
import { api } from '../api.js';
import { $, closeDialog, on, once, openDialog, render, renderChanged, sheetHeader, state, toast } from '../core.js';
import { SLOTS, dayLabel, html, int, newId, num, nowTime, round, slotAt, today } from '../format.js';
import { icon } from '../icons.js';
import { basisOf, change, copyOf, entry as entryNow, entryOf, profile, r1 } from '../store.js';
import { SOURCE_NOTE, kcalText, productForm, productLabel, productThumb } from './products.js';
import { decimal, ingredientRow, rowField } from '../recipe-form.js';

const MACRO_LABELS = [['fat', 'Fett'], ['carbs', 'KH'], ['protein', 'Eiweiß']];
const SHOWN = ['kcal', 'protein', 'carbs', 'fat'];
// What a form shows for an amount: the values the entry will have, rounded to tenths like its own (entryOf(), products.values_of
// on the server), and only then to whole kcal (BUG-163). grams: gramsOf(), or for something without weight 100 for one piece.
export const valuesOf = (basis, grams) => Object.fromEntries(SHOWN.map((k) => [k, basis[k] == null ? null : r1((basis[k] * grams) / 100)]));
export const sumOf = (list) => Object.fromEntries(SHOWN.map((k) => [k, r1(list.reduce((s, v) => s + (v?.[k] || 0), 0))]));

// Where new entries go: the diary's day, the slot the dialog was opened for, the person's slot times. Set by the
// add dialog, the Rezepte page and the diary (Object.assign: the other modules hold this object).
// pick: in pick mode, gets the chosen product instead of the amount form; back: returns from pick mode.
export const ctx = { day: today(), slot: 'morning', times: { noon_from: '11:00', evening_from: '15:00' }, llm: false, pick: null, back: null };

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

// A favourite is a heart (decision 0083); a star is the Essensplaner's rating.
export const favoriteButton = (act, on) => html`<button class="icon-btn fav ${on ? 'on' : ''}" data-act="${act}" aria-pressed="${on ? 'true' : 'false'}"
  title="Favorit" aria-label="Favorit">${icon(on ? 'heart' : 'heartOutline')}</button>`;

// An entry (PUT), queued with its effect on the copy on the phone; undo deletes it. Returns change()'s promise.
export const saveEntryOf = (id, body, from) => change({ path: 'entries/' + id, method: 'PUT', body }, [{ set: entryOf(id, body, from) }]);
export const deleteEntryNow = (id) => change({ path: 'entries/' + id, method: 'DELETE' }, [{ remove: id }]);

// A time inside the slot, for entries on other days than today: the usual one if it lies in the slot, else half an
// hour after the slot's start, or the start itself if the slot is shorter (default_time in profiles.py).
export function defaultTime(slot, times) {
  const usual = { morning: '08:00', noon: '12:30', evening: '19:00' }[slot];
  if (slotAt(usual, times) === slot) return usual;
  const start = { morning: '00:00', noon: times.noon_from, evening: times.evening_from }[slot];
  const [h, m] = start.split(':').map(Number);
  const minutes = h * 60 + m + 30;
  const later = [Math.floor(minutes / 60), minutes % 60].map((n) => String(n).padStart(2, '0')).join(':');
  return minutes < 24 * 60 && slotAt(later, times) === slot ? later : start;
}

// --- Amount form --------------------------------------------------------------------------------
// New entry: { product } or { recipe }. Existing entry: { entry } (values from its copy, entry.basis).
// keep: what was typed before „Produkt bearbeiten“ ({ amount, unit, slot, time }), shown again on the way back.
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

// The grams of an amount in the unit key, as the entry has them; null without a valid amount or for an unknown unit.
export function gramsOf(basis, key, amount, recipe = false) {
  const per = unitOptions(basis, recipe).find(([k]) => k === key)?.[2];
  return amount > 0 && per ? r1(amount * per) : null;
}

// Entering a recipe from the Rezepte page: into the day shown in the diary, the slot by the time.
async function fromRecipes() {
  const me = await profile().catch(() => copyOf('profile', { noon_from: '11:00', evening_from: '15:00' }));
  Object.assign(ctx, { day: state.day, slot: slotAt(state.day === today() ? nowTime() : '12:00', me), times: me, pick: null, back: null });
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
    ${whenFields(ctx.slot, ctx.day === today() ? nowTime() : defaultTime(ctx.slot, ctx.times))}
    <div class="actions sticky">
      <p class="err" id="fm" role="status"></p>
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
    if (i.quick) return { i, row, amount, values: amount > 0 ? valuesOf(i.basis, amount * 100) : null };
    const key = rowField(row, 'iu');
    const [unit, portion] = key.split(/:(.*)/s);
    const grams = gramsOf(i.basis, key, amount);
    return { i, row, amount, unit, portion: portion || null, values: grams == null ? null : valuesOf(i.basis, grams) };
  });
}

function showItems() {
  const rows = readItems();
  for (const { row, values } of rows) {
    row.querySelector('.note').textContent = !values ? 'Bitte eine Menge eingeben.' : values.kcal == null ? 'ohne kcal' : `${int(values.kcal)} kcal`;
  }
  const sum = sumOf(rows.map((r) => r.values));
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
  // A product changed to no kcal leaves its recipe items without (BUG-020); the server would refuse them.
  const noKcal = rows.find((r) => r.values.kcal == null);
  if (noKcal) return ($('#fm').textContent = `Für „${noKcal.i.name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.`);
  const time = $('#ft').value;
  if (!time) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  const when = { day: ctx.day, time, slot: $('#fs').value };
  const ids = rows.map(() => newId());
  const changes = rows.map(({ i, amount, unit, portion, values }, n) => {
    const id = ids[n];
    if (i.product_id != null && !i.quick) {
      return saveEntryOf(id, { ...when, product_id: i.product_id, amount, unit, portion }, { name: i.name, brand: i.brand, image: i.image, basis: basisOf(i.basis) });
    }
    return saveEntryOf(id, { ...when, name: i.quick ? `${i.name}${amount === 1 ? '' : ` (${num(amount)} ×)`}` : i.name, ...values }, null);
  });
  closeDialog();
  return renderChanged(changes, `${ids.length === 1 ? '1 Zutat' : `${ids.length} Zutaten`} eingetragen${state.tab === 'diary' ? '' : ` · ${dayLabel(ctx.day)}`}`, {
    action: 'Rückgängig', run: () => { ids.forEach(deleteEntryNow); return render(); },
  });
});

// Whose recipe an entry is of, from the copy of the recipes on the phone: one that isn't there (no longer shared, or not
// loaded yet) can be anyone's (BUG-195).
function recipeOrigin(id) {
  const r = copyOf('recipes', []).find((x) => x.id === id);
  return !r ? 'Rezept' : r.mine ? 'Eigenes Rezept' : `Rezept von ${r.owner.name}`;
}

export function amountForm({ product = null, recipe = null, entry = null, keep = null }) {
  const item = product || recipe;
  const basis = entry ? entry.basis : recipe ? recipe.basis : product;
  const isRecipe = entry ? !!entry.recipe_id : !!recipe;
  const isNew = !entry;
  const current = entry || (basis.source === 'generic' && basis.piece_grams ? { amount: 1, unit: 'piece' } // "1 Apfel"
    : { amount: basis.portions?.length ? 1 : 100, unit: basis.portions?.length ? 'portion' : 'g', portion: basis.portions?.[0]?.name });
  // A kept unit the product no longer offers (its portion deleted meanwhile) takes the default amount (BUG-058).
  const kept = keep && unitOptions(basis, isRecipe).some(([k]) => k === keep.unit) ? keep : null;
  const unitKey = kept ? kept.unit : current.unit === 'portion' ? `portion:${current.portion}` : current.unit;
  const time = keep ? keep.time : entry ? entry.time : ctx.day === today() ? nowTime() : defaultTime(ctx.slot, ctx.times);
  form = {
    id: entry ? entry.id : newId(), basis, entry, isRecipe, favorite: !!item?.favorite,
    productId: entry ? entry.product_id : product?.id ?? null, recipeId: entry ? entry.recipe_id : recipe && !recipe.planner ? recipe.id : null,
    plannerId: entry ? entry.planner_recipe_id ?? null : recipe?.planner ? recipe.id : null,
  };
  const p = entry ? { name: entry.name, brand: entry.brand, image: entry.image } : item;
  form.name = p.name;
  form.from = { name: p.name, brand: p.brand, image: p.image, basis: basisOf(basis), plan_id: entry?.plan_id };
  const favId = form.productId ?? form.recipeId;
  // Without kcal the server refuses the entry (BUG-020): said here, and nothing is sent.
  form.refused = basis.kcal == null ? `Für „${p.name}“ sind keine kcal bekannt. Bitte im Produkt ergänzen.` : null;
  const fixProduct = form.refused && isNew && product?.id != null;
  // An entry keeps no more of a deleted own recipe than its values: without weight (per_portion) those of a portion (BUG-154).
  const about = recipe?.planner ? `${int(recipe.per_portion.kcal)} kcal pro Portion · aus dem Essensplaner${recipe.estimated ? ' (geschätzt)' : ''}`
    : recipe ? html`${int(recipe.per_portion.kcal)} kcal pro Portion${recipe.portion_grams ? ` (${num(recipe.portion_grams)} g)` : ''}${recipe.mine ? '' : ` · von ${recipe.owner.name}`}`
    : isRecipe ? recipeOrigin(entry.recipe_id) : form.plannerId != null || entry?.plan_id != null ? 'Aus dem Essensplaner'
    : basis.per_portion ? `${int(basis.kcal)} kcal pro Portion` : html`${kcalText(basis)}${basis.source ? ` · ${SOURCE_NOTE[basis.source] || ''}` : ''}`;
  openDialog(html`
    ${sheetHeader({ title: productLabel(p), lead: productThumb(p), close: false, actions: favId != null && !entry ? favoriteButton('toggleFavorite', form.favorite) : '' })}
    <small class="mut">${about}</small>
    ${isNew && ctx.day !== today() ? html`<p class="mut small-print">Für ${dayLabel(ctx.day)}</p>` : ''}
    <div class="two amount">
      <label>Menge<input enterkeyhint="done" id="fa" inputmode="decimal" autocomplete="off" value="${kept ? kept.amount : num(current.amount)}" data-input="amountChanged" data-enter="saveEntry"></label>
      <label>Einheit<select id="fu" data-change="amountChanged">${unitOptions(basis, isRecipe).map(([k, label]) => html`<option value="${k}" ${k === unitKey ? html`selected` : ''}>${label}</option>`)}</select></label>
    </div>
    <div class="values" id="fv"></div>
    ${whenFields(keep ? keep.slot : entry ? entry.slot : ctx.slot, time)}
    <div class="actions sticky">
      <p class="err" id="fm" role="status">${form.refused || ''}</p>
      ${entry ? html`<button class="btn danger" data-act="deleteEntry" data-id="${entry.id}">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      ${fixProduct ? html`<button class="btn secondary" data-act="fixProduct">Produkt bearbeiten</button>` : ''}
      <button class="btn" data-act="saveEntry" ${form.refused ? html`disabled` : ''}>${isNew ? 'Eintragen' : 'Speichern'}</button>
    </div>`);
  form.product = product;
  showValues();
  if (isNew) $('#fa').select();
}

export const whenFields = (slot, time) => html`
  <div class="two">
    <label>Mahlzeit<select id="fs">${SLOTS.map(([k, label]) => html`<option value="${k}" ${k === slot ? html`selected` : ''}>${label}</option>`)}</select></label>
    <label>Uhrzeit<input id="ft" type="time" value="${time}" data-change="timeChanged"></label>
  </div>`;

// Changing the time moves the entry to the slot of that time (the slot can still be chosen after).
on('timeChanged', (el) => { if (el.value) $('#fs').value = slotAt(el.value, ctx.times); });

function readAmount() {
  const amount = decimal($('#fa').value);
  const [unit, portion] = $('#fu').value.split(/:(.*)/s);
  return { amount, unit, portion: portion || null, grams: gramsOf(form.basis, $('#fu').value, amount, form.isRecipe) };
}

function showValues() {
  const { grams } = readAmount();
  const v = grams == null ? {} : valuesOf(form.basis, grams);
  $('#fv').innerHTML = String(grams == null ? html`<span class="mut">Bitte eine Menge eingeben.</span>`
    : html`<b>${round(v.kcal) ?? '–'} kcal</b><small>${macroLine(v)} g</small>`);
}
on('amountChanged', showValues);

// The product form, then back to the amount form with the completed product (or as it was, on Abbrechen),
// with what was typed. A product deleted meanwhile can't be completed: the form says so (BUG-047).
on('fixProduct', (el) => once(el, async () => {
  const { product } = form;
  const keep = { amount: $('#fa').value, unit: $('#fu').value, slot: $('#fs').value, time: $('#ft').value };
  // Offline the product as it was chosen (saving it then says it needs a connection).
  const current = await api('products/' + product.id).catch((e) => {
    if (e.offline) return product;
    if (e.status === 404) return null;
    throw e;
  });
  if (!current) {
    form.refused = `„${product.name}“ gibt es nicht mehr. Bitte ein anderes Lebensmittel wählen.`;
    $('#fm').textContent = form.refused;
    return el.remove();
  }
  productForm(current, { onSaved: (saved) => amountForm({ product: saved, keep }), onCancel: () => amountForm({ product, keep }) });
}));

// The heart changes once the server has it, so a failure leaves it as it was (review FE-10).
on('toggleFavorite', (el) => once(el, async () => {
  const favorite = !form.favorite;
  await api(form.recipeId != null ? `recipes/${form.recipeId}/favorite` : 'favorites/' + form.productId, favorite ? 'PUT' : 'DELETE');
  form.favorite = favorite;
  el.outerHTML = String(favoriteButton('toggleFavorite', form.favorite));
  toast(form.favorite ? 'Zu den Favoriten hinzugefügt' : 'Aus den Favoriten entfernt');
}));

on('saveEntry', async () => {
  if (form.refused) return ($('#fm').textContent = form.refused);
  const { amount, unit, portion, grams } = readAmount();
  if (!(amount > 0) || grams == null) return ($('#fm').textContent = 'Bitte eine Menge eingeben.');
  const time = $('#ft').value;
  if (!time) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  const day = form.entry ? form.entry.day : ctx.day;
  const { id, entry } = form;
  const saved = saveEntryOf(form.id, { day, time, slot: $('#fs').value, product_id: form.productId, recipe_id: form.recipeId,
    planner_recipe_id: form.plannerId, amount, unit, portion }, form.from);
  closeDialog();
  if (entry) return renderChanged(saved, 'Gespeichert');
  return renderChanged(saved, `${form.name} eingetragen${state.tab === 'diary' ? '' : ` · ${dayLabel(day)}`}`, {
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
    ${whenFields(entry ? entry.slot : ctx.slot, entry ? entry.time : ctx.day === today() ? nowTime() : defaultTime(ctx.slot, ctx.times))}
    <div class="actions sticky">
      <p class="err" id="fm" role="status"></p>
      ${entry ? html`<button class="btn danger" data-act="deleteEntry" data-id="${entry.id}">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveQuick">${entry ? 'Speichern' : 'Eintragen'}</button>
    </div>`);
  $('#qn').focus();
}
on('quickEntry', () => quickForm());

on('saveQuick', async () => {
  const value = (id) => decimal($('#' + id).value);
  const body = { name: $('#qn').value.trim(), kcal: value('qk'), fat: value('qf'), carbs: value('qc'), protein: value('qp') };
  if (!body.name || body.kcal == null) return ($('#fm').textContent = 'Bitte angeben, was es war, und die kcal.');
  if (Object.values(body).some((v) => Number.isNaN(v) || v < 0)) return ($('#fm').textContent = 'kcal und Nährwerte müssen Zahlen sein.');
  if (!$('#ft').value) return ($('#fm').textContent = 'Bitte eine Uhrzeit angeben.');
  const { id, entry } = form;
  const saved = saveEntryOf(id, { ...body, day: entry ? entry.day : ctx.day, time: $('#ft').value, slot: $('#fs').value }, null);
  closeDialog();
  if (entry) return renderChanged(saved, 'Gespeichert');
  // Undo like any new entry (review UX-14).
  return renderChanged(saved, `${body.name} eingetragen`, { action: 'Rückgängig', run: () => { deleteEntryNow(id); return render(); } });
});

// Editing an entry from the diary; times: the person's slot times (for the time → slot rule).
export function editEntry(entry, times) {
  Object.assign(ctx, { day: entry.day, slot: entry.slot, times, pick: null, back: null });
  return entry.basis ? amountForm({ entry }) : quickForm(entry);
}

// Deletes an entry with „Rückgängig“ (the bulk restore brings it back with its id): the sheet's „Löschen“ and the
// diary's swipe (feature 0003).
export async function deleteEntryWithUndo(id, { close = false } = {}) {
  const before = entryNow(id);
  const deleted = deleteEntryNow(id);
  if (close) closeDialog();
  return renderChanged(deleted, 'Eintrag gelöscht', { action: 'Rückgängig', run: () => {
    change({ path: 'entries/bulk', method: 'POST', body: { action: 'restore', ids: [id] } }, before ? [{ set: before }] : []);
    return render();
  } });
}
on('deleteEntry', (el) => deleteEntryWithUndo(el.dataset.id, { close: true }));

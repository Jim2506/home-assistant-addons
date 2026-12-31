// The recipe editor (decision 0009): new recipes and changes, photo, scanning, tidying, deleting.
import { api } from '../api.js';
import { $, ask, closeDialog, on, once, openDialog, refreshPage, render, spinner, toast } from '../core.js';
import { decimal, html, nameKey, num, parseAmount, totalMinutes } from '../format.js';
import { icon } from '../icons.js';
import { householdNow } from '../household.js';
import { shrinkPhoto } from '../photos.js';
import { sheetWatch } from '../sheet.js';
import { MODEL_MS, scanDialog } from '../product-form.js';
import { ingredientActions, ingredientRow, photoField, rowField } from '../recipe-form.js';
import { currentCollection, recipeCollections } from './collections.js';
import { SEASONS, showRecipe } from './recipe.js';

// --- Editor -------------------------------------------------------------------------------
// Built from the parts both add-ons share (js/recipe-form.js, decision 0076). draft holds what is being
// edited, so the scanner can open over it and come back; every change of the rows goes through draft.
let meta = null; // { units, categories } from the server
const loadMeta = async () => (meta ||= await api('meta'));
let known = new Map(); // ingredient name key -> its main category in the recipes
let draft = null;
let drafts = 0; // draft.n: drawn again it is the same sheet (js/sheet.js), also once a new recipe has its id

// Tags the editor suggests (decisions 0076, 0077); they count only once ticked:
// vegetarisch: nothing from the meat and fish counter; vegan: nor from the dairy counter, no honey;
// schnell: 30 minutes or less; eiweißreich: a quarter of the kcal from protein, or 30 g per portion
// that are a fifth; leicht: 500 kcal
// or less; ofen / airfryer: the steps say so (degrees alone count for the oven unless the air fryer is named).
const named = (d) => d.ingredients.filter((i) => (i.name || '').trim());
const hasCategory = (d, c) => named(d).some((i) => categoryOf(i) === c);
const AIRFRYER = /airfryer|air fryer|heißluftfritteuse|heissluftfritteuse/i;
const OVEN = /ofen|umluft|unterhitze/i;
const AUTO_TAGS = [
  ['vegetarisch', (d) => named(d).length > 0 && !hasCategory(d, 'Fleisch & Fisch')],
  ['vegan', (d) => named(d).length > 0 && !hasCategory(d, 'Fleisch & Fisch') && !hasCategory(d, 'Milch, Käse & Eier')
    && !named(d).some((i) => /honig/i.test(i.name))],
  ['schnell', (d) => { const t = totalMinutes({ prep_minutes: whole(d.factsRaw.eft), cook_minutes: whole(d.factsRaw.efc) }); return t != null && t > 0 && t <= 30; }],
  ['eiweißreich', (d) => { const p = whole(d.factsRaw.efp); const k = whole(d.factsRaw.efk); const share = p != null && k > 0 ? (p * 4) / k : null;
    return share != null && (share >= 0.25 || (p >= 30 && share >= 0.2)); }],
  ['leicht', (d) => { const k = whole(d.factsRaw.efk); return k != null && k > 0 && k <= 500; }],
  ['ofen', (d) => OVEN.test(d.steps) || (/\d\s*°\s*c?\b|\bgrad\b/i.test(d.steps) && !AIRFRYER.test(d.steps))],
  ['airfryer', (d) => AIRFRYER.test(d.steps)],
];
// The tags draft d would get suggested, before what is already ticked is left out.
export const autoTags = (d) => AUTO_TAGS.filter(([, test]) => test(d)).map(([t]) => t);
const whole = (v) => { const x = parseAmount(String(v ?? '')); return x == null || Number.isNaN(x) ? null : Math.round(x); };
// The category an ingredient will get: its own choice, else the one its name has in the recipes.
const categoryOf = (i) => i.category || known.get(nameKey(i.name || '')) || null;

const ACTS = { input: 'ingredientEdited', remove: 'removeIngredient' };
function ingredientRows() {
  const units = [['', '–'], ...meta.units.map((u) => [u, u])];
  const option = (v, label, selected) => html`<option value="${v}" ${v === selected ? html`selected` : ''}>${label}</option>`;
  return html`<div class="list">${draft.ingredients.map((i, n) => ingredientRow({
    n, image: i.product?.image, title: i.name, name: i.name, amount: i.amount, units, unit: i.unit || '', acts: ACTS,
    note: noteOf(i),
    more: html`<details class="list ing-more" ${i.open ? html`open` : ''}><summary>Sorte, Zubereitung, Kategorie</summary>
      <input class="io" placeholder="Sorte, z. B. light" aria-label="Sorte oder Variante (für den Einkauf)" value="${i.note}">
      <input class="ip" placeholder="Zubereitung, z. B. gewürfelt" aria-label="Zubereitung" value="${i.prep}">
      <select class="ic" aria-label="Kategorie" data-change="ingredientEdited" data-i="${n}">${option('', 'Kategorie automatisch', i.category || '')}${meta.categories.map((c) => option(c, c, i.category || ''))}</select>
    </details>`,
  }))}</div>`;
}
// The line under the name: the category (or that it comes on saving), the product, the variant.
const noteOf = (i) => [
  categoryOf(i) || (i.name ? 'Kategorie beim Speichern' : ''),
  i.product ? `${i.product.brand ? `${i.product.brand} ` : ''}${i.product.name}` : '',
  [i.note, i.prep].filter(Boolean).join(', '),
].filter(Boolean).join(' · ');

// The suggestions follow what is typed; ticked tags stay ticked.
function refreshTags() {
  draft.tags = [...document.querySelectorAll('#etags input:checked')].map((x) => x.value);
  draft.steps = $('#ez').value;
  for (const id of ['eft', 'efc', 'efk', 'efp', 'efh', 'eff']) draft.factsRaw[id] = $('#' + id).value;
  $('#etags').innerHTML = String(tagChips());
}
on('refreshTags', refreshTags);

function tagChips() {
  const suggested = AUTO_TAGS.filter(([t, test]) => !draft.tags.includes(t) && test(draft)).map(([t]) => t);
  const all = [...new Set([...draft.tags, ...draft.knownTags, ...suggested])];
  return html`${all.map((t) => html`<label class="chip toggle ${suggested.includes(t) ? 'suggested' : ''}">
    <input type="checkbox" name="etag" value="${t}" ${draft.tags.includes(t) ? html`checked` : ''}>${t}</label>`)}`;
}

function showEditor() {
  const d = draft;
  const f = d.factsRaw;
  const numberField = (fid, label) => html`<label>${label}<input id="${fid}" inputmode="decimal" value="${f[fid] ?? ''}" data-input="refreshTags"></label>`;
  openDialog(html`
    <h3 data-sheet="edit-${d.n}">${d.id ? 'Rezept bearbeiten' : 'Neues Rezept'}</h3>
    ${photoField(d.photoSrc, { pick: 'photoPicked', drop: 'removePhoto' })}
    <label>Titel<input id="et" value="${d.title}"></label>
    <label>Portionen<input id="es" inputmode="numeric" value="${d.servings}">${d.servings_guessed
      ? html`<span class="hint">Nicht im Rezept angegeben, bitte prüfen.</span>` : ''}</label>
    <h4>Sammlungen</h4>
    <div class="chips" id="ecs">${d.allCollections.map((c) => html`<label class="chip toggle">
      <input type="checkbox" name="ecol" value="${c}" ${d.collections.some((x) => x.toLowerCase() === c.toLowerCase()) ? html`checked` : ''}>${c}</label>`)}</div>
    <input id="ecn" placeholder="Neue Sammlung (optional)" aria-label="Neue Sammlung" value="${d.newCollection}">
    <h4>Schlagwörter</h4>
    <div class="chips" id="etags">${tagChips()}</div>
    <input id="etn" placeholder="Schlagwort hinzufügen" aria-label="Schlagwort hinzufügen" enterkeyhint="done" data-enter="addTag" value="${d.newTag}">
    <h4>Saison</h4>
    <div class="chips" id="esea" role="group" aria-label="Saison">${SEASONS.map((s) => html`<label class="chip toggle">
      <input type="checkbox" value="${s}" ${d.seasons?.includes(s) ? html`checked` : ''}>${s}</label>`)}</div>
    <p class="mut small-print">${d.seasons == null ? 'Noch nicht ermittelt. ' : ''}Keine gewählt: passt das ganze Jahr. „Was kochen wir?“ und „Woche füllen“ schlagen es nur in seiner Saison vor.</p>
    <label>Quelle (Link, optional)<input id="eu" type="url" value="${d.source_url}"></label>
    <h4>Zutaten</h4>
    <div id="ei">${ingredientRows()}</div>
    ${ingredientActions([['addIngredient', 'plus', 'Zutat'], ['scanIngredient', 'barcode', 'Scannen'],
      ...(d.id ? [['tidyIngredients', 'tidy', 'Aufräumen']] : [])])}
    <p id="eth" class="mut small-print" aria-live="polite">${d.tidying ? TIDYING() : d.tidyNote}</p>
    <h4>Zubereitung</h4><textarea id="ez" rows="6" placeholder="Ein Schritt pro Zeile" data-input="refreshTags">${d.steps}</textarea>
    <h4>Zeiten und Nährwerte</h4>
    <p class="mut small-print">Nährwerte pro Portion; leer lassen, was unbekannt ist.</p>
    <div class="two">${numberField('eft', 'Arbeitszeit (Min.)')}${numberField('efc', 'Koch-/Backzeit (Min.)')}</div>
    <div class="two">${numberField('efk', 'kcal')}${numberField('efp', 'Eiweiß (g)')}</div>
    <div class="two">${numberField('efh', 'Kohlenhydrate (g)')}${numberField('eff', 'Fett (g)')}</div>
    <div class="actions sticky">
      <p class="err" id="em" role="status"></p>
      ${d.id ? html`<button class="btn danger" data-act="deleteRecipe" data-id="${d.id}" data-title="${d.title}">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="${d.id ? 'showRecipe' : 'closeDialog'}" data-id="${d.id || ''}">Abbrechen</button>
      <button class="btn" data-act="saveRecipe" ${d.saving ? html`disabled aria-busy="true"` : ''}>${d.saving ? spinner() : ''}Speichern</button>
    </div>`);
  if (d.tidying) $('#dlg [data-act=tidyIngredients]').disabled = true;
}

// Everything typed so far into draft (before the editor is drawn again or saved).
function captureEditor() {
  const d = draft;
  d.title = $('#et').value;
  d.servings = $('#es').value;
  d.collections = [...document.querySelectorAll('#ecs input:checked')].map((x) => x.value);
  d.newCollection = $('#ecn').value;
  d.newTag = $('#etn').value;
  d.tags = [...document.querySelectorAll('#etags input:checked')].map((x) => x.value);
  const seasons = [...document.querySelectorAll('#esea input:checked')].map((x) => x.value);
  if (d.seasons != null || seasons.length) d.seasons = seasons; // untouched stays "not determined"
  d.source_url = $('#eu').value;
  d.steps = $('#ez').value;
  for (const id of ['eft', 'efc', 'efk', 'efp', 'efh', 'eff']) d.factsRaw[id] = $('#' + id).value;
  for (const row of document.querySelectorAll('#ei .row.ingredient')) {
    const i = d.ingredients[Number(row.dataset.i)];
    const text = (cls) => row.querySelector('.' + cls).value; // as typed: the editor may be drawn again between two words
    Object.assign(i, { name: text('in'), amount: rowField(row, 'ia'), unit: rowField(row, 'iu') || null,
      note: text('io') || null, prep: text('ip') || null, category: rowField(row, 'ic') || null,
      open: row.querySelector('.ing-more').open });
  }
}
const redraw = () => { captureEditor(); showEditor(); };

async function editRecipe(id) {
  const [, collections, r, all, ingredients] = await Promise.all([loadMeta(), api('collections'), id ? api('recipes/' + id) : null,
    api('recipes'), api('ingredients')]);
  known = new Map(ingredients.map((i) => [nameKey(i.name), i.category]));
  const v = r || { title: '', servings: householdNow() || 2, collection: currentCollection(), also_in: [], source_url: '', ingredients: [], steps: [], tags: [], thumbnail: null, seasons: null };
  const f = v.facts || {};
  const n = f.nutrition || {};
  editFacts = v.facts || null;
  draft = {
    n: ++drafts, id, title: v.title, servings: v.servings, servings_guessed: v.servings_guessed, source_url: v.source_url || '',
    allCollections: collections.map((c) => c.name), collections: recipeCollections(v).filter(Boolean), newCollection: '', newTag: '', mainBefore: v.collection,
    tags: [...v.tags], seasons: v.seasons, seasonsBefore: JSON.stringify(v.seasons), knownTags: [...new Set(all.flatMap((x) => x.tags))].sort((a, b) => a.localeCompare(b, 'de')),
    // stored: { name } of the row in the stored recipe, {} for a row added here (see readIngredients)
    ingredients: (v.ingredients.length ? v.ingredients : [{}]).map((i) => ({ ...i, amount: i.amount == null ? '' : num(i.amount), stored: { name: i.name } })),
    steps: v.steps.join('\n'), photoSrc: v.thumbnail, photoChange: null, tidied: false, tidyNote: '',
    factsRaw: { eft: f.prep_minutes, efc: f.cook_minutes, efk: n.kcal, efp: n.protein, efh: n.carbs, eff: n.fat },
  };
  showEditor();
}
on('editRecipe', (el) => editRecipe(el.dataset.id ? +el.dataset.id : null));

on('addIngredient', () => {
  captureEditor();
  draft.ingredients.push({});
  showEditor();
  $(`#ei .row[data-i="${draft.ingredients.length - 1}"] .in`).focus();
});
on('removeIngredient', (el) => {
  captureEditor();
  draft.ingredients.splice(Number(el.dataset.i), 1);
  showEditor();
});
// A new name takes the category it has elsewhere (unless one was chosen for it); the line under it follows.
on('ingredientEdited', (el) => {
  const row = el.closest('.row');
  const i = draft.ingredients[Number(row.dataset.i)];
  if (el.classList.contains('in')) {
    i.name = el.value;
    i.product = null;
  }
  if (el.classList.contains('ic')) i.category = el.value || null;
  row.querySelector('.note').textContent = noteOf(i);
  if (el.classList.contains('in') || el.classList.contains('ic')) refreshTags();
});

// Scanning adds the product's name as an ingredient and links the product to it (decision 0076).
on('scanIngredient', () => {
  captureEditor();
  return scanDialog({
    title: 'Zutat scannen', onCancel: showEditor,
    onProduct: async (product) => {
      await api('ingredients/product', 'PUT', { name: product.name, product_id: product.id });
      draft.ingredients = draft.ingredients.filter((i) => i.name || i.amount);
      draft.ingredients.push({ name: product.name, amount: '', unit: 'g', product });
      showEditor();
      $(`#ei .row[data-i="${draft.ingredients.length - 1}"] .ia`).focus();
    },
  });
});

on('addTag', () => {
  captureEditor();
  const tag = draft.newTag.trim();
  draft.newTag = '';
  if (tag && !draft.tags.some((t) => t.toLowerCase() === tag.toLowerCase())) draft.tags.push(tag);
  showEditor();
  $('#etn').focus();
});

// Today's rules for the ingredients of an older recipe (decision 0068): the model's proposal fills the
// rows; nothing is saved until "Speichern", which then keeps the links of renamed ingredients.
// It takes a while: what is typed meanwhile stays, also an ingredient changed, added or removed (BUG-198).
const typedIn = (i) => JSON.stringify([i.name, i.amount, i.unit, i.note, i.prep, i.category].map((v) => v || ''));
const TIDIED = ['name', 'note', 'prep', 'category']; // what the server changes (tidy.py FIELDS)
function takeTidied(d, sent, tidied) {
  let changed = 0;
  const kept = [];
  sent.forEach(({ row, typed, ingredient }, n) => {
    const at = d.ingredients.indexOf(row);
    if (at < 0) return; // removed meanwhile
    if (typedIn(row) !== typed) {
      kept.push(row.name.trim() || ingredient.name);
      return;
    }
    const i = tidied[n];
    if (TIDIED.some((k) => (i[k] || '') !== (ingredient[k] || ''))) changed++;
    d.ingredients[at] = { ...i, amount: i.amount == null ? '' : num(i.amount), open: row.open, stored: row.stored };
  });
  d.tidied = true;
  d.tidyNote = [
    changed && `${changed === 1 ? '1 Zutat' : `${changed} Zutaten`} geändert. Bitte prüfen und speichern.`,
    !changed && !kept.length && 'Die Zutaten entsprechen schon den Regeln.',
    kept.length && `Nicht aufgeräumt, weil inzwischen bearbeitet: ${kept.join(', ')}.`,
  ].filter(Boolean).join(' ');
}
const TIDYING = () => html`${spinner()}Claude räumt die Zutaten auf …`;
on('tidyIngredients', async (el) => {
  captureEditor();
  const { ingredients, rows, error } = readIngredients();
  if (error) return ($('#em').textContent = error);
  if (!ingredients.length) return ($('#em').textContent = 'Noch keine Zutaten zum Aufräumen.');
  const [mine, still] = [draft, sheetWatch()]; // the editor closed or another sheet over it: that one stays
  const sent = rows.map((row, n) => ({ row, typed: typedIn(row), ingredient: ingredients[n] }));
  mine.tidying = true; // the editor may be drawn again meanwhile
  el.disabled = true;
  $('#eth').innerHTML = String(TIDYING());
  try {
    const r = await api('recipes/tidy', 'POST', { ingredients }, { timeout: MODEL_MS });
    mine.tidying = false;
    if (still()) captureEditor();
    takeTidied(mine, sent, r.ingredients);
    if (still()) showEditor();
  } catch (e) {
    mine.tidying = false;
    if (still()) {
      $('#eth').textContent = '';
      $('#dlg [data-act=tidyIngredients]').disabled = false;
    }
    if (e.offline || !still()) throw e;
    $('#em').textContent = e.message;
  }
});

// Also removes the recipe from plan and shopping list.
on('deleteRecipe', async (el) => {
  if (!(await ask(`„${el.dataset.title}“ löschen? Es wird auch aus Planer und Einkaufsliste entfernt.`, { ok: 'Löschen', danger: true }))) return;
  await api('recipes/' + el.dataset.id, 'DELETE');
  closeDialog();
  await render();
  toast('Rezept gelöscht');
});

// --- Photo: chosen in the editor, uploaded on save ----------------------------------------------
// draft.photoChange: null: unchanged, a Blob: new photo, 'remove': delete the current one.
// draft.scaling: a picked photo still being scaled down (a promise); „Speichern“ waits for it. Of several photos
// picked and „Entfernen“ the last action counts, also when an earlier photo is ready later.
const PHOTO_MAX_PX = 1600;
const PHOTO_TIMEOUT_MS = 30000;

on('photoPicked', async (el) => {
  const file = el.files[0];
  el.value = ''; // the same file can be picked again
  if (!file) return;
  const [mine, still] = [draft, sheetWatch()];
  const scaling = shrinkPhoto(file, PHOTO_MAX_PX);
  mine.scaling = scaling;
  try {
    const photo = await scaling;
    if (mine.scaling !== scaling) return;
    mine.photoChange = photo;
    mine.photoSrc = URL.createObjectURL(photo);
  } catch (e) {
    if (mine.scaling === scaling) throw e;
    return;
  } finally {
    if (mine.scaling === scaling) mine.scaling = null;
  }
  if (still()) redraw();
});
on('removePhoto', () => {
  draft.scaling = null;
  draft.photoChange = 'remove';
  draft.photoSrc = null;
  redraw();
});

// The photo of draft d; one picked or removed while this runs counts too.
async function savePhoto(d) {
  while (d.scaling || d.photoChange) {
    if (d.scaling) {
      await d.scaling.catch(() => {}); // photoPicked, waiting for it first, takes the photo or shows the error
      continue;
    }
    const change = d.photoChange;
    if (change === 'remove') await api(`recipes/${d.id}/photo`, 'DELETE');
    else await api(`recipes/${d.id}/photo`, 'PUT', change, { timeout: PHOTO_TIMEOUT_MS });
    if (d.photoChange === change) d.photoChange = null;
  }
}

// Times and nutrition as opened in the editor; a value still the same keeps "geschätzt".
let editFacts = null;
function readFacts() {
  const value = (fid) => {
    const x = decimal(draft.factsRaw[fid]);
    if (x === null) return null;
    return Number.isFinite(x) && x >= 0 ? Math.round(x) : NaN;
  };
  const times = { prep_minutes: value('eft'), cook_minutes: value('efc') };
  const nutrition = { kcal: value('efk'), protein: value('efp'), carbs: value('efh'), fat: value('eff') };
  if ([...Object.values(times), ...Object.values(nutrition)].some(Number.isNaN)) return null;
  const old = editFacts || {};
  const same = (now, before) => Object.keys(now).every((k) => now[k] === (before?.[k] ?? null));
  return { ...times, times_estimated: !!old.times_estimated && same(times, old),
    nutrition, nutrition_estimated: !!old.nutrition_estimated && same(nutrition, old.nutrition) };
}

// The ingredients of draft; { ingredients, rows: the row of each } or { error } (German). Category null: automatic (the server
// takes the name's category in the recipes or asks the model, decision 0076). old_name: the name the row has in the
// stored recipe, so that the server knows what was renamed (BUG-211).
function readIngredients() {
  const ingredients = [];
  const rows = [];
  for (const i of draft.ingredients) {
    const name = (i.name || '').trim();
    const amount = parseAmount(String(i.amount ?? ''));
    if (!name && amount == null) continue; // empty row
    if (!name) return { error: 'Bei einer Zutat fehlt der Name.' };
    if (Number.isNaN(amount) || amount < 0) return { error: `Menge bei „${name}“ ist keine Zahl.` };
    rows.push(i);
    i.stored ||= {};
    ingredients.push({ name, amount, unit: i.unit || null, category: i.category || known.get(nameKey(name)) || null,
      note: i.note?.trim() || null, prep: i.prep?.trim() || null, old_name: i.stored.name || null });
  }
  return { ingredients, rows };
}

// The collections: the main one stays main while it is chosen, else the first chosen; a new name
// typed joins them. None: "Unsortiert".
function readCollections() {
  const chosen = [...draft.collections];
  const typed = draft.newCollection.trim();
  if (typed && !chosen.some((c) => c.toLowerCase() === typed.toLowerCase())) chosen.push(typed);
  const before = draft.id ? draft.mainBefore : null;
  const main = chosen.find((c) => before && c.toLowerCase() === before.toLowerCase()) || chosen[0] || 'Unsortiert';
  return { collection: main, also_in: chosen.filter((c) => c !== main) };
}

// Reads the form; returns the request body or a German error message.
function readEditor() {
  captureEditor();
  const { ingredients, rows, error } = readIngredients();
  if (error) return { error };
  const body = {
    title: draft.title.trim(),
    servings: +draft.servings,
    ...readCollections(),
    source_url: draft.source_url.trim() || null,
    ingredients,
    steps: draft.steps.split('\n').map((s) => s.trim()).filter(Boolean),
    tags: draft.tags,
    ...(JSON.stringify(draft.seasons) !== draft.seasonsBefore ? { seasons: draft.seasons } : {}),
    facts: readFacts(),
    ...(draft.tidied ? { tidied: true } : {}),
  };
  if (!body.facts) return { error: 'Zeiten und Nährwerte müssen Zahlen sein.' };
  if (!body.title) return { error: 'Bitte einen Titel eingeben.' };
  if (!(body.servings >= 1)) return { error: 'Portionen müssen mindestens 1 sein.' };
  return { body, rows };
}

// What is typed while the recipe is being saved isn't part of it (BUG-208). Compared as it would be sent, so an
// empty row, a space or "1.50" for "1,5" is no change; with a tag typed but not added yet.
const formOf = ({ seasons, tidied, ...body }) => JSON.stringify([{ ...body, tags: [...body.tags].sort(),
  ingredients: body.ingredients.map(({ old_name, ...i }) => i) }, draft.seasons || [], draft.newTag.trim()]);
function changedSince(sent) {
  const { body, error } = readEditor();
  return !!error || formOf(body) !== sent || !!draft.scaling || !!draft.photoChange;
}
const UNSAVED = 'Gespeichert, aber deine Änderungen seitdem noch nicht. Bitte noch einmal auf „Speichern“ tippen.';

on('saveRecipe', (el) => once(el, async () => {
  const { body, rows, error } = readEditor();
  if (error) return ($('#em').textContent = error);
  $('#em').textContent = '';
  const sent = formOf(body);
  // Sorting in new ingredients takes a while: the editor may be closed or show another recipe by then (BUG-170).
  const [saving, still] = [draft, sheetWatch()];
  saving.saving = true; // drawn again meanwhile, „Speichern“ stays locked: a new recipe was saved twice (BUG-200)
  try {
    // Saving asks Claude for the categories of new ingredient names (0076): the model's timeout, not the
    // short one, or a second tap after "Keine Verbindung" saves the recipe twice (review FE-2).
    const saved = await api(saving.id ? 'recipes/' + saving.id : 'recipes', saving.id ? 'PUT' : 'POST', body, { timeout: MODEL_MS });
    saving.id = saved.id; // saving again (photo upload failed, changed meanwhile) must not create a second recipe
    saving.mainBefore = body.collection;
    rows.forEach((row, n) => { row.stored.name = body.ingredients[n].name; });
    if (body.seasons) saving.seasonsBefore = JSON.stringify(body.seasons);
    try {
      await savePhoto(saving);
    } catch (e) {
      if (!e.offline) e.message = 'Rezept gespeichert, das Foto aber nicht: ' + e.message;
      throw e;
    }
    await refreshPage();
    const shown = await showRecipe(saved.id, undefined, undefined, () => still() && !changedSince(sent));
    if (!shown && still()) $('#em').textContent = UNSAVED;
  } catch (e) {
    if (e.offline || !still()) throw e;
    $('#em').textContent = e.message;
  } finally {
    saving.saving = false;
    const button = still() && $('#dlg [data-act=saveRecipe]');
    if (button && button !== el) { // once() unlocks only the one tapped
      button.disabled = false;
      button.removeAttribute('aria-busy');
      button.querySelector('.spinner').remove();
    }
  }
}));

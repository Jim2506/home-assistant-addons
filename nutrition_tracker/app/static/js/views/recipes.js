// Rezepte ("Meine Rezepte", decision 0039): own recipes made of products, e.g. "Milch mit Proteinpulver"
// (one portion) or a casserole (five portions, weighed when done). Private to the creator until shared
// with chosen persons or everyone in this Home Assistant; shared ones show "von <Name>". Only the creator
// changes, shares or deletes a recipe; others can copy it as their own. Diary entries copy the values.
import { api } from '../api.js';
import { $, ask, closeDialog, fab, on, once, openDialog, registerView, render, sheetHeader, state, toast } from '../core.js';
import { html, int, num, today } from '../format.js';
import { icon } from '../icons.js';
import { addDialog } from './add.js';
import { amountText, enterItems, enterRecipe, favoriteButton, recipeNote, unitOptions } from './entry-form.js';
import { productLabel, productThumb, scanDialog } from './products.js';
import { decimal, ingredientActions, ingredientRow, photoField, rowField } from '../recipe-form.js';
import { shrinkPhoto, toBase64 } from '../photos.js';
import { cached, copyOf, isOnline } from '../store.js';

const PHOTO_PX = 1200; // a recipe picture is shown small

let recipes = [];
let planner = []; // the Essensplaner's recipes (decision 0042), if it is installed
let filter = '';

registerView('recipes', async () => {
  [recipes, planner] = await Promise.all([cached('recipes'), cached('planner/recipes').catch(() => copyOf('planner/recipes', []))]);
  return html`
    <div class="hd"><h2>Rezepte</h2></div>
    <p class="row mut">Eigene Rezepte aus Produkten, mit Nährwerten pro Portion. Nur für dich, bis du sie teilst.</p>
    ${recipes.length + planner.length ? html`<div class="search">${icon('search')}<input enterkeyhint="search" id="rq" type="search" aria-label="Rezepte durchsuchen" placeholder="Rezepte durchsuchen …" value="${filter}" data-input="filterRecipes"></div>` : ''}
    <div id="rl">${recipeRows()}</div>
    ${fab({ act: 'newRecipe', label: 'Rezept hinzufügen' })}`;
});

const shareNote = (r) => {
  if (!r.mine) return `von ${r.owner.name}`;
  if (r.shared_all) return 'Geteilt mit allen';
  return r.shared_with.length ? `Geteilt mit ${r.shared_with.length === 1 ? '1 Person' : `${r.shared_with.length} Personen`}` : 'Nur für dich';
};

function recipeRows() {
  const q = filter.trim().toLowerCase();
  const fromPlanner = (q ? planner.filter((r) => r.name.toLowerCase().includes(q)) : planner);
  const planned = fromPlanner.length ? html`<h4>Aus dem Essensplaner</h4>
    <p class="row mut small-print">Nährwerte pro Portion, wie der Essensplaner sie aus den Zutaten berechnet. Ändern lassen sie sich nur dort.</p>
    <div class="list">${fromPlanner.map((r) => html`
    <button class="row product" data-act="enterPlanner" data-id="${r.id}">
      ${productThumb(r)}
      <span>${r.name}<small class="note">${int(r.per_portion.kcal)} kcal / Portion${r.estimated ? ' · geschätzt' : ''}</small></span>
    </button>`)}</div>` : '';
  if (!recipes.length) return html`<p class="empty">Noch keine eigenen Rezepte. Lege eins an für das, was du oft gleich zubereitest.</p>${planned}`;
  const shown = q ? recipes.filter((r) => r.name.toLowerCase().includes(q)) : recipes;
  if (!shown.length && !fromPlanner.length) return html`<p class="empty">Kein Rezept gefunden.</p>`;
  const group = (title, list) => (list.length ? html`<h4>${title}</h4><div class="list">${list.map((r) => html`
    <button class="row product" data-act="openRecipe" data-id="${r.id}">
      ${productThumb(r)}
      <span>${r.name}<small class="note">${int(r.per_portion.kcal)} kcal / Portion · ${shareNote(r)}</small></span>
    </button>`)}</div>` : '');
  return html`${group('Meine Rezepte', shown.filter((r) => r.mine))}${group('Mit mir geteilt', shown.filter((r) => !r.mine))}${planned}`;
}

on('filterRecipes', (el) => {
  filter = el.value;
  $('#rl').innerHTML = String(recipeRows());
});

// --- Recipe -----------------------------------------------------------------------------------------
let shown = null; // the recipe in the dialog

export function recipeDialog(r) {
  shown = r;
  const v = r.per_portion;
  // On top as in the Essensplaner's recipe (decision 0083): ✕, the heart, and edit for the creator; deleting is
  // in the editor.
  openDialog(html`
    ${sheetHeader({ title: r.name, lead: productThumb(r), actions: html`${favoriteButton('recipeFavorite', r.favorite)}${r.mine
      ? html`<button class="icon-btn" data-act="editRecipe" title="Bearbeiten" aria-label="Bearbeiten">${icon('edit')}</button>` : ''}` })}
    <small class="mut">${shareNote(r)}</small>
    <div class="values"><b>${int(v.kcal)} kcal</b><small>pro Portion${r.portion_grams ? ` (${num(r.portion_grams)} g)` : ''} · Fett ${num(v.fat)} · KH ${num(v.carbs)} · Eiweiß ${num(v.protein)} g</small></div>
    <p class="mut small-print">${num(r.servings)} ${r.servings === 1 ? 'Portion' : 'Portionen'}, zusammen ${r.grams ? `${num(r.grams)} g${r.total_grams ? ' (fertig gewogen)' : ''} und ` : ''}${int(r.totals.kcal)} kcal.</p>
    <h4>Zutaten</h4>
    <div class="list">${r.items.map((i) => html`<div class="row entry">${productThumb(i)}
      <span>${productLabel(i)}<small class="note">${i.quick ? `${num(i.amount)} × · ohne Produkt` : amountText(i)}${i.product_id == null && !i.quick ? ' · Produkt gelöscht' : ''}</small></span>
      <span class="q">${int(i.kcal)} kcal</span></div>`)}</div>
    <div class="row-actions">
      <button class="btn secondary" data-act="enterShownItems">${icon('food')}Zutaten einzeln eintragen</button>
      ${r.mine ? html`<button class="btn secondary" data-act="shareRecipe">${icon('people')}Teilen</button>`
      : html`<button class="btn secondary" data-act="copyRecipe">${icon('copy')}Als eigenes Rezept kopieren</button>`}
    </div>
    <div class="actions sticky">
      <button class="btn secondary" data-act="closeDialog">Schließen</button>
      <button class="btn" data-act="enterShownRecipe">Eintragen</button>
    </div>`);
}

// Offline from the copy on the phone; changing, sharing and copying need a connection.
on('openRecipe', async (el) => {
  const copy = copyOf('recipes', []).find((r) => String(r.id) === el.dataset.id);
  return recipeDialog(!isOnline() && copy ? copy : await api('recipes/' + el.dataset.id).catch((e) => { if (e.offline && copy) return copy; throw e; }));
});
on('enterShownRecipe', () => enterRecipe(shown));
on('enterShownItems', () => enterItems(shown));
on('enterPlanner', (el) => enterRecipe(planner.find((r) => String(r.id) === el.dataset.id)));

on('recipeFavorite', (el) => once(el, async () => {
  const favorite = !shown.favorite;
  await api(`recipes/${shown.id}/favorite`, favorite ? 'PUT' : 'DELETE');
  shown.favorite = favorite; // only once the server has it (review FE-10)
  el.outerHTML = String(favoriteButton('recipeFavorite', shown.favorite));
  toast(shown.favorite ? 'Zu den Favoriten hinzugefügt' : 'Aus den Favoriten entfernt');
}));

on('copyRecipe', async () => {
  const copy = await api(`recipes/${shown.id}/copy`, 'POST');
  await render();
  recipeDialog(copy);
  toast('Als eigenes Rezept kopiert');
});

on('deleteRecipe', async () => {
  const shared = shown.shared_all || shown.shared_with.length;
  const message = `„${shown.name}“ löschen? Eingetragenes bleibt im Tagebuch.${shared ? ' Wer es geteilt bekommen hat, sieht es dann nicht mehr.' : ''}`;
  if (!(await ask(message, { ok: 'Löschen', danger: true }))) return;
  await api('recipes/' + shown.id, 'DELETE');
  closeDialog();
  await render();
  toast('Rezept gelöscht');
});

// --- Sharing ----------------------------------------------------------------------------------------
on('shareRecipe', async () => {
  const persons = await api('persons');
  const r = shown;
  const mode = r.shared_all ? 'all' : r.shared_with.length ? 'some' : 'none';
  openDialog(html`
    <h3>„${r.name}“ teilen</h3>
    <p class="mut small-print">Nur mit Personen in diesem Home Assistant. Sie können das Rezept eintragen und kopieren, ändern kannst nur du.</p>
    <fieldset class="slot-pick"><legend>Wer sieht das Rezept?</legend>
      <label class="row toggle"><input type="radio" name="share" value="none" ${mode === 'none' ? html`checked` : ''} data-change="shareMode"><span>Nur ich</span></label>
      <label class="row toggle"><input type="radio" name="share" value="all" ${mode === 'all' ? html`checked` : ''} data-change="shareMode"><span>Alle in diesem Home Assistant
        <small>auch wer das Ernährungstagebuch erst später öffnet</small></span></label>
      <label class="row toggle"><input type="radio" name="share" value="some" ${mode === 'some' ? html`checked` : ''} data-change="shareMode" ${persons.length ? '' : html`disabled`}><span>Bestimmte Personen
        ${persons.length ? '' : html`<small>Noch hat niemand sonst das Ernährungstagebuch geöffnet.</small>`}</span></label>
    </fieldset>
    <div id="sp" class="share-persons" ${mode === 'some' ? '' : html`hidden`}>
      ${persons.map((p) => html`<label class="row toggle"><input type="checkbox" name="person" value="${p.id}" ${r.shared_with.includes(p.id) ? html`checked` : ''}><span>${p.name}</span></label>`)}
    </div>
    <div class="actions sticky">
      <p class="err" id="sm" role="status"></p>
      <button class="btn secondary" data-act="backToRecipe">Abbrechen</button>
      <button class="btn" data-act="saveSharing">Speichern</button>
    </div>`);
});

on('shareMode', () => { $('#sp').hidden = document.querySelector('input[name=share]:checked').value !== 'some'; });
on('backToRecipe', () => recipeDialog(shown));

on('saveSharing', async () => {
  const mode = document.querySelector('input[name=share]:checked').value;
  const persons = mode === 'some' ? [...document.querySelectorAll('input[name=person]:checked')].map((x) => x.value) : [];
  if (mode === 'some' && !persons.length) return ($('#sm').textContent = 'Bitte mindestens eine Person wählen.');
  const r = await api(`recipes/${shown.id}/sharing`, 'PUT', { all: mode === 'all', persons });
  await render();
  recipeDialog(r);
  toast(mode === 'none' ? 'Nur noch für dich' : 'Geteilt');
});

// --- Editor -----------------------------------------------------------------------------------------
// draft: the recipe being edited; items keep the product's basis for the live values. An item whose
// product was deleted keeps its number (item) and is saved as it is.
let draft = null;

const itemOf = (product) => ({
  product_id: product.id, item: null, name: product.name, brand: product.brand, image: product.image,
  basis: product, amount: product.portions?.length ? 1 : 100, unit: product.portions?.length ? 'portion' : 'g', portion: product.portions?.[0]?.name || null,
});

function recipeEditor() {
  const d = draft;
  openDialog(html`
    <h3>${d.id ? 'Rezept bearbeiten' : 'Neues Rezept'}</h3>
    ${photoField(d.photo ? `data:image/jpeg;base64,${d.photo}` : d.image, { pick: 'recipePhoto', drop: 'dropRecipePhoto' })}
    <label>Name<input id="rn" maxlength="200" value="${d.name}" placeholder="z. B. Milch mit Proteinpulver"></label>
    <div class="two">
      <label>Portionen<input id="rs" inputmode="decimal" autocomplete="off" value="${num(d.servings)}" data-input="recipeChanged"></label>
      <label>Gewicht fertig (g)<input id="rg" inputmode="decimal" autocomplete="off" value="${d.total_grams == null ? '' : num(d.total_grams)}" placeholder="Summe" data-input="recipeChanged"></label>
    </div>
    <p class="mut small-print">Das Gewicht fertig nur angeben, wenn es sich beim Kochen ändert (z. B. Nudeln, Auflauf). Dann lässt sich auch in Gramm eintragen.</p>
    <h4>Zutaten</h4>
    <div id="ri">${itemRows()}</div>
    ${ingredientActions([['addIngredient', 'search', 'Zutat suchen'], ['scanIngredient', 'barcode', 'Scannen'], ['addQuickItem', 'plus', 'Ohne Produkt']])}
    <p class="mut small-print">„Ohne Produkt“ für Kleinigkeiten wie eine Prise Salz oder einen Löffel Öl: nur Name und kcal.</p>
    <div class="values" id="rv"></div>
    <div class="actions sticky">
      <p class="err" id="rm" role="status"></p>
      ${d.id ? html`<button class="btn danger" data-act="deleteRecipe">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="${d.id ? 'cancelRecipeEdit' : 'closeDialog'}">Abbrechen</button>
      <button class="btn" data-act="saveRecipe">Speichern</button>
    </div>`);
  showRecipeValues();
}

// The rows (js/recipe-form.js, decision 0076): a product with amount and unit, or an item without
// product: how many, and its kcal each.
const ACTS = { input: 'recipeChanged', remove: 'removeIngredient' };
const unitKey = (i) => (i.unit === 'portion' ? `portion:${i.portion}` : i.unit);
const itemRows = () => (draft.items.length ? html`<div class="list">${draft.items.map((i, n) => (i.quick
  ? ingredientRow({ n, name: i.name, namePlaceholder: 'z. B. Prise Salz', amount: i.amount, acts: ACTS,
    extra: html`<span class="mut">×</span><input class="ik" inputmode="decimal" autocomplete="off" value="${i.kcal == null ? '' : num(i.kcal)}"
      placeholder="kcal" aria-label="kcal je Stück" data-i="${n}" data-input="recipeChanged"><span class="mut">kcal</span>` })
  : ingredientRow({ n, image: i.image, title: i.name, label: productLabel(i), amount: i.amount, acts: ACTS,
    units: unitOptions(i.basis).map(([k, label]) => [k, label]), unit: unitKey(i) })))}</div>`
  : html`<p class="mut small-print">Noch keine Zutaten.</p>`);

// Reads the form into draft; grams per item for the live values.
function readDraft() {
  draft.name = $('#rn').value.trim();
  draft.servings = decimal($('#rs').value);
  draft.total_grams = decimal($('#rg').value);
  for (const row of document.querySelectorAll('#ri .row.ingredient')) {
    const i = draft.items[Number(row.dataset.i)];
    i.amount = decimal(rowField(row, 'ia'));
    if (i.quick) {
      i.name = rowField(row, 'in');
      i.kcal = decimal(rowField(row, 'ik'));
      continue;
    }
    const key = rowField(row, 'iu');
    const [unit, portion] = key.split(/:(.*)/s);
    i.unit = unit;
    i.portion = portion || null;
    const per = unitOptions(i.basis).find(([k]) => k === key)?.[2];
    i.grams = i.amount > 0 && per ? i.amount * per : null;
  }
}

function showRecipeValues() {
  readDraft();
  let kcal = 0;
  draft.items.forEach((i, n) => {
    const k = i.quick ? (i.kcal == null || !(i.amount > 0) ? null : i.kcal * i.amount)
      : i.grams == null || i.basis.kcal == null ? null : (i.basis.kcal * i.grams) / 100;
    kcal += k || 0;
    $(`#ri .row[data-i="${n}"] .note`).textContent = k == null ? 'ohne kcal' : `${int(k)} kcal`;
  });
  const servings = draft.servings > 0 ? draft.servings : null;
  const below = !draft.items.length ? 'Noch keine Zutaten.' : servings ? `${int(kcal / servings)} kcal pro Portion` : 'Bitte die Portionen angeben.';
  $('#rv').innerHTML = String(html`<b>${int(kcal)} kcal</b><small>${below}</small>`);
}
on('recipeChanged', showRecipeValues);

on('newRecipe', () => {
  draft = { id: null, name: '', servings: 1, total_grams: null, items: [], image: null, photo: null, dropPhoto: false };
  recipeEditor();
});
on('editRecipe', () => {
  const r = shown;
  draft = { id: r.id, name: r.name, servings: r.servings, total_grams: r.total_grams, image: r.image, photo: null, dropPhoto: false,
    items: r.items.map((i) => (i.quick ? { quick: true, name: i.name, kcal: i.basis.kcal, protein: i.basis.protein, carbs: i.basis.carbs,
      fat: i.basis.fat, amount: i.amount } : { ...i, item: i.product_id == null ? i.pos : null })) };
  recipeEditor();
});
on('cancelRecipeEdit', () => recipeDialog(shown));

on('addIngredient', () => {
  readDraft();
  return addDialog({ day: state.day || today(), slot: 'morning', times: { noon_from: '11:00', evening_from: '15:00' },
    pick: (product) => { draft.items.push(itemOf(product)); recipeEditor(); }, back: recipeEditor });
});
on('scanIngredient', () => {
  readDraft();
  return scanDialog({ title: 'Zutat scannen', onProduct: (product) => { draft.items.push(itemOf(product)); recipeEditor(); }, onCancel: recipeEditor });
});
on('addQuickItem', () => {
  readDraft();
  draft.items.push({ quick: true, name: '', kcal: null, amount: 1 });
  recipeEditor();
  $(`#ri .row[data-i="${draft.items.length - 1}"] .in`).focus();
});
// The picture (decision 0075): scaled on the phone, sent with "Speichern".
on('recipePhoto', async (el) => {
  const file = el.files[0];
  if (!file) return;
  readDraft();
  try {
    draft.photo = await toBase64(await shrinkPhoto(file, PHOTO_PX));
  } catch (e) {
    return toast(e.message);
  }
  draft.dropPhoto = false;
  recipeEditor();
});
on('dropRecipePhoto', () => {
  readDraft();
  Object.assign(draft, { photo: null, image: null, dropPhoto: true });
  recipeEditor();
});
on('removeIngredient', (el) => {
  readDraft();
  draft.items.splice(Number(el.dataset.i), 1);
  recipeEditor();
});

on('saveRecipe', async (el) => {
  readDraft();
  const d = draft;
  const error = !d.name ? 'Bitte einen Namen angeben.'
    : !(d.servings > 0) ? 'Bitte die Zahl der Portionen angeben.'
    : Number.isNaN(d.total_grams) || d.total_grams === 0 ? 'Das Gewicht muss eine Zahl sein.'
    : !d.items.length ? 'Bitte mindestens eine Zutat hinzufügen.'
    : d.items.some((i) => !(i.amount > 0)) ? 'Bitte bei jeder Zutat eine Menge angeben.'
    : d.items.some((i) => i.quick && (!i.name || !(i.kcal >= 0))) ? 'Bitte bei jeder Zutat ohne Produkt Name und kcal angeben.' : null;
  if (error) return ($('#rm').textContent = error);
  const body = { name: d.name, servings: d.servings, total_grams: d.total_grams, photo: d.photo, drop_photo: d.dropPhoto,
    items: d.items.map((i) => (i.quick
      ? { quick: { name: i.name, kcal: i.kcal, protein: i.protein ?? null, carbs: i.carbs ?? null, fat: i.fat ?? null }, amount: i.amount }
      : { product_id: i.product_id, item: i.item, amount: i.amount, unit: i.unit, portion: i.portion })) };
  el.disabled = true;
  let saved;
  try {
    saved = await api(d.id ? 'recipes/' + d.id : 'recipes', d.id ? 'PUT' : 'POST', body);
  } catch (e) {
    el.disabled = false;
    if (e.offline) throw e;
    return ($('#rm').textContent = e.message);
  }
  await render();
  recipeDialog(saved);
  toast('Rezept gespeichert');
});

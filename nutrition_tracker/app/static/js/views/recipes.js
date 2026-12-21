// Rezepte ("Meine Rezepte", decision 0039): own recipes made of products, e.g. "Milch mit Proteinpulver"
// (one portion) or a casserole (five portions, weighed when done). Private to the creator until shared
// with chosen persons or everyone in this Home Assistant; shared ones show "von <Name>". Only the creator
// changes, shares or deletes a recipe; others can copy it as their own. Diary entries copy the values.
import { api } from '../api.js';
import { $, ask, closeDialog, on, openDialog, registerView, render, state, toast } from '../core.js';
import { html, int, num, placeholder, today } from '../format.js';
import { icon } from '../icons.js';
import { addDialog, amountText, enterRecipe, recipeNote, unitOptions } from './add.js';
import { productLabel, productThumb } from './products.js';
import { cached, copyOf, isOnline } from '../store.js';

let recipes = [];
let planner = []; // the Essensplaner's recipes (decision 0042), if it is installed
let filter = '';

registerView('recipes', async () => {
  [recipes, planner] = await Promise.all([cached('recipes'), cached('planner/recipes').catch(() => copyOf('planner/recipes', []))]);
  return html`
    <div class="hd"><h2>Rezepte</h2></div>
    <p class="row mut">Eigene Rezepte aus Produkten, mit Nährwerten pro Portion. Nur für dich, bis du sie teilst.</p>
    <div class="pad-actions"><button class="btn" data-act="newRecipe">${icon('plus')}Neues Rezept</button></div>
    ${recipes.length + planner.length > 6 ? html`<div class="search">${icon('search')}<input enterkeyhint="search" id="rq" type="search" aria-label="Rezepte filtern" placeholder="Rezepte filtern …" value="${filter}" data-input="filterRecipes"></div>` : ''}
    <div id="rl">${recipeRows()}</div>`;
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
      ${placeholder(r.name)}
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
  openDialog(html`
    <div class="dlg-hd">${placeholder(r.name)}<h3>${r.name}</h3>
      <button class="icon-btn ${r.favorite ? 'on' : ''}" data-act="recipeFavorite" aria-pressed="${r.favorite}" title="Favorit" aria-label="Favorit">${icon(r.favorite ? 'star' : 'starOutline')}</button></div>
    <small class="mut">${shareNote(r)}</small>
    <div class="values"><b>${int(v.kcal)} kcal</b><small>pro Portion (${num(r.portion_grams)} g) · Fett ${num(v.fat)} · KH ${num(v.carbs)} · Eiweiß ${num(v.protein)} g</small></div>
    <p class="mut small-print">${num(r.servings)} ${r.servings === 1 ? 'Portion' : 'Portionen'}, zusammen ${num(r.grams)} g${r.total_grams ? ' (fertig gewogen)' : ''} und ${int(r.totals.kcal)} kcal.</p>
    <h4>Zutaten</h4>
    <div class="list">${r.items.map((i) => html`<div class="row entry">${productThumb(i)}
      <span>${productLabel(i)}<small class="note">${amountText(i)}${i.product_id == null ? ' · Produkt gelöscht' : ''}</small></span>
      <span class="q">${int(i.kcal)} kcal</span></div>`)}</div>
    <div class="row-actions">
      ${r.mine ? html`
        <button class="btn secondary" data-act="editRecipe">${icon('edit')}Bearbeiten</button>
        <button class="btn secondary" data-act="shareRecipe">${icon('people')}Teilen</button>`
      : html`<button class="btn secondary" data-act="copyRecipe">${icon('copy')}Als eigenes Rezept kopieren</button>`}
      ${r.mine ? html`<button class="btn danger" data-act="deleteRecipe">${icon('delete')}Löschen</button>` : ''}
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
on('enterPlanner', (el) => enterRecipe(planner.find((r) => String(r.id) === el.dataset.id)));

on('recipeFavorite', async (el) => {
  shown.favorite = !shown.favorite;
  await api(`recipes/${shown.id}/favorite`, shown.favorite ? 'PUT' : 'DELETE');
  el.classList.toggle('on', shown.favorite);
  el.setAttribute('aria-pressed', shown.favorite);
  el.innerHTML = String(icon(shown.favorite ? 'star' : 'starOutline'));
  toast(shown.favorite ? 'Zu den Favoriten hinzugefügt' : 'Aus den Favoriten entfernt');
});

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
    <p class="err" id="sm" role="status"></p>
    <div class="actions sticky">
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
    <label>Name<input id="rn" maxlength="200" value="${d.name}" placeholder="z. B. Milch mit Proteinpulver"></label>
    <div class="two">
      <label>Portionen<input id="rs" inputmode="decimal" autocomplete="off" value="${num(d.servings)}" data-input="recipeChanged"></label>
      <label>Gewicht fertig (g)<input id="rg" inputmode="decimal" autocomplete="off" value="${d.total_grams == null ? '' : num(d.total_grams)}" placeholder="Summe" data-input="recipeChanged"></label>
    </div>
    <p class="mut small-print">Das Gewicht fertig nur angeben, wenn es sich beim Kochen ändert (z. B. Nudeln, Auflauf). Dann lässt sich auch in Gramm eintragen.</p>
    <h4>Zutaten</h4>
    <div id="ri">${itemRows()}</div>
    <button class="chip" data-act="addIngredient">${icon('plus')}Zutat</button>
    <div class="values" id="rv"></div>
    <p class="err" id="rm" role="status"></p>
    <div class="actions sticky">
      <button class="btn secondary" data-act="${d.id ? 'cancelRecipeEdit' : 'closeDialog'}">Abbrechen</button>
      <button class="btn" data-act="saveRecipe">Speichern</button>
    </div>`);
  showRecipeValues();
}

const itemRows = () => (draft.items.length ? html`<div class="list">${draft.items.map((i, n) => {
  const key = i.unit === 'portion' ? `portion:${i.portion}` : i.unit;
  return html`<div class="row ingredient">${productThumb(i)}
    <span>${productLabel(i)}<small class="note" id="rk-${n}"></small>
      <span class="input-row"><input id="ra-${n}" inputmode="decimal" autocomplete="off" value="${num(i.amount)}" aria-label="Menge" data-input="recipeChanged">
        <select id="ru-${n}" aria-label="Einheit" data-change="recipeChanged">${unitOptions(i.basis).map(([k, label]) => html`<option value="${k}" ${k === key ? html`selected` : ''}>${label}</option>`)}</select></span></span>
    <button class="icon-btn" data-act="removeIngredient" data-i="${n}" aria-label="${i.name} entfernen" title="Entfernen">${icon('close')}</button></div>`;
})}</div>` : html`<p class="mut small-print">Noch keine Zutaten.</p>`);

const decimal = (id) => {
  const v = $('#' + id).value.trim().replace(',', '.');
  return v === '' ? null : Number(v);
};

// Reads the form into draft; grams per item for the live values.
function readDraft() {
  draft.name = $('#rn').value.trim();
  draft.servings = decimal('rs');
  draft.total_grams = decimal('rg');
  draft.items.forEach((i, n) => {
    i.amount = decimal('ra-' + n);
    const [unit, portion] = $('#ru-' + n).value.split(/:(.*)/s);
    i.unit = unit;
    i.portion = portion || null;
    const per = unitOptions(i.basis).find(([k]) => k === $('#ru-' + n).value)?.[2];
    i.grams = i.amount > 0 && per ? i.amount * per : null;
  });
}

function showRecipeValues() {
  readDraft();
  let kcal = 0;
  draft.items.forEach((i, n) => {
    const k = i.grams == null || i.basis.kcal == null ? null : (i.basis.kcal * i.grams) / 100;
    kcal += k || 0;
    $('#rk-' + n).textContent = k == null ? 'ohne kcal' : `${int(k)} kcal`;
  });
  const servings = draft.servings > 0 ? draft.servings : null;
  $('#rv').innerHTML = String(draft.items.length ? html`<b>${int(kcal)} kcal</b><small>${servings ? `${int(kcal / servings)} kcal pro Portion` : 'Bitte die Portionen angeben.'}</small>` : '');
}
on('recipeChanged', showRecipeValues);

on('newRecipe', () => {
  draft = { id: null, name: '', servings: 1, total_grams: null, items: [] };
  recipeEditor();
});
on('editRecipe', () => {
  const r = shown;
  draft = { id: r.id, name: r.name, servings: r.servings, total_grams: r.total_grams,
    items: r.items.map((i) => ({ ...i, item: i.product_id == null ? i.pos : null })) };
  recipeEditor();
});
on('cancelRecipeEdit', () => recipeDialog(shown));

on('addIngredient', () => {
  readDraft();
  return addDialog({ day: state.day || today(), slot: 'morning', times: { noon_from: '11:00', evening_from: '15:00' },
    pick: (product) => { draft.items.push(itemOf(product)); recipeEditor(); }, back: recipeEditor });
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
    : d.items.some((i) => !(i.amount > 0)) ? 'Bitte bei jeder Zutat eine Menge angeben.' : null;
  if (error) return ($('#rm').textContent = error);
  const body = { name: d.name, servings: d.servings, total_grams: d.total_grams,
    items: d.items.map((i) => ({ product_id: i.product_id, item: i.item, amount: i.amount, unit: i.unit, portion: i.portion })) };
  el.disabled = true;
  let saved;
  try {
    saved = await api(d.id ? 'recipes/' + d.id : 'recipes', d.id ? 'PUT' : 'POST', body);
  } catch (e) {
    if (e.offline) throw e;
    el.disabled = false;
    return ($('#rm').textContent = e.message);
  }
  await render();
  recipeDialog(saved);
  toast('Rezept gespeichert');
});

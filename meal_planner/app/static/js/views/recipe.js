// Recipe dialogs: detail view, planning, editor (decision 0009) and import.
import { api } from '../api.js';
import { $, ask, closeDialog, on, once, openDialog, render, state, toast } from '../core.js';
import { addDays, fmt, html, iso, minutes, monday, num, parseAmount, placeholder, totalMinutes } from '../format.js';
import { icon } from '../icons.js';
import { defaultServings, household, householdNow, shares } from '../household.js';
import { importEvents, trackImport } from '../imports.js';
import { shrinkPhoto, toBase64 } from '../photos.js';
import { ingredientProductDialog } from './products.js';
import { MODEL_MS, scanDialog } from '../product-form.js';
import { ingredientActions, ingredientRow, photoField, rowField } from '../recipe-form.js';
import { checkDialog } from './check.js';
import {
  NEW_COLLECTION_MISSING, collectionPicker, currentCollection, pickedCollection, recipeCollections,
} from './collections.js';

// --- Detail -------------------------------------------------------------------------------
// Opened from the planner (data-servings set), amounts are scaled to the planned servings and
// the plan/list actions are left out (the planner card has them).
// The − / + stepper scales the amounts for this view only; Einplanen / Einkaufsliste take the
// servings shown.
let shown = null; // { r, servings } of the open recipe

// The variant ("light") matters when buying, the preparation ("gewürfelt") when cooking.
const hints = (i) => [i.note, i.prep].filter(Boolean).join(', ');
// Tapping an ingredient opens its product (decision 0034); the linked product shows below the name.
const ingredientList = (r, servings) => {
  const factor = servings && r.servings ? servings / r.servings : 1;
  return r.ingredients.map((i, n) => html`
    <li class="linkable" data-act="ingredientProduct" data-enter="ingredientProduct" data-index="${n}" tabindex="0"
      title="Produkt wählen"><span class="amt">${i.amount == null ? '' : fmt(i.amount * factor, i.unit)}</span>
      <span>${i.name}${hints(i) ? html` <small>${hints(i)}</small>` : ''}${i.product ? html`
        <span class="product-name">${icon('product')}${i.product.brand ? `${i.product.brand} ` : ''}${i.product.name}</span>` : ''}</span></li>`);
};

on('ingredientProduct', (el) => {
  const { r, servings, planned } = shown;
  const i = r.ingredients[+el.dataset.index];
  return ingredientProductDialog(i.name, i.product, async () => {
    await showRecipe(r.id, planned, servings);
    return render();
  });
});

export async function showRecipe(id, servings, view = servings) {
  const [r] = await Promise.all([api('recipes/' + id), household()]);
  shown = { r, servings: view || defaultServings(r), planned: servings }; // the recipe's servings (decision 0078)
  const source = /^https?:\/\//.test(r.source_url || '')
    ? html`<a class="chip" href="${r.source_url}" target="_blank" rel="noopener">${icon('external')}Original</a>` : '';
  openDialog(html`
    <div class="hero">
      ${r.thumbnail ? html`<img src="${r.thumbnail}" alt="">` : placeholder(r.title, 'ph big')}
      <button class="icon-btn over" data-act="closeDialog" title="Schließen" aria-label="Schließen">${icon('close')}</button>
      <button class="icon-btn over right" data-act="editRecipe" data-id="${r.id}" title="Bearbeiten" aria-label="Bearbeiten">${icon('edit')}</button>
    </div>
    <h3 tabindex="-1" autofocus>${r.title}</h3>
    <div class="chips">
      <span class="chip stepper" role="group" aria-label="Portionen">
        ${icon('people')}
        <button class="icon-btn" data-act="scaleRecipe" data-delta="-1" title="Weniger Portionen" aria-label="Weniger Portionen"
          ${shown.servings <= 1 ? html`disabled` : ''}>${icon('minus')}</button>
        <span id="rs">${shown.servings} Portionen</span>
        <button class="icon-btn" data-act="scaleRecipe" data-delta="1" title="Mehr Portionen" aria-label="Mehr Portionen"
          ${shown.servings >= 100 ? html`disabled` : ''}>${icon('plus')}</button>
      </span>
      ${r.servings_guessed && !servings ? html`<button class="chip warn" data-act="editRecipe" data-id="${r.id}"
        title="Das Rezept nennt keine Portionen; angenommen sind ${r.servings}. Im Editor prüfen.">Portionen geschätzt</button>` : ''}
      ${recipeCollections(r).map((c) => html`<span class="chip">${icon('folder')}${c}</span>`)}
      ${r.tags.map((t) => html`<span class="chip">${icon('tag')}${t}</span>`)}
      ${seasonChip(r)}
      ${source}
    </div>
    ${stars(r, servings)}
    ${factsBlock(r)}
    ${r.notes ? html`
      <button class="notes" data-act="editNotes" title="Notiz ändern">${icon('note')}<span>${r.notes}</span></button>`
      : html`<button class="chip" data-act="editNotes">${icon('note')}Notiz hinzufügen</button>`}
    <h4>Zutaten</h4>
    <ul class="ingredients" id="ri">${ingredientList(r, shown.servings)}</ul>
    ${r.steps.length ? html`
      <h4>Zubereitung <button class="chip cook-btn" data-act="cook" data-id="${r.id}" data-servings="${shown.servings}">${icon('cook')}Kochmodus</button></h4>
      <ol class="steps">${r.steps.map((s) => html`<li>${s}</li>`)}</ol>` : ''}
    ${servings ? '' : html`
      <div class="actions sticky">
        <button class="btn secondary" data-act="listRecipe" data-id="${r.id}">${icon('cartPlus')}Einkaufsliste</button>
        <button class="btn" data-act="planRecipe" data-id="${r.id}">${icon('plan')}Einplanen</button>
      </div>`}`);
}
// The seasons it fits (decision 0078), only when they are not all of them.
const seasonChip = (r) => (r.seasons?.length && r.seasons.length < SEASONS.length
  ? html`<span class="chip" title="Passt in diese Jahreszeiten; außerhalb schlägt der Planer es nicht vor">${icon('plan')}${r.seasons.join(', ')}</span>` : '');
// data-servings: opened from the planner (planned servings); data-view: servings shown before.
on('showRecipe', (el) => showRecipe(+el.dataset.id, +el.dataset.servings || null, +el.dataset.view || undefined));

// Only the amounts and the number are redrawn.
on('scaleRecipe', (el) => {
  shown.servings = Math.min(100, Math.max(1, shown.servings + +el.dataset.delta));
  $('#ri').innerHTML = String(ingredientList(shown.r, shown.servings));
  $('#rs').textContent = `${shown.servings} Portionen`;
  const cook = $('.cook-btn');
  if (cook) cook.dataset.servings = shown.servings;
  const [less, more] = el.closest('.stepper').querySelectorAll('button');
  less.disabled = shown.servings <= 1;
  more.disabled = shown.servings >= 100;
});

// Rating: 1-5 stars for the household; tapping the current rating removes it.
const stars = (r, servings) => html`
  <div class="stars" role="group" aria-label="Bewertung">${[1, 2, 3, 4, 5].map((n) => html`
    <button class="icon-btn ${n <= (r.rating || 0) ? 'on' : ''}" data-act="rateRecipe" data-id="${r.id}" data-rating="${n}"
      data-current="${r.rating ?? ''}" data-servings="${servings ?? ''}" title="${n} ${n === 1 ? 'Stern' : 'Sterne'}" aria-label="${n} ${n === 1 ? 'Stern' : 'Sterne'}">${icon(n <= (r.rating || 0) ? 'star' : 'starOutline')}</button>`)}
  </div>`;

on('rateRecipe', async (el) => {
  const rating = +el.dataset.rating === +el.dataset.current ? null : +el.dataset.rating;
  await api(`recipes/${el.dataset.id}/rating`, 'PUT', { rating });
  await showRecipe(+el.dataset.id, +el.dataset.servings || null, shown?.servings);
  return render(); // cards show the rating
});

// Working/cooking time and nutrition per serving (decision 0033): from the source or estimated by
// the model; "Zeiten und Nährwerte ermitteln" / the refresh button asks the model for them.
const NUTRIENTS = [['protein', 'Eiweiß'], ['carbs', 'Kohlenhydrate'], ['fat', 'Fett']];
const estimated = (yes) => (yes ? html` <small class="mut">geschätzt</small>` : '');
// r.nutrition (decision 0034): from the source, the model's whole-dish guess, or calculated from the
// ingredients (own products, generic values for the rest); basis says which.
function basisText(n) {
  if (n.basis !== 'ingredients') return '';
  const parts = [];
  if (n.products) parts.push(`${n.products} mit eigenem Produkt`);
  if (n.estimated) parts.push(`${n.estimated} geschätzt`);
  if (n.missing.length) parts.push(`ohne ${n.missing.join(', ')}`);
  return `Aus den Zutaten berechnet: ${parts.join(', ')}`;
}
function factsBlock(r) {
  const f = r.facts;
  const n = r.nutrition;
  if (!f && !n) return html`<button class="chip" data-act="fillFacts" data-id="${r.id}">${icon('nutrition')}Zeiten und Nährwerte ermitteln</button>`;
  const total = totalMinutes(f);
  const values = n ? [n.kcal != null ? `${n.kcal} kcal` : '', ...NUTRIENTS.filter(([k]) => n[k] != null).map(([k, label]) => `${n[k]} g ${label}`)].filter(Boolean) : [];
  return html`<div class="facts">
    <div>
      ${total == null ? '' : html`<p>${icon('timer')}<span>${f.prep_minutes != null && f.cook_minutes
        ? `${minutes(f.prep_minutes)} Arbeitszeit · ${minutes(total)} gesamt` : `${minutes(total)} gesamt`}${estimated(f.times_estimated)}</span></p>`}
      ${values.length ? html`<p>${icon('nutrition')}<span>${values.join(' · ')} pro Portion${estimated(n.basis === 'estimate')}${n.basis === 'ingredients'
        ? html`<small class="basis">${basisText(n)}</small>` : ''}</span></p>` : ''}
    </div>
    <button class="icon-btn" data-act="fillFacts" data-id="${r.id}" title="Neu ermitteln" aria-label="Zeiten und Nährwerte neu ermitteln">${icon('refresh')}</button>
  </div>`;
}
const FACTS_TIMEOUT_MS = 90000; // one model request
on('fillFacts', async (el) => {
  const { servings, planned } = shown;
  el.disabled = true;
  el.innerHTML = String(html`${icon('pending')}${el.classList.contains('chip') ? 'Wird ermittelt …' : ''}`);
  try {
    await api(`recipes/${el.dataset.id}/facts`, 'POST', {}, { timeout: FACTS_TIMEOUT_MS });
  } catch (e) {
    if (e.offline) throw e;
    toast(e.message);
  }
  await showRecipe(+el.dataset.id, planned, servings);
  return render(); // cards show the time
});

// The household's own notes, e.g. "nächstes Mal weniger Salz" (decision 0030).
on('editNotes', () => {
  const { r, servings, planned } = shown;
  openDialog(html`
    <h3>Notiz zu „${r.title}“</h3>
    <textarea id="nt" rows="5" placeholder="z. B. Nächstes Mal weniger Salz, passt gut zu Reis">${r.notes || ''}</textarea>
    <div class="actions">
      <button class="btn secondary" data-act="showRecipe" data-id="${r.id}" data-servings="${planned ?? ''}" data-view="${servings}">Abbrechen</button>
      <button class="btn" data-act="saveNotes">Speichern</button>
    </div>`);
  $('#nt').focus();
});
on('saveNotes', async () => {
  const { r, servings, planned } = shown;
  await api(`recipes/${r.id}/notes`, 'PUT', { notes: $('#nt').value });
  return showRecipe(r.id, planned, servings);
});

// From the collections: put a recipe on the list without planning it, after the check dialog.
on('listRecipe', () => {
  const { r, servings } = shown;
  return checkDialog({
    recipe: r,
    servings,
    back: () => showRecipe(r.id, null, servings),
    save: async (excluded) => {
      await api('shopping/recipes', 'POST', { recipe_id: r.id, servings, excluded });
      await showRecipe(r.id, null, servings);
      toast('Auf der Einkaufsliste', { action: 'Ansehen', run: () => { closeDialog(); state.tab = 'shop'; return render(); } });
    },
  });
});

// --- Planning: one or several days, optionally as meal prep (decisions 0028, 0078) -------------
export const SEASONS = ['Frühling', 'Sommer', 'Herbst', 'Winter']; // the server's importer.SEASONS
const PLAN_DAYS = 14;
export const MEALS = ['Frühstück', 'Mittag', 'Abend']; // optional slot of a plan entry (decision 0030)
export const mealSelect = (id, selected = '') => html`
  <select id="${id}"><option value="">Egal</option>${MEALS.map((m) => html`<option ${m === selected ? html`selected` : ''}>${m}</option>`)}</select>`;
const longDay = (d) => d.toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });
const weekday = (d) => d.toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '');

// recipes: a recipe select (planner); else recipeId. start: first day offered; day: preselected.
// after: 'planner' re-renders the planner, else a confirmation offers to open it. back: markup
// of the cancel button. From the planner, "Ohne Rezept" plans an own text instead (decision 0035);
// free: start with it (no recipes yet). meal: preselected slot. fixed: servings stay when another recipe
// is chosen ("Etwas dazu einplanen" for the portions missing, decision 0078).
export function planForm({ recipeId, servings, recipes, start = new Date(), day = iso(start), back, after = '', free = false, meal = '', fixed = false }) {
  const days = Array.from({ length: PLAN_DAYS }, (_, i) => addDays(start, i));
  const today = iso(new Date());
  openDialog(html`
    <h3>Einplanen</h3>
    ${recipes ? html`<div class="chips" role="group" aria-label="Art des Eintrags">
      <button class="chip ${free ? '' : 'on'}" data-act="planMode" data-free="" aria-pressed="${free ? 'false' : 'true'}"
        ${recipes.length ? '' : html`disabled`}>${icon('food')}Rezept</button>
      <button class="chip ${free ? 'on' : ''}" data-act="planMode" data-free="1" aria-pressed="${free ? 'true' : 'false'}">${icon('note')}Ohne Rezept</button>
    </div>
    <label class="for-recipe" ${free ? html`hidden` : ''}>Rezept<select id="pr" data-change="planRecipeChanged">${recipes.map((r) => html`
      <option value="${r.id}" data-servings="${defaultServings(r)}" ${r.id === recipeId ? html`selected` : ''}>${r.title}</option>`)}</select></label>
    <label class="for-free" ${free ? '' : html`hidden`}>Was gibt es?<input id="pt" maxlength="100" placeholder="z. B. Essen bei Oma, Pizza bestellen"></label>` : ''}
    <div class="two">
      <label class="for-recipe" ${free ? html`hidden` : ''}>Portionen<input id="ps" inputmode="numeric" value="${servings ?? ''}"
        data-input="planHint" ${fixed ? html`data-fixed="1"` : ''}></label>
      <label>Mahlzeit${mealSelect('pml', meal)}</label>
    </div>
    <p id="ph" class="mut small-print for-recipe" aria-live="polite" ${free ? html`hidden` : ''}></p>
    <fieldset class="daypick" id="pd"><legend>An welchen Tagen?</legend>${days.map((d) => html`
      <label title="${longDay(d)}"><input type="checkbox" value="${iso(d)}" aria-label="${longDay(d)}" data-change="planDaysChanged"
        ${iso(d) === day ? html`checked` : ''}><span>${iso(d) === today ? 'Heute' : weekday(d)}</span><b>${d.getDate()}.</b></label>`)}
    </fieldset>
    <label class="row toggle" id="pm-row" hidden><input type="checkbox" id="pm" data-change="planHint">
      <span>Meal Prep<small>Einmal am ersten Tag kochen, an den anderen Tagen gibt es, was übrig bleibt. Eingekauft wird nur für den Kochtag.</small></span></label>
    <p id="pe" class="err"></p>
    <div class="actions">
      ${back || html`<button class="btn secondary" data-act="closeDialog">Abbrechen</button>`}
      <button class="btn" data-act="savePlan" data-id="${recipes ? '' : recipeId}" data-after="${after}">${icon('plan')}Einplanen</button>
    </div>`);
  planHint();
}
on('planRecipeChanged', (el) => {
  if (!$('#ps').dataset.fixed) $('#ps').value = el.selectedOptions[0].dataset.servings;
  planHint();
});
const planFree = () => !!$('.for-free') && !$('.for-free').hidden;
on('planDaysChanged', () => {
  $('#pm-row').hidden = planFree() || document.querySelectorAll('#pd input:checked').length < 2;
  planHint();
});

// What the portions do for the household (decision 0078): enough, left over or short; with meal prep what each
// day gets of them, and a button to cook enough for every day.
const portions = (n) => `${n} ${n === 1 ? 'Portion' : 'Portionen'}`;
export function planHintText(cooked, days, mealPrep, persons) {
  if (!(cooked >= 1)) return { text: '' };
  if (mealPrep && days.length > 1) {
    const split = shares(cooked, days.length, persons);
    const each = days.map((d, n) => `${d} ${split[n]}`).join(' · ');
    const empty = days.find((d, n) => !split[n]);
    if (!persons) return { text: `Aufgeteilt: ${each}`, empty };
    const missing = split.reduce((s, n) => s + Math.max(0, persons - n), 0);
    const left = cooked - persons * days.length;
    return { text: `Pro Tag: ${each}${missing ? ` · es fehlen ${portions(missing)}` : left > 0 ? ` · ${portions(left)} bleiben übrig` : ''}`,
      enough: missing ? persons * days.length : null, empty };
  }
  if (!persons) return { text: '' };
  if (cooked < persons) return { text: `Reicht für ${cooked} von ${persons}.`, short: true };
  return { text: cooked === persons ? `Reicht für ${persons}.` : `${persons} essen mit · ${portions(cooked - persons)} ${cooked - persons === 1 ? 'bleibt' : 'bleiben'} übrig` };
}
function planHint() {
  const box = $('#ph');
  if (!box) return;
  const checked = [...document.querySelectorAll('#pd input:checked')];
  const days = checked.map((b) => new Date(b.value + 'T12:00').toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', ''));
  const mealPrep = !planFree() && checked.length > 1 && $('#pm').checked;
  const { text, enough, empty } = planHintText(+$('#ps').value, days, mealPrep, householdNow());
  box.innerHTML = String(html`${empty ? `Für ${empty} bleibt nichts übrig. ` : ''}${text}${enough
    ? html` <button class="chip" data-act="planEnough" data-n="${enough}">Für alle Tage: ${enough} kochen</button>` : ''}`);
}
on('planHint', planHint);
on('planEnough', (el) => {
  $('#ps').value = el.dataset.n;
  planHint();
});
on('planMode', (el) => {
  const free = !!el.dataset.free;
  document.querySelectorAll('[data-act=planMode]').forEach((b) => {
    b.classList.toggle('on', b === el);
    b.setAttribute('aria-pressed', String(b === el));
  });
  document.querySelectorAll('.for-recipe').forEach((x) => { x.hidden = free; });
  $('.for-free').hidden = !free;
  $('#pm-row').hidden = free || document.querySelectorAll('#pd input:checked').length < 2;
  planHint();
  if (free) $('#pt').focus();
});

on('planRecipe', (el) => planForm({
  recipeId: +el.dataset.id,
  servings: shown.servings,
  back: html`<button class="btn secondary" data-act="showRecipe" data-id="${el.dataset.id}" data-view="${shown.servings}">Zurück</button>`,
}));

on('savePlan', async (el) => {
  const days = [...document.querySelectorAll('#pd input:checked')].map((b) => b.value);
  if (!days.length) return ($('#pe').textContent = 'Bitte mindestens einen Tag auswählen.');
  const free = planFree();
  const title = free ? $('#pt').value.trim() : null;
  if (free && !title) return ($('#pe').textContent = 'Bitte eintragen, was es gibt.');
  const mealPrep = !free && days.length > 1 && $('#pm').checked;
  const planned = await once(el, () => api('plan', 'POST', free ? { days, title, meal: $('#pml').value || null } : {
    days, recipe_id: +(el.dataset.id || $('#pr').value), servings: +$('#ps').value || null, meal_prep: mealPrep, meal: $('#pml').value || null,
  }));
  if (!planned) return; // a second tap while the first was sent
  if (el.dataset.after === 'planner') {
    closeDialog();
    return render();
  }
  const first = new Date(days[0] + 'T12:00');
  openDialog(html`
    <p>${days.length === 1 ? `Eingeplant für ${longDay(first)}.` : `Eingeplant an ${days.length} Tagen ab ${longDay(first)}${mealPrep ? ' (Meal Prep)' : ''}.`}</p>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">OK</button>
      <button class="btn" data-act="openPlannerAt" data-day="${days[0]}">Zum Planer</button>
    </div>`);
});

on('openPlannerAt', (el) => {
  state.tab = 'plan';
  state.week = monday(new Date(el.dataset.day + 'T12:00'));
  closeDialog();
  return render();
});

// From the editor. Also removes the recipe from plan and shopping list.
on('deleteRecipe', async (el) => {
  if (!(await ask(`„${el.dataset.title}“ löschen? Es wird auch aus Planer und Einkaufsliste entfernt.`, { ok: 'Löschen', danger: true }))) return;
  await api('recipes/' + el.dataset.id, 'DELETE');
  closeDialog();
  await render();
  toast('Rezept gelöscht');
});

// --- Editor -------------------------------------------------------------------------------
// Built from the parts both add-ons share (js/recipe-form.js, decision 0076). draft holds what is being
// edited, so the scanner can open over it and come back; every change of the rows goes through draft.
let meta = null; // { units, categories } from the server
const loadMeta = async () => (meta ||= await api('meta'));
let known = new Map(); // ingredient name key -> its main category in the recipes
const nameKey = (name) => name.trim().toLowerCase().replaceAll('ß', 'ss'); // the server's name_key (0063)
let draft = null;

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
    more: html`<details class="ing-more" ${i.open ? html`open` : ''}><summary>Sorte, Zubereitung, Kategorie</summary>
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
    <h3>${d.id ? 'Rezept bearbeiten' : 'Neues Rezept'}</h3>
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
    <input id="etn" placeholder="Schlagwort hinzufügen" aria-label="Schlagwort hinzufügen" enterkeyhint="done" data-enter="addTag">
    <h4>Saison</h4>
    <div class="chips" id="esea" role="group" aria-label="Saison">${SEASONS.map((s) => html`<label class="chip toggle">
      <input type="checkbox" value="${s}" ${d.seasons?.includes(s) ? html`checked` : ''}>${s}</label>`)}</div>
    <p class="mut small-print">${d.seasons == null ? 'Noch nicht ermittelt. ' : ''}Keine gewählt: passt das ganze Jahr. „Was kochen wir?“ und „Woche füllen“ schlagen es nur in seiner Saison vor.</p>
    <label>Quelle (Link, optional)<input id="eu" type="url" value="${d.source_url}"></label>
    <h4>Zutaten</h4>
    <div id="ei">${ingredientRows()}</div>
    ${ingredientActions([['addIngredient', 'plus', 'Zutat'], ['scanIngredient', 'barcode', 'Scannen'],
      ...(d.id ? [['tidyIngredients', 'tidy', 'Aufräumen']] : [])])}
    <p id="eth" class="mut small-print" aria-live="polite">${d.tidyNote}</p>
    <h4>Zubereitung</h4><textarea id="ez" rows="6" placeholder="Ein Schritt pro Zeile" data-input="refreshTags">${d.steps}</textarea>
    <h4>Zeiten und Nährwerte</h4>
    <p class="mut small-print">Nährwerte pro Portion; leer lassen, was unbekannt ist.</p>
    <div class="two">${numberField('eft', 'Arbeitszeit (Min.)')}${numberField('efc', 'Koch-/Backzeit (Min.)')}</div>
    <div class="two">${numberField('efk', 'kcal')}${numberField('efp', 'Eiweiß (g)')}</div>
    <div class="two">${numberField('efh', 'Kohlenhydrate (g)')}${numberField('eff', 'Fett (g)')}</div>
    <p id="em" class="err"></p>
    ${d.id ? html`<button class="btn danger" data-act="deleteRecipe" data-id="${d.id}" data-title="${d.title}">${icon('delete')}Rezept löschen</button>` : ''}
    <div class="actions sticky">
      <button class="btn secondary" data-act="${d.id ? 'showRecipe' : 'closeDialog'}" data-id="${d.id || ''}">Abbrechen</button>
      <button class="btn" data-act="saveRecipe">Speichern</button>
    </div>`);
}

// Everything typed so far into draft (before the editor is drawn again or saved).
function captureEditor() {
  const d = draft;
  d.title = $('#et').value;
  d.servings = $('#es').value;
  d.collections = [...document.querySelectorAll('#ecs input:checked')].map((x) => x.value);
  d.newCollection = $('#ecn').value;
  d.tags = [...document.querySelectorAll('#etags input:checked')].map((x) => x.value);
  const seasons = [...document.querySelectorAll('#esea input:checked')].map((x) => x.value);
  if (d.seasons != null || seasons.length) d.seasons = seasons; // untouched stays "not determined"
  d.source_url = $('#eu').value;
  d.steps = $('#ez').value;
  for (const id of ['eft', 'efc', 'efk', 'efp', 'efh', 'eff']) d.factsRaw[id] = $('#' + id).value;
  for (const row of document.querySelectorAll('#ei .row.ingredient')) {
    const i = d.ingredients[Number(row.dataset.i)];
    Object.assign(i, { name: rowField(row, 'in'), amount: rowField(row, 'ia'), unit: rowField(row, 'iu') || null,
      note: rowField(row, 'io') || null, prep: rowField(row, 'ip') || null, category: rowField(row, 'ic') || null,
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
  photoChange = null;
  editFacts = v.facts || null;
  draft = {
    id, title: v.title, servings: v.servings, servings_guessed: v.servings_guessed, source_url: v.source_url || '',
    allCollections: collections.map((c) => c.name), collections: recipeCollections(v).filter(Boolean), newCollection: '', mainBefore: v.collection,
    tags: [...v.tags], seasons: v.seasons, seasonsBefore: JSON.stringify(v.seasons), knownTags: [...new Set(all.flatMap((x) => x.tags))].sort((a, b) => a.localeCompare(b, 'de')),
    ingredients: (v.ingredients.length ? v.ingredients : [{}]).map((i) => ({ ...i, amount: i.amount == null ? '' : num(i.amount) })),
    steps: v.steps.join('\n'), photoSrc: v.thumbnail, tidied: false, tidyNote: '',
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
  const tag = $('#etn').value.trim();
  if (tag && !draft.tags.some((t) => t.toLowerCase() === tag.toLowerCase())) draft.tags.push(tag);
  showEditor();
  $('#etn').focus();
});

// Today's rules for the ingredients of an older recipe (decision 0068): the model's proposal fills the
// rows; nothing is saved until "Speichern", which then keeps the links of renamed ingredients.
on('tidyIngredients', async (el) => {
  captureEditor();
  const { ingredients, error } = readIngredients();
  if (error) return ($('#em').textContent = error);
  if (!ingredients.length) return ($('#em').textContent = 'Noch keine Zutaten zum Aufräumen.');
  el.disabled = true;
  $('#eth').textContent = 'Claude räumt die Zutaten auf …';
  try {
    const r = await api('recipes/tidy', 'POST', { ingredients }, { timeout: MODEL_MS });
    draft.ingredients = r.ingredients.map((i) => ({ ...i, amount: i.amount == null ? '' : num(i.amount) }));
    draft.tidied = true;
    draft.tidyNote = r.changed ? `${r.changed === 1 ? '1 Zutat' : `${r.changed} Zutaten`} geändert. Bitte prüfen und speichern.`
      : 'Die Zutaten entsprechen schon den Regeln.';
    showEditor();
  } catch (e) {
    $('#eth').textContent = '';
    if (e.offline) throw e;
    $('#em').textContent = e.message;
  } finally {
    el.disabled = false;
  }
});

// --- Photo: chosen in the editor, uploaded on save ----------------------------------------------
// null: unchanged, a Blob: new photo, 'remove': delete the current one.
let photoChange = null;
const PHOTO_MAX_PX = 1600;
const PHOTO_TIMEOUT_MS = 30000;

on('photoPicked', async (el) => {
  const file = el.files[0];
  el.value = ''; // the same file can be picked again
  if (!file) return;
  captureEditor();
  photoChange = await shrinkPhoto(file, PHOTO_MAX_PX);
  draft.photoSrc = URL.createObjectURL(photoChange);
  showEditor();
});
on('removePhoto', () => {
  captureEditor();
  photoChange = 'remove';
  draft.photoSrc = null;
  showEditor();
});

async function savePhoto(id) {
  if (photoChange instanceof Blob) await api(`recipes/${id}/photo`, 'PUT', photoChange, { timeout: PHOTO_TIMEOUT_MS });
  else if (photoChange === 'remove') await api(`recipes/${id}/photo`, 'DELETE');
  photoChange = null;
}

// Times and nutrition as opened in the editor; a value still the same keeps "geschätzt".
let editFacts = null;
function readFacts() {
  const value = (fid) => {
    const v = String(draft.factsRaw[fid] ?? '').trim().replace(',', '.');
    if (!v) return null;
    const x = Number(v);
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

// The ingredients of draft; { ingredients } or { error } (German). Category null: automatic (the server
// takes the name's category in the recipes or asks the model, decision 0076).
function readIngredients() {
  const ingredients = [];
  for (const i of draft.ingredients) {
    const name = (i.name || '').trim();
    const amount = parseAmount(String(i.amount ?? ''));
    if (!name && amount == null) continue; // empty row
    if (!name) return { error: 'Bei einer Zutat fehlt der Name.' };
    if (Number.isNaN(amount) || amount < 0) return { error: `Menge bei „${name}“ ist keine Zahl.` };
    ingredients.push({ name, amount, unit: i.unit || null, category: i.category || known.get(nameKey(name)) || null,
      note: i.note || null, prep: i.prep || null });
  }
  return { ingredients };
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
  const { ingredients, error } = readIngredients();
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
  return { body };
}

on('saveRecipe', async (el) => {
  const { body, error } = readEditor();
  if (error) return ($('#em').textContent = error);
  el.disabled = true;
  try {
    // Saving asks Claude for the categories of new ingredient names (0076): the model's timeout, not the
    // short one, or a second tap after "Keine Verbindung" saves the recipe twice (review FE-2).
    const saved = await api(draft.id ? 'recipes/' + draft.id : 'recipes', draft.id ? 'PUT' : 'POST', body, { timeout: MODEL_MS });
    draft.id = saved.id; // saving again (photo upload failed) must not create a second recipe
    try {
      await savePhoto(saved.id);
    } catch (e) {
      if (!e.offline) e.message = 'Rezept gespeichert, das Foto aber nicht: ' + e.message;
      throw e;
    }
    await render();
    await showRecipe(saved.id);
  } catch (e) {
    el.disabled = false;
    if (e.offline) throw e;
    $('#em').textContent = e.message;
  }
});

// --- Import (in the background, decision 0026) -----------------------------------------------
let importImages = []; // base64 JPEGs picked in the import dialog
const MAX_IMAGES = 4;
const IMAGE_MAX_PX = 2000; // the model reads text in photos better with some resolution

on('importImagesPicked', async (el) => {
  const files = [...el.files];
  el.value = '';
  if (files.length > MAX_IMAGES) return ($('#iin').textContent = `Höchstens ${MAX_IMAGES} Bilder auf einmal.`);
  importImages = await Promise.all(files.map(async (f) => toBase64(await shrinkPhoto(f, IMAGE_MAX_PX))));
  $('#iin').textContent = importImages.length === 1 ? '1 Bild ausgewählt' : `${importImages.length} Bilder ausgewählt`;
});

async function importDialog(url = '') {
  const collections = await api('collections');
  importImages = [];
  openDialog(html`
    <h3>Rezept hinzufügen</h3>
    <input id="u" type="url" inputmode="url" aria-label="Link" placeholder="Link (Instagram oder Rezeptseite)" value="${url}">
    <textarea id="c" rows="4" aria-label="Beschreibungstext" placeholder="Optional: Beschreibungstext einfügen, falls der Link nicht klappt"></textarea>
    <div class="photo-import">
      <label class="btn secondary">${icon('camera')}Foto oder Screenshot<input id="ii" type="file" accept="image/*" multiple data-change="importImagesPicked" hidden></label>
      <span id="iin" class="mut">z. B. eine Kochbuchseite</span>
    </div>
    <label>Sammlung${collectionPicker('k', collections.map((c) => c.name), currentCollection())}</label>
    <p id="m"></p>
    <div class="actions">
      <button class="btn secondary" data-act="editRecipe">${icon('edit')}Manuell eingeben</button>
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" id="ib" data-act="importRecipe">${icon('import')}Importieren</button>
    </div>`);
  if (url) $('#c').focus();
}
on('importDialog', () => importDialog());

const IMAGE_UPLOAD_MS = 60000; // photos make the request large

// Starts the import; a link that is already saved is only imported again after asking.
async function startImport(body) {
  let job;
  try {
    job = await api('imports', 'POST', body, { timeout: IMAGE_UPLOAD_MS });
  } catch (e) {
    if (e.status !== 409) throw e;
    if (!(await ask(`${e.message} Trotzdem noch einmal importieren?`, { ok: 'Importieren' }))) return false;
    job = await api('imports', 'POST', { ...body, force: true }, { timeout: IMAGE_UPLOAD_MS });
  }
  trackImport(job);
  return true;
}

on('importRecipe', async () => {
  const message = $('#m');
  const collection = pickedCollection('k');
  if (!collection) return (message.textContent = NEW_COLLECTION_MISSING);
  const body = { url: $('#u').value.trim() || null, caption: $('#c').value.trim() || null, collection, images: importImages.length ? importImages : null };
  if (!body.url && !body.caption && !body.images) return (message.textContent = 'Bitte einen Link, Text oder ein Foto angeben.');
  $('#ib').disabled = true;
  try {
    if (await startImport(body)) {
      closeDialog();
      await render();
    }
  } catch (e) {
    if (e.offline) throw e;
    message.textContent = 'Fehlgeschlagen: ' + e.message;
  } finally {
    if ($('#ib')) $('#ib').disabled = false;
  }
});

// Finished imports: new recipe in the collections, a snackbar to open it (with the importer's
// warnings: few ingredients, redirected link). A failed one offers the dialog again, e.g. to
// paste the description when the link didn't work.
importEvents.addEventListener('done', ({ detail: job }) => {
  if (state.tab === 'rec' && !document.activeElement?.matches('input, textarea')) render();
  toast(`„${job.title}“ importiert.${job.warnings.length ? ' ' + job.warnings.join(' ') : ''}`, {
    action: 'Ansehen', ms: job.warnings.length ? 12000 : 6000, run: () => showRecipe(job.recipe_id),
  });
});
importEvents.addEventListener('failed', ({ detail: job }) => {
  toast(`Import fehlgeschlagen: ${job.error}`, { action: 'Nochmal', ms: 12000, run: () => importDialog(job.url || '') });
});

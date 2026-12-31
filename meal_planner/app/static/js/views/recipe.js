// Recipe sheet: detail view, rating, times and nutrition, notes, the list and planning buttons.
// The plan form is js/plan-form.js, the editor views/recipe-editor.js (decision 0009), the import views/import.js.
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, refreshPage, render, spinner, state, toast } from '../core.js';
import { fmt, html, minutes, placeholder, totalMinutes } from '../format.js';
import { icon } from '../icons.js';
import { defaultServings, household, portions } from '../household.js';
import { planForm } from '../plan-form.js';
import { sheetWatch } from '../sheet.js';
import { ingredientProductDialog } from './products.js';
import { checkDialog } from './check.js';
import { recipeCollections } from './collections.js';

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
    <li class="linkable" data-act="ingredientProduct" data-enter="ingredientProduct" data-index="${n}" role="button" tabindex="0"
      title="Produkt wählen"><span class="amt">${i.amount == null ? '' : fmt(i.amount * factor, i.unit)}</span>
      <span>${i.name}${hints(i) ? html` <small>${hints(i)}</small>` : ''}${i.product ? html`
        <span class="product-name">${icon('product')}${i.product.brand ? `${i.product.brand} ` : ''}${i.product.name}</span>` : ''}</span></li>`);
};

on('ingredientProduct', (el) => {
  const { r, servings, planned } = shown;
  const i = r.ingredients[+el.dataset.index];
  return ingredientProductDialog(i.name, i.product, async (still) => {
    await showRecipe(r.id, planned, servings, still);
    return refreshPage();
  });
});

let asked = 0; // of two cards tapped quickly the second one opens, whichever answer comes first
// still(): from sheetWatch() at the tap, for an action that waits for something else first. The sheet closed or
// another one opened meanwhile: nothing is shown (BUG-170). Returns whether it is.
export async function showRecipe(id, servings, view = servings, still = sheetWatch()) {
  if (!still()) return false;
  const n = ++asked;
  const [r] = await Promise.all([api('recipes/' + id), household()]);
  if (n !== asked || !still()) return false;
  shown = { r, servings: view || defaultServings(r), planned: servings }; // the recipe's servings (decision 0078)
  const source = /^https?:\/\//.test(r.source_url || '')
    ? html`<a class="chip" href="${r.source_url}" target="_blank" rel="noopener">${icon('external')}Original</a>` : '';
  // ✕ and edit on top, as in the tracker's recipe (decision 0083); they stay in reach while the sheet scrolls.
  openDialog(html`
    <div class="sheet-top" data-sheet="recipe-${r.id}">
      <button class="icon-btn over" data-act="closeDialog" title="Schließen" aria-label="Schließen">${icon('close')}</button>
      <button class="icon-btn over" data-act="editRecipe" data-id="${r.id}" title="Bearbeiten" aria-label="Bearbeiten">${icon('edit')}</button>
    </div>
    <div class="hero">${r.thumbnail ? html`<img src="${r.thumbnail}" alt="">` : placeholder(r.title, 'ph big')}</div>
    <h3 tabindex="-1" autofocus>${r.title}</h3>
    <div class="chips">
      <span class="chip stepper" role="group" aria-label="Portionen">
        ${icon('people')}
        <button class="icon-btn" data-act="scaleRecipe" data-delta="-1" title="Weniger Portionen" aria-label="Weniger Portionen"
          ${shown.servings <= 1 ? html`disabled` : ''}>${icon('minus')}</button>
        <span id="rs">${portions(shown.servings)}</span>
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
  return true;
}
export const SEASONS = ['Frühling', 'Sommer', 'Herbst', 'Winter']; // the server's importer.SEASONS
// The seasons it fits (decision 0078), only when they are not all of them.
const seasonChip = (r) => (r.seasons?.length && r.seasons.length < SEASONS.length
  ? html`<span class="chip" title="Passt in diese Jahreszeiten; außerhalb schlägt der Planer es nicht vor">${icon('plan')}${r.seasons.join(', ')}</span>` : '');
// data-servings: opened from the planner (planned servings); data-view: servings shown before.
on('showRecipe', (el) => showRecipe(+el.dataset.id, +el.dataset.servings || null, +el.dataset.view || undefined));

// Only the amounts and the number are redrawn.
on('scaleRecipe', (el) => {
  shown.servings = Math.min(100, Math.max(1, shown.servings + +el.dataset.delta));
  $('#ri').innerHTML = String(ingredientList(shown.r, shown.servings));
  $('#rs').textContent = portions(shown.servings);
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
  const still = sheetWatch();
  const rating = +el.dataset.rating === +el.dataset.current ? null : +el.dataset.rating;
  await api(`recipes/${el.dataset.id}/rating`, 'PUT', { rating });
  await showRecipe(+el.dataset.id, +el.dataset.servings || null, shown?.servings, still);
  return refreshPage(); // the cards show the rating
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
  const still = sheetWatch();
  const was = el.innerHTML;
  el.disabled = true;
  el.innerHTML = String(html`${spinner()}${el.classList.contains('chip') ? 'Wird ermittelt …' : ''}`);
  try {
    await api(`recipes/${el.dataset.id}/facts`, 'POST', {}, { timeout: FACTS_TIMEOUT_MS });
  } catch (e) {
    if (e.offline) { // the button as before, for another try (review FE-10)
      el.innerHTML = was;
      el.disabled = false;
      throw e;
    }
    toast(e.message);
  }
  // Closed meanwhile, or something else open: the sheet stays as the person left it (BUG-095).
  if (still()) await showRecipe(shown.r.id, shown.planned, shown.servings);
  return refreshPage(); // the cards show the time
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
  const still = sheetWatch();
  const { r, servings, planned } = shown;
  await api(`recipes/${r.id}/notes`, 'PUT', { notes: $('#nt').value });
  return showRecipe(r.id, planned, servings, still);
});

// From the collections: put a recipe on the list without planning it, after the check dialog.
on('listRecipe', () => {
  const { r, servings } = shown;
  return checkDialog({
    recipe: r,
    servings,
    back: () => showRecipe(r.id, null, servings),
    save: async (excluded) => {
      const still = sheetWatch();
      await api('shopping/recipes', 'POST', { recipe_id: r.id, servings, excluded });
      await showRecipe(r.id, null, servings, still);
      toast('Auf der Einkaufsliste', { action: 'Ansehen', run: () => { closeDialog(); state.tab = 'shop'; return render(); } });
    },
  });
});

on('planRecipe', (el) => planForm({
  recipeId: +el.dataset.id,
  servings: shown.servings,
  back: html`<button class="btn secondary" data-act="showRecipe" data-id="${el.dataset.id}" data-view="${shown.servings}">Zurück</button>`,
}));

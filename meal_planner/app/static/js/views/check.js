// Check dialog (decision 0027): before a recipe goes on the shopping list, its ingredients are
// shown with checkboxes; unticked ones stay off the list ("habe ich noch da"). Pantry staples
// ("habe ich immer da") start unticked. Also edits the choice of a recipe already on the list.
import { api } from '../api.js';
import { $, closeDialog, on, openDialog } from '../core.js';
import { fmt, html } from '../format.js';
import { portions } from '../household.js';
import { icon } from '../icons.js';

// Comparable form of a name, like the server's str.casefold() for German names.
export const fold = (name) => name.trim().toLowerCase().replaceAll('ß', 'ss');

let ctx = null; // { save(excluded names), back() }

// recipe: the full recipe; servings: amounts are scaled to them; excluded: folded names left
// off (null: the pantry staples and alsoOff, e.g. what is in the freezer for this plan entry);
// save(names) stores the choice; back() for "Abbrechen".
export async function checkDialog({ recipe, servings, excluded = null, alsoOff = [], save, back = closeDialog, ok = 'Auf die Liste' }) {
  const pantry = new Set((await api('pantry')).map(fold));
  const off = new Set(excluded ?? [...recipe.ingredients.map((i) => fold(i.name)).filter((n) => pantry.has(n)), ...alsoOff.map(fold)]);
  const factor = servings && recipe.servings ? servings / recipe.servings : 1;
  ctx = { save, back };
  openDialog(html`
    <h3>Was brauchst du?</h3>
    <p class="mut">${recipe.title} · ${portions(servings)}. Was du noch da hast, abwählen: das wird nicht eingekauft.</p>
    <div class="list check-list" id="cl">${recipe.ingredients.map((i) => {
      const name = fold(i.name);
      return html`
      <div class="row">
        <label><input type="checkbox" class="ck" data-name="${i.name}" data-change="checkSameName" ${off.has(name) ? '' : html`checked`}>
          <span>${i.name}${i.note ? html`<small class="note">${i.note}</small>` : ''}</span>
          <span class="q">${i.amount == null ? '' : fmt(i.amount * factor, i.unit)}</span></label>
        <button class="icon-btn ${pantry.has(name) ? 'on' : ''}" data-act="togglePantry" data-name="${i.name}"
          aria-pressed="${pantry.has(name) ? 'true' : 'false'}" title="Habe ich immer da"
          aria-label="${i.name}: habe ich immer da">${icon('pantry')}</button>
      </div>`;
    })}</div>
    <p class="mut hint-row">${icon('pantry')}<span>Habe ich immer da: wird künftig von selbst abgewählt.</span></p>
    <div class="actions sticky">
      <button class="btn secondary" data-act="checkBack">Abbrechen</button>
      <button class="btn" data-act="confirmCheck">${icon('cartPlus')}${ok}</button>
    </div>`);
}

const rowsNamed = (selector, name) => [...document.querySelectorAll(`#cl ${selector}`)].filter((el) => fold(el.dataset.name) === fold(name));

// The list leaves out by name: an ingredient listed twice is ticked or unticked together.
on('checkSameName', (el) => rowsNamed('.ck', el.dataset.name).forEach((box) => { box.checked = el.checked; }));

on('togglePantry', async (el) => {
  const have = el.getAttribute('aria-pressed') !== 'true';
  await api('pantry', 'PUT', { name: el.dataset.name, have });
  rowsNamed('[data-act=togglePantry]', el.dataset.name).forEach((b) => {
    b.classList.toggle('on', have);
    b.setAttribute('aria-pressed', String(have));
  });
  rowsNamed('.ck', el.dataset.name).forEach((box) => { box.checked = !have; });
});

on('checkBack', () => ctx.back());
on('confirmCheck', (el) => {
  el.disabled = true;
  const excluded = [...new Set([...document.querySelectorAll('#cl .ck')].filter((b) => !b.checked).map((b) => b.dataset.name))];
  return Promise.resolve(ctx.save(excluded)).finally(() => { if ($('#cl')) el.disabled = false; });
});

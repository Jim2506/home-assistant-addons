// The plan form: one or several days, optionally as meal prep (decisions 0028, 0078); from the recipe
// sheet and the planner.
import { api } from './api.js';
import { $, choose, closeDialog, on, once, openDialog, render, segmented, state } from './core.js';
import { SLOTS, addDays, html, iso, monday } from './format.js';
import { icon } from './icons.js';
import { defaultServings, householdNow, shares } from './household.js';

const PLAN_DAYS = 14;
// Optional slot of a plan entry (decision 0030), the words of the tracker's meals (shared SLOTS, decision 0083).
export const MEALS = SLOTS.map(([, label]) => label);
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
    ${recipes ? html`${segmented([{ value: 'recipe', label: 'Rezept', icon: 'food', disabled: !recipes.length }, { value: 'free', label: 'Ohne Rezept', icon: 'note' }],
      { act: 'planMode', selected: free ? 'free' : 'recipe', label: 'Art des Eintrags' })}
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
    <p id="pe" class="err" role="status"></p>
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
  const free = el.dataset.value === 'free';
  choose(el);
  document.querySelectorAll('.for-recipe').forEach((x) => { x.hidden = free; });
  $('.for-free').hidden = !free;
  $('#pm-row').hidden = free || document.querySelectorAll('#pd input:checked').length < 2;
  planHint();
  if (free) $('#pt').focus();
});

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

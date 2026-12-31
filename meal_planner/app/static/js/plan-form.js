// The plan form: one or several days, optionally as meal prep (decisions 0028, 0078); from the recipe
// sheet and the planner. A planned meal's leftovers for one more day have a shorter one (decision 0100).
import { api } from './api.js';
import { $, choose, closeDialog, on, once, openDialog, render, segmented, state, toast } from './core.js';
import { SLOTS, addDays, dayShort, html, iso, monday } from './format.js';
import { icon } from './icons.js';
import { defaultServings, householdNow, portions, shares } from './household.js';

const PLAN_DAYS = 14;
// Optional slot of a plan entry (decision 0030), the words of the tracker's meals (shared SLOTS, decision 0083).
export const MEALS = SLOTS.map(([, label]) => label);
export const mealSelect = (id, selected = '') => html`
  <select id="${id}"><option value="">Egal</option>${MEALS.map((m) => html`<option ${m === selected ? html`selected` : ''}>${m}</option>`)}</select>`;
// The number in a „Portionen“ field: null if it is left empty, undefined if it is refused, which the line for
// errors then says (BUG-123).
export function typedPortions(field, line) {
  const text = $(field).value.trim();
  const ok = !text || (+text >= 1 && +text <= 100 && Number.isInteger(+text));
  $(line).textContent = ok ? '' : 'Portionen: eine Zahl von 1 bis 100.';
  if (!ok) return undefined;
  return text ? +text : null;
}
const longDay = (d) => d.toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });
const weekday = (d) => d.toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '');

// Two weeks as tiles, seven in a row, from start on; selected: the ISO day chosen first. One day can be chosen
// (radio inputs), or several with multiple; change: the data-change action. calendar (one day only, decision
// 0102): the chosen day stands beside the question and opens the date picker, for the days without a tile.
export const dayTiles = ({ id, legend, start, selected, multiple = false, change = '', calendar = false }) => html`
  <fieldset class="daypick" id="${id}"><legend>${legend}${calendar ? html`
    <label class="day-date">${icon('planner')}<span>${dayShort(selected)}</span><input type="date" value="${selected}" max="9999-12-31"
      aria-label="Anderes Datum wählen" data-act="openCalendar" data-change="calendarDay"></label>` : ''}</legend>
    ${tiles({ id, start, selected, multiple, change: calendar ? 'tileDay' : change })}
  </fieldset>`;
function tiles({ id, start, selected, multiple, change }) {
  const today = iso(new Date());
  return html`${Array.from({ length: PLAN_DAYS }, (_, i) => addDays(start, i)).map((d) => html`
    <label title="${longDay(d)}"><input type="${multiple ? 'checkbox' : 'radio'}" name="${id}" value="${iso(d)}" aria-label="${longDay(d)}"
      ${change ? html`data-change="${change}"` : ''} ${iso(d) === selected ? html`checked` : ''}><span>${iso(d) === today ? 'Heute' : weekday(d)}</span><b>${d.getDate()}.</b></label>`)}`;
}
on('tileDay', (el) => {
  const box = el.closest('.daypick');
  box.querySelector('.day-date span').textContent = dayShort(el.value);
  box.querySelector('.day-date input').value = el.value;
});
// A mouse click on a date field only sets the cursor; the picker needs asking for.
on('openCalendar', (el) => {
  el.value ||= el.closest('.daypick').querySelector('input:checked').value; // cleared before
  try {
    el.showPicker?.();
  } catch { /* the browser doesn't allow it here: the date can still be typed */ }
});
// A day without a tile shows the two weeks from its Monday. Only the tiles are drawn again: the field keeps
// the focus while a date is typed.
on('calendarDay', (el) => {
  if (el.value < '1000') return; // cleared, or a year not typed to its end
  const box = el.closest('.daypick');
  const tile = box.querySelector(`input[name="${box.id}"][value="${el.value}"]`);
  if (tile) tile.checked = true;
  else {
    box.querySelectorAll(':scope > label').forEach((x) => x.remove());
    box.insertAdjacentHTML('beforeend', String(tiles({ id: box.id, start: monday(new Date(el.value + 'T12:00')), selected: el.value, change: 'tileDay' })));
  }
  box.querySelector('.day-date span').textContent = dayShort(el.value);
});

// recipes: a recipe select (planner); else recipeId. start: first day offered; day: preselected.
// after: 'planner' re-renders the planner, else a confirmation offers to open it. back: markup
// of the cancel button. From the planner, "Ohne Rezept" plans an own text instead (decision 0035);
// free: start with it (no recipes yet). meal: preselected slot. fixed: servings stay when another recipe
// is chosen ("Etwas dazu einplanen" for the portions missing, decision 0078).
export function planForm({ recipeId, servings, recipes, start = new Date(), day = iso(start), back, after = '', free = false, meal = '', fixed = false }) {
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
    ${dayTiles({ id: 'pd', legend: 'An welchen Tagen?', start, selected: day, multiple: true, change: 'planDaysChanged' })}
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
  const servings = free ? null : typedPortions('#ps', '#pe');
  if (servings === undefined) return;
  const mealPrep = !free && days.length > 1 && $('#pm').checked;
  const planned = await once(el, () => api('plan', 'POST', free ? { days, title, meal: $('#pml').value || null } : {
    days, recipe_id: +(el.dataset.id || $('#pr').value), servings, meal_prep: mealPrep, meal: $('#pml').value || null,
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

// "Reste einplanen" (decision 0100): the dish of a planned entry p lasts for one more day. The new entry belongs to
// the cook day, also when p eats leftovers itself; the cook day's servings and the shopping list stay as they are.
// Chosen first: the day after p, or today if that is later and among the tiles; what the household eats, else
// what p's own day does.
export function leftoverForm(p) {
  const start = new Date(p.day + 'T12:00');
  const [next, today, last] = [iso(addDays(start, 1)), iso(new Date()), iso(addDays(start, PLAN_DAYS - 1))];
  openDialog(html`
    <h3>Reste einplanen</h3>
    <p class="mut"><span id="pdish">${p.title}</span>, Kochtag ${dayShort(p.leftover_day ?? p.day)}<br>Reste kommen nicht auf die Einkaufsliste.</p>
    <div class="two">
      <label>Portionen<input id="ps" inputmode="numeric" value="${householdNow() || Math.max(1, p.eats ?? p.servings)}" data-input="planHint"></label>
      <label>Mahlzeit${mealSelect('pml', p.meal || '')}</label>
    </div>
    <p id="ph" class="mut small-print" aria-live="polite"></p>
    ${dayTiles({ id: 'pd', legend: 'An welchem Tag?', start, selected: today > next && today <= last ? today : next })}
    <p id="pe" class="err" role="status"></p>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveLeftovers" data-id="${p.recipe_id}" data-of="${p.leftover_of ?? p.id}" data-title="${p.title}">${icon('plan')}Einplanen</button>
    </div>`);
  planHint();
}
// "Anderes Rezept" gave the cook day another recipe while this sheet is open: its leftovers are that dish now. What was
// chosen stays (BUG-140).
export function leftoversFollowSwap(cookId, recipe) {
  const save = $(`#dlg[open] [data-act=saveLeftovers][data-of="${cookId}"]`);
  if (!save) return;
  Object.assign(save.dataset, { id: recipe.id, title: recipe.title });
  $('#pdish').textContent = recipe.title;
}
on('saveLeftovers', async (el) => {
  const day = $('#pd input:checked').value;
  const servings = typedPortions('#ps', '#pe');
  if (servings === undefined) return;
  const planned = await once(el, () => api('plan', 'POST', {
    days: [day], recipe_id: +el.dataset.id, servings, meal: $('#pml').value || null, leftover_of: +el.dataset.of,
  }));
  if (!planned) return; // a second tap while the first was sent
  closeDialog();
  await render();
  toast(`Reste von „${el.dataset.title}“ eingeplant für ${longDay(new Date(day + 'T12:00'))}`, {
    action: 'Rückgängig',
    run: async () => {
      await api('plan/' + planned.id, 'DELETE');
      return render();
    },
  });
});

on('openPlannerAt', (el) => {
  state.tab = 'plan';
  state.week = monday(new Date(el.dataset.day + 'T12:00'));
  closeDialog();
  return render();
});

// "Gegessen?" (decision 0042): with the Ernährungstagebuch installed, a planned meal (or, from the cooking
// mode, a recipe) is recorded there as one portion, for the HA user who taps it. Without known kcal the
// app asks for them. Undo takes the entry out of the diary again.
import { api } from './api.js';
import { $, closeDialog, on, once, openDialog, render, toast } from './core.js';
import { decimal, html } from './format.js';
import { icon } from './icons.js';

// Promise of whether it is there. Only a yes is kept until the page is loaded again: after a no (stopped,
// updating; BUG-118) or a failed request (review FE-10) the next one asks again.
let linked = null;

export const trackerLinked = () => {
  linked ||= api('tracker').catch(() => ({ linked: false })).then((r) => {
    if (!r.linked) linked = null;
    return r.linked;
  });
  return linked;
};

const undo = (id) => async () => {
  await api('tracker/entries/' + id, 'DELETE');
  await render();
  toast('Aus dem Ernährungstagebuch genommen');
};

// body: { plan_id } or { recipe_id }, with kcal once asked for.
export async function recordEaten(body) {
  let e;
  try {
    e = await api('tracker/eaten', 'POST', body);
  } catch (err) {
    if (err.status === 409) return kcalDialog(body, err.message);
    throw err;
  }
  await render();
  toast(`${e.name}: 1 Portion im Ernährungstagebuch`, { action: 'Rückgängig', run: undo(e.id) });
}

// A meal without known values: the kcal of one portion, typed in.
let asking = null;
function kcalDialog(body, message) {
  asking = body;
  openDialog(html`
    <h3>Wie viele kcal?</h3>
    <p class="mut">${message} Für das Ernährungstagebuch reicht eine Schätzung für eine Portion.</p>
    <label>kcal pro Portion<input enterkeyhint="done" id="ek" inputmode="numeric" autocomplete="off" data-enter="saveEatenKcal"></label>
    <p class="err" id="em" role="status"></p>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveEatenKcal">${icon('nutrition')}Eintragen</button>
    </div>`);
  $('#ek').focus();
}
on('saveEatenKcal', async () => {
  const kcal = decimal($('#ek').value);
  if (!$('#ek').value.trim() || !(kcal >= 0) || kcal > 20000) return ($('#em').textContent = 'Bitte die kcal als Zahl eingeben.');
  closeDialog();
  return recordEaten({ ...asking, kcal });
});

// The chip of a planned meal; eaten: { plan id: diary entry id } of the person.
export const eatenChip = (p, eaten) => {
  const done = eaten[p.id];
  return html`
  <button class="chip eaten ${done ? 'on' : ''}" aria-pressed="${done ? 'true' : 'false'}" data-act="toggleEaten" data-plan="${p.id}"
    title="${done ? 'Aus dem Ernährungstagebuch nehmen' : 'Eine Portion ins Ernährungstagebuch eintragen'}">
    ${icon(done ? 'check' : 'nutrition')}${done ? 'Gegessen' : 'Gegessen?'}</button>`;
};

export function toggleEaten(el, eaten) {
  const id = +el.dataset.plan;
  return once(el, async () => { // usable again when it fails
    if (!eaten[id]) return recordEaten({ plan_id: id });
    await api('tracker/entries/' + eaten[id], 'DELETE');
    await render();
    toast('Aus dem Ernährungstagebuch genommen', { action: 'Rückgängig', run: () => recordEaten({ plan_id: id }) });
  });
}

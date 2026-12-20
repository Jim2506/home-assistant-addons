// Tagebuch: one day of the person, entries by meal slot (Morgens, Mittags, Abends) with sums. On top the
// week strip and the delta card: what is left or over per nutrient (decision 0039).
// Edit mode selects entries to move, copy or delete them together (with undo); a slot or the whole
// day can be copied from another day (decision 0038).
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, registerView, render, state, toast } from '../core.js';
import { SLOTS, dayLabel, html, int, newId, num, round, slotName } from '../format.js';
import { icon } from '../icons.js';
import { dayNav, shiftDay, weekStrip } from '../week.js';
import { addDialog, amountText, editEntry } from './add.js';
import { productThumb } from './products.js';

let current = null; // the day as last loaded from /api/diary

// Delta per macro: eaten / goal, and below what is left or over.
const MACROS = [['fat', 'Fett'], ['carbs', 'Kohlenhydrate'], ['protein', 'Eiweiß']];
const delta = (v, goal) => {
  if (!goal) return html`<em>kein Ziel</em>`;
  const left = Math.round(goal - v);
  return left < 0 ? html`<em class="over">${int(-left)} g zu viel</em>` : html`<em>noch ${int(left)} g</em>`;
};

registerView('diary', async () => {
  const [day, week] = await Promise.all([api('diary?day=' + state.day), api('week?day=' + state.day)]);
  current = day;
  const { totals, goals } = current;
  const editing = state.selected != null;
  const left = goals.kcal ? Math.round(goals.kcal - totals.kcal) : null;
  return html`
    <div class="hd">
      <h2>Tagebuch</h2>
      ${current.entries.length ? html`<button class="icon-btn ${editing ? 'on' : ''}" data-act="toggleSelect" title="Auswählen" aria-label="Auswählen" aria-pressed="${editing}">${icon('edit')}</button>` : ''}
      <button class="icon-btn" data-act="copyFromDay" title="Von einem anderen Tag kopieren" aria-label="Von einem anderen Tag kopieren">${icon('copy')}</button>
    </div>
    ${dayNav(state.day, dayLabel(state.day))}
    ${weekStrip(week, state.day)}
    <div class="summary">
      <div class="kcal-line"><span><b>${int(totals.kcal)}</b> kcal gegessen${goals.kcal ? html` <small>von ${int(goals.kcal)}</small>` : ''}</span>
        ${left == null ? html`<button class="link" data-act="tab" data-tab="profile">Ziel festlegen</button>`
          : html`<span class="${left < 0 ? 'over' : ''}">${left < 0 ? `${int(-left)} kcal zu viel` : `noch ${int(left)} kcal`}</span>`}</div>
      ${goals.kcal ? html`<div class="bar-track"><span style="width: ${Math.min(100, (totals.kcal / goals.kcal) * 100).toFixed(1)}%" class="${left < 0 ? 'over' : ''}"></span></div>` : ''}
      <div class="macros">
        ${MACROS.map(([k, label]) => html`<span>${label}<b>${int(totals[k])}${goals[k] ? html`<small>/${int(goals[k])}</small>` : ''} g</b>${delta(totals[k], goals[k])}</span>`)}
      </div>
    </div>
    ${SLOTS.map(([slot, label]) => slotSection(slot, label))}
    ${editing ? selectBar() : html`<div class="fab-space"></div><button class="fab" data-act="addEntry" aria-label="Mahlzeit eintragen" title="Mahlzeit eintragen">${icon('plus')}</button>`}`;
});

function slotSection(slot, label) {
  const entries = current.entries.filter((e) => e.slot === slot);
  const sum = current.slots[slot];
  const editing = state.selected != null;
  return html`
    <section class="slot">
      <div class="slot-hd">
        ${editing && entries.length ? html`<input type="checkbox" data-change="selectSlot" data-slot="${slot}" aria-label="${label} auswählen"
          ${entries.every((e) => state.selected.has(e.id)) ? html`checked` : ''}>` : ''}
        <h4>${label}</h4>
        <small>${entries.length ? html`${num(round(sum.kcal))} kcal · F ${num(round(sum.fat))} · KH ${num(round(sum.carbs))} · E ${num(round(sum.protein))}` : ''}</small>
        ${editing ? '' : html`<button class="icon-btn" data-act="addEntry" data-slot="${slot}" aria-label="${label} eintragen" title="${label} eintragen">${icon('plus')}</button>`}
      </div>
      ${entries.length ? html`<div class="list">${entries.map(entryRow)}</div>` : ''}
    </section>`;
}

function entryRow(e) {
  const body = html`
    ${e.basis ? productThumb(e) : html`<div class="ph quick" aria-hidden="true">${icon('quick')}</div>`}
    <span>${e.name}${e.brand ? html` <small>${e.brand}</small>` : ''}<small class="note">${amountText(e)} · ${e.time}</small></span>
    <span class="q">${num(round(e.kcal))} kcal</span>`;
  if (state.selected != null) {
    return html`<label class="row entry"><input type="checkbox" data-change="selectEntry" data-id="${e.id}" ${state.selected.has(e.id) ? html`checked` : ''}>${body}</label>`;
  }
  return html`<button class="row entry" data-act="openEntry" data-id="${e.id}">${body}</button>`;
}

const selectBar = () => html`
  <div class="bar select-bar">
    <span>${state.selected.size} ausgewählt</span>
    <button class="icon-btn" data-act="bulkDialog" data-action="move" ${state.selected.size ? '' : html`disabled`} title="Verschieben" aria-label="Verschieben">${icon('move')}</button>
    <button class="icon-btn" data-act="bulkDialog" data-action="copy" ${state.selected.size ? '' : html`disabled`} title="Kopieren" aria-label="Kopieren">${icon('copy')}</button>
    <button class="icon-btn" data-act="bulkDelete" ${state.selected.size ? '' : html`disabled`} title="Löschen" aria-label="Löschen">${icon('delete')}</button>
    <button class="btn secondary" data-act="toggleSelect">Fertig</button>
  </div>`;

on('openEntry', (el) => editEntry(current.entries.find((e) => e.id === el.dataset.id), current));
// The plus buttons: for a slot (data-slot) or, the floating one, by the time of day.
on('addEntry', (el) => addDialog({ day: state.day, slot: el.dataset.slot || null, times: current }));
on('toggleSelect', () => {
  state.selected = state.selected ? null : new Set();
  return render();
});
on('selectEntry', (el) => {
  state.selected[el.checked ? 'add' : 'delete'](el.dataset.id);
  return render();
});
on('selectSlot', (el) => {
  for (const e of current.entries.filter((x) => x.slot === el.dataset.slot)) state.selected[el.checked ? 'add' : 'delete'](e.id);
  return render();
});

// --- Bulk move / copy / delete -------------------------------------------------------------------
const targetFields = (day, keepLabel) => html`
  <div class="two">
    <label>Tag<input id="bd" type="date" value="${day}"></label>
    <label>Mahlzeit<select id="bs"><option value="">${keepLabel}</option>
      ${SLOTS.map(([k, label]) => html`<option value="${k}">${label}</option>`)}</select></label>
  </div>`;

on('bulkDialog', (el) => {
  const move = el.dataset.action === 'move';
  const n = state.selected.size;
  openDialog(html`
    <h3>${n} ${n === 1 ? 'Eintrag' : 'Einträge'} ${move ? 'verschieben' : 'kopieren'}</h3>
    ${targetFields(move ? state.day : shiftDay(state.day, 1), 'wie bisher')}
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="bulkRun" data-action="${el.dataset.action}">${move ? 'Verschieben' : 'Kopieren'}</button>
    </div>`);
});

on('bulkRun', async (el) => {
  const day = $('#bd').value;
  const slot = $('#bs').value || null;
  if (!day) return;
  const ids = [...state.selected];
  const before = current.entries.filter((e) => state.selected.has(e.id));
  if (el.dataset.action === 'move') {
    await api('entries/bulk', 'POST', { action: 'move', ids, day, slot });
    closeDialog();
    state.selected = null;
    await render();
    // Undo: each entry back to its own day and slot.
    return toast(`${ids.length} verschoben`, { action: 'Rückgängig', run: async () => {
      for (const group of groupBy(before, (e) => `${e.day}|${e.slot}`)) {
        await api('entries/bulk', 'POST', { action: 'move', ids: group.map((e) => e.id), day: group[0].day, slot: group[0].slot });
      }
      return render();
    } });
  }
  const copies = await copyEntries(ids, day, slot);
  closeDialog();
  state.selected = null;
  await render();
  toast(`${ids.length} kopiert nach ${dayLabel(day)}`, { action: 'Rückgängig', run: () => api('entries/bulk', 'POST', { action: 'delete', ids: copies }).then(render) });
});

const groupBy = (items, key) => Object.values(items.reduce((g, x) => ((g[key(x)] ||= []).push(x), g), {}));

async function copyEntries(ids, day, slot) {
  const newIds = ids.map(() => newId());
  await api('entries/bulk', 'POST', { action: 'copy', ids, new_ids: newIds, day, slot });
  return newIds;
}

on('bulkDelete', async () => {
  const ids = [...state.selected];
  await api('entries/bulk', 'POST', { action: 'delete', ids });
  state.selected = null;
  await render();
  toast(`${ids.length} gelöscht`, { action: 'Rückgängig', run: () => api('entries/bulk', 'POST', { action: 'restore', ids }).then(render) });
});

// --- Copy from another day ------------------------------------------------------------------------
let source = null; // the other day as loaded

on('copyFromDay', () => {
  source = null;
  openDialog(html`
    <h3>Von einem anderen Tag kopieren</h3>
    <p class="mut">Nach ${dayLabel(state.day)}, in dieselbe Mahlzeit.</p>
    <label>Von<input id="cd" type="date" value="${shiftDay(state.day, -1)}" data-change="loadSource"></label>
    <div id="cs"></div>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" id="cgo" data-act="copyRun" disabled>Kopieren</button>
    </div>`);
  return loadSource();
});

async function loadSource() {
  const day = $('#cd').value;
  if (!day) return;
  source = await api('diary?day=' + day);
  const present = SLOTS.filter(([slot]) => source.entries.some((e) => e.slot === slot));
  $('#cs').innerHTML = String(present.length ? html`
    <fieldset class="slot-pick"><legend>Was?</legend>
      <label class="row toggle"><input type="radio" name="cslot" value="" checked><span>Ganzer Tag <small>${source.entries.length} Einträge, ${num(round(source.totals.kcal))} kcal</small></span></label>
      ${present.map(([slot, label]) => html`<label class="row toggle"><input type="radio" name="cslot" value="${slot}"><span>${label}
        <small>${source.entries.filter((e) => e.slot === slot).map((e) => e.name).join(', ')}</small></span></label>`)}
    </fieldset>` : html`<p class="empty">An diesem Tag ist nichts eingetragen.</p>`);
  $('#cgo').disabled = !present.length;
}
on('loadSource', loadSource);

on('copyRun', async () => {
  const slot = document.querySelector('input[name=cslot]:checked')?.value || null;
  const ids = source.entries.filter((e) => !slot || e.slot === slot).map((e) => e.id);
  const copies = await copyEntries(ids, state.day, null);
  closeDialog();
  await render();
  toast(`${slot ? slotName(slot) : 'Tag'} kopiert`, { action: 'Rückgängig', run: () => api('entries/bulk', 'POST', { action: 'delete', ids: copies }).then(render) });
});


// Tagebuch: one day of the person, entries by meal slot (Frühstück, Mittag, Abend) with sums. On top the
// week strip and the delta card: what is left or over per nutrient (decision 0039). Everything comes from
// the copy on the phone and works offline (decision 0041); changes are queued.
// Edit mode selects entries to move, copy or delete them together (with undo); a slot or the whole
// day can be copied from another day (decision 0038).
import { api } from '../api.js';
import { $, closeDialog, fab, on, once, openDialog, registerView, render, renderChanged, state, toast } from '../core.js';
import { SLOTS, dayLabel, html, int, newId, num, round, slotName } from '../format.js';
import { icon } from '../icons.js';
import { change, dayData, enterParked, isOnline, loadWeek, park, parked, profile, unpark, weekData } from '../store.js';
import { dayMissing, dayNav, goalMark, kcalLeft, notLoadedText, shiftDay, weekStrip } from '../week.js';
import { addDialog } from './add.js';
import { amountText, deleteEntryWithUndo, editEntry } from './entry-form.js';
import { productForm, productThumb, unknownProduct } from './products.js';

let current = null; // the day as last loaded from /api/diary

// Delta per macro: eaten / goal, and below what is left or over.
const MACROS = [['fat', 'Fett'], ['carbs', 'Kohlenhydrate'], ['protein', 'Eiweiß']];
const delta = (v, goal) => {
  if (!goal) return html`<em>kein Ziel</em>`;
  const left = kcalLeft(v, goal);
  return left < 0 ? html`<em class="over">${int(-left)} g zu viel</em>` : html`<em>noch ${int(left)} g</em>`;
};

registerView('diary', async () => {
  await profile().catch(() => null); // goals and slot times; offline the copy
  const have = await loadWeek(state.day);
  current = dayData(state.day);
  const week = weekData(state.day);
  const { totals, goals } = current;
  const editing = state.selected != null;
  const left = goals.kcal ? kcalLeft(totals.kcal, goals.kcal) : null;
  const mark = goalMark(week.days.find((d) => d.day === state.day), goals.kcal);
  return html`
    <div class="hd">
      <h2>Tagebuch</h2>
      ${current.entries.length ? html`<button class="icon-btn ${editing ? 'on' : ''}" data-act="toggleSelect" title="Auswählen" aria-label="Auswählen" aria-pressed="${editing}">${icon('select')}</button>` : ''}
      <button class="icon-btn" data-act="copyFromDay" title="Von einem anderen Tag kopieren" aria-label="Von einem anderen Tag kopieren">${icon('copy')}</button>
    </div>
    ${dayNav(state.day)}
    ${weekStrip(week, state.day)}
    ${dayMissing(have)}
    <div class="panel summary">
      <div class="kcal-line"><span><b>${int(totals.kcal)}</b> kcal gegessen${goals.kcal ? html` <small>von ${int(goals.kcal)}</small>` : ''}</span>
        ${left == null ? html`<button class="link" data-act="tab" data-tab="profile">Ziel festlegen</button>`
          : html`<span class="${left < 0 ? 'over' : ''}">${left < 0 ? `${int(-left)} kcal zu viel` : `noch ${int(left)} kcal`}</span>`}</div>
      ${goals.kcal ? html`<div class="bar-track"><span style="width: ${Math.min(100, (totals.kcal / goals.kcal) * 100).toFixed(1)}%" class="${mark}"></span></div>` : ''}
      <div class="macros">
        ${MACROS.map(([k, label]) => html`<span>${label}<b>${int(totals[k])}${goals[k] ? html`<small>/${int(goals[k])}</small>` : ''} g</b>${delta(totals[k], goals[k])}</span>`)}
      </div>
    </div>
    ${SLOTS.map(([slot, label]) => slotSection(slot, label))}
    ${editing ? selectBar() : fab({ act: 'addEntry', label: 'Mahlzeit eintragen' })}`;
});

function slotSection(slot, label) {
  const entries = current.entries.filter((e) => e.slot === slot);
  const waiting = current.parked.filter((x) => x.slot === slot);
  const sum = current.slots[slot];
  const editing = state.selected != null;
  return html`
    <section class="slot">
      <div class="section-hd">
        ${editing && entries.length ? html`<input type="checkbox" data-change="selectSlot" data-slot="${slot}" aria-label="${label} auswählen"
          ${entries.every((e) => state.selected.has(e.id)) ? html`checked` : ''}>` : ''}
        <h4>${label}</h4>
        <small>${entries.length ? html`${num(round(sum.kcal))} kcal · F ${num(round(sum.fat))} · KH ${num(round(sum.carbs))} · E ${num(round(sum.protein))}` : ''}</small>
        ${editing ? '' : html`<button class="icon-btn" data-act="addEntry" data-slot="${slot}" aria-label="${label} eintragen" title="${label} eintragen">${icon('plus')}</button>`}
      </div>
      ${entries.length || waiting.length ? html`<div class="list">${entries.map(entryRow)}${waiting.map(parkedRow)}</div>` : ''}
    </section>`;
}

function entryRow(e) {
  const body = html`
    ${e.basis ? productThumb(e) : html`<div class="ph quick" aria-hidden="true">${icon('quick')}</div>`}
    <span>${e.name}${e.brand ? html` <small>${e.brand}</small>` : ''}<small class="note">${amountText(e)} · ${e.time}${e.pending ? html` <span class="pending" title="Noch nicht übertragen">${icon('pending')}</span>` : ''}</small></span>
    <span class="q">${num(round(e.kcal))} kcal</span>`;
  if (state.selected != null) {
    return html`<label class="row entry"><input type="checkbox" data-change="selectEntry" data-id="${e.id}" ${state.selected.has(e.id) ? html`checked` : ''}>${body}</label>`;
  }
  // A left swipe deletes it, with undo (feature 0003); tap and keys open it.
  return html`<button class="row entry" data-act="openEntry" data-swipe="swipeDeleteEntry" data-id="${e.id}">${body}</button>`;
}

// A barcode scanned offline that the phone didn't know: entered once Home Assistant can look it up, and its product has
// kcal (BUG-153).
const withoutKcal = (x) => !x.unknown && x.product;
const parkedName = (x) => (withoutKcal(x) ? x.product.name : 'Unbekanntes Produkt');
const parkedRow = (x) => html`<button class="row entry parked" data-act="openParked" data-id="${x.id}">
  <div class="ph quick" aria-hidden="true">${icon('barcode')}</div>
  <span>${parkedName(x)}<small class="note">EAN ${x.ean} · ${num(x.amount)} g · ${x.time}</small>
    <small class="note">${x.unknown ? 'Nicht gefunden: antippen zum Anlegen' : withoutKcal(x) ? 'Ohne kcal: ergänzen' : 'Wird ergänzt, sobald Home Assistant erreichbar ist'}</small></span>
  <span class="q">? kcal</span></button>`;

// The product was created or completed: enters the barcode with its amount and time, if there are kcal now.
async function enterNow(x, product) {
  const saved = enterParked(x, product);
  closeDialog();
  if (saved) return renderChanged(saved, `${product.name} eingetragen`);
  await render();
  return toast(`„${product.name}“ hat noch keine kcal und ist nicht eingetragen.`);
}

on('openParked', (el) => {
  const x = parked().find((p) => p.id === el.dataset.id);
  if (!x) return render();
  if (x.unknown && isOnline()) {
    return once(el, async () => { // someone else may have saved the product since: it goes on with that (BUG-153)
      const own = (await api('products').catch(() => [])).find((p) => p.ean === x.ean);
      return own ? enterNow(x, own) : unknownProduct(x.ean, (product) => enterNow(x, product));
    });
  }
  openDialog(html`
    <h3>${parkedName(x)}</h3>
    <p>EAN ${x.ean}, ${num(x.amount)} g, ${slotName(x.slot)} um ${x.time}.</p>
    <p class="mut">${x.unknown ? 'Open Food Facts kennt es nicht. Mit Verbindung lässt es sich hier anlegen (Fotos oder von Hand).'
      : withoutKcal(x) ? `Für „${x.product.name}“ sind keine kcal bekannt. Sobald sie im Produkt stehen, wird es eingetragen.`
      : 'Ohne Verbindung lässt es sich nicht nachschlagen. Sobald Home Assistant erreichbar ist, wird es bei Open Food Facts gesucht und eingetragen.'}</p>
    <div class="actions">
      <button class="btn danger" data-act="dropParked" data-id="${x.id}">${icon('delete')}Verwerfen</button>
      <button class="btn secondary" data-act="closeDialog">Schließen</button>
      ${withoutKcal(x) ? html`<button class="btn" data-act="completeParked" data-id="${x.id}">Produkt bearbeiten</button>` : ''}
    </div>`);
});
on('completeParked', (el) => once(el, async () => {
  const x = parked().find((p) => p.id === el.dataset.id);
  if (!x?.product) { // entered meanwhile: someone else added the kcal
    closeDialog();
    return render();
  }
  return productForm(await api('products/' + x.product.id), { onSaved: (product) => enterNow(x, product) });
}));
on('dropParked', (el) => {
  const x = parked().find((p) => p.id === el.dataset.id);
  unpark(el.dataset.id);
  closeDialog();
  render();
  if (x) toast('Verworfen', { action: 'Rückgängig', run: () => { park(x); return render(); } });
});

// The bar itself says that these are selected: a hint before the first pick, then just the count.
const selectedText = (n) => (n ? `${n} ${n === 1 ? 'Eintrag' : 'Einträge'}` : 'Antippen');
const selectBar = () => html`
  <div class="bar select-bar">
    <span>${selectedText(state.selected.size)}</span>
    <button class="icon-btn" data-act="bulkDialog" data-action="move" ${state.selected.size ? '' : html`disabled`} title="Verschieben" aria-label="Verschieben">${icon('move')}</button>
    <button class="icon-btn" data-act="bulkDialog" data-action="copy" ${state.selected.size ? '' : html`disabled`} title="Kopieren" aria-label="Kopieren">${icon('copy')}</button>
    <button class="icon-btn" data-act="bulkDelete" ${state.selected.size ? '' : html`disabled`} title="Löschen" aria-label="Löschen">${icon('delete')}</button>
    <button class="btn secondary" data-act="toggleSelect">Fertig</button>
  </div>`;

// Not while selecting: „Auswählen“ is set at once, its page may still be loading under the finger.
on('swipeDeleteEntry', (el) => (state.selected == null ? deleteEntryWithUndo(el.dataset.id) : undefined));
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
    <p class="err" id="bm" role="status"></p>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="bulkRun" data-action="${el.dataset.action}">${move ? 'Verschieben' : 'Kopieren'}</button>
    </div>`);
});

on('bulkRun', async (el) => {
  const day = $('#bd').value;
  const slot = $('#bs').value || null;
  if (!day) return ($('#bm').textContent = 'Bitte einen Tag wählen.');
  const before = current.entries.filter((e) => state.selected.has(e.id));
  const ids = before.map((e) => e.id);
  if (el.dataset.action === 'move') {
    const moved = move(before, day, slot);
    closeDialog();
    state.selected = null;
    // Undo: each entry back to its own day and slot.
    return renderChanged(moved, `${ids.length} verschoben`, { action: 'Rückgängig', run: () => {
      for (const group of groupBy(before, (e) => `${e.day}|${e.slot}`)) move(group, group[0].day, group[0].slot);
      return render();
    } });
  }
  const { copies, copied } = copyEntries(before, day, slot);
  closeDialog();
  state.selected = null;
  return renderChanged(copied, `${ids.length} kopiert nach ${dayLabel(day)}`, { action: 'Rückgängig', run: () => { removeEntries(copies); return render(); } });
});

const groupBy = (items, key) => Object.values(items.reduce((g, x) => ((g[key(x)] ||= []).push(x), g), {}));

// Bulk changes, queued with their effect on the copy on the phone (decision 0041).
const move = (entries, day, slot) => change({ path: 'entries/bulk', method: 'POST', body: { action: 'move', ids: entries.map((e) => e.id), day, slot } },
  entries.map((e) => ({ set: { ...e, day, slot: slot || e.slot } })));

function copyEntries(entries, day, slot) {
  const copies = entries.map((e) => ({ ...e, id: newId(), day, slot: slot || e.slot }));
  const copied = change({ path: 'entries/bulk', method: 'POST', body: { action: 'copy', ids: entries.map((e) => e.id), new_ids: copies.map((c) => c.id), day, slot } },
    copies.map((c) => ({ set: c })));
  return { copies, copied };
}

export function removeEntries(entries) {
  return change({ path: 'entries/bulk', method: 'POST', body: { action: 'delete', ids: entries.map((e) => e.id) } }, entries.map((e) => ({ remove: e.id })));
}
export function restoreEntries(entries) {
  change({ path: 'entries/bulk', method: 'POST', body: { action: 'restore', ids: entries.map((e) => e.id) } }, entries.map((e) => ({ set: e })));
}

on('bulkDelete', async () => {
  const before = current.entries.filter((e) => state.selected.has(e.id));
  const removed = removeEntries(before);
  state.selected = null;
  return renderChanged(removed, `${before.length} gelöscht`, { action: 'Rückgängig', run: () => { restoreEntries(before); return render(); } });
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
  if (!day) {
    source = null;
    $('#cs').innerHTML = '';
    $('#cgo').disabled = true;
    return;
  }
  if (day === state.day) { // copying a day into itself would double it (BUG-024)
    source = null;
    $('#cs').innerHTML = String(html`<p class="empty">Das ist der Tag, in den kopiert wird.</p>`);
    $('#cgo').disabled = true;
    return;
  }
  const have = await loadWeek(day);
  if ($('#cd')?.value !== day) return; // another day was picked meanwhile; its answer shows (review FE-5)
  source = dayData(day);
  if (have !== true) {
    $('#cs').innerHTML = String(html`<p class="empty">${have ? notLoadedText(have) : 'Dieser Tag ist nicht auf dem Handy gespeichert.'}</p>`);
    $('#cgo').disabled = true;
    return;
  }
  const present = SLOTS.filter(([slot]) => source.entries.some((e) => e.slot === slot));
  $('#cs').innerHTML = String(present.length ? html`
    <fieldset class="slot-pick"><legend>Was?</legend>
      <label class="row toggle"><input type="radio" name="cslot" value="" checked><span>Ganzer Tag <small>${source.entries.length === 1 ? '1 Eintrag' : `${source.entries.length} Einträge`}, ${num(round(source.totals.kcal))} kcal</small></span></label>
      ${present.map(([slot, label]) => html`<label class="row toggle"><input type="radio" name="cslot" value="${slot}"><span>${label}
        <small>${source.entries.filter((e) => e.slot === slot).map((e) => e.name).join(', ')}</small></span></label>`)}
    </fieldset>` : html`<p class="empty">An diesem Tag ist nichts eingetragen.</p>`);
  $('#cgo').disabled = !present.length;
}
on('loadSource', loadSource);

on('copyRun', async () => {
  const slot = document.querySelector('input[name=cslot]:checked')?.value || null;
  const { copies, copied } = copyEntries(source.entries.filter((e) => !slot || e.slot === slot), state.day, null);
  closeDialog();
  return renderChanged(copied, `${slot ? slotName(slot) : 'Tag'} kopiert`, { action: 'Rückgängig', run: () => { removeEntries(copies); return render(); } });
});


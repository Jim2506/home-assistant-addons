// Bericht (decision 0040): Gewicht, Hüfte and Taille per person. A card with the latest value (for the
// weight: change since the start, progress to the target, BMI), a quick entry for today with −/+, a chart
// over a chosen period and the list of values with their change. One value per kind and day.
import { $, closeDialog, on, openDialog, registerView, render, renderChanged, segmented, toast } from '../core.js';
import { dayLabel, decimal, html, today } from '../format.js';
import { icon } from '../icons.js';
import { cached, change, copyOf, measureUndo, queue, undoWhenSent, withWaiting } from '../store.js';

// key, name, unit, step of − / +, the range the server takes (MEASURE_RANGE in routes/body.py)
const KINDS = [['weight', 'Gewicht', 'kg', 0.1, 20, 400], ['hip', 'Hüfte', 'cm', 0.5, 30, 300], ['waist', 'Taille', 'cm', 0.5, 30, 300]];
const PERIODS = [[30, '1 Monat'], [90, '3 Monate'], [180, '6 Monate'], [365, '1 Jahr']];
const view = { kind: 'weight', days: 30 };
let current = null; // the report as loaded, with the values not sent yet (review FE-7)

const kindOf = (k) => KINDS.find(([key]) => key === k);
const dec = (v, digits = 1) => (v == null ? '–' : v.toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits }));
const signed = (v, unit) => (v == null ? '' : `${v > 0 ? '+' : v < 0 ? '−' : '±'}${dec(Math.abs(v))} ${unit}`);
const dateText = (isoDay) => new Date(isoDay + 'T12:00').toLocaleDateString('de-DE', { weekday: 'short', day: 'numeric', month: 'numeric', year: '2-digit' });
// WHO classes for adults.
const bmiClass = (b) => (b < 18.5 ? 'Untergewicht' : b < 25 ? 'Normalgewicht' : b < 30 ? 'Übergewicht' : 'Adipositas');
// The queue with a move (PUT with from_day) as the two steps it makes: the old day removed, the new one set.
const steps = (ops) => ops.flatMap((op) => (op.req.body?.from_day
  ? [{ ...op, req: { path: op.req.path.replace(/[^/]+$/, op.req.body.from_day), method: 'DELETE' } }, op] : [op]));

registerView('report', async () => {
  current = withWaiting(await cached(`report?kind=${view.kind}&days=${view.days}`), steps(queue()), copyOf('profile')?.start_weight ?? null);
  const [kind, label, unit] = kindOf(view.kind);
  return html`
    <div class="hd"><h2>Bericht</h2></div>
    ${segmented(KINDS.map(([value, name]) => ({ value, label: name })), { act: 'reportKind', selected: kind, label: 'Messwert' })}
    <div class="panel">${kind === 'weight' ? weightCard(current) : sizeCard(current, unit)}${quickEntry(current, label, unit)}</div>
    ${segmented(PERIODS.map(([value, name]) => ({ value, label: name })), { act: 'reportDays', selected: view.days, label: 'Zeitraum' })}
    ${waitingValues(kind, unit)}
    <div class="panel">${chart(current, unit)}</div>
    <div class="section-hd"><h4>Einträge</h4>
      <button class="icon-btn" data-act="measureOther" aria-label="${label} für einen anderen Tag" title="${label} für einen anderen Tag">${icon('plus')}</button></div>
    ${valueList(current, unit)}`;
});

// Without a latest value: none at all, or the last one waits to be deleted and the one before isn't known (withWaiting).
const noLatest = (r, none) => html`<p class="mut">${r.latestUnknown ? 'Der letzte Wert steht hier, sobald die Änderung übertragen ist.' : none}</p>`;

function weightCard(r) {
  if (!r.latest) return noLatest(r, 'Noch kein Gewicht eingetragen.');
  const reached = r.to_target != null && (r.start >= r.target ? r.to_target <= 0 : r.to_target >= 0);
  return html`
    <div class="big-value"><b>${dec(r.latest.value)} kg</b><small>${dayLabel(r.latest.day)}</small></div>
    ${r.since_start != null ? html`<p class="mut">${signed(r.since_start, 'kg')} seit Start (${dec(r.start)} kg)</p>` : ''}
    ${r.progress != null ? html`
      <div class="bar-track progress"><span style="width: ${r.progress}%"></span></div>
      <div class="progress-ends"><small>Start ${dec(r.start)} kg</small><small>Ziel ${dec(r.target)} kg</small></div>
      <p class="target-left">${reached ? 'Ziel erreicht' : `noch ${dec(Math.abs(r.to_target))} kg bis zum Ziel`} <small>${r.progress} %</small></p>`
    : html`<p class="mut small-print">Mit Start- und Zielgewicht im Profil steht hier der Fortschritt. <button class="link" data-act="tab" data-tab="profile">Profil</button></p>`}
    ${r.bmi != null ? html`<p class="bmi">BMI <b>${dec(r.bmi)}</b> <small>${bmiClass(r.bmi)}</small></p>`
      : html`<p class="mut small-print">Mit der Größe im Profil steht hier auch der BMI.</p>`}`;
}

function sizeCard(r, unit) {
  if (!r.latest) return noLatest(r, 'Noch nichts eingetragen.');
  const change = r.first && r.first.day !== r.latest.day ? r.latest.value - r.first.value : null;
  return html`
    <div class="big-value"><b>${dec(r.latest.value)} ${unit}</b><small>${dayLabel(r.latest.day)}</small></div>
    ${change != null ? html`<p class="mut">${signed(Math.round(change * 10) / 10, unit)} seit ${dateText(r.first.day)}</p>` : ''}`;
}

// Today's value with − / + (the stepper of both apps); starts at today's value, else the latest.
function quickEntry(r, label, unit) {
  const todays = r.latest && r.latest.day === today() ? r.latest.value : null;
  const start = todays ?? r.latest?.value ?? (view.kind === 'weight' ? r.start : null);
  return html`
    <div class="quick-measure">
      <span>Heute</span>
      <span class="stepper" role="group" aria-label="${label} heute">
        <button class="icon-btn" data-act="stepMeasure" data-dir="-1" title="Weniger" aria-label="Weniger">${icon('minus')}</button>
        <input enterkeyhint="done" id="mv" inputmode="decimal" autocomplete="off" value="${start == null ? '' : dec(start)}" placeholder="${unit}" aria-label="${label} heute in ${unit}" data-enter="saveToday">
        <button class="icon-btn" data-act="stepMeasure" data-dir="1" title="Mehr" aria-label="Mehr">${icon('plus')}</button>
      </span>
      <button class="btn" data-act="saveToday">${todays == null ? 'Eintragen' : 'Ändern'}</button>
    </div>
    <p class="err" id="qm" role="status"></p>`;
}

// Line over the period; x by date from the start of the period to today. For the weight, the target as a dashed line.
function chart(r, unit) {
  const pts = r.values;
  if (!pts.length) return html`<p class="mut small-print">In diesem Zeitraum ist nichts eingetragen.</p>`;
  const W = 320; const H = 150; const L = 36; const R = 8; const T = 10; const B = 22;
  const target = view.kind === 'weight' ? r.target : null;
  const ys = pts.map((p) => p.value).concat(target != null ? [target] : []);
  let lo = Math.min(...ys); let hi = Math.max(...ys);
  const pad = Math.max(0.5, (hi - lo) * 0.1);
  lo -= pad; hi += pad;
  const t0 = new Date(r.since + 'T12:00').getTime(); const t1 = new Date(today() + 'T12:00').getTime();
  const x = (d) => L + ((new Date(d + 'T12:00').getTime() - t0) / Math.max(1, t1 - t0)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const line = pts.map((p) => `${x(p.day).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ');
  const ticks = [hi - pad, (hi + lo) / 2, lo + pad];
  return html`
    <svg class="line-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Verlauf ${dec(pts[0].value)} bis ${dec(pts.at(-1).value)} ${unit}">
      ${ticks.map((v) => html`<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"></line>
        <text class="tick" x="${L - 4}" y="${(y(v) + 3).toFixed(1)}" text-anchor="end">${dec(v)}</text>`)}
      ${target != null ? html`<line class="target" x1="${L}" x2="${W - R}" y1="${y(target).toFixed(1)}" y2="${y(target).toFixed(1)}"></line>
        <text class="tick target-text" x="${W - R}" y="${(y(target) - 4).toFixed(1)}" text-anchor="end">Ziel</text>` : ''}
      <polyline points="${line}"></polyline>
      ${pts.map((p) => html`<circle cx="${x(p.day).toFixed(1)}" cy="${y(p.value).toFixed(1)}" r="3"></circle>`)}
      <text class="tick" x="${L}" y="${H - 6}">${dateText(r.since)}</text>
      <text class="tick" x="${W - R}" y="${H - 6}" text-anchor="end">Heute</text>
    </svg>`;
}

// Values entered offline that are not on the server yet (decision 0041); the card, chart and list show them
// already, marked as waiting. A change whose undo waits too is left out, as there (withWaiting, BUG-074).
function waitingValues(kind, unit) {
  const ops = steps(queue()).filter((op) => !op.undo && op.req.path.startsWith(`measurements/${kind}/`));
  if (!ops.length) return '';
  return html`<p class="notice">${icon('pending')}<span>Noch nicht übertragen: ${ops.map((op) => {
    const day = op.req.path.split('/').pop();
    return op.req.method === 'DELETE' ? `${dateText(day)} gelöscht` : `${dateText(day)} ${dec(op.req.body.value)} ${unit}`;
  }).join(', ')}</span></p>`;
}

function valueList(r, unit) {
  if (!r.values.length) return html`<p class="empty">Keine Einträge in diesem Zeitraum.</p>`;
  return html`<div class="list">${[...r.values].reverse().map((v) => html`
    <button class="row measure" data-act="editMeasure" data-day="${v.day}" data-value="${v.value}">
      <span>${dateText(v.day)}${v.pending ? html` <span class="pending" title="Noch nicht übertragen">${icon('pending')}</span>` : ''}${v.bmi != null ? html`<small class="note">BMI ${dec(v.bmi)}</small>` : ''}</span>
      <span class="q"><b>${dec(v.value)} ${unit}</b><small class="note ${v.change > 0 ? 'up' : ''}">${signed(v.change, unit)}</small></span>
    </button>`)}</div>`;
}

const parse = (s) => decimal(s);

on('reportKind', (el) => { view.kind = el.dataset.value; return render(); });
on('reportDays', (el) => { view.days = Number(el.dataset.value); return render(); });

on('stepMeasure', (el) => {
  const [, , , step] = kindOf(view.kind);
  const v = parse($('#mv').value) ?? current.latest?.value ?? (view.kind === 'weight' ? 70 : 90);
  if (Number.isNaN(v)) return;
  $('#mv').value = dec(Math.round((v + step * Number(el.dataset.dir)) * 10) / 10);
});

// Measurements are queued like entries and sent in order (decision 0041).
const send = (kind, day, method, body) => change({ path: `measurements/${kind}/${day}`, method, body });

// Saves a value (moved from another day: from = {day, value}); undo brings back what was there before.
// A move is one change (from_day), so a refused value leaves the old day as it was (BUG-015). What the day
// had before: within the shown period the phone knows it (with the changes still waiting), so the undo is
// queued at once and kept over a reload (BUG-045); before the period it comes from the server's answer
// (was, BUG-016), and offline the undo says it waits for that answer and is kept with the change (BUG-059).
async function saveMeasure(day, value, from = null) {
  const [kind, label] = kindOf(view.kind);
  const moved = from && from.day !== day;
  const known = day >= current.since;
  const before = known ? (current.values.find((v) => v.day === day)?.value ?? null) : undefined;
  let sent;
  const req = { path: `measurements/${kind}/${day}`, method: 'PUT', body: moved ? { value, from_day: from.day } : { value } };
  const queued = change(req);
  queued.then((a) => { sent = a; });
  closeDialog();
  const undo = (was) => measureUndo(req, was, from?.value).forEach((r) => change(r));
  return renderChanged(queued, `${label} gespeichert`, { action: 'Rückgängig', run: async () => {
    if (known) {
      undo(before);
      return render();
    }
    // Before the period the answer says what the day had: the undo waits for it in the queue, kept over a reload.
    // Sent by another tab, this page never hears the answer: it can't be undone here (BUG-073).
    if (sent === undefined) {
      return toast(undoWhenSent(queued.id, from?.value)
        ? 'Wird rückgängig gemacht, sobald Home Assistant erreichbar ist.' : 'Rückgängig ist hier nicht mehr möglich.');
    }
    if (!sent) return render(); // refused: nothing changed
    undo(sent.was);
    return render();
  } });
}

// The server's range of the kind, checked before anything is queued: a refused change would only show later.
function outOfRange(value) {
  const [, label, unit, , low, high] = kindOf(view.kind);
  return value < low || value > high ? `${label} muss zwischen ${low} und ${high} ${unit} liegen.` : '';
}

on('saveToday', () => {
  const value = parse($('#mv').value);
  if (!(value > 0)) return ($('#qm').textContent = 'Bitte einen Wert eingeben.');
  if (outOfRange(value)) return ($('#qm').textContent = outOfRange(value));
  return saveMeasure(today(), value);
});

function measureDialog(day, value) {
  const [, label, unit] = kindOf(view.kind);
  openDialog(html`
    <h3>${label}</h3>
    <div class="two">
      <label>Tag<input id="md" type="date" value="${day}" max="${today()}"></label>
      <label>${label} (${unit})<input enterkeyhint="done" id="mx" inputmode="decimal" autocomplete="off" value="${value == null ? '' : dec(value)}" data-enter="saveMeasureDialog"></label>
    </div>
    <div class="actions sticky">
      <p class="err" id="mm" role="status"></p>
      ${value != null ? html`<button class="btn danger" data-act="deleteMeasure" data-day="${day}" data-value="${value}">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveMeasureDialog" data-day="${value != null ? day : ''}" data-value="${value ?? ''}">Speichern</button>
    </div>`);
  $('#mx').focus();
}

on('editMeasure', (el) => measureDialog(el.dataset.day, Number(el.dataset.value)));
on('measureOther', () => measureDialog(today(), null));

on('saveMeasureDialog', async () => {
  const day = $('#md').value;
  const value = parse($('#mx').value);
  if (!day || !(value > 0)) return ($('#mm').textContent = 'Bitte Tag und Wert angeben.');
  if (outOfRange(value)) return ($('#mm').textContent = outOfRange(value));
  const old = $('#dlg [data-act=saveMeasureDialog]').dataset;
  return saveMeasure(day, value, old.day ? { day: old.day, value: Number(old.value) } : null); // refusals: onRejected
});

on('deleteMeasure', async (el) => {
  const [kind, label] = kindOf(view.kind);
  const { day, value } = el.dataset;
  const deleted = send(kind, day, 'DELETE');
  closeDialog();
  return renderChanged(deleted, `${label} gelöscht`, { action: 'Rückgängig', run: () => { send(kind, day, 'PUT', { value: Number(value) }); return render(); } });
});

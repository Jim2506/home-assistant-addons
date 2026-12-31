// Übersicht (decision 0039): "Dein Tag" with a gauge of the kcal goal, bars for the macros and the split
// of the kcal into Fett, Kohlenhydrate and Eiweiß; "Deine Woche" with a bar per day against the goal, a
// table per day and the week's sums. The week goal is 7 x the day goal.
import { registerView, state } from '../core.js';
import { html, int, today } from '../format.js';
import { dayData, isOnline, loadWeek, profile, weekData } from '../store.js';
import { dayMissing, dayNav, goalMark, kcalLeft, pct, unknownDay, weekStrip } from '../week.js';

const MACROS = [['fat', 'Fett', 9], ['carbs', 'Kohlenhydrate', 4], ['protein', 'Eiweiß', 4]]; // kcal per gram

registerView('overview', async () => {
  await profile().catch(() => null);
  const have = await loadWeek(state.day);
  const day = dayData(state.day);
  const week = weekData(state.day);
  const { totals, goals } = day;
  const missing = week.days.filter(unknownDay).length; // offline or failed, not loaded
  return html`
    <div class="hd"><h2>Übersicht</h2></div>
    ${dayNav(state.day)}
    ${weekStrip(week, state.day)}
    ${have === true ? html`<h4>Dein Tag</h4>
    <div class="panel">
      ${gauge(totals.kcal, goals.kcal, goalMark(week.days.find((d) => d.day === state.day), goals.kcal))}
      ${MACROS.map(([k, label]) => macroBar(label, totals[k], goals[k], k))}
      ${goals.kcal ? '' : html`<p class="mut small-print">Ohne Ziel gibt es nichts zu vergleichen. <button class="link" data-act="tab" data-tab="profile">Ziele festlegen</button></p>`}
    </div>
    <h4>Nährwertverteilung</h4>
    <div class="panel">${split(totals)}</div>` : dayMissing(have)}
    ${missing && missing === week.days.filter((d) => d.day <= today()).length ? '' : html`<h4>Deine Woche</h4>
    <div class="panel">${weekChart(week, state.day)}${weekTable(week, missing)}</div>`}`;
});

// Half circle: eaten against the goal; mark (goalMark): red when over, green when a past day kept it.
function gauge(kcal, goal, mark) {
  const share = goal ? Math.min(100, (kcal / goal) * 100) : 0;
  const left = goal ? kcalLeft(kcal, goal) : null;
  const arc = 'M 10 50 A 40 40 0 0 1 90 50';
  return html`
    <div class="gauge">
      <svg viewBox="0 0 100 56" aria-hidden="true">
        <path class="track" d="${arc}" pathLength="100"></path>
        ${share ? html`<path class="fill ${mark}" d="${arc}" pathLength="100" stroke-dasharray="${share.toFixed(1)} 100"></path>` : ''}
      </svg>
      <div class="gauge-text"><b>${int(kcal)}</b><small>${goal ? `von ${int(goal)} kcal` : 'kcal'}</small></div>
    </div>
    ${left == null ? '' : html`<p class="gauge-left ${left < 0 ? 'over' : ''}">${left < 0 ? `${int(-left)} kcal zu viel` : `noch ${int(left)} kcal`}</p>`}`;
}

const macroBar = (label, v, goal, key) => html`
  <div class="mbar">
    <div class="mbar-hd"><span>${label}</span><span>${int(v)}${goal ? ` / ${int(goal)}` : ''} g${goal ? html` <small>${pct(v, goal)} %</small>` : ''}</span></div>
    ${goal ? html`<div class="bar-track"><span class="${key} ${kcalLeft(v, goal) < 0 ? 'over' : ''}" style="width: ${Math.min(100, (v / goal) * 100).toFixed(1)}%"></span></div>` : ''}
  </div>`;

// Where the kcal come from: Fett 9 kcal/g, Kohlenhydrate and Eiweiß 4 kcal/g.
function split(totals) {
  const kcal = Object.fromEntries(MACROS.map(([k, , per]) => [k, (totals[k] || 0) * per]));
  const sum = Object.values(kcal).reduce((a, b) => a + b, 0);
  if (!sum) return html`<p class="mut small-print">Noch nichts mit Nährwerten eingetragen.</p>`;
  return html`
    <div class="stack" aria-hidden="true">${MACROS.map(([k]) => html`<span class="${k}" style="width: ${((kcal[k] / sum) * 100).toFixed(1)}%"></span>`)}</div>
    <table class="split">
      <tr><th></th><th>Gramm</th><th>kcal</th><th>Anteil</th></tr>
      ${MACROS.map(([k, label]) => html`<tr><td><i class="dot ${k}"></i>${label}</td><td>${int(totals[k])} g</td><td>${int(kcal[k])}</td><td>${Math.round((kcal[k] / sum) * 100)} %</td></tr>
        ${k === 'carbs' ? html`<tr class="sub"><td>davon Zucker</td><td>${int(totals.sugar)} g</td><td></td><td></td></tr>` : ''}`)}
    </table>`;
}

// A bar per day; the line is the day goal. Days to come stay empty; offline, a day not on the phone gets
// a dashed outline instead of a bar (like '–' in the table).
function weekChart(week, day) {
  const goal = week.goals.kcal;
  const top = Math.max(goal ? goal * 1.25 : 0, ...week.days.map((d) => d.kcal)) || 1;
  return html`
    <div class="chart" role="img" aria-label="kcal pro Tag">
      ${goal ? html`<span class="goal-line" style="bottom: calc(20px + (100% - 20px) * ${(goal / top).toFixed(3)})"></span>` : ''}
      ${week.days.map((d) => html`<div class="col ${d.day === day ? 'on' : ''} ${unknownDay(d) ? 'missing' : ''}">
        ${unknownDay(d) ? html`<span class="bar"></span>` : html`<span class="bar ${goalMark(d, goal)}" style="height: ${((d.kcal / top) * 100).toFixed(1)}%"></span>`}
        <small>${new Date(d.day + 'T12:00').toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '')}</small></div>`)}
    </div>`;
}

const dayCell = (day) => new Date(day + 'T12:00').toLocaleDateString('de-DE', { weekday: 'short', day: 'numeric', month: 'numeric' });

// Days not on the phone (offline, or failed to load) show '–', and the week's sums give way to a note
// (they'd be too low).
function weekTable(week, missing) {
  const goal = week.goals.kcal;
  const now = today();
  const eaten = week.days.filter((d) => d.count);
  const left = goal ? kcalLeft(week.totals.kcal, goal * 7) : null;
  const average = eaten.length ? week.totals.kcal / eaten.length : null;
  const rows = week.days.map((d) => {
    const future = d.day > now;
    if (unknownDay(d)) return html`<tr class="mut"><td>${dayCell(d.day)}</td><td>–</td><td></td><td></td></tr>`;
    const diff = goal && !future ? -kcalLeft(d.kcal, goal) : null;
    return html`<tr class="${future ? 'mut' : ''}">
      <td>${dayCell(d.day)}</td>
      <td>${future && !d.count ? '–' : int(d.kcal)}${goal ? html`<small> / ${int(goal)}</small>` : ''}</td>
      <td class="${diff > 0 ? 'over' : ''}">${diff == null ? '' : `${diff > 0 ? '+' : diff < 0 ? '−' : ''}${int(Math.abs(diff))}`}</td>
      <td>${goal && !future ? `${pct(d.kcal, goal)} %` : ''}</td></tr>`;
  });
  return html`
    <table class="days">
      <tr><th>Tag</th><th>kcal</th><th>Differenz</th><th>%</th></tr>
      ${rows}
    </table>
    ${missing ? html`<p class="mut small-print">${isOnline() ? 'Nicht alle Tage dieser Woche konnten geladen werden.'
      : 'Nicht alle Tage dieser Woche sind auf dem Handy gespeichert. Die Summen der Woche erscheinen, sobald Home Assistant erreichbar ist.'}</p>` : html`<div class="week-sum">
      <span>Gegessen<b>${int(week.totals.kcal)} kcal</b></span>
      ${goal ? html`<span>Wochenziel<b>${int(goal * 7)} kcal</b></span>
        <span>${left < 0 ? 'Zu viel' : 'Übrig'}<b class="${left < 0 ? 'over' : ''}">${int(Math.abs(left))} kcal</b></span>
        <span>Erreicht<b>${pct(week.totals.kcal, goal * 7)} %</b></span>` : ''}
      <span>Ø pro Tag<b>${int(average)} kcal</b><small>${eaten.length} ${eaten.length === 1 ? 'Tag' : 'Tage'} mit Einträgen</small></span>
    </div>`}`;
}

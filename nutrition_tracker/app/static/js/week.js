// Day navigation and the week strip (Monday to Sunday, a ring per day for the share of the kcal goal),
// shared by Übersicht and Tagebuch. Both views show state.day.
import { on, render, state } from './core.js';
import { addDays, html, int, iso, today } from './format.js';
import { icon } from './icons.js';

export const shiftDay = (isoDay, n) => iso(addDays(new Date(isoDay + 'T12:00'), n));
const longDate = (isoDay) => new Date(isoDay + 'T12:00').toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });

export const dayNav = (day, label) => html`
  <div class="daynav">
    <button class="icon-btn" data-act="shiftDay" data-n="-1" aria-label="Tag davor">${icon('prev')}</button>
    <label class="daypicker"><b>${label}</b><small>${longDate(day)}</small>
      <input type="date" value="${day}" data-change="pickDay" aria-label="Tag wählen"></label>
    <button class="icon-btn" data-act="shiftDay" data-n="1" aria-label="Tag danach">${icon('next')}</button>
  </div>`;

// Ring: the share of the day goal; full and red when over. Without a goal, full in a quiet color on days
// with entries.
const ring = (kcal, count, goal) => {
  const share = goal ? Math.min(100, (kcal / goal) * 100) : count ? 100 : 0;
  const cls = goal ? (kcal > goal ? 'over' : '') : 'nogoal';
  return html`<svg class="ring ${cls}" viewBox="0 0 36 36" aria-hidden="true">
    <circle class="track" cx="18" cy="18" r="15.9155"></circle>
    ${share ? html`<circle class="fill" cx="18" cy="18" r="15.9155" pathLength="100" stroke-dasharray="${share.toFixed(1)} 100"></circle>` : ''}
  </svg>`;
};

export const weekStrip = (week, day) => html`
  <div class="week" role="group" aria-label="Woche">
    ${week.days.map((d) => {
      const date = new Date(d.day + 'T12:00');
      const label = `${longDate(d.day)}: ${d.count ? `${int(d.kcal)} kcal` : 'nichts eingetragen'}`;
      return html`<button class="wday ${d.day === day ? 'on' : ''} ${d.day === today() ? 'today' : ''}" data-act="weekDay" data-day="${d.day}"
        aria-label="${label}" aria-pressed="${d.day === day}" title="${label}">
        <small>${date.toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '')}</small>
        <span class="ring-box">${ring(d.kcal, d.count, week.goals.kcal)}<b>${date.getDate()}</b></span>
      </button>`;
    })}
  </div>`;

const showDay = (day) => {
  state.day = day;
  state.selected = null;
  return render();
};
on('shiftDay', (el) => showDay(shiftDay(state.day, Number(el.dataset.n))));
on('pickDay', (el) => el.value && showDay(el.value));
on('weekDay', (el) => showDay(el.dataset.day));

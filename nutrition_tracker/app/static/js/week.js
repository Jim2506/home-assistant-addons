// Day navigation, the week strip (Monday to Sunday, a ring per day for the share of the kcal goal) and how a
// day did against that goal, shared by Übersicht and Tagebuch. Both views show state.day.
import { on, periodNav, render, state } from './core.js';
import { addDays, dayLabel, html, int, iso, today } from './format.js';
import { icon } from './icons.js';
import { isOnline } from './store.js';

export const shiftDay = (isoDay, n) => iso(addDays(new Date(isoDay + 'T12:00'), n));
const longDate = (isoDay) => new Date(isoDay + 'T12:00').toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });

// The day in words (decision 0083): "Heute", "Gestern", "Morgen" with the date under it; another day its
// weekday, the date under it (with the year when it isn't this one).
export function dayWords(isoDay) {
  const word = dayLabel(isoDay);
  if (['Heute', 'Gestern', 'Morgen'].includes(word)) return { label: word, sub: longDate(isoDay) };
  const date = new Date(isoDay + 'T12:00');
  const year = isoDay.slice(0, 4) === today().slice(0, 4) ? {} : { year: 'numeric' };
  return { label: date.toLocaleDateString('de-DE', { weekday: 'long' }), sub: date.toLocaleDateString('de-DE', { day: 'numeric', month: 'long', ...year }) };
}

// The navigator of Übersicht and Tagebuch, the same as the planner's week (ui.js periodNav).
export const dayNav = (day) => periodNav({ ...dayWords(day), value: day, pick: 'pickDay',
  prev: { act: 'shiftDay', n: -1, label: 'Tag davor' }, next: { act: 'shiftDay', n: 1, label: 'Tag danach' },
  home: day === today() ? null : { act: 'toToday', label: 'Zu heute' } });

// Offline, for a day the phone never loaded (loadWeek() said no): the same notice in Übersicht and Tagebuch.
export const notOnPhone = () => html`<p class="off">${icon('offline')}<span>Dieser Tag ist nicht auf dem Handy gespeichert. Was schon eingetragen ist, erscheint, sobald Home Assistant erreichbar ist.</span></p>`;
// Home Assistant answered, but with an error (loadWeek() gave the Error; BUG-056).
export const notLoadedText = (e) => `Dieser Tag konnte nicht geladen werden: ${e.message}`;
// The notice for a day loadWeek() didn't have: offline or an error; none when it has the day.
export const dayMissing = (have) => (have === true ? '' : have
  ? html`<p class="off" role="alert">${icon('alert')}<span>${notLoadedText(have)}</span></p>` : notOnPhone());

// A past day of weekData() that isn't on the phone (offline, or its week failed to load): its values aren't
// known (not 0 kcal).
export const unknownDay = (d) => d.day <= today() && !d.known;
// Why such a day is unknown: online, Home Assistant answered with an error (BUG-062); else offline.
export const unknownText = () => (isOnline() ? 'konnte nicht geladen werden' : 'nicht auf dem Handy gespeichert');

// What is left of a kcal goal (a day's or the week's), in the whole kcal the app shows; below 0: too much. The
// grams of the macros count the same way (BUG-127).
export const kcalLeft = (kcal, goal) => Math.round(goal) - Math.round(kcal);
export const pct = (v, goal) => Math.round((v / goal) * 100);
const KEPT_FROM = 80; // percent of the goal; less looks like a day that wasn't entered completely

// How a day of weekData() did against the kcal goal, the same for every mark that shows it (decision 0101): 'over'
// at once; 'kept' only when the day is past, on the phone and reached KEPT_FROM; else ''.
export function goalMark(d, goal) {
  if (!goal) return '';
  if (kcalLeft(d.kcal, goal) < 0) return 'over';
  return d.day < today() && !unknownDay(d) && pct(d.kcal, goal) >= KEPT_FROM ? 'kept' : '';
}
const MARK_TEXT = { over: ', über dem Ziel', kept: ', Ziel eingehalten' };

// Ring: the share of the day goal; full and red when over, green when kept. Without a goal, full in a quiet
// color on days with entries.
// A day not on the phone: a dashed track and no fill.
const ring = (d, goal) => {
  const missing = unknownDay(d);
  const share = missing ? 0 : goal ? Math.min(100, (d.kcal / goal) * 100) : d.count ? 100 : 0;
  const cls = missing ? 'missing' : goal ? goalMark(d, goal) : 'nogoal';
  return html`<svg class="ring ${cls}" viewBox="0 0 36 36" aria-hidden="true">
    <circle class="track" cx="18" cy="18" r="15.9155"></circle>
    ${share ? html`<circle class="fill" cx="18" cy="18" r="15.9155" pathLength="100" stroke-dasharray="${share.toFixed(1)} 100"></circle>` : ''}
  </svg>`;
};

export const weekStrip = (week, day) => html`
  <div class="week" role="group" aria-label="Woche">
    ${week.days.map((d) => {
      const date = new Date(d.day + 'T12:00');
      const label = `${longDate(d.day)}: ${unknownDay(d) ? unknownText() : d.count ? `${int(d.kcal)} kcal${MARK_TEXT[goalMark(d, week.goals.kcal)] || ''}` : 'nichts eingetragen'}`;
      return html`<button class="wday ${d.day === day ? 'on' : ''} ${d.day === today() ? 'today' : ''}" data-act="weekDay" data-day="${d.day}"
        aria-label="${label}" aria-pressed="${d.day === day}" title="${label}">
        <small>${date.toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '')}</small>
        <span class="ring-box">${ring(d, week.goals.kcal)}<b>${date.getDate()}</b></span>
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
on('toToday', () => showDay(today()));

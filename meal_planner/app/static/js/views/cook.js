// Cooking mode: one step at a time in large type, full screen, and the screen stays on
// (Screen Wake Lock API, where the browser offers it: secure context, not every webview).
// Durations in a step ("20 Minuten köcheln") become timer buttons (decision 0030); timers are
// kept on the device and survive a reload (decision 0032). The server learns of each timer too and fires an
// HA event when it ends, for a notification while the page is closed (decision 0062).
import { api } from '../api.js';
import { $, closeDialog, on, once, openDialog, toast } from '../core.js';
import { fmt, html } from '../format.js';
import { portions } from '../household.js';
import { recordEaten, trackerLinked } from '../eaten.js';
import { icon } from '../icons.js';
import { sheetWatch } from '../sheet.js';
import { showRecipe } from './recipe.js';

let cook = null; // { n, r, servings, step }
let cooks = 0; // n: its steps are one sheet (js/sheet.js), opened again it is another
let lock = null;

// --- Timers: keep running when the step or the dialog changes; ring and vibrate at the end ---
// "20 Minuten", "1 Std.", "30 Sekunden"; a range "10–15 Min." offers both ends. A running timer
// can be shortened or extended (decision 0033).
const DURATION = /(\d+(?:[,.]\d+)?)(?:\s*(?:-|–|bis)\s*(\d+(?:[,.]\d+)?))?\s*(Stunden|Stunde|Std\.?|Minuten|Minute|Min\.?|Sekunden|Sek\.?)(?![a-zäöü])/gi;
const UNIT_S = { s: 1, m: 60, h: 3600 };
const UNIT_LABEL = { s: 'Sek.', m: 'Min.', h: 'Std.' };
const unitOf = (word) => {
  const w = word.toLowerCase();
  return w.startsWith('s') && !w.startsWith('st') ? 's' : w.startsWith('st') ? 'h' : 'm';
};
export function durations(text) {
  return [...text.matchAll(DURATION)].flatMap(([, from, to, word]) => {
    const unit = unitOf(word);
    const one = (n) => ({ seconds: Math.round(parseFloat(n.replace(',', '.')) * UNIT_S[unit]), label: `${n} ${UNIT_LABEL[unit]}` });
    return to ? [one(from), one(to)] : [one(from)];
  }).filter((d) => d.seconds > 0);
}

// Stored with their end time, so a reload or an app restart picks them up again; one that ended
// meanwhile rings at once.
const STORE = 'cookTimers';
function loadTimers() {
  try {
    const list = JSON.parse(localStorage.getItem(STORE));
    return Array.isArray(list) ? list.filter((t) => t && Number.isFinite(t.end) && typeof t.label === 'string') : [];
  } catch {
    return [];
  }
}
const saveTimers = () => {
  try {
    if (timers.length) localStorage.setItem(STORE, JSON.stringify(timers));
    else localStorage.removeItem(STORE);
  } catch { /* storage full or blocked: timers still run until the page closes */ }
};
let timers = loadTimers(); // { id, label, end }
let nextTimer = Math.max(0, ...timers.map((t) => t.id)) + 1;
let ticker = null;
const left = (t) => Math.max(0, Math.ceil((t.end - Date.now()) / 1000));
const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
// The clocks are updated in place every second (data-clock); the buttons are only redrawn when
// timers start or stop, so a tap never lands on a button that is being replaced.
const timerChips = () => html`${timers.map((t) => html`
  <button class="chip on timer" data-act="stopTimer" data-id="${t.id}" title="Timer beenden" aria-label="Timer ${t.label} beenden">
    ${icon('timer')}<span data-clock="${t.id}">${clock(left(t))}</span></button>`)}`;
const ADJUST = [[-60, '−1 Min.', 'Eine Minute weniger'], [60, '+1 Min.', 'Eine Minute mehr'], [300, '+5 Min.', 'Fünf Minuten mehr']];
const timerRows = () => html`${timers.map((t) => html`
  <div class="timer-row">
    ${icon('timer')}<b data-clock="${t.id}">${clock(left(t))}</b>
    ${ADJUST.map(([delta, text, label]) => html`<button class="chip" data-act="adjustTimer" data-id="${t.id}" data-delta="${delta}" aria-label="${label}">${text}</button>`)}
    <button class="icon-btn" data-act="stopTimer" data-id="${t.id}" title="Timer beenden" aria-label="Timer ${t.label} beenden">${icon('close')}</button>
  </div>`)}`;

// One AudioContext for all rings, made on the tap that starts a timer: iOS keeps a context made
// without a tap silent, and a new one per ring was never closed (review FE-3).
let audio = null;
function unlockAudio() {
  try {
    audio ||= new AudioContext();
    if (audio.state === 'suspended') audio.resume();
  } catch { /* no audio */ }
}
function ring() {
  navigator.vibrate?.([300, 150, 300, 150, 300]);
  try {
    const ctx = audio || (audio = new AudioContext()); // timers from before a reload: no tap yet
    if (ctx.state === 'suspended') ctx.resume();
    for (let i = 0; i < 3; i++) {
      const tone = ctx.createOscillator();
      const gain = ctx.createGain();
      tone.frequency.value = 880;
      gain.gain.value = 0.2;
      tone.connect(gain).connect(ctx.destination);
      tone.start(ctx.currentTime + i * 0.4);
      tone.stop(ctx.currentTime + i * 0.4 + 0.25);
    }
  } catch { /* no audio: the snackbar and vibration remain */ }
}
// Outside the cooking mode (closed, or after a reload) running timers sit in a strip at the top
// that pushes the page down (body.has-timers), so it covers nothing.
function timerBar() {
  let bar = document.getElementById('timerbar');
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'timerbar';
    bar.className = 'timers';
    document.body.append(bar);
  }
  return bar;
}
function renderTimers() {
  const box = $('#timerctl');
  if (box) box.innerHTML = String(timerRows());
  const bar = timerBar();
  bar.hidden = !timers.length || !!cook;
  bar.innerHTML = bar.hidden ? '' : String(timerChips());
  document.body.classList.toggle('has-timers', !bar.hidden);
}
function tick() {
  const ended = timers.filter((x) => !left(x));
  for (const t of ended) {
    ring();
    toast(`Timer „${t.label}“ ist abgelaufen.`, { ms: 15000 });
  }
  timers = timers.filter((t) => left(t));
  if (ended.length) {
    saveTimers();
    renderTimers();
  }
  for (const t of timers) document.querySelectorAll(`[data-clock="${t.id}"]`).forEach((el) => { el.textContent = clock(left(t)); });
  if (!timers.length) ticker = clearInterval(ticker);
}
const runTimers = () => {
  ticker ||= setInterval(tick, 1000);
  tick();
};
// The server's copy of a timer (decision 0062). Best effort: offline the page still rings. shared: the server
// instance that has it, so it ends here too when it is stopped on another device; after a restart of the
// add-on (another instance) it is sent again.
const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`);
let sending = 0; // reports on their way: until they arrive, the server's list is older than this page
async function report(t) {
  sending++;
  try {
    const { instance } = await api(`timers/${t.key}`, 'PUT', { seconds: Math.max(1, left(t)), label: t.label, recipe: t.recipe || '' });
    t.shared = instance || false;
    saveTimers();
  } catch { /* offline: it rings here all the same */ } finally {
    sending--;
  }
}
const unreport = (t) => t?.key && api(`timers/${t.key}`, 'DELETE').catch(() => {});

// Timers of the other devices (decision 0067): the server's list, merged into this page's. A timer started
// elsewhere is added, a changed one takes the new end, one stopped elsewhere goes; one that is about to end
// stays, so it rings here too.
const DRIFT_MS = 2000; // differences below this are the request's delay, not a change
export function mergeTimers(mine, { instance, timers: theirs }, now, nextId) {
  const byKey = new Map(theirs.map((s) => [s.key, s]));
  const out = mine
    .map((t) => (t.shared && t.shared !== instance ? { ...t, shared: false } : t)) // the add-on restarted: send again
    .filter((t) => !(t.shared && t.key && !byKey.has(t.key) && t.end - now > DRIFT_MS))
    .map((t) => {
      const s = byKey.get(t.key);
      if (!s) return t;
      const end = now + s.seconds * 1000;
      return { ...t, end: Math.abs(end - t.end) > DRIFT_MS ? end : t.end, shared: instance };
    });
  for (const s of theirs) {
    if (!out.some((t) => t.key === s.key) && s.seconds > 0) {
      out.push({ id: nextId++, key: s.key, label: s.label, recipe: s.recipe, end: now + s.seconds * 1000, shared: instance });
    }
  }
  return out;
}
const SYNC_MS = 15000;
async function syncTimers() {
  if (document.hidden) return;
  timers.filter((t) => t.key && !t.shared && left(t) > 0).forEach(report); // started offline: tell the others now
  if (sending) return;
  let theirs;
  try {
    theirs = await api('timers');
  } catch {
    return; // offline: the timers here keep running
  }
  if (sending || !Array.isArray(theirs?.timers)) return;
  const merged = mergeTimers(timers, theirs, Date.now(), nextTimer);
  if (JSON.stringify(merged) === JSON.stringify(timers)) return;
  if (merged.some((t) => t.key && !t.shared && left(t) > 0)) setTimeout(syncTimers, 0); // send them right away
  nextTimer = Math.max(nextTimer, ...merged.map((t) => t.id + 1));
  timers = merged;
  saveTimers();
  renderTimers();
  if (timers.length) runTimers();
}
on('startTimer', (el) => {
  unlockAudio();
  const t = { id: nextTimer++, key: newKey(), label: el.dataset.label, recipe: el.dataset.recipe, end: Date.now() + el.dataset.seconds * 1000 };
  timers.push(t);
  saveTimers();
  renderTimers();
  runTimers();
  report(t);
});
on('stopTimer', (el) => {
  unreport(timers.find((t) => t.id === +el.dataset.id));
  timers = timers.filter((t) => t.id !== +el.dataset.id);
  saveTimers();
  renderTimers();
  tick();
});
// Shorter or longer, e.g. "10–15 Minuten" started at 10 and not done yet; never below a few seconds.
const MIN_LEFT_MS = 5000;
on('adjustTimer', (el) => {
  unlockAudio();
  const t = timers.find((x) => x.id === +el.dataset.id);
  if (!t) return;
  t.end = Math.max(t.end + +el.dataset.delta * 1000, Date.now() + MIN_LEFT_MS);
  saveTimers();
  tick();
  if (t.key) report(t);
});
// Timers from before a reload; also when the add-on page was in the background meanwhile.
if (timers.length) {
  renderTimers();
  runTimers();
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  if (timers.length) runTimers();
  syncTimers();
});
syncTimers();
setInterval(syncTimers, SYNC_MS);

// The screen stays on while cooking: the Wake Lock API where the browser offers it, which it does only
// over HTTPS. Over plain http (Home Assistant at http://homeassistant.local:8123), or when the lock is
// refused, a tiny muted video plays on a loop out of sight: phones don't dim while a video plays.
let video = null;
function playVideo() {
  if (!video) {
    video = Object.assign(document.createElement('video'), { src: 'media/awake.mp4', muted: true, loop: true, playsInline: true });
    video.setAttribute('playsinline', '');
    video.setAttribute('aria-hidden', 'true');
    video.className = 'awake';
    document.body.append(video);
  }
  video.play().catch(() => {}); // refused too: the screen times out as usual
}
async function keepAwake() {
  if (lock) return;
  if (navigator.wakeLock) {
    try {
      const got = await navigator.wakeLock.request('screen');
      if (!cook) return got.release().catch(() => {}); // cooking ended while asking (review FE-13)
      lock = got;
      lock.addEventListener('release', () => { if (lock === got) lock = null; });
      return;
    } catch {
      lock = null; // denied (battery saver, not visible): the video instead
    }
  }
  if (cook) playVideo();
}
function letSleep() {
  $('#dlg').removeEventListener('close', letSleep);
  cook = null;
  lock?.release().catch(() => {});
  lock = null;
  video?.pause();
  renderTimers();
}
// The browser drops the lock (and pauses the video) when the page is hidden; take it again on return.
document.addEventListener('visibilitychange', () => { if (cook && !document.hidden) keepAwake(); });

function show() {
  const { r, servings, step } = cook;
  const factor = servings && r.servings ? servings / r.servings : 1;
  const last = step === r.steps.length - 1;
  openDialog(html`
    <div class="cook-hd" data-sheet="cook-${cook.n}">
      <button class="icon-btn" data-act="leaveCooking" data-id="${r.id}" title="Kochmodus beenden" aria-label="Kochmodus beenden">${icon('close')}</button>
      <span>Schritt ${step + 1} von ${r.steps.length}</span>
    </div>
    <h3>${r.title}</h3>
    ${r.notes ? html`<p class="notice">${icon('note')}<span>${r.notes}</span></p>` : ''}
    <p class="cook-step" aria-live="polite">${r.steps[step]}</p>
    <div class="chips">${durations(r.steps[step]).map((d) => html`
      <button class="chip" data-act="startTimer" data-seconds="${d.seconds}" data-label="${d.label}" data-recipe="${r.title}">${icon('timer')}Timer ${d.label}</button>`)}</div>
    <div id="timerctl" class="timer-ctl">${timerRows()}</div>
    <details class="list cook-ing" ${cook.ingredientsOpen ? html`open` : ''}><summary>Zutaten für ${portions(servings)}</summary>
      <ul class="ingredients">${r.ingredients.map((i) => html`
        <li><span class="amt">${i.amount == null ? '' : fmt(i.amount * factor, i.unit)}</span> <span>${i.name}${i.prep ? html` <small>${i.prep}</small>` : ''}</span></li>`)}</ul>
    </details>
    <p class="mut cook-awake">Der Bildschirm bleibt an, solange der Kochmodus offen ist.</p>
    <div class="actions sticky">
      <button class="btn secondary" data-act="cookStep" data-delta="-1" ${step === 0 ? html`disabled` : ''}>${icon('prev')}Zurück</button>
      ${last
        ? html`${cook.linked ? html`<button class="btn secondary" data-act="cookEaten" data-id="${r.id}" title="Eine Portion ins Ernährungstagebuch eintragen">${icon('nutrition')}Gegessen</button>` : ''}
          <button class="btn" data-act="stopCooking" data-id="${r.id}">${icon('check')}Fertig</button>`
        : html`<button class="btn" data-act="cookStep" data-delta="1">Weiter${icon('next')}</button>`}
    </div>`, { cls: 'cooking' });
  renderTimers();
}

on('cook', async (el) => {
  const still = sheetWatch();
  const r = await api('recipes/' + el.dataset.id);
  const linked = await trackerLinked();
  if (!still()) return; // the recipe was closed meanwhile (BUG-172)
  if (!r.steps.length) return toast('Dieses Rezept hat keine Schritte.');
  cook = { n: ++cooks, r, servings: +el.dataset.servings || r.servings, step: 0, linked };
  show();
  // Before the await: closed while the lock is asked for, the screen may still sleep (review FE-13).
  $('#dlg').addEventListener('close', letSleep, { once: true });
  await keepAwake();
});
function goStep(delta) {
  if (!cook) return;
  const step = Math.min(cook.r.steps.length - 1, Math.max(0, cook.step + delta));
  if (step === cook.step) return;
  cook.ingredientsOpen = !!$('.cook-ing')?.open; // stays open on the next step
  cook.step = step;
  show();
}
on('cookStep', (el) => goStep(+el.dataset.delta));
// Swiping left or right changes the step, like turning a page (review UX-13); taps, vertical scrolling and
// the controls (timers, ingredients, buttons) stay as they are.
const SWIPE_PX = 60;
let swipe = null;
document.addEventListener('touchstart', (e) => {
  const t = e.touches[0];
  swipe = cook && e.touches.length === 1 && e.target.closest('#dlg.cooking') && !e.target.closest('button, details, .timer-ctl')
    ? { x: t.clientX, y: t.clientY } : null;
}, { passive: true });
document.addEventListener('touchend', (e) => {
  if (!swipe || !cook) return;
  const t = e.changedTouches[0];
  const dx = t.clientX - swipe.x;
  const dy = t.clientY - swipe.y;
  swipe = null;
  if (Math.abs(dx) >= SWIPE_PX && Math.abs(dy) < Math.abs(dx) / 2) goStep(dx < 0 ? 1 : -1);
}, { passive: true });
on('cookEaten', (el) => once(el, () => recordEaten({ recipe_id: +el.dataset.id })));
// Back to the recipe (the dialog stays open, so release the lock here). Only once the recipe is shown: until
// then, and when it can't be loaded, the cooking mode goes on (BUG-115).
on('stopCooking', (el) => once(el, async () => {
  if (await showRecipe(+el.dataset.id, null, cook?.servings)) letSleep();
}));
// ✕ leads there too, but it always leaves: without an answer (offline, the recipe was deleted) the dialog closes,
// which releases the lock, and the message shows on the page (BUG-173).
on('leaveCooking', (el) => once(el, async () => {
  const still = sheetWatch();
  let back = false;
  try {
    back = await showRecipe(+el.dataset.id, null, cook?.servings, still);
  } finally {
    if (back) letSleep();
    else if (still()) closeDialog();
  }
}));

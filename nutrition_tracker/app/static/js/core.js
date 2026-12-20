// App state, rendering, dialogs and the action dispatcher shared by all views.
import { html, today } from './format.js';
import { icon } from './icons.js';
import { isOnline, waiting } from './store.js';

export const $ = (s) => document.querySelector(s);

// UI state. selected: ids of the entries chosen in the diary's edit mode, null when not editing.
export const state = {
  tab: 'diary',
  day: today(),
  selected: null,
};

// --- Views ----------------------------------------------------------------------------
const views = {};
export const registerView = (tab, fn, navTab = tab) => { views[tab] = { fn, navTab }; };
export const setApp = (markup) => { $('#app').innerHTML = String(markup); };

const OFFLINE_NOTICE = () => html`<h2>Keine Verbindung</h2><div class="off">${icon('offline')}<span>Home Assistant ist gerade nicht erreichbar, und diese Seite ist nicht auf dem Handy gespeichert.</span></div>`;

// Offline or changes still to send (decision 0041): a line on top of every view.
export function statusLine() {
  const n = waiting();
  const changes = n === 1 ? '1 Änderung' : `${n} Änderungen`;
  if (!isOnline()) {
    return html`<div class="off status">${icon('offline')}<span>Offline. Einträge werden auf dem Handy gespeichert${n ? html` <b>(${changes} warten)</b>` : ''}.</span></div>`;
  }
  return n ? html`<div class="off status sending">${icon('pending')}<span>${changes} ${n === 1 ? 'wird' : 'werden'} übertragen …</span></div>` : '';
}

// Renders can overlap (tab tapped while the previous one still loads); only the latest one is shown.
let renderSeq = 0;
let shownPage = null;
const pageOf = () => state.tab;
const LOADING_MS = 300; // a new page that takes longer shows "Lädt …" instead of the old one (decision 0048)
const LOADING = () => html`<div class="loading" role="status"><span class="spinner"></span>Lädt …</div>`;
const ERROR_STATE = (e) => html`<div class="error-state" role="alert"><h2>Das hat nicht geklappt</h2><p>${e.message}</p>
  <button class="btn" data-act="reload">${icon('refresh')}Neu laden</button></div>`;

export async function render() {
  const seq = ++renderSeq;
  const view = views[state.tab];
  const page = pageOf();
  const newPage = page !== shownPage;
  document.querySelectorAll('nav button').forEach((b) => b.classList.toggle('on', b.dataset.tab === view.navTab));
  const loading = newPage && setTimeout(() => { if (seq === renderSeq) setApp(LOADING()); }, LOADING_MS);
  let markup;
  try {
    markup = await view.fn();
  } catch (e) {
    console.error(e);
    markup = e.offline ? OFFLINE_NOTICE() : ERROR_STATE(e); // a way out instead of an empty or stale page
  } finally {
    clearTimeout(loading);
  }
  if (seq !== renderSeq) return;
  setApp(html`${statusLine()}${markup}`);
  if (newPage) {
    shownPage = page;
    window.scrollTo(0, 0); // a new tab or collection starts at the top
  }
}

// --- Dialog ---------------------------------------------------------------------------
export function openDialog(markup, { cls = '' } = {}) {
  const d = $('#dlg');
  d.className = cls;
  d.innerHTML = String(markup);
  if (!d.open) d.showModal();
}
export const closeDialog = () => $('#dlg').close();

// In-app confirmation instead of confirm(). Resolves true for the confirm button.
export function ask(message, { ok = 'OK', danger = false } = {}) {
  const d = $('#ask');
  d.innerHTML = String(html`
    <p>${message}</p>
    <div class="actions">
      <button class="btn secondary" value="">Abbrechen</button>
      <button class="btn ${danger ? 'destructive' : ''}" value="ok">${ok}</button>
    </div>`);
  return new Promise((resolve) => {
    d.onclick = (e) => {
      const b = e.target.closest('button');
      if (b && !b.closest('#toast')) d.close(b.value);
      else if (e.target === d) d.close(''); // backdrop
    };
    d.onclose = () => resolve(d.returnValue === 'ok');
    d.returnValue = '';
    d.showModal();
    d.querySelector('[value=ok]').focus();
  });
}

// Snackbar above the navigation, e.g. "Gelöscht · Rückgängig". A popover, moved into an open modal
// dialog while there is one (everything outside it is inert).
let toastTimer, toastEl;
export function toast(message, { action, run, ms = 5000 } = {}) {
  const t = (toastEl ||= $('#toast'));
  clearTimeout(toastTimer);
  if (t.matches(':popover-open')) t.hidePopover();
  ([...document.querySelectorAll('dialog[open]')].pop() || document.body).append(t);
  t.innerHTML = String(html`<span>${message}</span>${action ? html`<button>${action}</button>` : ''}`);
  t.showPopover();
  const hide = () => { if (t.matches(':popover-open')) t.hidePopover(); };
  if (action) t.querySelector('button').onclick = () => { hide(); Promise.resolve().then(run).catch(report); };
  toastTimer = setTimeout(hide, ms);
}

// --- Actions --------------------------------------------------------------------------
// data-act (click), data-change, data-input, data-enter (Enter key) with a handler registered via on().
const actions = {};
export const on = (name, fn) => {
  if (actions[name]) throw new Error(`action ${name} registered twice`);
  actions[name] = fn;
};

function report(e) {
  console.error(e);
  toast(e.message, { ms: 8000 });
}

function dispatch(attr) {
  return (event) => {
    if (attr === 'enter' && event.key !== 'Enter') return;
    const el = event.target.closest?.(`[data-${attr}]`);
    if (!el) return;
    const fn = actions[el.dataset[attr]];
    if (!fn) return report(new Error(`unknown action ${el.dataset[attr]}`));
    Promise.resolve()
      .then(() => fn(el, event))
      .catch(report);
  };
}

export function installActions() {
  document.addEventListener('click', dispatch('act'));
  document.addEventListener('change', dispatch('change'));
  document.addEventListener('input', dispatch('input'));
  document.addEventListener('keydown', dispatch('enter'));
  window.addEventListener('unhandledrejection', (e) => report(e.reason));
}

on('tab', (el) => {
  state.tab = el.dataset.tab;
  state.selected = null;
  return render();
});
on('closeDialog', closeDialog);
on('reload', () => render());

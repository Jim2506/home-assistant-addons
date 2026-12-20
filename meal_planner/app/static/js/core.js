// App state, rendering, dialogs and the action dispatcher shared by all views.
import { html, monday } from './format.js';
import { icon } from './icons.js';

export const $ = (s) => document.querySelector(s);

// UI state. coll: null = collections overview, '*' = all recipes, else a collection name.
export const state = {
  tab: 'rec', // start on the collections
  week: monday(new Date()),
  coll: null,
  search: '',
  recipesOpen: false, // "Für N Rezepte" on the shopping list expanded
};

// --- Views ----------------------------------------------------------------------------
// navTab: the nav button to highlight, for pages opened from a tab (ingredients → Sammlungen).
const views = {};
export const registerView = (tab, fn, navTab = tab) => { views[tab] = { fn, navTab }; };
export const setApp = (markup) => { $('#app').innerHTML = String(markup); };

const OFFLINE_NOTICE = () => html`<h2>Keine Verbindung</h2><div class="off">${icon('offline')}<span>Home Assistant ist gerade nicht erreichbar. Die Einkaufsliste funktioniert offline weiter.</span></div>`;

// Renders can overlap (tab tapped while the previous one still loads); only the latest one is shown.
let renderSeq = 0;
let shownPage = null;
const pageOf = () => `${state.tab}|${state.coll ?? ''}`;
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
  setApp(markup);
  if (newPage) {
    shownPage = page;
    window.scrollTo(0, 0); // a new tab or collection starts at the top
  }
}

// --- Dialog ---------------------------------------------------------------------------
// cls: a class for the dialog, e.g. 'cooking' for the full-screen cooking mode.
export function openDialog(markup, { cls = '' } = {}) {
  const d = $('#dlg');
  d.className = cls;
  d.innerHTML = String(markup);
  if (!d.open) d.showModal();
}
export const closeDialog = () => $('#dlg').close();

// In-app confirmation instead of confirm() (which looks foreign and is blocked in some webviews).
// Resolves true for the confirm button, false for cancel, Escape or the backdrop.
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

// Snackbar above the navigation, e.g. "Entfernt · Rückgängig". A new one replaces the old one.
// A popover, so it shows above an open modal dialog. Everything outside a modal dialog is inert,
// so while one is open the snackbar is moved into it (and closes with it).
// The element is kept here: replacing a dialog's content may remove it from the page.
let toastTimer, toastEl;
export function toast(message, { action, run, ms = 5000 } = {}) {
  const t = (toastEl ||= $('#toast'));
  clearTimeout(toastTimer);
  if (t.matches(':popover-open')) t.hidePopover();
  ([...document.querySelectorAll('dialog[open]')].pop() || document.body).append(t); // #ask is after #dlg
  t.innerHTML = String(html`<span>${message}</span>${action ? html`<button>${action}</button>` : ''}`);
  t.showPopover();
  const hide = () => { if (t.matches(':popover-open')) t.hidePopover(); };
  if (action) t.querySelector('button').onclick = () => { hide(); Promise.resolve().then(run).catch(report); };
  toastTimer = setTimeout(hide, ms);
}

// --- Actions --------------------------------------------------------------------------
// Markup declares behaviour with data attributes instead of inline handlers (ES modules
// have no globals): data-act (click), data-change, data-input, data-enter (Enter key),
// data-toggle (<details>). The handler gets the element (arguments in el.dataset) and the event.
// The innermost element with the attribute wins, so a button inside a clickable card
// doesn't also trigger the card.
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
  document.addEventListener('toggle', dispatch('toggle'), true); // toggle doesn't bubble
  window.addEventListener('unhandledrejection', (e) => report(e.reason));
}

on('tab', (el) => {
  state.tab = el.dataset.tab;
  return render();
});
on('closeDialog', closeDialog);
on('reload', () => render());

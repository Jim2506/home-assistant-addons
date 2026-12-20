// App state and rendering; dialogs, toast and actions come from ui.js (shared with the other add-on).
import { html, today } from './format.js';
import { icon } from './icons.js';
import { isOnline, waiting } from './store.js';
import { $, on, pageShown } from './ui.js';

// Views import all of it from here.
export { $, ask, closeDialog, installActions, on, openDialog, toast } from './ui.js';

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

// The back gesture on a subpage returns to the tab it belongs to (its navTab), else to the tab of the
// navigation last shown (review UX-4).
const inNav = (tab) => !!document.querySelector(`nav [data-tab="${tab}"]`);
let rootTab = state.tab;

export async function render() {
  const seq = ++renderSeq;
  const view = views[state.tab];
  const page = pageOf();
  const newPage = page !== shownPage;
  const root = inNav(state.tab);
  if (root) rootTab = state.tab;
  pageShown(root, () => {
    const home = views[state.tab].navTab;
    state.tab = inNav(home) ? home : rootTab;
    state.selected = null;
    render();
  });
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

on('tab', (el) => {
  state.tab = el.dataset.tab;
  state.selected = null;
  return render();
});
on('reload', () => render());

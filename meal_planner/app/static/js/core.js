// App state and rendering; dialogs, toast and actions come from ui.js (shared with the other add-on).
import { html, monday } from './format.js';
import { icon } from './icons.js';
import { $, on, pageShown } from './ui.js';

// Views import all of it from here.
export { $, ask, closeDialog, installActions, on, once, openDialog, toast } from './ui.js';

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

// Every tab but the shopping list needs the server; offline it says so and leads to the list (review UX-11).
const OFFLINE_NOTICE = () => html`<h2>Keine Verbindung</h2><div class="off">${icon('offline')}<span>Home Assistant ist gerade nicht erreichbar. Die Einkaufsliste funktioniert offline weiter.</span></div>
  <div class="actions offline-actions"><button class="btn" data-act="tab" data-tab="shop">${icon('shopping')}Zur Einkaufsliste</button>
  <button class="btn secondary" data-act="reload">${icon('refresh')}Neu laden</button></div>`;

// Renders can overlap (tab tapped while the previous one still loads); only the latest one is shown.
let renderSeq = 0;
let shownPage = null;
const pageOf = () => `${state.tab}|${state.coll ?? ''}`;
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
  const root = inNav(state.tab) && !(state.tab === 'rec' && state.coll); // a collection is a subpage of Sammlungen
  if (root) rootTab = state.tab;
  pageShown(root, () => {
    const home = views[state.tab].navTab;
    state.tab = inNav(home) ? home : rootTab;
    state.coll = null;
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
  setApp(markup);
  if (newPage) {
    shownPage = page;
    window.scrollTo(0, 0); // a new tab or collection starts at the top
  }
}

on('tab', (el) => {
  state.tab = el.dataset.tab;
  return render();
});
on('reload', () => render());

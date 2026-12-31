// App state and rendering; dialogs, toast, actions and the renderer come from ui.js (shared with the
// other add-on, decision 0083).
import { html, monday } from './format.js';
import { icon } from './icons.js';
import { createRenderer, offlineNotice } from './ui.js';

// Views import all of it from here.
export { $, ask, choose, closeDialog, fab, installActions, menuRow, on, once, openDialog, periodNav, segmented, setApp, sheetHeader, spinner, statusLine, toast } from './ui.js';

// UI state. coll: null = collections overview, '*' = all recipes, else a collection name.
export const state = {
  tab: 'rec', // start on the collections
  week: monday(new Date()),
  coll: null,
  search: '',
  recipesOpen: false, // "Für N Rezepte" on the shopping list expanded
};

// A collection is a subpage of Sammlungen; going back leaves it. Every tab but the shopping list needs the
// server; offline it says so and leads to the list (review UX-11).
export const { registerView, render } = createRenderer({
  state,
  pageOf: () => `${state.tab}|${state.coll ?? ''}`,
  isRoot: () => !(state.tab === 'rec' && state.coll),
  onBack: () => { state.coll = null; }, // a tab keeps the collection last open
  offline: () => offlineNotice('Home Assistant ist gerade nicht erreichbar. Die Einkaufsliste funktioniert offline weiter.',
    html`<button class="btn" data-act="tab" data-tab="shop">${icon('shopping')}Zur Einkaufsliste</button>`),
});

// Someone types on the page: drawing it again in the background would replace the field, and the phone's keyboard
// would close (BUG-174). Only what is around the field is drawn then. A field in a sheet isn't concerned.
export const typing = () => !!document.activeElement?.matches('#app :is(input:not([type]), input[type=text], input[type=search], textarea)');

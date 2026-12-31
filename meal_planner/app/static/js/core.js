// App state and rendering; dialogs, toast, actions and the renderer come from ui.js (shared with the
// other add-on, decision 0083).
import { html, monday } from './format.js';
import { icon } from './icons.js';
import { $, createRenderer, offlineNotice } from './ui.js';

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
const pageOf = () => `${state.tab}|${state.coll ?? ''}`;
const renderer = createRenderer({
  state,
  pageOf,
  isRoot: () => !(state.tab === 'rec' && state.coll),
  onBack: () => { state.coll = null; }, // a tab keeps the collection last open
  offline: () => offlineNotice('Home Assistant ist gerade nicht erreichbar. Die Einkaufsliste funktioniert offline weiter.',
    html`<button class="btn" data-act="tab" data-tab="shop">${icon('shopping')}Zur Einkaufsliste</button>`),
});
export const { render } = renderer;
const views = {}; // tab -> its markup
export const registerView = (tab, fn, navTab) => {
  views[tab] = fn;
  renderer.registerView(tab, fn, navTab);
};

// Something that ran in the background changed what the page shows (times, a rating, tidied names): the page again.
// While someone types in a field of it (search, filter), that field stays, or the phone's keyboard would close
// (BUG-174), and everything around it is drawn again. The shopping list draws itself.
const typingIn = () => {
  const el = document.activeElement;
  return el?.matches('#app :is(input:not([type]), input[type=text], input[type=search], textarea)') ? el : null;
};
export async function refreshPage() {
  if (state.tab === 'shop') return;
  if (!typingIn() && await render({ unless: typingIn }) !== false) return;
  const field = typingIn();
  if (!field) return render(); // left it just now
  const page = pageOf();
  const fresh = document.createElement('template');
  try {
    fresh.innerHTML = String(await views[state.tab]());
  } catch (e) {
    return console.error(e); // offline: the page stays as it is until it is opened again
  }
  if (!field.isConnected || pageOf() !== page) return; // another page, or this one drawn meanwhile
  const top = (root, el) => [...root.children].find((c) => c.contains(el));
  const [kept, same] = [top($('#app'), field), top(fresh.content, fresh.content.getElementById(field.id))];
  if (!same) return render(); // the field isn't on this page (any more), e.g. right after the back gesture
  while (kept.previousSibling) kept.previousSibling.remove();
  while (kept.nextSibling) kept.nextSibling.remove();
  const nodes = [...fresh.content.childNodes];
  const at = nodes.indexOf(same);
  kept.before(...nodes.slice(0, at));
  kept.after(...nodes.slice(at + 1));
}

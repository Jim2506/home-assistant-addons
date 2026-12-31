// App state and rendering; dialogs, toast, actions and the renderer come from ui.js (shared with the
// other add-on, decision 0083).
import { html, today } from './format.js';
import { anyOnlyHere, isOnline, onlyHere, waiting } from './store.js';
import { createRenderer, offlineNotice, statusLine, on as onAction, toast, toastGone } from './ui.js';

// Views import all of it from here.
export { $, ask, choose, closeDialog, fab, installActions, menuRow, once, openDialog, periodNav, segmented, setApp, sheetHeader, spinner, toast } from './ui.js';

// on() registers an action with ui.js and keeps it here by name, so a gesture (swipe.js: data-swipe) can run it
// like a tap runs data-act, errors shown the same way.
const actions = {};
export const on = (name, fn) => {
  onAction(name, fn);
  actions[name] = fn;
};
export const runAction = (name, el, event) => Promise.resolve()
  .then(() => {
    if (!actions[name]) throw new Error(`unknown action ${name}`);
    return actions[name](el, event);
  })
  .catch((e) => { console.error(e); toast(e.message, { ms: 8000 }); });

// UI state. selected: ids of the entries chosen in the diary's edit mode, null when not editing.
export const state = {
  tab: 'diary',
  day: today(),
  selected: null,
};

// Offline or changes still to send (decision 0041): a line on top of every page.
const FULL = 'Der Speicher auf dem Handy ist voll:'; // what is made offline is only in this page (BUG-105)
const status = () => statusLine({ online: isOnline(), waiting: waiting(), offlineText: anyOnlyHere()
  ? `${FULL} Neue Änderungen bleiben nur, bis die App geschlossen wird.` : 'Einträge werden auf dem Handy gespeichert.' });

export const { registerView, render } = createRenderer({
  state,
  onBack: () => { state.selected = null; },
  onTab: () => { state.selected = null; },
  wrap: (markup) => html`${status()}${markup}`,
  offline: () => offlineNotice('Home Assistant ist gerade nicht erreichbar, und diese Seite ist nicht auf dem Handy gespeichert.'),
});

// "Nicht gespeichert" of the refused change id stays for its time. The success toast of other changes that is due meanwhile,
// or that it covers, comes after it with its "Rückgängig" (BUG-121), unless a newer toast takes its place.
let success = null; // the success toast that shows: { ids, show }
let next = null; // the one that comes after the refusal
let refusal = null; // the refusal that shows
export async function toastRefused(id, message) {
  const mine = {};
  const other = next || success;
  next = other?.ids.includes(id) ? null : other;
  success = null;
  refusal = mine;
  toast(message, { ms: 8000 });
  const over = await toastGone();
  if (refusal !== mine) return; // another refusal took its place, and what comes next
  refusal = null;
  const then = next;
  next = null;
  if (over && then) toastSuccess(then);
}
function toastSuccess(it) {
  if (refusal) {
    next = it;
    return;
  }
  success = it;
  it.show();
  toastGone().then(() => { if (success === it) success = null; });
}

// The success toast of changes or parked barcodes (their ids), which says so if they are lost with the page (BUG-105).
export const toastKept = (ids, message, options) => toastSuccess({ ids, show: () => showKept(ids, message, options) });
function showKept(ids, message, options) {
  if (!ids.some(onlyHere)) return toast(message, options);
  return toast(`${message.replace(/\.$/, '')}. ${FULL} Die Änderung bleibt nur erhalten, bis die App geschlossen wird.`, { ...options, ms: 8000 });
}

// After queued changes (the promise or promises change() returned): draws the page again, then the success
// toast. Without an answer yet (offline, slow) it shows too; a change refused by then keeps its "Nicht
// gespeichert" toast (BUG-071). One that is only in this page counts as saved with its answer (BUG-105).
export async function renderChanged(changes, message, options) {
  const all = [changes].flat();
  const ids = all.map((change) => change.id);
  let refused = false;
  for (const change of all) change.then((answer) => { if (answer === null) refused = true; });
  await render();
  if (isOnline() && ids.some(onlyHere)) await Promise.all(all.map((change) => change.tried));
  if (!refused) toastKept(ids, message, options);
}

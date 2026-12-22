// App state and rendering; dialogs, toast, actions and the renderer come from ui.js (shared with the
// other add-on, decision 0083).
import { html, today } from './format.js';
import { isOnline, waiting } from './store.js';
import { createRenderer, offlineNotice, statusLine } from './ui.js';

// Views import all of it from here.
export { $, ask, choose, closeDialog, fab, installActions, menuRow, on, once, openDialog, periodNav, segmented, setApp, sheetHeader, toast } from './ui.js';

// UI state. selected: ids of the entries chosen in the diary's edit mode, null when not editing.
export const state = {
  tab: 'diary',
  day: today(),
  selected: null,
};

// Offline or changes still to send (decision 0041): a line on top of every page.
const status = () => statusLine({ online: isOnline(), waiting: waiting(), offlineText: 'Einträge werden auf dem Handy gespeichert.' });

export const { registerView, render } = createRenderer({
  state,
  onBack: () => { state.selected = null; },
  onTab: () => { state.selected = null; },
  wrap: (markup) => html`${status()}${markup}`,
  offline: () => offlineNotice('Home Assistant ist gerade nicht erreichbar, und diese Seite ist nicht auf dem Handy gespeichert.'),
});

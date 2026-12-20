// Entry point: registers all views and actions (by importing them), then renders. The data on the phone
// (store.js, decision 0041) is refreshed at start and synced whenever Home Assistant is reachable again.
import { installActions, render, state, toast } from './core.js';
import { icon } from './icons.js';
import { isOnline, onRejected, onUpdate, prefetch, sync, waiting } from './store.js';
import { followHaTheme } from './theme.js';
import './views/overview.js';
import './views/diary.js';
import './views/recipes.js';
import './views/add.js';
import './views/products.js';
import './views/report.js';
import './views/profile.js';

followHaTheme(); // inside HA: use its colors and light/dark mode (decision 0019)
document.querySelectorAll('nav [data-icon]').forEach((el) => { el.innerHTML = String(icon(el.dataset.icon)); });
installActions();
render();

// Fresh data or a sent change: show it, unless a dialog is open (it may show values being edited).
let pending = null;
onUpdate(() => {
  pending ||= setTimeout(() => {
    pending = null;
    if (!document.querySelector('#dlg[open]')) render();
  }, 50);
});
onRejected((op, e) => toast(`Nicht gespeichert: ${e.message}`, { ms: 8000 }));
prefetch().catch(() => {});
setInterval(() => { if (!isOnline() || waiting()) sync().catch(() => {}); }, 15000);
window.addEventListener('online', () => sync().catch(() => {}));
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') sync().then(() => state.tab && render()).catch(() => {});
});

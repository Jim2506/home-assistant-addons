// Entry point: registers all views and actions (by importing them), then renders. The data on the phone
// (store.js, decision 0041) is refreshed at start and synced whenever Home Assistant is reachable again.
import { installActions, registerView, render, runAction, state, toastRefused } from './core.js';
import { html, today } from './format.js';
import { icon } from './icons.js';
import { isOnline, onRejected, onUpdate, prefetch, sync, waiting } from './store.js';
import { install as installSwipe, swiping } from './swipe.js';
import { followHaTheme } from './theme.js';
import './views/overview.js';
import './views/diary.js';
import './views/recipes.js';
import './views/add.js';
import './views/entry-form.js';
import './views/products.js';
import './views/report.js';
import './views/profile.js';
import { usagePage } from './views/usage.js';

registerView('usage', usagePage, 'profile'); // KI-Nutzung, the same page in both add-ons (decision 0083)
followHaTheme(); // inside HA: use its colors and light/dark mode (decision 0019)
document.querySelectorAll('nav [data-icon]').forEach((el) => { el.innerHTML = String(icon(el.dataset.icon)); });
installActions();
installSwipe(runAction, html`${icon('delete')}<span>Löschen</span>`); // the diary's entries (feature 0003)
render();

// Fresh data or a sent change: show it, unless a dialog is open (it may show values being edited); then
// once it closes, however it closes (review FE-8). While someone types in a field of the page (the recipe
// or product filter), wait: a redraw would take the text and the keyboard away (decision 0048). Also while a
// finger drags a diary row (feature 0003): the row would vanish under it.
const typing = () => document.activeElement?.matches?.('#app input, #app textarea');
let pending = null;
let skipped = false;
const redrawSoon = (ms) => {
  pending ||= setTimeout(() => {
    pending = null;
    if (typing()) redrawSoon(1000);
    else if (swiping()) redrawSoon(300);
    else if (document.querySelector('#dlg[open]')) skipped = true;
    else render({ unless: typing }).then((shown) => { if (shown === false) redrawSoon(1000); }); // typing began meanwhile
  }, ms);
};
document.querySelector('#dlg').addEventListener('close', () => {
  if (!skipped) return;
  skipped = false;
  redrawSoon(50);
});
onUpdate(() => redrawSoon(50));
onRejected((op, e) => toastRefused(op.id, `Nicht gespeichert: ${e.message}`));
prefetch().catch(() => {});
// A page left open overnight (the Companion app keeps it): the diary moves on to the new day if it showed
// the day that was today, so nothing is entered on yesterday by mistake (review FE-3).
let todayWas = today();
function newDay() {
  const now = today();
  if (now === todayWas) return;
  if (state.day === todayWas) state.day = now;
  todayWas = now;
  if (state.tab) redrawSoon(0);
}
setInterval(() => {
  newDay();
  if (!isOnline() || waiting()) sync().catch(() => {});
}, 15000);
window.addEventListener('online', () => sync().catch(() => {}));
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState !== 'visible') return;
  newDay();
  sync().then(() => state.tab && redrawSoon(0)).catch(() => {});
});

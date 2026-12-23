// Entry point: registers all views and actions (by importing them), then renders.
import { installActions, registerView, render, state } from './core.js';
import { iso, monday } from './format.js';
import { icon } from './icons.js';
import { resumeImports } from './imports.js';
import { announceBatches } from './bulk.js';
import { household } from './household.js';
import { followHaTheme } from './theme.js';
import './views/planner.js';
import './views/collections.js';
import './views/recipe.js';
import './views/recipe-editor.js';
import './views/import.js';
import './views/ingredients.js';
import './views/products.js';
import './views/cook.js';
import { usagePage } from './views/usage.js';
import { startSync } from './views/shopping.js';

registerView('usage', usagePage, 'rec'); // KI-Nutzung, the same page in both add-ons (decision 0083)
followHaTheme(); // inside HA: use its colors and light/dark mode (decision 0019)
document.querySelectorAll('nav [data-icon]').forEach((el) => { el.innerHTML = String(icon(el.dataset.icon)); });
installActions();
startSync();
resumeImports(); // imports started before a reload or before the app was closed are still announced (decision 0090)
household().finally(render); // the default servings (decision 0074) before the first recipe is shown
setTimeout(announceBatches, 1500); // what a batch brought while the app was closed (decision 0075)
// A page left open over the weekend (the Companion app keeps it): on Monday the planner moves on to the new
// week if it showed the week that was current (review FE-3).
let weekWas = iso(monday(new Date()));
function newWeek() {
  const now = iso(monday(new Date()));
  if (now === weekWas) return;
  if (iso(state.week) === weekWas) {
    state.week = monday(new Date());
    if (state.tab === 'plan' && !document.querySelector('#dlg[open]')) render();
  }
  weekWas = now;
}
setInterval(newWeek, 60000);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  newWeek();
  announceBatches();
});

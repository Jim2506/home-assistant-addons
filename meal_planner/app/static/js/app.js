// Entry point: registers all views and actions (by importing them), then renders.
import { installActions, render } from './core.js';
import { icon } from './icons.js';
import { resumeImports } from './imports.js';
import { household } from './household.js';
import { followHaTheme } from './theme.js';
import './views/planner.js';
import './views/collections.js';
import './views/recipe.js';
import './views/ingredients.js';
import './views/products.js';
import './views/cook.js';
import './views/usage.js';
import { startSync } from './views/shopping.js';

followHaTheme(); // inside HA: use its colors and light/dark mode (decision 0019)
document.querySelectorAll('nav [data-icon]').forEach((el) => { el.innerHTML = String(icon(el.dataset.icon)); });
installActions();
startSync();
resumeImports(); // imports started before a reload are still announced
household().finally(render); // the default servings (decision 0074) before the first recipe is shown

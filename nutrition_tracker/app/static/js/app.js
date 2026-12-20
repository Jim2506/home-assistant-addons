// Entry point: registers all views and actions (by importing them), then renders.
import { installActions, render } from './core.js';
import { icon } from './icons.js';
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

// How many people eat (decision 0074): the default servings wherever a recipe is planned, put on the list
// or shown. null: each recipe's own servings. Loaded once at start; householdNow() for markup built at once.
import { api } from './api.js';

let loading = null;
let known = null;

export const household = () => (loading ??= api('household').then(
  (h) => { known = h.persons; return known; },
  () => { loading = null; return known; }, // offline: try again next time
));
export const householdNow = () => known;
// The servings for a recipe when none were chosen: the household's, else the recipe's.
export const defaultServings = (r) => known || r.servings;

export async function setHousehold(persons) {
  await api('household', 'PUT', { persons });
  known = persons;
  loading = Promise.resolve(persons);
}

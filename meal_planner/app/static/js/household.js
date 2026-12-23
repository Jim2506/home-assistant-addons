// How many people eat per meal (decisions 0074, 0078): recipes are planned and bought with their own servings;
// this says whether they are enough, what meal prep shares out and where the planner warns. null: not given.
// Loaded once at start; householdNow() for markup built at once.
import { api } from './api.js';

let loading = null;
let known = null;

export const household = () => (loading ??= api('household').then(
  (h) => { known = h.persons; return known; },
  () => { loading = null; return known; }, // offline: try again next time
));
export const householdNow = () => known;
// The servings for a recipe when none were chosen: the recipe's own (decision 0078).
export const defaultServings = (r) => r.servings;
// "1 Portion", "2 Portionen".
export const portions = (n) => `${n} ${n === 1 ? 'Portion' : 'Portionen'}`;

// What cooked portions do over days (the server's household.shares): each day the household eats its fill
// from what is left; without a household they are shared out evenly.
export function shares(cooked, days, persons = known) {
  if (!persons) return Array.from({ length: days }, (_, n) => Math.floor(cooked / days) + (n < cooked % days));
  const out = [];
  let left = cooked;
  for (let n = 0; n < days; n++) {
    out.push(Math.min(persons, left));
    left -= out[n];
  }
  return out;
}

export async function setHousehold(persons) {
  await api('household', 'PUT', { persons });
  known = persons;
  loading = Promise.resolve(persons);
}

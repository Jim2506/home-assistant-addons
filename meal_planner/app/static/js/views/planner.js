// Planner tab: one week, meals per day, cart toggle per meal.
import { api, refused } from '../api.js';
import { $, closeDialog, on, once, openDialog, periodNav, registerView, render, state, toast } from '../core.js';
import { addDays, dayShort, html, iso, monday, recipeCount, thumb } from '../format.js';
import { eatenChip, toggleEaten } from '../eaten.js';
import { defaultServings, household, householdNow, portions } from '../household.js';
import { icon } from '../icons.js';
import { checkDialog, fold } from './check.js';
import { cookedText, ratingStars } from './collections.js';
import { MEALS, dayTiles, leftoverForm, leftoversFollowSwap, mealSelect, planForm, typedPortions } from '../plan-form.js';

const dayName = (d) => d.toLocaleDateString('de-DE', { weekday: 'long' });
const dayDate = (d) => d.toLocaleDateString('de-DE', { day: 'numeric', month: 'numeric' });
const long = (d) => d.toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });
const fromIso = (day) => new Date(day + 'T12:00');
// "14.–20. Dezember", across months "29. Dez. – 4. Jan."
function range(a, b) {
  const same = a.getMonth() === b.getMonth();
  const left = same ? `${a.getDate()}.` : a.toLocaleDateString('de-DE', { day: 'numeric', month: 'short' });
  const right = b.toLocaleDateString('de-DE', same ? { day: 'numeric', month: 'long' } : { day: 'numeric', month: 'short' });
  return same ? `${left}–${right}` : `${left} – ${right}`;
}

let entries = []; // plan entries of the shown week
let eaten = { linked: false, eaten: {} }; // with the Ernährungstagebuch: { plan id: diary entry id } of the person

// "Gegessen?" up to today, if the Ernährungstagebuch is installed (decision 0042).
const ateChip = (p) => (eaten.linked && p.day <= iso(new Date()) ? eatenChip(p, eaten.eaten) : '');

const cartChip = (p) => html`
  <button class="chip cart ${p.list_id ? 'on' : ''}" aria-pressed="${p.list_id ? 'true' : 'false'}"
    title="${p.list_id ? 'Von der Einkaufsliste nehmen' : 'Auf die Einkaufsliste setzen'}"
    data-act="toggleCart" data-plan="${p.id}" data-list="${p.list_id ?? ''}">
    ${icon(p.list_id ? 'cartCheck' : 'cartPlus')}${p.list_id ? 'Auf der Liste' : 'Einkaufsliste'}</button>`;

// The week in words (decision 0083): "Diese Woche", "Nächste Woche", "In 3 Wochen"; start and now are Mondays.
export function weekWord(start, now) {
  const n = Math.round((new Date(start + 'T12:00') - new Date(now + 'T12:00')) / (7 * 864e5));
  return n === 0 ? 'Diese Woche' : n === 1 ? 'Nächste Woche' : n === -1 ? 'Vorige Woche' : n > 0 ? `In ${n} Wochen` : `Vor ${-n} Wochen`;
}

// A card holds buttons (cart, ⋮), so it is no button itself: its title is, and a tap anywhere on the card does
// the same (review UX-16).
// An entry without recipe (decision 0035): only its text, as a reminder; tapping it opens the menu.
const freeMeal = (p) => html`
  <div class="card meal free" data-act="mealMenu" data-id="${p.id}">
    <span class="ph">${icon('note')}</span>
    <div class="body">
      <button class="title" data-act="mealMenu" data-id="${p.id}">${p.title}</button>
      <small>${p.meal ? `${p.meal} · ` : ''}Ohne Rezept</small>
      ${ateChip(p)}
    </div>
    <button class="icon-btn" data-act="mealMenu" data-id="${p.id}"
      title="Ändern oder entfernen" aria-label="${p.title} ändern oder entfernen">${icon('more')}</button>
  </div>`;

// Portions a meal is short of the household (decision 0078), per entry id: the meals of a day are grouped by
// slot (no slot is a group too); an entry without recipe covers its group; past days don't count. A cook day
// that is today counts with all it cooks: leftovers planned from it mean the dish lasted (decision 0100). The
// chip goes on the group's last recipe entry.
export function missingPortions(meals, persons, today) {
  const out = {};
  if (!persons) return out;
  const groups = new Map();
  for (const p of meals) {
    if (p.day < today) continue;
    const key = `${p.day}|${p.meal || ''}`;
    groups.set(key, [...(groups.get(key) || []), p]);
  }
  for (const group of groups.values()) {
    if (group.some((p) => p.recipe_id == null)) continue;
    const has = (p) => (p.day === today && !p.leftover_of ? p.servings : Math.max(0, p.eats ?? p.servings));
    const eats = group.reduce((s, p) => s + has(p), 0);
    if (eats < persons) out[group[group.length - 1].id] = persons - eats;
  }
  return out;
}
let missing = {}; // plan entry id -> portions missing that meal
const missingChip = (p) => (missing[p.id] ? html`<button class="chip warn" data-act="missingMenu" data-id="${p.id}"
  title="Der Haushalt isst ${portions(householdNow())}">${icon('alert')}${portions(missing[p.id])} ${missing[p.id] === 1 ? 'fehlt' : 'fehlen'}</button>` : '');

// Leftover entries (meal prep, decision 0028) aren't shopped for: their cook day is. A cook day's leftover days take
// from what it eats itself (eats, from the server), also those in a week not shown.
const meal = (p) => (p.recipe_id == null ? freeMeal(p) : html`
  <div class="card meal" data-act="showRecipe" data-id="${p.recipe_id}" data-servings="${p.servings}">
    ${thumb(p.thumbnail, p.title)}
    <div class="body">
      <button class="title" data-act="showRecipe" data-id="${p.recipe_id}" data-servings="${p.servings}" aria-label="Rezept ${p.title} öffnen">${p.title}</button>
      <small>${p.meal ? `${p.meal} · ` : ''}${portions(p.servings)}${p.eats !== p.servings ? ' · Meal Prep' : ''}</small>
      <div class="meal-chips">${p.leftover_of ? html`<span class="chip leftover">${icon('leftovers')}Reste vom ${dayShort(p.leftover_day)}</span>` : cartChip(p)}${missingChip(p)}${ateChip(p)}</div>
      ${p.thaw.length ? html`<span class="chip thaw" title="Liegt im Tiefkühler">${icon('snowflake')}${p.thaw.join(', ')}</span>` : ''}
    </div>
    <button class="icon-btn" data-act="mealMenu" data-id="${p.id}"
      title="Ändern oder entfernen" aria-label="${p.title} ändern oder entfernen">${icon('more')}</button>
  </div>`);

// Planned kcal of a day (decision 0066): one portion of each meal, as one person eats it. "mind." when a meal
// has no values (an entry without recipe, a recipe without nutrition).
export function dayKcalText(meals) {
  const known = meals.filter((p) => p.kcal != null);
  if (!known.length) return '';
  const total = Math.round(known.reduce((s, p) => s + p.kcal, 0) / 10) * 10;
  return `${known.length < meals.length ? 'mind.' : 'ca.'} ${total.toLocaleString('de-DE')} kcal`;
}
const dayKcal = (meals) => {
  const text = dayKcalText(meals);
  return text ? html`<small title="Geplant pro Person: eine Portion jeder Mahlzeit">${text}</small>` : '';
};

registerView('plan', async () => {
  // The week before is loaded too: an empty week can take it over.
  const [both, ate] = await Promise.all([api(`plan?start=${iso(addDays(state.week, -7))}&days=14`),
    api(`tracker/eaten?start=${iso(state.week)}&days=7`).catch(() => ({ linked: false, eaten: {} })), household()]);
  eaten = ate;
  const start = iso(state.week);
  entries = both.filter((p) => p.day >= start);
  missing = missingPortions(entries, householdNow(), iso(new Date()));
  const before = both.length - entries.length;
  const days = Array.from({ length: 7 }, (_, i) => addDays(state.week, i));
  const today = iso(new Date());
  const thisWeek = iso(monday(new Date()));
  // A day ahead with a free slot for "Woche füllen": nothing without a slot, and not all three slots planned.
  const emptyAhead = days.some((d) => {
    const meals = entries.filter((p) => p.day === iso(d));
    return iso(d) >= today && !meals.some((p) => !p.meal) && !MEALS.every((m) => meals.some((p) => p.meal === m));
  });
  return html`
    <div class="hd"><h2>Planer</h2></div>
    ${periodNav({ label: weekWord(start, thisWeek), sub: range(days[0], days[6]), value: start, pick: 'pickWeek',
      prev: { act: 'shiftWeek', n: -7, label: 'Vorige Woche' }, next: { act: 'shiftWeek', n: 7, label: 'Nächste Woche' },
      home: start === thisWeek ? null : { act: 'thisWeek', label: 'Zu dieser Woche' } })}
    <div class="chip-row">
      <button class="chip" data-act="suggestMeals">${icon('idea')}Was kochen wir?</button>
      ${!entries.length && before ? html`<button class="chip" data-act="copyWeek">${icon('copy')}Vorwoche übernehmen</button>` : ''}
      ${emptyAhead ? html`<button class="chip" data-act="fillWeek">${icon('fillWeek')}Woche füllen</button>` : ''}
    </div>
    ${days.map((d) => {
      const day = iso(d);
      const meals = entries.filter((p) => p.day === day);
      return html`
      <section class="day ${day === today ? 'today' : ''} ${meals.length ? '' : 'empty-day'}">
        <div class="section-hd">
          <h4>${dayName(d)} <span>${dayDate(d)}</span>${day === today ? html` <em>Heute</em>` : ''}</h4>
          ${dayKcal(meals)}
          <button class="icon-btn" data-act="planDialog" data-day="${day}" title="Essen planen" aria-label="Essen planen am ${long(d)}">${icon('plus')}</button>
        </div>
        ${meals.map(meal)}
      </section>`;
    })}
    ${entries.some((p) => p.recipe_id != null) ? html`<button class="btn block" data-act="weekToList">${icon('cartPlus')}Woche auf die Einkaufsliste</button>` : ''}
    ${entries.length ? '' : html`<p class="empty">Für diese Woche ist noch nichts geplant. Mit + an einem Tag ein Rezept oder einen eigenen Eintrag einplanen.</p>`}`;
});

on('toggleEaten', (el) => toggleEaten(el, eaten.eaten));

on('shiftWeek', (el) => {
  state.week = addDays(state.week, +el.dataset.n);
  return render();
});
on('pickWeek', (el) => {
  if (!el.value) return undefined;
  state.week = monday(fromIso(el.value));
  return render();
});
on('thisWeek', () => {
  state.week = monday(new Date());
  return render();
});

// + at a day: that day is preselected; more days can be picked (decision 0028).
on('planDialog', async (el) => {
  const recipes = await api('recipes');
  const start = fromIso(el.dataset.day);
  planForm({ recipes, recipeId: recipes[0]?.id, servings: recipes[0] && defaultServings(recipes[0]), start, after: 'planner', free: !recipes.length });
});

// --- Change, move or remove a planned meal -----------------------------------------------
const byId = (id) => entries.find((p) => p.id === +id);

// "N Portionen fehlen" (decision 0078): cook more on the cook day (the list follows), or plan something besides.
on('missingMenu', (el) => {
  const p = byId(el.dataset.id);
  const n = missing[p.id];
  const cookDay = p.leftover_of ? `am ${dayShort(p.leftover_day)}` : '';
  const listed = p.leftover_of ? p.leftover_list_id : p.list_id;
  openDialog(html`
    <h3>${portions(n)} ${n === 1 ? 'fehlt' : 'fehlen'}</h3>
    <p class="mut">${long(fromIso(p.day))}${p.meal ? `, ${p.meal}` : ''}: ${householdNow()} essen mit, „${p.title}“ reicht für ${householdNow() - n}.</p>
    <div class="list menu">
      <button class="row" data-act="cookMore" data-id="${p.id}" data-n="${n}">${icon('cook')}<span>${n} mehr kochen${cookDay ? ` ${cookDay}` : ''}
        <small class="mut">${p.leftover_of ? 'Der Kochtag kocht mehr, dieser Tag bekommt es' : 'Mehr Portionen an diesem Tag'}${listed ? '; die Einkaufsliste geht mit' : ''}</small></span></button>
      <button class="row" data-act="planBesides" data-id="${p.id}" data-n="${n}">${icon('plus')}<span>Etwas dazu einplanen
        <small class="mut">Ein Rezept mit ${portions(n)} oder ein Eintrag ohne Rezept</small></span></button>
    </div>
    <div class="actions"><button class="btn secondary" data-act="closeDialog">Abbrechen</button></div>`);
});
on('cookMore', (el) => once(el, async () => {
  await api(`plan/${el.dataset.id}/more`, 'POST', { servings: +el.dataset.n });
  closeDialog();
  return render();
}));
on('planBesides', async (el) => {
  const p = byId(el.dataset.id);
  const recipes = await api('recipes');
  planForm({ recipes, recipeId: recipes.find((r) => r.id !== p.recipe_id)?.id, servings: +el.dataset.n, fixed: true,
    start: fromIso(p.day), meal: p.meal || '', after: 'planner', free: !recipes.length });
});

// Ingredients in the freezer for this entry (decision 0036): meat, fish and frozen goods first.
const FREEZER_FIRST = ['Fleisch & Fisch', 'Tiefkühl'];
function freezerPicker(p, recipe) {
  const names = [...new Map(recipe.ingredients.map((i) => [fold(i.name), i])).values()]
    .sort((a, b) => FREEZER_FIRST.includes(b.category) - FREEZER_FIRST.includes(a.category));
  const marked = new Set(p.thaw.map(fold));
  return html`
    <h4>Liegt im Tiefkühler</h4>
    <p class="mut small-print">Nur diesmal: wird nicht eingekauft, und die Auftau-Erinnerung nennt es am Vorabend.</p>
    <div class="chips" id="mz" data-recipe="${p.recipe_id}">${names.map((i) => html`
      <label class="chip toggle"><input type="checkbox" value="${i.name}" ${marked.has(fold(i.name)) ? html`checked` : ''}>${i.name}</label>`)}</div>`;
}

// The ⋮ of a meal. Its day: the shown week and the next as tiles, other days through the calendar (decision 0102).
on('mealMenu', (el) => mealMenu(el.dataset.id));
const menuOpenFor = (id) => !!$(`#dlg[open] [data-act=swapMeal][data-id="${id}"]`);
// swapped: drawn again after "Anderes Rezept", only while it is still open for this meal (BUG-140), with the
// portions, the slot and the day as they stand in it (BUG-109). A sheet still loading then isn't open yet: it asks
// again for the recipe the entry has by now.
async function mealMenu(id, { swapped = false } = {}) {
  if (swapped && !menuOpenFor(id)) return;
  let recipeId, recipe;
  do {
    const entry = byId(id);
    if (!entry) { // gone meanwhile, e.g. removed on another device
      if (swapped && menuOpenFor(id)) closeDialog();
      return;
    }
    recipeId = entry.recipe_id;
    recipe = recipeId != null && !entry.leftover_of ? await api('recipes/' + recipeId) : null;
  } while (byId(id)?.recipe_id !== recipeId);
  if (swapped && !menuOpenFor(id)) return; // left while the recipe was on its way
  const p = byId(id);
  const now = swapped
    ? { servings: $('#mp').value, meal: $('#mm').value, day: $('#md input:checked').value, start: fromIso($('#md input[type=radio]').value) }
    : { servings: p.servings, meal: p.meal || '', day: p.day, start: state.week };
  openDialog(html`
    <h3>${p.title}</h3>
    ${p.leftover_of ? html`<p class="mut">Reste vom ${dayShort(p.leftover_day)}.</p>` : ''}
    ${p.recipe_id == null ? html`<label>Was gibt es?<input id="mt" maxlength="100" value="${p.title}"></label>` : ''}
    <div class="two">
      ${p.recipe_id == null ? '' : html`<label>Portionen<input id="mp" inputmode="numeric" enterkeyhint="done" value="${now.servings}"></label>`}
      <label>Mahlzeit${mealSelect('mm', now.meal)}</label>
    </div>
    ${dayTiles({ id: 'md', legend: 'An welchem Tag?', start: now.start, selected: now.day, calendar: true })}
    ${recipe ? freezerPicker(p, recipe) : ''}
    ${p.recipe_id != null ? html`<button class="btn secondary block" data-act="planLeftovers" data-id="${p.id}">${icon('leftovers')}Reste einplanen</button>` : ''}
    ${recipe ? html`<button class="btn secondary block" data-act="swapMeal" data-id="${p.id}">${icon('shuffle')}Anderes Rezept</button>` : ''}
    <div class="actions sticky">
      <p class="err" id="mme" role="status"></p>
      <button class="btn danger" data-act="deletePlan" data-id="${p.id}">${icon('delete')}Entfernen</button>
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveMeal" data-id="${p.id}">Speichern</button>
    </div>`);
}

on('planLeftovers', (el) => leftoverForm(byId(el.dataset.id)));

// "Anderes Rezept" (decision 0064): the next suggestion for this week, not one offered before for this
// entry; leftover days and the shopping list follow on the server. The menu stays open for another tap.
const offered = new Map(); // plan entry id -> recipe ids it had
on('swapMeal', (el) => once(el, async () => {
  const p = byId(el.dataset.id);
  const skip = [...new Set([...(offered.get(p.id) || []), p.recipe_id])];
  try {
    const recipe = await api(`plan/${p.id}/swap`, 'POST', { skip });
    offered.set(p.id, [...skip, recipe.id]);
    // What is opened or saved before the week has loaded again is the new recipe's.
    for (const e of entries) if (e.id === p.id || e.leftover_of === p.id) Object.assign(e, { recipe_id: recipe.id, title: recipe.title, thaw: [] });
    leftoversFollowSwap(p.id, recipe);
  } catch (e) {
    if (e.status === 404) return toast('Kein weiterer Vorschlag für diese Woche.');
    throw e;
  }
  await render();
  return mealMenu(p.id, { swapped: true });
}));

// "Woche füllen" (decisions 0064, 0073): a suggestion on every free day from today on, the main ingredient
// varying, in season; from the chosen collections, in the chosen slot (kept on the server), with the recipes'
// servings unless others are given (0078). With a household size, what the recipes give beyond it becomes
// Reste-Tage on the server (feature 0002).
on('fillWeek', async () => {
  const [options, collections, persons] = await Promise.all([api('plan/fill'), api('collections'), household()]);
  const chosen = new Set(options.collections.map((n) => n.toLowerCase()));
  const names = collections.filter((c) => c.count).map((c) => c.name);
  openDialog(html`
    <h3>Woche füllen</h3>
    <p class="mut">Plant die freien Tage ab heute, jeden Tag mit einer anderen Hauptzutat.
      ${persons ? `Was ein Rezept mehr ergibt, als ${persons} ${persons === 1 ? 'Person isst' : 'Personen essen'}, kommt als Reste-Tag in den nächsten Tagen dran.`
    : 'Ohne Haushaltsgröße (Sammlungen → ⋮ → Haushalt) plant jeder Tag ein ganzes Rezept.'}</p>
    ${names.length > 1 ? html`<div class="also-in"><span>Aus den Sammlungen <small class="mut">(keine gewählt: alle)</small></span>
      <div class="chips" id="fwc">${names.map((n) => html`
        <label class="chip toggle"><input type="checkbox" value="${n}" ${chosen.has(n.toLowerCase()) ? html`checked` : ''}>${n}</label>`)}</div></div>` : ''}
    <label>Mahlzeit${mealSelect('fwm', options.meal || '')}</label>
    <label>Portionen<input id="fwp" inputmode="numeric" enterkeyhint="done" placeholder="wie im Rezept"></label>
    <p id="fwe" class="err" role="status"></p>
    <div class="actions"><button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="runFillWeek">Füllen</button></div>`);
});
on('runFillWeek', (el) => once(el, async () => {
  const servings = typedPortions('#fwp', '#fwe');
  if (servings === undefined) return undefined;
  const meal = $('#fwm').value || null;
  const { added, ids, empty, leftover_days: rest } = await api('plan/fill', 'POST', {
    start: iso(state.week), meal, servings,
    collections: [...document.querySelectorAll('#fwc input:checked')].map((b) => b.value),
  });
  closeDialog();
  await render();
  if (!added) return toast(empty ? 'Für die freien Tage passt gerade kein Vorschlag.' : `Kein Tag ist mehr frei${meal ? ` für ${meal}` : ''}.`);
  toast(`${added} ${added === 1 ? 'Gericht' : 'Gerichte'} eingeplant${rest ? ` · ${rest} ${rest === 1 ? 'Reste-Tag' : 'Reste-Tage'}` : ''}${empty ? ` · für ${empty} ${empty === 1 ? 'Tag' : 'Tage'} passte nichts` : ''}`, {
    action: 'Rückgängig',
    run: async () => {
      for (const id of ids) await api('plan/' + id, 'DELETE');
      return render();
    },
  });
}));

on('saveMeal', async (el) => {
  const p = byId(el.dataset.id);
  const day = $('#md input:checked').value;
  const free = p.recipe_id == null;
  if (free && !$('#mt').value.trim()) return ($('#mme').textContent = 'Bitte eintragen, was es gibt.');
  const servings = free ? null : typedPortions('#mp', '#mme'); // left empty: the number stays as it is
  if (servings === undefined) return;
  // The chips of the recipe before a swap aren't this one's (the sheet is drawn again once the week has loaded).
  const thaw = $('#mz') && +$('#mz').dataset.recipe === p.recipe_id ? [...document.querySelectorAll('#mz input:checked')].map((b) => b.value) : undefined;
  const saved = await once(el, () => api('plan/' + p.id, 'PUT', free ? { day, title: $('#mt').value.trim(), meal: $('#mm').value }
    : { day, servings, meal: $('#mm').value, thaw }));
  if (!saved) return; // a second tap while the first was sent
  closeDialog();
  await render();
  if (day !== p.day) toast(`„${p.title}“ verschoben auf ${long(fromIso(day))}`);
});

// Removed at once; "Rückgängig" plans it again, and puts it back on the list if it was there, with the servings, the
// choice and the ticks it had there (the server answers them: the list keeps its own, decision 0028).
// A cook day's leftover days become ordinary meals; the undo links them to it again.
on('deletePlan', (el) => once(el, async () => {
  const p = byId(el.dataset.id);
  const { leftovers, recipes, items } = await api('plan/' + p.id, 'DELETE');
  closeDialog();
  await render();
  toast(`„${p.title}“ entfernt`, {
    action: 'Rückgängig',
    run: async () => {
      const meal = { day: p.day, meal: p.meal,
        ...(p.recipe_id == null ? { title: p.title } : { recipe_id: p.recipe_id, servings: p.servings, leftover_of: p.leftover_of }) };
      try {
        const again = await api('plan', 'POST', meal).catch((e) => {
          if (p.leftover_of == null || !refused(e)) throw e; // it may be planned already: not sent again (BUG-216)
          return api('plan', 'POST', { ...meal, leftover_of: null }); // cook day gone meanwhile
        });
        if (p.thaw.length) await api('plan/' + again.id, 'PUT', { thaw: p.thaw });
        for (const id of leftovers) await api('plan/' + id, 'PUT', { leftover_of: again.id }).catch(() => {}); // moved or gone meanwhile
        if (recipes.length) await api('shopping/restore', 'POST', { recipes: recipes.map((r) => ({ ...r, plan_id: again.id, recipe_id: p.recipe_id })), items });
      } finally {
        await render(); // what is planned shows, whatever failed
      }
    },
  });
}));

// Cart chip: on the list after the check dialog (what's still at home stays off), or off it.
on('toggleCart', async (el) => {
  const listId = el.dataset.list;
  if (listId) {
    return once(el, async () => {
      const removed = await api('shopping/recipes/' + listId, 'DELETE');
      toast('Von der Einkaufsliste genommen', {
        action: 'Rückgängig', run: async () => { await api('shopping/restore', 'POST', removed); return render(); },
      });
      return render();
    });
  }
  const p = byId(el.dataset.plan);
  return checkDialog({
    recipe: await api('recipes/' + p.recipe_id),
    servings: p.servings,
    alsoOff: p.thaw,
    save: async (excluded) => {
      await api('shopping/recipes', 'POST', { plan_id: p.id, excluded });
      closeDialog();
      return render();
    },
  });
});

// Put the displayed week on the list; in the current week only from today on.
// Pantry staples stay off, leftover days are skipped (their cook day buys for them).
on('weekToList', (el) => once(el, async () => {
  const start = iso(state.week);
  const end = iso(addDays(state.week, 7));
  const today = iso(new Date());
  const { added, ids } = await api('shopping/recipes/range', 'POST', { start: today > start && today < end ? today : start, end });
  state.tab = 'shop';
  await render();
  if (!added) return toast('Alle Rezepte der Woche stehen schon auf der Liste.');
  toast(`${recipeCount(added)} auf die Liste`, {
    action: 'Rückgängig',
    run: async () => {
      for (const id of ids) await api('shopping/recipes/' + id, 'DELETE');
      return render();
    },
  });
}));

on('copyWeek', async (el) => {
  const copied = await once(el, () => api('plan/copy', 'POST', { source: iso(addDays(state.week, -7)), target: iso(state.week) }));
  if (!copied) return;
  const { added, ids } = copied;
  await render();
  toast(`${added} ${added === 1 ? 'Gericht' : 'Gerichte'} aus der Vorwoche übernommen`, {
    action: 'Rückgängig',
    run: async () => {
      for (const id of ids) await api('plan/' + id, 'DELETE');
      return render();
    },
  });
});

// "Was kochen wir?": well rated recipes not cooked for a while, from the server. "Andere
// Vorschläge" pages through the ranking (back to the start at its end); tag chips narrow it.
const SUGGEST_LIMIT = 6;
let suggest = { offset: 0, tag: null, have: '' };

// "Was ist da?" (decision 0064): recipes for what is at home instead of the ranking.
const haveField = () => html`
  <div class="search have">${icon('fridge')}<input id="have" type="search" enterkeyhint="search" data-enter="haveSearch"
    aria-label="Was ist da? Zutaten mit Komma getrennt" placeholder="Was ist da? z. B. Zucchini, Feta" value="${suggest.have}">
    <button class="icon-btn" data-act="haveSearch" title="Rezepte dazu" aria-label="Rezepte dazu">${icon('search')}</button></div>`;

async function haveDialog() {
  const today = new Date();
  const start = iso(state.week) > iso(today) ? state.week : today;
  const list = await api('plan/with?have=' + encodeURIComponent(suggest.have));
  openDialog(html`
    <h3>Was kochen wir?</h3>
    ${haveField()}
    ${list.length ? list.map((r) => html`
      <div class="card" data-act="planSuggestion" data-enter="planSuggestion" data-id="${r.id}" data-servings="${defaultServings(r)}" data-start="${iso(start)}"
        role="button" tabindex="0">
        ${thumb(r.thumbnail, r.title)}<b>${r.title}<small>mit ${r.uses.join(', ')}${r.missing.length
          ? ` · fehlt: ${r.missing.slice(0, 3).join(', ')}${r.missing.length > 3 ? ` und ${r.missing.length - 3} mehr` : ''}`
          : ' · alles da'}</small></b>
        <span class="icon-btn" aria-hidden="true">${icon('plan')}</span>
      </div>`)
      : html`<p class="empty">Kein Rezept mit „${suggest.have}“.</p>`}
    <p class="mut">Gewürze, Öle und der Vorrat zählen als da.</p>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Schließen</button>
      <button class="btn secondary" data-act="haveClear">Alle Vorschläge</button>
    </div>`, { cls: 'suggest' });
}
on('haveSearch', () => {
  suggest = { offset: 0, tag: null, have: $('#have').value.trim() };
  return suggestDialog();
});
on('haveClear', () => {
  suggest = { offset: 0, tag: null, have: '' };
  return suggestDialog();
});

async function suggestDialog() {
  if (suggest.have) return haveDialog();
  const today = new Date();
  const start = iso(state.week) > iso(today) ? state.week : today;
  const query = (offset) => `plan/suggestions?start=${iso(start)}&limit=${SUGGEST_LIMIT}&offset=${offset}`
    + (suggest.tag ? `&tag=${encodeURIComponent(suggest.tag)}` : '');
  const [recipes, first] = await Promise.all([api('recipes'), api(query(suggest.offset))]);
  let list = first;
  if (!list.length && suggest.offset) { // past the end: start over
    suggest.offset = 0;
    list = await api(query(0));
  }
  const tags = [...new Map(recipes.flatMap((r) => r.tags).map((t) => [t.toLowerCase(), t])).values()]
    .sort((a, b) => a.localeCompare(b, 'de'));
  const more = list.length === SUGGEST_LIMIT || suggest.offset > 0;
  openDialog(html`
    <h3>Was kochen wir?</h3>
    ${haveField()}
    <p class="mut">Gut bewertete Rezepte, die länger nicht dran waren.</p>
    ${tags.length ? html`<div class="chips">${tags.map((t) => html`
      <button class="chip ${suggest.tag === t ? 'on' : ''}" data-act="suggestTag" data-tag="${t}"
        aria-pressed="${suggest.tag === t ? 'true' : 'false'}">${icon('tag')}${t}</button>`)}</div>` : ''}
    ${list.length ? list.map((r) => html`
      <div class="card" data-act="planSuggestion" data-enter="planSuggestion" data-id="${r.id}" data-servings="${defaultServings(r)}" data-start="${iso(start)}"
        role="button" tabindex="0">
        ${thumb(r.thumbnail, r.title)}<b>${r.title}<small>${r.rating ? html`${ratingStars(r.rating)} · ` : ''}${cookedText(r)}</small></b>
        <span class="icon-btn" aria-hidden="true">${icon('plan')}</span>
      </div>`)
      : html`<p class="empty">${suggest.tag ? `Keine Vorschläge mit „${suggest.tag}“.` : 'Keine Vorschläge: alle Rezepte sind schon geplant oder gerade erst gekocht worden.'}</p>`}
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Schließen</button>
      ${more ? html`<button class="btn" data-act="moreSuggestions">${icon('idea')}Andere Vorschläge</button>` : ''}
    </div>`, { cls: 'suggest' });
}
on('suggestMeals', () => {
  suggest = { offset: 0, tag: null, have: '' };
  return suggestDialog();
});
on('suggestBack', suggestDialog);
on('moreSuggestions', () => {
  suggest.offset += SUGGEST_LIMIT;
  return suggestDialog();
});
on('suggestTag', (el) => {
  suggest = { offset: 0, tag: suggest.tag === el.dataset.tag ? null : el.dataset.tag, have: '' };
  return suggestDialog();
});
on('planSuggestion', (el) => planForm({
  recipeId: +el.dataset.id,
  servings: +el.dataset.servings,
  start: fromIso(el.dataset.start),
  after: 'planner',
  back: html`<button class="btn secondary" data-act="suggestBack">Zurück</button>`,
}));

// Collections tab (decision 0011): grid overview, one collection, search across all recipes.
import { api } from '../api.js';
import { $, ask, closeDialog, fab, menuRow, on, once, openDialog, refreshPage, registerView, render, spinner, state, toast } from '../core.js';
import { html, minutes, placeholder, recipeCount, thumb, totalMinutes } from '../format.js';
import { icon } from '../icons.js';
import { batchText, chooseRun, pollAfter, resultText, unseenBatch } from '../bulk.js';
import { household, householdNow, portions, setHousehold } from '../household.js';
import { sheetWatch } from '../sheet.js';
import { checkImports, importEvents, runningImports } from '../imports.js';

export const DEFAULT_COLLECTION = 'Unsortiert';
let recipes = [];
let collections = [];

// Collection that new recipes go to: the one currently open, else the default.
export const currentCollection = () => (state.coll && state.coll !== '*' ? state.coll : DEFAULT_COLLECTION);

// Collection field in the import dialog and the editor: a real dropdown of all collections
// (an <input list> only suggests names matching what's already typed), plus "new collection".
// The empty value marks "new"; an empty name is never a valid collection.
// The default collection is always offered (the API hides it while it's empty).
export const collectionPicker = (id, names, selected) => html`
  <select id="${id}" data-change="collectionPicked">
    ${[...new Set([DEFAULT_COLLECTION, ...names, selected])].map((n) => html`<option value="${n}" ${n === selected ? html`selected` : ''}>${n}</option>`)}
    <option value="">+ Neue Sammlung …</option>
  </select>
  <input id="${id}-new" placeholder="Name der neuen Sammlung" hidden>`;

on('collectionPicked', (el) => {
  const name = $(`#${el.id}-new`);
  name.hidden = el.value !== '';
  if (!name.hidden) name.focus();
});

// All collections of a recipe: its own first, then the others it is also in (decision 0071).
export const recipeCollections = (r) => [r.collection, ...(r.also_in || [])];
export const inCollection = (r, name) => recipeCollections(r).some((n) => n.toLowerCase() === name.toLowerCase());

// "Auch in" in the editor: the other collections as toggle chips (decision 0071).
export const alsoInPicker = (names, main, also) => {
  const others = names.filter((n) => n.toLowerCase() !== main.toLowerCase());
  const checked = new Set(also.map((n) => n.toLowerCase()));
  return others.length ? html`<div class="also-in"><span>Auch in</span><div class="chips" id="eal">${others.map((n) => html`
    <label class="chip toggle"><input type="checkbox" value="${n}" ${checked.has(n.toLowerCase()) ? html`checked` : ''}>${n}</label>`)}</div></div>` : '';
};
export const pickedAlsoIn = () => [...document.querySelectorAll('#eal input:checked')].map((b) => b.value);

// The chosen collection name, or '' when "new" was picked without a name.
export const pickedCollection = (id) => $(`#${id}`).value || $(`#${id}-new`).value.trim();
export const NEW_COLLECTION_MISSING = 'Bitte einen Namen für die neue Sammlung eingeben.';

registerView('rec', async () => {
  [recipes, collections] = await Promise.all([api('recipes'), api('collections')]);
  checkImports();
  if (!factsPoll) refreshFacts().catch(() => {}); // only a hint: offline it just stays away
  refreshDuplicates().catch(() => {});
  if (state.coll && state.coll !== '*' && !collections.some((c) => c.name === state.coll)) state.coll = null;
  if (state.coll) return collectionView();
  return html`
    <div class="hd top">
      <h2>Sammlungen</h2>
      <button class="icon-btn more" data-act="moreMenu" title="Mehr" aria-label="Mehr">${icon('more')}<span id="more-dot" class="dot" ${newHints() ? '' : html`hidden`}></span></button>
    </div>
    <div class="search">${icon('search')}<input enterkeyhint="search" id="q" type="search" aria-label="Rezepte durchsuchen" placeholder="Rezepte durchsuchen …" value="${state.search}" data-input="search"></div>
    <div id="imports">${importBanner()}</div>
    <div id="factsfill">${factsBanner()}</div>
    <div id="rv">${overview()}</div>
    ${addRecipeButton()}`;
});

// The ⋮ menu of the start page (decision 0072): the pages needed now and then, and the hints that wait
// (missing times and nutrition, possible duplicates). A dot on ⋮ shows a hint not seen yet. The entries both
// apps have read the same as in the tracker's Profil (decision 0083).
const MORE = [['ing', 'merge', 'Zutaten und Vorrat', 'Gleiche Zutaten zusammenführen, Vorrat festlegen'],
  ['prod', 'product', 'Produkte und Nährwerte', 'Alle Produkte mit Nährwerten ansehen, scannen, ändern'],
  [null, 'download', 'Sichern und wiederherstellen', 'Rezepte, Plan und Einkaufsliste als Datei'],
  ['usage', 'usage', 'KI-Nutzung und Kosten', 'Aufrufe von Claude mit Tokens und Kosten']];
const DUPES_SEEN = 'duplicatesSeen'; // number of pairs when the menu was last opened
const seen = (key) => +(localStorage.getItem(key) || 0);
const remember = (key, n) => { try { localStorage.setItem(key, String(n)); } catch { /* private mode: the dot comes back */ } };
const factsHint = () => facts.missing && !facts.running && !facts.batch;
// Counted, and no run changing it: until the first answer it is the empty start value.
const factsCounted = () => facts.known && !facts.running && !facts.batch;
const newHints = () => (factsHint() && facts.missing > seen(FACTS_HIDDEN)) || dupes.length > seen(DUPES_SEEN);
function showDot() {
  // Fewer than seen (filled, deleted, kept): count from there, so the next new one shows the dot again.
  // Only once each is known.
  if (factsCounted() && facts.missing < seen(FACTS_HIDDEN)) remember(FACTS_HIDDEN, facts.missing);
  if (dupesKnown && dupes.length < seen(DUPES_SEEN)) remember(DUPES_SEEN, dupes.length);
  const d = $('#more-dot');
  if (d) d.hidden = !newHints();
}

function moreMenu() {
  const hints = [
    factsHint() && html`<div class="row hint">${icon('nutrition')}<span>${recipeCount(facts.missing)} ohne vollständige Zeiten, Nährwerte oder Saison</span>
      <button class="chip" data-act="fillAllFacts">Ermitteln</button></div>`,
    dupes.length && html`<div class="row hint">${icon('copy')}<span>${dupes.length === 1 ? 'Ein Rezept ist vielleicht doppelt'
      : `${dupes.length} Rezeptpaare sind vielleicht doppelt`}</span><button class="chip" data-act="duplicatesDialog">Ansehen</button></div>`,
  ].filter(Boolean);
  openDialog(html`
    <h3>Mehr</h3>
    <div class="list menu">${MORE.map(([tab, ic, label, note]) => menuRow({ attrs: html`data-act="moreGo" data-tab="${tab || ''}"`, ic, label, note }))}
      ${menuRow({ attrs: html`data-act="householdDialog"`, ic: 'people', label: 'Haushalt', note: householdText() })}</div>
    ${hints.length ? html`<h4>Hinweise</h4><div class="list">${hints}</div>` : ''}
    <div class="actions"><button class="btn secondary" data-act="closeDialog">Schließen</button></div>`);
  if (factsCounted()) remember(FACTS_HIDDEN, facts.missing); // not before it is known (BUG-116)
  if (dupesKnown) remember(DUPES_SEEN, dupes.length);
  showDot();
}
on('moreMenu', moreMenu);

// How many people eat per meal (decisions 0074, 0078): what meal prep shares out and the planner checks.
const householdText = () => (householdNow() ? `${householdNow()} ${householdNow() === 1 ? 'Person' : 'Personen'}` : 'nicht angegeben');
on('householdDialog', async () => {
  const persons = await household();
  openDialog(html`
    <h3>Haushalt</h3>
    <p class="mut">So viele essen pro Mahlzeit mit. Eingeplant und eingekauft wird, was das Rezept ergibt; beim Einplanen steht dann, ob es reicht oder was übrig bleibt, Meal Prep teilt die Reste danach auf, und der Planer zeigt, wo Portionen fehlen.</p>
    <label>Personen im Haushalt<input id="hh" inputmode="numeric" enterkeyhint="done" data-enter="saveHousehold" value="${persons ?? ''}" placeholder="nicht angegeben"></label>
    <p id="hhe" class="err" role="status"></p>
    <div class="actions"><button class="btn secondary" data-act="moreMenu">Zurück</button>
      <button class="btn" data-act="saveHousehold">Speichern</button></div>`);
});
on('saveHousehold', async () => {
  const value = $('#hh').value.trim();
  if (value && !(Number.isInteger(+value) && +value >= 1 && +value <= 20)) return ($('#hhe').textContent = 'Personen: eine Zahl von 1 bis 20.');
  await setHousehold(value ? +value : null);
  toast(value ? `Haushalt: ${householdText()} pro Mahlzeit.` : 'Haushalt nicht mehr angegeben.');
  return moreMenu();
});
on('moreGo', (el) => {
  if (!el.dataset.tab) return backupDialog();
  closeDialog();
  state.tab = el.dataset.tab;
  return render();
});

// Imports running in the background (decision 0026), updated while they run.
const importBanner = () => {
  const n = runningImports().length;
  return n ? html`<p class="notice">${spinner()}<span>${n === 1 ? 'Ein Rezept wird' : `${n} Rezepte werden`} importiert … Du kannst solange weitermachen.</span></p>` : '';
};
importEvents.addEventListener('changed', () => {
  const banner = $('#imports');
  if (banner) banner.innerHTML = String(importBanner());
});

// Recipes without times and nutrition (decision 0033), or with ingredients that have no values yet
// (decision 0034): offered once, filled in the background.
let facts = { missing: 0, running: false };
let factsPoll = null;
const FACTS_POLL_MS = 3000;
const FACTS_HIDDEN = 'factsBannerHidden'; // number of recipes missing when the hint was last seen (⋮ menu)
// On the page only while a run goes; the offer to start one is in the ⋮ menu (decision 0072).
const factsBanner = () => {
  if (facts.batch) return html`<p class="notice">${spinner()}<span>${batchText(facts.batch, 'Zeiten, Nährwerte und Saison')}</span></p>`;
  if (facts.running) {
    return html`<p class="notice">${spinner()}<span>Zeiten, Nährwerte und Saison werden ermittelt … ${facts.done + facts.failed} von ${facts.total}</span></p>`;
  }
  return '';
};
async function refreshFacts(start = null) {
  clearTimeout(factsPoll);
  factsPoll = null;
  const was = facts;
  facts = { ...await api('facts', start ? 'POST' : 'GET', start || undefined), known: true };
  const box = $('#factsfill');
  if (box) box.innerHTML = String(factsBanner());
  showDot();
  if (facts.running || facts.batch) {
    factsPoll = setTimeout(() => refreshFacts().catch(() => {}), pollAfter(facts, FACTS_POLL_MS));
  // a run that ended before its start was answered (quick, or failing at once) is over too (BUG-069, as BUG-052, BUG-119)
  } else if (was.running || was.batch || (start && (start.batch ? facts.batch_result : facts.done + facts.failed > 0))) {
    const r = was.batch || start?.batch ? unseenBatch('facts', facts.batch_result) : facts; // a batch's: once per phone (0075)
    if (r) toast(resultText('facts', r), { ms: r.failed ? 15000 : 5000 });
    await refreshPage(); // the cards show the times
  }
}
on('fillAllFacts', () => {
  const n = facts.missing;
  chooseRun('Zeiten, Nährwerte und Saison ermitteln', `Für ${recipeCount(n)} Zeiten, Nährwerte und Saison ermitteln? ${n === 1 ? 'Das ist höchstens eine Anfrage' : `Das sind bis zu ${n} Anfragen`} an Claude mit dem API-Key des Add-ons; es läuft im Hintergrund.`, 'startFacts');
});
on('startFacts', async (el) => {
  closeDialog();
  await refreshFacts({ batch: !!el.dataset.batch });
});

// Recipes that are probably the same (decision 0068): the same title or mostly the same ingredients.
let dupes = [];
let dupesKnown = false;
const REASONS = { title: 'gleicher Titel', ingredients: 'fast dieselben Zutaten' };
async function refreshDuplicates() {
  dupes = await api('recipes/duplicates');
  dupesKnown = true;
  showDot();
}
const dupeRecipe = (r) => html`<button class="dupe" data-act="showRecipe" data-id="${r.id}">${thumb(r.thumbnail, r.title)}<span>${r.title}</span></button>`;
function duplicatesDialog() {
  if (!dupes.length) return closeDialog();
  openDialog(html`
    <h3 data-sheet="duplicates">Vielleicht doppelt</h3>
    <p class="mut">Ein Rezept antippen, um es anzusehen; löschen lässt es sich dort unter „Bearbeiten“.</p>
    <div class="list">${dupes.map((p) => html`
      <div class="row dupe-pair">
        <div class="dupes">${dupeRecipe(p.a)}${dupeRecipe(p.b)}</div>
        <small class="mut">${REASONS[p.reason] || ''}</small>
        <button class="btn secondary" data-act="notDuplicate" data-a="${p.a.id}" data-b="${p.b.id}">Kein Duplikat</button>
      </div>`)}</div>
    <div class="actions"><button class="btn secondary" data-act="closeDialog">Schließen</button></div>`);
}
on('duplicatesDialog', duplicatesDialog);
on('notDuplicate', async (el) => {
  const still = sheetWatch();
  const pair = el.closest('.dupe-pair');
  pair.inert = true; // on its way out: its recipes don't open any more
  try {
    await api('recipes/duplicates/ignore', 'POST', { a: +el.dataset.a, b: +el.dataset.b });
    await refreshDuplicates();
  } finally {
    pair.inert = false;
  }
  if (still()) duplicatesDialog(); // else a recipe was opened from it, or it was closed
});

// Only the results are redrawn while typing, so the search field keeps focus.
on('search', (el) => {
  state.search = el.value;
  $('#rv').innerHTML = String(overview());
});

// Floats above the navigation, so it is in reach however many collections there are (decisions 0072, 0083).
const addRecipeButton = () => fab({ act: 'importDialog', label: 'Rezept hinzufügen' });

// Read-only stars on cards; the detail view has the clickable ones.
export const ratingStars = (n) => html`<span class="rating" role="img" aria-label="${n} von 5 Sternen">${Array.from({ length: n }, () => icon('star'))}</span>`;

// --- Sorting and filtering a collection (remembered on this device) ------------------------
const SORTS = {
  new: { label: 'Neueste zuerst', compare: (a, b) => b.id - a.id },
  az: { label: 'A–Z', compare: (a, b) => a.title.localeCompare(b.title, 'de', { sensitivity: 'base' }) },
  rating: { label: 'Beste zuerst', compare: (a, b) => (b.rating || 0) - (a.rating || 0) || b.id - a.id },
  // Never cooked last in both directions: "lange nicht gekocht" is about dishes we know.
  cooked: { label: 'Zuletzt gekocht', compare: (a, b) => byCooked(a, b, -1) },
  long: { label: 'Lange nicht gekocht', compare: (a, b) => byCooked(a, b, 1) },
};
function byCooked(a, b, direction) {
  if (!a.last_cooked || !b.last_cooked) return !a.last_cooked - !b.last_cooked || b.id - a.id;
  return direction * a.last_cooked.localeCompare(b.last_cooked);
}
const stored = (key, fallback) => {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
};
const store = (key, value) => {
  try {
    localStorage.setItem(key, value);
  } catch { /* private mode: not remembered */ }
};
let sort = SORTS[stored('recipeSort')] ? stored('recipeSort') : 'new';
let topRated = stored('recipeTopRated') === '1';
const TOP_RATING = 4;
let tag = null; // tag filter: recipes with this tag only (case ignored)
const hasTag = (r, t) => r.tags.some((x) => x.toLowerCase() === t.toLowerCase());

const sortBar = (tags) => html`
  <div class="chip-row" role="group" aria-label="Sortieren und filtern">
    <label class="chip select">${icon('sort')}<select data-change="sortRecipes" aria-label="Sortierung">
      ${Object.entries(SORTS).map(([key, s]) => html`<option value="${key}" ${key === sort ? html`selected` : ''}>${s.label}</option>`)}
    </select></label>
    <button class="chip ${topRated ? 'on' : ''}" data-act="toggleTopRated" aria-pressed="${topRated ? 'true' : 'false'}">${icon('star')}Ab ${TOP_RATING} Sternen</button>
    ${tags.map((t) => html`<button class="chip ${tag && t.toLowerCase() === tag.toLowerCase() ? 'on' : ''}" data-act="filterTag" data-tag="${t}"
      aria-pressed="${tag && t.toLowerCase() === tag.toLowerCase() ? 'true' : 'false'}">${icon('tag')}${t}</button>`)}
  </div>`;
on('filterTag', (el) => {
  tag = tag && tag.toLowerCase() === el.dataset.tag.toLowerCase() ? null : el.dataset.tag;
  return render();
});
on('sortRecipes', (el) => {
  sort = el.value;
  store('recipeSort', sort);
  return render();
});
on('toggleTopRated', () => {
  topRated = !topRated;
  store('recipeTopRated', topRated ? '1' : '0');
  return render();
});

const daysAgo = (day) => Math.round((Date.now() - new Date(day + 'T12:00')) / 86400000);
export const cookedText = (r) => {
  if (!r.last_cooked) return 'noch nie gekocht';
  const d = daysAgo(r.last_cooked);
  return d <= 0 ? 'heute gekocht' : d === 1 ? 'gestern gekocht' : d < 14 ? `vor ${d} Tagen gekocht` : `vor ${Math.round(d / 7)} Wochen gekocht`;
};

const recipeCard = (r, showCollection) => html`
  <div class="card" data-act="showRecipe" data-enter="showRecipe" data-id="${r.id}" role="button" tabindex="0">
    ${thumb(r.thumbnail, r.title)}<b>${r.title}<small>${r.rating ? html`${ratingStars(r.rating)} · ` : ''}${
      sort === 'cooked' || sort === 'long' ? cookedText(r) : `${portions(r.servings)} · ${r.ingredients.length === 1 ? '1 Zutat' : `${r.ingredients.length} Zutaten`}${totalMinutes(r.facts) ? ` · ${minutes(totalMinutes(r.facts))}` : ''}`}${showCollection ? ' · ' + r.collection : ''}</small></b>
  </div>`;

const tile = (c) => html`
  <div class="tile" data-act="openCollection" data-enter="openCollection" data-name="${c.name}" role="button" tabindex="0">
    <div class="collage">${c.thumbs.length ? c.thumbs.map((t) => html`<img src="${t}" loading="lazy" alt="">`) : placeholder(c.label || c.name)}</div>
    <b>${c.label || c.name}</b><small>${recipeCount(c.count)}</small>
  </div>`;

// Search matches title, tags and ingredient names; without search text: the collection grid.
function overview() {
  const q = state.search.trim().toLowerCase();
  if (q) {
    const hits = recipes.filter((r) => r.title.toLowerCase().includes(q) || r.tags.some((t) => t.toLowerCase().includes(q))
      || r.ingredients.some((i) => i.name.toLowerCase().includes(q)));
    return hits.length ? hits.map((r) => recipeCard(r, true)) : html`<p class="empty">Keine Rezepte gefunden.</p>`;
  }
  const all = { name: '*', label: 'Alle Rezepte', count: recipes.length, thumbs: recipes.filter((r) => r.thumbnail).slice(0, 3).map((r) => r.thumbnail) };
  return html`<div class="grid">${[all, ...collections].map(tile)}
    <button class="tile new" data-act="newCollection">${icon('newFolder')}Sammlung erstellen</button></div>`;
}

function collectionView() {
  const all = state.coll === '*';
  const coll = collections.find((c) => c.name === state.coll);
  const inThis = all ? recipes : recipes.filter((r) => inCollection(r, state.coll));
  // Tags of these recipes, most used first; one spelling per tag.
  const counts = new Map();
  inThis.flatMap((r) => r.tags).forEach((t) => {
    const k = t.toLowerCase();
    counts.set(k, { name: counts.get(k)?.name || t, n: (counts.get(k)?.n || 0) + 1 });
  });
  const tags = [...counts.values()].sort((a, b) => b.n - a.n || a.name.localeCompare(b.name, 'de')).map((t) => t.name);
  const activeTag = tag && counts.has(tag.toLowerCase()) ? tag : null;
  const shown = inThis.filter((r) => (!topRated || (r.rating || 0) >= TOP_RATING) && (!activeTag || hasTag(r, activeTag)))
    .sort(SORTS[sort].compare);
  const editable = !all && state.coll !== DEFAULT_COLLECTION;
  return html`
    <div class="hd">
      <button class="icon-btn" data-act="openCollection" data-name="" title="Zurück" aria-label="Zurück">${icon('back')}</button>
      <h2>${all ? 'Alle Rezepte' : state.coll}</h2>
      ${editable ? html`<button class="icon-btn" data-act="collectionMenu" data-id="${coll.id}" title="Sammlung bearbeiten" aria-label="Sammlung bearbeiten">${icon('more')}</button>` : ''}
    </div>
    <div id="imports">${importBanner()}</div>
    ${inThis.length > 1 || tags.length ? sortBar(tags) : ''}
    ${shown.length ? shown.map((r) => recipeCard(r, all))
      : html`<p class="empty">${inThis.length ? 'Keine Rezepte passen zum Filter.' : 'Noch keine Rezepte in dieser Sammlung.'}</p>`}
    ${addRecipeButton()}`;
}

on('openCollection', (el) => {
  state.coll = el.dataset.name || null;
  return render();
});

// --- Create, rename, delete ---------------------------------------------------------------
function nameDialog(title, value, id) {
  openDialog(html`
    <h3>${title}</h3>
    <input enterkeyhint="done" id="cn" value="${value}" placeholder="Name der Sammlung" data-enter="saveCollection" data-id="${id ?? ''}">
    <p id="cm" class="err" role="status"></p>
    <div class="actions"><button class="btn secondary" data-act="closeDialog">Abbrechen</button><button class="btn" data-act="saveCollection" data-id="${id ?? ''}">Speichern</button></div>`);
  $('#cn').focus();
}
on('newCollection', () => nameDialog('Neue Sammlung', ''));
on('renameCollection', (el) => nameDialog('Sammlung umbenennen', byId(el.dataset.id).name, el.dataset.id));
on('saveCollection', async (el) => {
  const name = $('#cn').value.trim();
  if (!name) return ($('#cm').textContent = 'Bitte einen Namen eingeben.');
  const id = el.dataset.id;
  try {
    const saved = await api(id ? 'collections/' + id : 'collections', id ? 'PUT' : 'POST', { name });
    state.coll = saved.name;
    closeDialog();
    return render();
  } catch (e) {
    if (e.offline) throw e;
    $('#cm').textContent = e.message;
  }
});

const byId = (id) => collections.find((c) => c.id === +id);
on('collectionMenu', (el) => {
  const c = byId(el.dataset.id);
  openDialog(html`
    <h3>${c.name}</h3><p class="mut">${recipeCount(c.count)}</p>
    <div class="actions">
      <button class="btn danger" data-act="deleteCollection" data-id="${c.id}">${icon('delete')}Löschen</button>
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="renameCollection" data-id="${c.id}">${icon('edit')}Umbenennen</button>
    </div>`);
});
// --- Backup: everything as one file (decisions 0029, 0065) ---------------------------------------
const RESTORE_TIMEOUT_MS = 120000;
const CHECK_TIMEOUT_MS = 30000; // the add-on may wait for the Supervisor and the Ernährungstagebuch
const backupDialog = () => openDialog(html`
  <h3>Sichern und wiederherstellen</h3>
  <p>Alle Rezepte mit Fotos, Bewertungen und Notizen, dazu Plan, Einkaufsliste, Vorrat, Produkte und Nährwert-Schätzungen als eine Datei, z. B. zum Umzug oder als zusätzliche Sicherung. Home-Assistant-Backups enthalten das alles schon.</p>
  <p class="mut">Beim Wiederherstellen kommt nur dazu, was es noch nicht gibt; nichts wird überschrieben.</p>
  <div class="actions">
    <a class="btn secondary" href="api/backup" download data-act="saveBackup">${icon('download')}Datei sichern</a>
    <label class="btn">${icon('upload')}Aus Datei wiederherstellen<input id="bf" type="file" accept="application/json,.json" data-change="restoreBackup" hidden></label>
  </div>
  <p id="bm" class="err" role="status"></p>
  <div class="actions"><button class="btn secondary" data-act="closeDialog">Schließen</button></div>`);

// Asked first: for a refused download the browser would save or show an error of its own, without the message
// (decision 0104). The download itself stays the browser's.
on('saveBackup', (el, event) => {
  event.preventDefault();
  return once(el, async () => {
    $('#bm').textContent = '';
    try {
      await api('backup/check', 'GET', undefined, { timeout: CHECK_TIMEOUT_MS });
    } catch (e) {
      if (e.offline) throw e;
      if (el.isConnected) $('#bm').textContent = e.message;
      return;
    }
    Object.assign(document.createElement('a'), { href: el.href, download: '' }).click();
  });
});

on('restoreBackup', async (el) => {
  const file = el.files[0];
  el.value = '';
  if (!file) return;
  let data;
  try {
    data = JSON.parse(await file.text());
  } catch {
    $('#bm').textContent = 'Die Datei ist keine Essensplaner-Sicherung.';
    return;
  }
  // The input is disabled (no second restore meanwhile); its label shows that it works (feature 0006).
  return once(el, async () => {
    try {
      const { added, skipped, planned } = await api('backup', 'POST', data, { timeout: RESTORE_TIMEOUT_MS });
      closeDialog();
      await render();
      const plan = planned ? `, ${planned} ${planned === 1 ? 'Planeintrag' : 'Planeinträge'}` : '';
      toast(`${recipeCount(added)} hinzugefügt${skipped ? `, ${skipped} schon vorhanden` : ''}${plan}.`);
    } catch (e) {
      if (e.offline) throw e;
      $('#bm').textContent = e.status === 422 ? 'Die Datei ist keine gültige Essensplaner-Sicherung.' : e.message;
    }
  }, { busy: el.closest('label') });
});

on('deleteCollection', async (el) => {
  const c = byId(el.dataset.id);
  // Recipes in other collections too stay there (decision 0071); only the others move.
  const moved = c.alone ? ` ${recipeCount(c.alone)} ${c.alone === 1 ? 'wird' : 'werden'} nach „${DEFAULT_COLLECTION}“ verschoben.` : '';
  if (!(await ask(`Sammlung „${c.name}“ löschen?${moved}`, { ok: 'Löschen', danger: true }))) return;
  await api('collections/' + c.id, 'DELETE');
  state.coll = null;
  closeDialog();
  await render();
  toast('Sammlung gelöscht');
});

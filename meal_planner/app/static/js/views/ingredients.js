// Ingredients page (decision 0016): merge differently named ingredients across all recipes,
// e.g. "Knoblauchzehen" into "Knoblauch". Also lists the pantry staples (decision 0027).
// Opened from the collections overview.
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, registerView, render, spinner, toast, typing } from '../core.js';
import { html, recipeCount } from '../format.js';
import { batchText, chooseRun, pollAfter, resultText, unseenBatch } from '../bulk.js';
import { icon } from '../icons.js';

let ingredients = []; // { name, recipes, category }, sorted by name
let pantry = []; // pantry staples: names
let suggestions = []; // { names, target } from the server, minus dismissed ones (decision 0023)
const selected = new Set(); // names as listed
let filter = '';
let tidying = { missing: 0, running: false }; // the bulk run (decision 0068)
let tidyPoll = null;
const TIDY_POLL_MS = 3000;

const byName = (a, b) => a.name.localeCompare(b.name, 'de', { sensitivity: 'base' });
const recipesDative = (n) => (n === 1 ? '1 Rezept' : `${n} Rezepten`); // after "von", "in"
const recipesText = (n) => `in ${recipesDative(n)}`;

async function load() {
  let all;
  [ingredients, all, pantry, tidying] = await Promise.all([api('ingredients'), api('ingredients/suggestions'), api('pantry'), api('tidy')]);
  if ((tidying.running || tidying.batch) && !tidyPoll) tidyPoll = setTimeout(refreshTidy, pollAfter(tidying, TIDY_POLL_MS));
  ingredients.sort(byName);
  const hidden = dismissed();
  suggestions = all.filter((s) => !hidden.includes(suggestionKey(s.names)));
  for (const name of [...selected]) if (!ingredients.some((i) => i.name === name)) selected.delete(name);
}

registerView('ing', async () => {
  await load();
  return html`
    <div class="hd"><button class="icon-btn" data-act="tab" data-tab="rec" title="Zurück" aria-label="Zurück">${icon('back')}</button><h2>Zutaten</h2></div>
    <div id="above">${aboveFilter()}</div>
    <div class="search">${icon('search')}<input enterkeyhint="search" id="iq" type="search" aria-label="Zutaten filtern" placeholder="Zutaten filtern …" value="${filter}" data-input="filterIngredients"></div>
    <div id="il">${rows()}</div>
    <div id="ia" class="bar">${actionBar()}</div>`;
}, 'rec');

const aboveFilter = () => html`
    <h4>Habe ich immer da</h4>
    ${pantry.length ? html`<div class="chips pad" id="pantry">${pantry.map((n) => html`
      <span class="chip removable">${n}<button class="icon-btn" data-act="removePantry" data-name="${n}" title="Entfernen"
        aria-label="${n} entfernen">${icon('close')}</button></span>`)}</div>` : ''}
    <p class="row mut">${pantry.length ? 'Diese Zutaten kommen nicht von selbst auf die Einkaufsliste; sie werden dort zum Prüfen angezeigt.'
      : 'Noch nichts. Beim Setzen eines Rezepts auf die Einkaufsliste lassen sich Zutaten als „habe ich immer da“ markieren, z. B. Salz und Öl.'}</p>
    <div id="tidy">${tidySection()}</div>
    <h4>Zusammenführen</h4>
    <p class="row mut">Gleiche Zutaten mit verschiedenen Namen auswählen und zusammenführen, z. B. „Knoblauch“ und „Knoblauchzehen“. Das ändert die Zutat in allen Rezepten.</p>
    ${suggestions.length ? html`
      <h4>Vorschläge</h4>
      <div class="list">${suggestions.map((s) => html`
        <div class="row suggestion">
          <span>${s.names.join(', ')}<small class="mut">→ ${s.target}</small></span>
          <button class="btn secondary" data-act="useSuggestion" data-names="${JSON.stringify(s.names)}">Zusammenführen</button>
          <button class="icon-btn" data-act="dismissSuggestion" data-names="${JSON.stringify(s.names)}"
            title="Vorschlag ausblenden" aria-label="Vorschlag ausblenden">${icon('close')}</button>
        </div>`)}</div>
      <h4>Alle Zutaten</h4>` : ''}`;

// The page again after the tidying; while someone types in the filter only what is around it (BUG-174).
async function refreshPage() {
  if (!typing() && await render({ unless: typing }) !== false) return;
  await load();
  if (!$('#iq')) return; // another page meanwhile
  $('#above').innerHTML = String(aboveFilter());
  $('#il').innerHTML = String(rows());
  $('#ia').innerHTML = String(actionBar());
}

// Older recipes with today's rules (decision 0068): names, variants, preparation and categories.
function tidySection() {
  if (tidying.batch) {
    return html`<h4>Ältere Rezepte aufräumen</h4>
      <p class="notice">${spinner()}<span>${batchText(tidying.batch, 'Aufräumen')}</span></p>`;
  }
  if (tidying.running) {
    return html`<h4>Ältere Rezepte aufräumen</h4>
      <p class="notice">${spinner()}<span>Zutaten werden aufgeräumt … ${tidying.done + tidying.failed} von ${tidying.total}</span></p>`;
  }
  if (!tidying.missing) return '';
  return html`<h4>Ältere Rezepte aufräumen</h4>
    <p class="row mut">${recipeCount(tidying.missing)} ${tidying.missing === 1 ? 'stammt' : 'stammen'} von früher. Claude bringt die Zutaten auf den heutigen Stand:
      einheitliche Namen, Sorte und Zubereitung getrennt, passende Kategorie. Mengen bleiben, verknüpfte Produkte und „Habe ich immer da“ gehen mit.</p>
    <button class="btn secondary block" data-act="tidyAll">${icon('tidy')}Aufräumen</button>`;
}
async function refreshTidy(start = null) {
  clearTimeout(tidyPoll);
  tidyPoll = null;
  const was = tidying;
  try {
    tidying = await api('tidy', start ? 'POST' : 'GET', start || undefined);
  } catch (e) {
    if (start) throw e; // a refused start (e.g. the daily limit) is reported like any other action
    return; // polling offline: the section stays as it was
  }
  const box = $('#tidy');
  if (box) box.innerHTML = String(tidySection());
  if (tidying.running || tidying.batch) tidyPoll = setTimeout(refreshTidy, pollAfter(tidying, TIDY_POLL_MS));
  // a run that ended before its start was answered (quick, or failing at once) is over too (BUG-052, BUG-119)
  else if (was.running || was.batch || (start && (start.batch ? tidying.batch_result : tidying.done + tidying.failed > 0))) {
    const r = was.batch || start?.batch ? unseenBatch('tidy', tidying.batch_result) : tidying; // a batch's: once per phone (0075)
    if (r) toast(resultText('tidy', r), { ms: r.failed ? 15000 : 5000 });
    if (box) await refreshPage(); // new names in the list
  }
}
on('tidyAll', () => {
  const n = tidying.missing;
  chooseRun('Ältere Rezepte aufräumen', `Die Zutaten von ${recipesDative(n)} aufräumen? ${n === 1 ? 'Das ist eine Anfrage' : `Das sind ${n} Anfragen`} an Claude mit dem API-Key des Add-ons; es läuft im Hintergrund und speichert direkt. Vorher wird eine Kopie der Datenbank angelegt.`, 'startTidy');
});
on('startTidy', async (el) => {
  closeDialog();
  await refreshTidy({ batch: !!el.dataset.batch });
});

function rows() {
  const q = filter.trim().toLowerCase();
  const shown = q ? ingredients.filter((i) => i.name.toLowerCase().includes(q) || selected.has(i.name)) : ingredients;
  if (!ingredients.length) return html`<p class="empty">Noch keine Rezepte mit Zutaten.</p>`;
  if (!shown.length) return html`<p class="empty">Keine Zutat gefunden.</p>`;
  return html`<div class="list">${shown.map((i) => html`
    <label class="row">
      <input type="checkbox" data-change="selectIngredient" data-name="${i.name}" ${selected.has(i.name) ? html`checked` : ''}>
      <span>${i.name} <small class="mut">· ${recipesText(i.recipes)}</small></span>
    </label>`)}</div>`;
}

function actionBar() {
  if (!selected.size) return '';
  const label = selected.size === 1 ? 'Umbenennen' : `${selected.size} zusammenführen`;
  return html`<button class="btn secondary" data-act="clearIngredientSelection">Auswahl aufheben</button><button class="btn" data-act="mergeDialog">${icon('merge')}${label}</button>`;
}

// Dismissed suggestions are remembered on this device; they come back if the names change.
const DISMISSED = 'dismissedSuggestions';
const suggestionKey = (names) => names.map((n) => n.toLowerCase()).sort().join('|');
function dismissed() {
  try {
    return JSON.parse(localStorage.getItem(DISMISSED)) || [];
  } catch {
    return [];
  }
}
on('dismissSuggestion', (el) => {
  try {
    localStorage.setItem(DISMISSED, JSON.stringify([...dismissed(), suggestionKey(JSON.parse(el.dataset.names))]));
  } catch { /* private mode: shown again next time */ }
  return render();
});
// Select the suggested names and open the usual merge dialog (target: the most used name).
on('useSuggestion', (el) => {
  selected.clear();
  JSON.parse(el.dataset.names).forEach((n) => selected.add(n));
  document.querySelectorAll('[data-change=selectIngredient]').forEach((box) => { box.checked = selected.has(box.dataset.name); });
  $('#ia').innerHTML = String(actionBar());
  mergeDialog();
});

// Only list and bar are redrawn, so the filter field keeps focus.
on('filterIngredients', (el) => {
  filter = el.value;
  $('#il').innerHTML = String(rows());
});
on('selectIngredient', (el) => {
  if (el.checked) selected.add(el.dataset.name);
  else selected.delete(el.dataset.name);
  $('#ia').innerHTML = String(actionBar());
});
on('removePantry', async (el) => {
  await api('pantry', 'PUT', { name: el.dataset.name, have: false });
  return render();
});
on('clearIngredientSelection', () => {
  selected.clear();
  return render();
});

// Target name: one of the selected names (default: the most used) or a different one.
function mergeDialog() {
  const chosen = ingredients.filter((i) => selected.has(i.name)).sort((a, b) => b.recipes - a.recipes);
  const single = chosen.length === 1;
  openDialog(html`
    <h3>${single ? 'Zutat umbenennen' : 'Zutaten zusammenführen'}</h3>
    ${single ? '' : html`<p>${chosen.map((i) => i.name).join(', ')}</p>`}
    <label>Neuer Name
      ${single ? '' : html`<select id="mt" data-change="mergeTargetPicked">
        ${chosen.map((i) => html`<option value="${i.name}">${i.name}</option>`)}
        <option value="">Anderer Name …</option>
      </select>`}
      <input id="mt-new" placeholder="Neuer Name" value="${single ? chosen[0].name : ''}" ${single ? '' : html`hidden`}>
    </label>
    <p class="mut">Varianten wie „Schmelzkäse light“ → „Schmelzkäse“ bleiben als Hinweis („light“) an der Zutat erhalten.</p>
    <p id="me" class="err" role="status"></p>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="mergeIngredients">${single ? 'Umbenennen' : 'Zusammenführen'}</button>
    </div>`);
}
on('mergeDialog', mergeDialog);
on('mergeTargetPicked', (el) => {
  const name = $('#mt-new');
  name.hidden = el.value !== '';
  if (!name.hidden) name.focus();
});

on('mergeIngredients', async () => {
  const target = $('#mt')?.value || $('#mt-new').value.trim();
  if (!target) {
    $('#me').textContent = 'Bitte einen Namen eingeben.';
    return;
  }
  const { recipes } = await api('ingredients/merge', 'POST', { names: [...selected], target });
  selected.clear();
  filter = '';
  await render();
  openDialog(html`<p>„${target}“ in ${recipes === 1 ? '1 Rezept' : `${recipes} Rezepten`} angepasst.</p><div class="actions"><button class="btn" data-act="closeDialog">OK</button></div>`);
});

// Profil: day goals (the week goal is 7 x), body data and where the meal slots start. Private per person.
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, render, registerView, toast } from '../core.js';
import { html, num } from '../format.js';
import { icon } from '../icons.js';
import { prefetch, profile } from '../store.js';

const GOALS = [['kcal', 'kcal'], ['fat', 'Fett (g)'], ['carbs', 'Kohlenhydrate (g)'], ['protein', 'Eiweiß (g)']];

registerView('profile', async () => {
  const p = await profile();
  const field = (id, label, value, attrs = html`inputmode="decimal" autocomplete="off"`) =>
    html`<label>${label}<input id="${id}" value="${value == null ? '' : num(value)}" ${attrs}></label>`;
  return html`
    <div class="hd"><h2>Profil</h2></div>
    <div class="form-page">
      ${p.person.identified
        ? html`<p class="mut">${icon('account')}<span>Angemeldet als <b>${p.person.name}</b>. Tagebuch, Ziele und Favoriten sieht nur diese Person; die Produkte teilen sich alle.</span></p>`
        : html`<p class="notice">${icon('idea')}<span>Kein Home-Assistant-Benutzer erkannt (Aufruf außerhalb von Home Assistant). Alles wird unter „${p.person.name}“ gespeichert.</span></p>`}
      <div class="list"><button class="row product" data-act="tab" data-tab="prod">${icon('product')}<span>Produkte<small class="note">Alle Produkte mit Nährwerten ansehen, scannen, ändern</small></span>${icon('next')}</button>
        ${p.llm ? html`<button class="row product" data-act="tab" data-tab="usage">${icon('usage')}<span>KI-Nutzung<small class="note">Aufrufe von Claude mit Tokens und Kosten</small></span>${icon('next')}</button>` : ''}
        <button class="row product" data-act="backupDialog">${icon('download')}<span>Sichern und wiederherstellen<small class="note">Meine Einträge, Ziele, Messwerte und Rezepte als Datei</small></span>${icon('next')}</button></div>
      ${p.planner ? html`<p class="mut small-print">${icon('planner')}<span>Verbunden mit dem Essensplaner: seine Rezepte stehen unter Rezepte, „Gegessen?“ im Planer trägt hier ein, und er nutzt diese Produkte.</span></p>` : ''}
      <h4>Ziele pro Tag</h4>
      <div class="grid2">${GOALS.map(([k, label]) => field('g-' + k, label, p.goals[k]))}</div>
      <p class="mut small-print" id="week">${weekText(p.goals.kcal)}</p>
      <h4>Körper</h4>
      <p class="mut small-print">Größe für den BMI, Start- und Zielgewicht für den Fortschritt im Bericht. Ohne Startgewicht zählt das erste eingetragene Gewicht.</p>
      <div class="grid2">
        ${field('height', 'Größe (cm)', p.height_cm)}
        ${field('start', 'Startgewicht (kg)', p.start_weight)}
        ${field('target', 'Zielgewicht (kg)', p.target_weight)}
      </div>
      <h4>Mahlzeiten</h4>
      <p class="mut small-print">Ein Eintrag landet nach seiner Uhrzeit in einer Mahlzeit; Morgens beginnt um 0 Uhr.</p>
      <div class="two">
        ${field('noon', 'Mittags ab', p.noon_from, html`type="time"`)}
        ${field('evening', 'Abends ab', p.evening_from, html`type="time"`)}
      </div>
      <p class="err" id="pm" role="status"></p>
      <button class="btn block" data-act="saveProfile">Speichern</button>
      ${p.sensors?.available && p.person.identified ? html`<h4>In Home Assistant</h4>${sensorsBlock(p.sensors)}` : ''}
      ${p.llm ? '' : html`<p class="mut small-print">Ohne Anthropic-API-Key in der Add-on-Konfiguration lassen sich Packungsfotos nicht auslesen und allgemeine Lebensmittel nicht schätzen. Scannen und Open Food Facts gehen auch so.</p>`}
    </div>`;
});

// Sensors in Home Assistant (decision 0043): off by default, since every HA user can read them.
const sensorsBlock = (s) => html`
  <div id="sensors">
    <label class="switch-row"><input type="checkbox" data-change="toggleSensors" ${s.on ? html`checked` : ''}>
      <span>Meine Werte als Sensoren<small class="note">kcal und Makros von heute, übrige kcal und das letzte Gewicht, für Dashboards und Automationen</small></span></label>
    <p class="mut small-print">${s.on ? html`Sensoren: ${s.entities[0].replace('_kcal_heute', '_…')} (kcal_heute, kcal_uebrig, eiweiss_heute, kohlenhydrate_heute, fett_heute, gewicht).` : ''}
      Sensoren kann jeder Benutzer dieses Home Assistant sehen. Das Tagebuch selbst bleibt privat.</p>
  </div>`;

on('toggleSensors', async (el) => {
  el.disabled = true;
  try {
    const s = await api('sensors', 'PUT', { on: el.checked });
    $('#sensors').outerHTML = String(sensorsBlock(s));
    toast(s.on ? 'Sensoren angelegt' : 'Sensoren entfernt');
  } catch (e) {
    el.checked = !el.checked;
    el.disabled = false;
    throw e;
  }
  profile().catch(() => {});
});

// Backup file (decision 0065): this person's data and all products; restoring adds, nothing is overwritten.
const RESTORE_TIMEOUT_MS = 120000;
on('backupDialog', () => openDialog(html`
  <h3>Sichern und wiederherstellen</h3>
  <p>Dein Tagebuch mit Profil, Zielen, Messwerten, eigenen Rezepten und Favoriten, dazu alle Produkte mit Fotos, als eine Datei, z. B. zum Umzug oder als zusätzliche Sicherung. Home-Assistant-Backups enthalten das alles schon.</p>
  <p class="mut">Beim Wiederherstellen kommt nur dazu, was es noch nicht gibt, und zwar zu dir; nichts wird überschrieben.</p>
  <div class="actions">
    <a class="btn secondary" href="api/backup" download>${icon('download')}Datei sichern</a>
    <label class="btn">${icon('upload')}Aus Datei wiederherstellen<input type="file" accept="application/json,.json" data-change="restoreBackup" hidden></label>
  </div>
  <p id="bm" class="err" role="status"></p>
  <div class="actions"><button class="btn secondary" data-act="closeDialog">Schließen</button></div>`));

const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
on('restoreBackup', async (el) => {
  const file = el.files[0];
  el.value = '';
  if (!file) return;
  let data;
  try {
    data = JSON.parse(await file.text());
  } catch {
    $('#bm').textContent = 'Die Datei ist keine Sicherung des Ernährungstagebuchs.';
    return;
  }
  try {
    const n = await api('backup', 'POST', data, { timeout: RESTORE_TIMEOUT_MS });
    closeDialog();
    await prefetch(); // the phone's copy gets the restored days, products and recipes
    await render();
    const parts = [count(n.entries, 'Eintrag', 'Einträge'), count(n.recipes, 'Rezept', 'Rezepte'),
      count(n.products, 'Produkt', 'Produkte'), count(n.measurements, 'Messwert', 'Messwerte')];
    if (n.linked) parts.push(`${n.linked === 1 ? '1 Mahlzeit' : `${n.linked} Mahlzeiten`} wieder mit dem Essensplaner verbunden`);
    toast(`Wiederhergestellt: ${parts.join(', ')}.`);
  } catch (e) {
    $('#bm').textContent = e.offline ? 'Ohne Verbindung lässt sich nichts wiederherstellen.'
      : e.status === 422 ? 'Die Datei ist keine gültige Sicherung des Ernährungstagebuchs.' : e.message;
  }
});

const weekText = (kcal) => (kcal ? `Wochenziel: ${num(Math.round(kcal * 7))} kcal (7 × Tagesziel)` : 'Das Wochenziel ist 7 × das Tagesziel.');

on('saveProfile', async (el) => {
  const value = (id) => { const v = $('#' + id).value.trim().replace(',', '.'); return v === '' ? null : Number(v); };
  const body = {
    goals: Object.fromEntries(GOALS.map(([k]) => [k, value('g-' + k)])),
    height_cm: value('height'), start_weight: value('start'), target_weight: value('target'),
    noon_from: $('#noon').value, evening_from: $('#evening').value,
  };
  if ([...Object.values(body.goals), body.height_cm, body.start_weight, body.target_weight].some((v) => Number.isNaN(v))) {
    return ($('#pm').textContent = 'Ziele, Größe und Gewichte müssen Zahlen sein.');
  }
  el.disabled = true;
  try {
    await api('profile', 'PUT', body);
  } catch (e) {
    // Goals change the copy on every phone, so they are not queued like entries (review UX-11).
    $('#pm').textContent = e.offline ? 'Ohne Verbindung lässt sich das Profil nicht speichern. Die Eingaben bleiben stehen: bitte später noch einmal „Speichern“.' : e.message;
    return;
  } finally {
    el.disabled = false;
  }
  profile().catch(() => {}); // the copy on the phone gets the new goals
  $('#pm').textContent = '';
  $('#week').textContent = weekText(body.goals.kcal);
  toast('Profil gespeichert');
});

// Runs over many recipes, now or through the Batch API at half the price (decision 0069): the question
// before a run, and the notice while a batch waits for its answers.
import { api } from './api.js';
import { openDialog, toast } from './core.js';
import { html, recipeCount } from './format.js';

export const BATCH_POLL_MS = 30000; // a batch takes minutes to hours: no need to ask more often

// How long to wait before asking again: soon while a run goes or a batch is being sent, else BATCH_POLL_MS.
export const pollAfter = (status, ms) => (status.running || status.batch?.state === 'preparing' ? ms : BATCH_POLL_MS);

// Opens the question; both buttons run act, the batch one with data-batch="1".
export function chooseRun(title, text, act) {
  openDialog(html`
    <h3>${title}</h3>
    <p>${text}</p>
    <p class="mut">Im Batch kostet es die Hälfte. Die Ergebnisse kommen meist nach einigen Minuten, spätestens nach 24 Stunden;
      die App muss dafür nicht offen sein.</p>
    <div class="actions">
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn secondary" data-act="${act}">Jetzt</button>
      <button class="btn" data-act="${act}" data-batch="1">Im Batch</button>
    </div>`);
}

// What a batch brought, announced once per phone, whichever page is open (decision 0075): the server keeps
// the latest result of each kind with the time it ended; this phone remembers the last one it showed.
const SEEN = 'batchesSeen'; // {kind: ended}
const RESULT_MAX_AGE_MS = 3 * 24 * 3600 * 1000; // a phone opened for the first time in days doesn't dig up old news
const failedText = (r) => (r.failed ? ` ${r.failed} nicht möglich${r.error ? `: ${r.error}` : ''}` : '');
const RESULT_TEXT = {
  facts: (r) => `Zeiten, Nährwerte und Saison für ${recipeCount(r.done)} ermittelt.`,
  tidy: (r) => `${recipeCount(r.done)} aufgeräumt, ${r.changed === 1 ? '1 Zutat' : `${r.changed || 0} Zutaten`} geändert.`,
};
export const resultText = (kind, r) => RESULT_TEXT[kind](r) + failedText(r);

// The result if this phone hasn't shown it yet (and marks it shown), else null.
export function unseenBatch(kind, result) {
  if (!result?.ended || Date.now() - new Date(result.ended) > RESULT_MAX_AGE_MS) return null;
  let seen = {};
  try { seen = JSON.parse(localStorage.getItem(SEEN) || '{}'); } catch { /* broken: start over */ }
  if (seen[kind] && seen[kind] >= result.ended) return null;
  try { localStorage.setItem(SEEN, JSON.stringify({ ...seen, [kind]: result.ended })); } catch { /* private mode */ }
  return result;
}

export async function announceBatches() {
  let all;
  try { all = await api('batches'); } catch { return; } // offline: next time
  const news = Object.entries(all).filter(([kind, r]) => unseenBatch(kind, r));
  if (news.length) {
    toast(news.map(([kind, r]) => resultText(kind, r)).join(' '), { ms: news.some(([, r]) => r.failed) ? 15000 : 8000 });
  }
}

// The notice text while a batch is prepared or waits.
export function batchText(batch, what) {
  if (batch.state === 'preparing') return `${what}: Anfragen werden vorbereitet …`;
  const n = batch.total === 1 ? '1 Rezept' : `${batch.total} Rezepte`;
  const since = new Date(batch.submitted).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  return `${what} für ${n} im Batch angefragt (seit ${since} Uhr). Die Ergebnisse kommen meist nach einigen Minuten.`;
}

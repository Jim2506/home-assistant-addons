// Runs over many recipes, now or through the Batch API at half the price (decision 0069): the question
// before a run, and the notice while a batch waits for its answers.
import { openDialog } from './core.js';
import { html } from './format.js';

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

// The notice text while a batch is prepared or waits.
export function batchText(batch, what) {
  if (batch.state === 'preparing') return `${what}: Anfragen werden vorbereitet …`;
  const n = batch.total === 1 ? '1 Rezept' : `${batch.total} Rezepte`;
  const since = new Date(batch.submitted).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  return `${what} für ${n} im Batch angefragt (seit ${since} Uhr). Die Ergebnisse kommen meist nach einigen Minuten.`;
}

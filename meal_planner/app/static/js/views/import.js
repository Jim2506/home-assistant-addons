// Adding recipes: the import dialog and the announcements of finished imports.
import { api } from '../api.js';
import { $, ask, closeDialog, on, openDialog, render, state, toast } from '../core.js';
import { html, int } from '../format.js';
import { icon } from '../icons.js';
import { importEvents, trackImport } from '../imports.js';
import { shrinkPhoto, toBase64 } from '../photos.js';
import { NEW_COLLECTION_MISSING, collectionPicker, currentCollection, pickedCollection } from './collections.js';
import { showRecipe } from './recipe.js';

// --- Import (in the background, decision 0026) -----------------------------------------------
let importImages = []; // base64 JPEGs picked in the import dialog
const MAX_IMAGES = 4;
const IMAGE_MAX_PX = 2000; // the model reads text in photos better with some resolution

on('importImagesPicked', async (el) => {
  const files = [...el.files];
  el.value = '';
  if (files.length > MAX_IMAGES) return ($('#iin').textContent = `Höchstens ${MAX_IMAGES} Bilder auf einmal.`);
  importImages = await Promise.all(files.map(async (f) => toBase64(await shrinkPhoto(f, IMAGE_MAX_PX))));
  $('#iin').textContent = importImages.length === 1 ? '1 Bild ausgewählt' : `${importImages.length} Bilder ausgewählt`;
});

async function importDialog(url = '') {
  const collections = await api('collections');
  importImages = [];
  openDialog(html`
    <h3>Rezept hinzufügen</h3>
    <input id="u" type="url" inputmode="url" aria-label="Link" placeholder="Link (Instagram oder Rezeptseite)" value="${url}">
    <textarea id="c" rows="4" maxlength="50000" aria-label="Beschreibungstext" data-input="captionInput" placeholder="Optional: Beschreibungstext einfügen, falls der Link nicht klappt"></textarea>
    <div class="photo-import">
      <label class="btn secondary">${icon('camera')}Foto oder Screenshot<input id="ii" type="file" accept="image/*" multiple data-change="importImagesPicked" hidden></label>
      <span id="iin" class="mut">z. B. eine Kochbuchseite</span>
    </div>
    <label>Sammlung${collectionPicker('k', collections.map((c) => c.name), currentCollection())}</label>
    <p id="m" class="err" role="status"></p>
    <div class="actions">
      <button class="btn secondary" data-act="editRecipe">${icon('edit')}Manuell eingeben</button>
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" id="ib" data-act="importRecipe">${icon('import')}Importieren</button>
    </div>`);
  if (url) $('#c').focus();
}
on('importDialog', () => importDialog());

// The browser cuts a longer paste at maxlength without a word; the dialog says so (BUG-048).
on('captionInput', (el) => {
  const note = `Der Text ist zu lang und wurde nach ${int(el.maxLength)} Zeichen abgeschnitten.`;
  const message = $('#m');
  if (el.value.length >= el.maxLength) message.textContent = note;
  else if (message.textContent === note) message.textContent = '';
});

const IMAGE_UPLOAD_MS = 60000; // photos make the request large

// Starts the import; a link that is already saved is only imported again after asking.
async function startImport(body) {
  let job;
  try {
    job = await api('imports', 'POST', body, { timeout: IMAGE_UPLOAD_MS });
  } catch (e) {
    if (e.status !== 409) throw e;
    if (!(await ask(`${e.message} Trotzdem noch einmal importieren?`, { ok: 'Importieren' }))) return false;
    job = await api('imports', 'POST', { ...body, force: true }, { timeout: IMAGE_UPLOAD_MS });
  }
  trackImport(job);
  return true;
}

on('importRecipe', async () => {
  const message = $('#m');
  const collection = pickedCollection('k');
  if (!collection) return (message.textContent = NEW_COLLECTION_MISSING);
  const body = { url: $('#u').value.trim() || null, caption: $('#c').value.trim() || null, collection, images: importImages.length ? importImages : null };
  if (!body.url && !body.caption && !body.images) return (message.textContent = 'Bitte einen Link, Text oder ein Foto angeben.');
  $('#ib').disabled = true;
  try {
    if (await startImport(body)) {
      closeDialog();
      await render();
    }
  } catch (e) {
    if (e.offline) throw e;
    message.textContent = 'Fehlgeschlagen: ' + e.message;
  } finally {
    if ($('#ib')) $('#ib').disabled = false;
  }
});

// Finished imports: new recipe in the collections, a snackbar to open it (with the importer's
// warnings: few ingredients, redirected link). A failed one offers the dialog again, e.g. to
// paste the description when the link didn't work.
importEvents.addEventListener('done', ({ detail: job }) => {
  if (state.tab === 'rec' && !document.activeElement?.matches('input, textarea')) render();
  toast(`„${job.title}“ importiert.${job.warnings.length ? ' ' + job.warnings.join(' ') : ''}`, {
    action: 'Ansehen', ms: job.warnings.length ? 12000 : 6000, run: () => showRecipe(job.recipe_id),
  });
});
importEvents.addEventListener('failed', ({ detail: job }) => {
  toast(`Import fehlgeschlagen: ${job.error}`, { action: 'Nochmal', ms: 12000, run: () => importDialog(job.url || '') });
});

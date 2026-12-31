// Products in both add-ons (decision 0076): scanning the barcode (Open Food Facts), photos of the package
// read by the model, and the product form with portions. Shared and byte-identical (tests/test_shared.py);
// what differs per app comes in through setProductHooks(): the tracker's copy on the phone for offline
// scans, the Essensplaner's ingredient links. Started as the Essensplaner's products page (decision 0034);
// the products page itself is built here too (productListPage, decision 0083).
import { api } from './api.js';
import { $, ask, closeDialog, on, once, openDialog, render, spinner, toast } from './core.js';
import { decimal, html, num, placeholder } from './format.js';
import { icon } from './icons.js';
import { shrinkPhoto, toBase64 } from './photos.js';

// Open Food Facts; more than the server waits for it (OFF_DEADLINE_S in off.py, BUG-078), and the Essensplaner for the
// tracker (TRACKER_OFF_S, BUG-107).
export const LOOKUP_MS = 57000;
export const MODEL_MS = 90000; // reading photos, estimating with the model
const PHOTO_PX = 1600;
const NUTRIENTS = [
  ['kcal', 'kcal'], ['protein', 'Eiweiß (g)'], ['carbs', 'Kohlenhydrate (g)'], ['fat', 'Fett (g)'],
  ['sugar', 'davon Zucker (g)'], ['saturated_fat', 'gesättigte Fetts. (g)'], ['fiber', 'Ballaststoffe (g)'], ['salt', 'Salz (g)'],
];
const BARCODE_FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];
export const SOURCE_NOTE = { estimate: 'geschätzt', openfoodfacts: 'Open Food Facts', photo: 'von Fotos', manual: 'eigene Angaben', generic: 'allgemein (Bundeslebensmittelschlüssel)' };

export const validEan = (code) => {
  if (!/^(\d{8}|\d{12,14})$/.test(code)) return false;
  const digits = [...code].map(Number);
  const check = digits.pop();
  const sum = digits.reverse().reduce((s, d, i) => s + d * (i % 2 === 0 ? 3 : 1), 0);
  return (10 - (sum % 10)) % 10 === check;
};
export const kcalText = (p) => (p.kcal == null ? 'ohne kcal' : `${num(p.kcal)} kcal / 100 g`);
export const productThumb = (p) => (p.image ? html`<img src="${p.image}" alt="" loading="lazy">` : placeholder(p.name));
export const productLabel = (p) => html`${p.name}${p.brand ? html` <small>${p.brand}</small>` : ''}`;

// What each app adds. offlineProduct(ean): a product on the phone for a barcode scanned offline.
// saved(product): after every save. created(product): after a new product from the products page,
// instead of closing. formExtras(p): { note, actions } markup in the form of a saved product.
const hooks = {
  offlineProduct: () => null,
  saved: () => {},
  created: null,
  formExtras: () => ({ note: '', actions: '' }),
  deleteQuestion: (name) => `„${name}“ löschen?`,
};
export const setProductHooks = (h) => Object.assign(hooks, h);

// The flow the sheets are part of: then(product) gets the product found or saved (an ingredient, an
// entry); cancel() goes back to where it started. Both null from the products page.
let then = null;
let cancel = null;
let unknownOffline = null;

// A request about a saved product. The Essensplaner's say which add-on they are from (store): an id counts only there,
// so its server refuses one from before the products moved (409, decision 0105), and the page behind is loaded again.
export const productRequest = async ({ id, store }, method = 'GET', body = undefined, options = {}) => {
  try {
    return await api(`products/${id}${store ? `?store=${store}` : ''}`, method, body, options);
  } catch (e) {
    if (store && e.status === 409) render();
    throw e;
  }
};

const back = () => (cancel ? cancel() : closeDialog());
on('productCancel', () => { stopCamera(); return back(); });
on('scanProduct', () => scanDialog());
on('editProduct', async (el) => productForm(await productRequest(el.dataset)));
on('newProduct', () => productForm({ name: '', source: 'manual' }));

// --- Scanner ------------------------------------------------------------------------------------
// Live: the browser's BarcodeDetector on the camera picture (Chrome on Android). Otherwise, or if the
// camera is not allowed: a photo of the barcode (decoded by the browser or read by the model), or
// the number typed in.
let stream = null;
let scanTimer = null;

function stopCamera() {
  clearTimeout(scanTimer);
  stream?.getTracks().forEach((t) => t.stop());
  stream = null;
}
$('#dlg')?.addEventListener('close', stopCamera);

// The camera stops while the app is in the background and starts again on return, if the scanner
// is still open (review FE-4).
let scanDetector = null;
let pausedCamera = false;
document.addEventListener('visibilitychange', () => {
  if (document.hidden && stream) {
    stopCamera();
    pausedCamera = true;
  } else if (!document.hidden && pausedCamera) {
    pausedCamera = false;
    if ($('#sv') && scanDetector) startCamera(scanDetector).catch(() => {});
  }
});

async function barcodeDetector() {
  if (!('BarcodeDetector' in window)) return null;
  try {
    const formats = (await window.BarcodeDetector.getSupportedFormats()).filter((f) => BARCODE_FORMATS.includes(f));
    return formats.length ? new window.BarcodeDetector({ formats }) : null;
  } catch {
    return null;
  }
}

// onProduct(product): the product found or saved; without, the form of the products page.
// onCancel(): "Abbrechen" (default: close). onUnknownOffline(ean): offline, for a barcode the phone
// doesn't know (the tracker parks it, decision 0041).
export async function scanDialog({ title = 'Produkt scannen', onProduct = null, onCancel = null, onUnknownOffline = null } = {}) {
  then = onProduct;
  cancel = onCancel;
  unknownOffline = onUnknownOffline;
  const detector = await barcodeDetector();
  const live = !!(detector && navigator.mediaDevices?.getUserMedia);
  openDialog(html`
    <h3>${title}</h3>
    ${live ? html`<div class="scan" id="scan"><video id="sv" playsinline muted></video><span class="scan-line"></span></div>` : ''}
    <p class="mut small-print" id="sh">${live ? 'Strichcode vor die Kamera halten.' : noLiveScan()}</p>
    <label class="btn secondary">${icon('camera')}${live ? 'Foto vom Strichcode' : 'Strichcode fotografieren'}
      <input type="file" accept="image/*" capture="environment" hidden data-change="barcodePhoto"></label>
    <label>EAN-Nummer (unter dem Strichcode)
      <span class="input-row"><input enterkeyhint="done" id="se" inputmode="numeric" autocomplete="off" data-enter="eanEntered">
      <button class="btn secondary" data-act="eanEntered">Suchen</button></span></label>
    <p class="err" id="sm" role="status"></p>
    <button class="chip" data-act="productWithoutCode">${icon('camera')}Kein Strichcode? Packung fotografieren</button>
    <div class="actions"><button class="btn secondary" data-act="productCancel">Abbrechen</button></div>`);
  if (live) startCamera(detector).catch((e) => {
    $('#scan')?.remove();
    const hint = $('#sh');
    if (hint) hint.textContent = cameraTrouble(e);
  });
}

// Why there is no camera picture, and what works instead. Browsers give the camera (and read barcodes)
// only over https: the Companion app at home often opens Home Assistant over http.
const INSTEAD = 'Foto vom Strichcode aufnehmen oder Nummer eintippen.';
const noLiveScan = () => (window.isSecureContext
  ? `Dieses Gerät kann Strichcodes nicht live lesen. ${INSTEAD}`
  : `Live scannen geht nur, wenn Home Assistant über https geöffnet ist (z. B. über die Adresse von unterwegs). ${INSTEAD}`);
const cameraTrouble = (e) => ({
  NotAllowedError: 'Die Kamera ist nicht freigegeben (Einstellungen der App bzw. des Browsers).',
  NotReadableError: 'Die Kamera wird gerade von einer anderen App benutzt.',
  NotFoundError: 'Keine Kamera gefunden.',
}[e?.name] || 'Die Kamera ließ sich nicht starten.') + ` ${INSTEAD}`;

async function startCamera(detector) {
  scanDetector = detector;
  stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false });
  const video = $('#sv');
  if (!video) return stopCamera(); // dialog closed meanwhile
  video.srcObject = stream;
  await video.play();
  const tick = async () => {
    if (!stream) return;
    try {
      const hit = (await detector.detect(video)).map((c) => c.rawValue).find(validEan);
      if (hit) return found(hit);
    } catch {
      // a frame that couldn't be read: try the next one
    }
    scanTimer = setTimeout(tick, 250);
  };
  tick();
}

// waiting: the text says that something is in progress (with the spinner, feature 0006).
const scanMessage = (text, waiting = false) => { const m = $('#sm'); if (m) m.innerHTML = String(html`${waiting ? spinner() : ''}${text}`); };

on('barcodePhoto', async (el) => {
  const file = el.files[0];
  el.value = '';
  if (!file) return;
  stopCamera();
  const detector = await barcodeDetector();
  if (detector) {
    const bitmap = await createImageBitmap(file).catch(() => null);
    const hit = bitmap && (await detector.detect(bitmap).catch(() => [])).map((c) => c.rawValue).find(validEan);
    if (hit) return found(hit);
  }
  scanMessage('Strichcode wird gelesen …', true);
  try {
    const { ean } = await api('products/barcode', 'POST', { image: await toBase64(await shrinkPhoto(file, PHOTO_PX)) }, { timeout: MODEL_MS });
    return found(ean);
  } catch (e) {
    if (e.offline) throw e;
    scanMessage(e.message);
  }
});

on('eanEntered', () => {
  const ean = $('#se').value.replace(/\s/g, '');
  if (!validEan(ean)) return scanMessage('Die Nummer stimmt nicht. Bitte die Ziffern unter dem Strichcode prüfen (8, 12, 13 oder 14 Stellen).');
  return found(ean);
});

async function found(ean) {
  stopCamera();
  scanMessage('');
  const hint = $('#sh');
  if (hint) hint.innerHTML = String(html`${spinner()}${ean} wird gesucht …`);
  let res;
  try {
    res = await api('products/lookup?ean=' + ean, 'GET', undefined, { timeout: LOOKUP_MS });
  } catch (e) {
    if (e.status === 404) return photoDialog(ean);
    if (!e.offline) return scanMessage(e.message);
    // Offline: a product already on the phone, else the app parks the barcode.
    const own = hooks.offlineProduct(ean);
    if (own && then) return then(own);
    if (unknownOffline) return unknownOffline(ean);
    throw e;
  }
  if (res.product && then) return then(res.product);
  return productForm(res.product || res.draft, { onSaved: then, onCancel: cancel });
}

// --- Unknown product: photos of the front and the nutrition table ---------------------------------
const shots = { front: null, table: null };
let shotsEan = null;

function photoDialog(ean = null) {
  shots.front = shots.table = null;
  shotsEan = ean;
  const pick = (which, label) => html`
    <label class="btn secondary shot" id="shot-${which}">${icon('camera')}<span>${label}</span>
      <input type="file" accept="image/*" capture="environment" hidden data-change="productShot" data-which="${which}"></label>`;
  openDialog(html`
    <h3>${ean ? 'Unbekanntes Produkt' : 'Packung fotografieren'}</h3>
    <p class="mut">${ean ? `Open Food Facts kennt ${ean} nicht. ` : ''}Fotografiere die Vorderseite und die Nährwerttabelle; Name und Werte werden dann ausgelesen.</p>
    <div class="shots">${pick('front', 'Vorderseite')}${pick('table', 'Nährwerttabelle')}</div>
    <p class="err" id="sm" role="status"></p>
    <div class="actions">
      <button class="btn secondary" data-act="productByHand">Von Hand eingeben</button>
      <button class="btn" data-act="readShots">Fotos auslesen</button>
    </div>`);
}
on('productWithoutCode', () => { stopCamera(); photoDialog(); });

// A parked barcode Open Food Facts doesn't know: photos or by hand, then onSaved(product).
export function unknownProduct(ean, onSaved) {
  then = onSaved;
  cancel = null;
  photoDialog(ean);
}

on('productShot', async (el) => {
  const file = el.files[0];
  el.value = '';
  if (!file) return;
  shots[el.dataset.which] = await toBase64(await shrinkPhoto(file, PHOTO_PX));
  const box = $('#shot-' + el.dataset.which);
  box.classList.add('done');
  box.querySelector('span').textContent = `${el.dataset.which === 'front' ? 'Vorderseite' : 'Nährwerttabelle'} aufgenommen`;
});

on('readShots', async (el) => {
  const images = [shots.front, shots.table].filter(Boolean);
  if (!images.length) return scanMessage('Bitte zuerst mindestens ein Foto aufnehmen.');
  el.disabled = true;
  scanMessage('Fotos werden gelesen …', true);
  try {
    const { draft } = await api('products/read', 'POST', { images }, { timeout: MODEL_MS });
    productForm({ ...draft, ean: shotsEan }, { photo: shots.front, onSaved: then, onCancel: cancel });
  } catch (e) {
    el.disabled = false;
    if (e.offline) throw e;
    scanMessage(e.message);
  }
});

on('productByHand', () => productForm({ ean: shotsEan, name: '', source: 'manual' }, { photo: shots.front, onSaved: then, onCancel: cancel }));

// --- Product form -------------------------------------------------------------------------------
// p: a saved product (has id) or a draft. photo: base64 JPEG to store as its picture.
// onSaved(product): instead of going back to the products page; onCancel(): "Abbrechen".
let editing = null;

export function productForm(p, { photo = null, onSaved = null, onCancel = null } = {}) {
  then = onSaved;
  cancel = onCancel;
  editing = { id: p.id || null, store: p.store, image_url: p.image_url || null, source: p.source || 'manual', portions: p.portions || [], photo };
  const img = photo ? `data:image/jpeg;base64,${photo}` : p.image || p.image_url;
  const field = (id, label, value, attrs = '') => html`<label>${label}<input id="${id}" value="${value ?? ''}" ${attrs}></label>`;
  const decimal = (id, label, value) => field(id, label, value == null ? '' : num(value), html`inputmode="decimal" autocomplete="off"`);
  const from = !p.id && { openfoodfacts: 'Von Open Food Facts', photo: 'Von den Fotos gelesen', estimate: 'Typische Werte, vom Modell geschätzt' }[p.source];
  const extras = p.id ? hooks.formExtras(p) : { note: '', actions: '' };
  openDialog(html`
    <h3>${p.id ? 'Produkt bearbeiten' : 'Neues Produkt'}</h3>
    ${from ? html`<p class="notice">${icon('idea')}<span>${from}. Bitte prüfen${p.source === 'estimate' ? '' : ' und mit der Packung vergleichen'}.</span></p>` : ''}
    <div class="photo">
      <div id="pimg">${img ? html`<img src="${img}" alt="">` : placeholder(p.name || '?')}</div>
      <label class="btn secondary">${icon('camera')}Foto<input type="file" accept="image/*" capture="environment" hidden data-change="productPhoto"></label>
    </div>
    ${field('pn', 'Name', p.name, html`maxlength="200" placeholder="z. B. Frischkäse light"`)}
    <div class="two">${field('pb', 'Marke', p.brand, html`maxlength="200"`)}${field('pq2', 'Füllmenge', p.quantity, html`maxlength="200" placeholder="200 g"`)}</div>
    <div class="two">${decimal('ppg', 'Packung (g)', p.package_grams)}${decimal('pps', '1 Stück (g)', p.piece_grams)}</div>
    ${field('pe', 'EAN', p.ean, html`inputmode="numeric" autocomplete="off"`)}
    <h4>Nährwerte pro 100 g</h4>
    <div class="grid2">${NUTRIENTS.map(([k, label]) => decimal('pv-' + k, label, p[k]))}</div>
    <h4>Portionen</h4>
    <div id="pp">${portionRows()}</div>
    <button class="chip" data-act="addPortion">${icon('plus')}Portion</button>
    ${extras.note}
    ${p.id && extras.actions ? html`<div class="row-actions">${extras.actions}</div>` : ''}
    <div class="actions sticky">
      <p class="err" id="pm" role="status"></p>
      ${p.id ? html`<button class="btn danger" data-act="deleteProduct" data-id="${p.id}" data-store="${p.store || ''}" data-name="${p.name}">${icon('delete')}Löschen</button>` : ''}
      <button class="btn secondary" data-act="productCancel">Abbrechen</button>
      <button class="btn" data-act="saveProduct">${then && !p.id ? 'Speichern und weiter' : 'Speichern'}</button>
    </div>`);
}

// Portion sizes ("Scheibe = 40 g"): name and grams per row.
const portionRows = () => html`${editing.portions.map((x, i) => html`
  <div class="input-row portion"><input id="pon-${i}" value="${x.name}" placeholder="z. B. Scheibe" maxlength="200" aria-label="Portion">
    <input id="pog-${i}" value="${x.grams == null ? '' : num(x.grams)}" inputmode="decimal" placeholder="g" aria-label="Gramm">
    <button class="icon-btn" data-act="removePortion" data-i="${i}" aria-label="Portion entfernen">${icon('close')}</button></div>`)}`;

function readPortions() {
  editing.portions = editing.portions.map((_, i) => ({ name: $('#pon-' + i).value.trim(), grams: decimalValue('pog-' + i) }));
}
on('addPortion', () => {
  readPortions();
  editing.portions.push({ name: '', grams: null });
  $('#pp').innerHTML = String(portionRows());
  $('#pon-' + (editing.portions.length - 1)).focus();
});
on('removePortion', (el) => {
  readPortions();
  editing.portions.splice(Number(el.dataset.i), 1);
  $('#pp').innerHTML = String(portionRows());
});

on('productPhoto', async (el) => {
  const file = el.files[0];
  el.value = '';
  if (!file) return;
  editing.photo = await toBase64(await shrinkPhoto(file, PHOTO_PX));
  $('#pimg').innerHTML = String(html`<img src="${'data:image/jpeg;base64,' + editing.photo}" alt="">`);
});

// null for an empty field, NaN for something that isn't a number.
const decimalValue = (id) => decimal($('#' + id).value);

function readProduct() {
  readPortions();
  const portions = editing.portions.filter((x) => x.name || x.grams != null);
  const body = {
    name: $('#pn').value.trim(), brand: $('#pb').value.trim() || null, quantity: $('#pq2').value.trim() || null,
    ean: $('#pe').value.replace(/\s/g, '') || null, package_grams: decimalValue('ppg'), piece_grams: decimalValue('pps'),
    portions, source: editing.source,
  };
  for (const [k] of NUTRIENTS) body[k] = decimalValue('pv-' + k);
  if (!body.name) return { error: 'Bitte einen Namen angeben.' };
  if (body.ean && !validEan(body.ean)) return { error: 'Die EAN-Nummer stimmt nicht.' };
  if (portions.some((x) => !x.name || !(x.grams > 0))) return { error: 'Jede Portion braucht einen Namen und Gramm.' };
  if ([...Object.values(body), ...portions.map((x) => x.grams)].some((v) => Number.isNaN(v))) return { error: 'Gewichte und Nährwerte müssen Zahlen sein.' };
  if (editing.photo) body.photo = editing.photo;
  else if (!editing.id && editing.image_url) body.image_url = editing.image_url;
  return { body };
}

on('saveProduct', (el) => once(el, async () => {
  const { body, error } = readProduct();
  if (error) return ($('#pm').textContent = error);
  let saved;
  try {
    saved = await (editing.id ? productRequest(editing, 'PUT', body, { timeout: LOOKUP_MS }) : api('products', 'POST', body, { timeout: LOOKUP_MS }));
  } catch (e) {
    if (e.offline) throw e; // once() enables it again: once back, Speichern works again (review FE-10)
    return ($('#pm').textContent = e.message);
  }
  hooks.saved(saved);
  if (then) return then(saved);
  if (!editing.id && hooks.created) return hooks.created(saved);
  closeDialog();
  toast('Produkt gespeichert');
  return render();
}));

on('deleteProduct', async (el) => {
  if (!(await ask(hooks.deleteQuestion(el.dataset.name), { ok: 'Löschen', danger: true }))) return;
  await productRequest(el.dataset, 'DELETE');
  closeDialog();
  toast('Produkt gelöscht');
  return render();
});

// --- Products page (decision 0083) ----------------------------------------------------------------
// The same page in both apps, opened from ⋮ "Mehr" or Profil. intro: the line on top; top: markup under it
// (a notice); before: markup above the products (the Essensplaner's ingredients without product);
// note(p): the line under a product; empty: the text while there are no own products. The general foods
// (decision 0079) are folded away under their own heading unless asked for or filtered; general(p) says
// which ones (the Essensplaner keeps one linked to an ingredient with its own products).
let page = null;
let filter = '';
let showGeneric = false;
export function productListPage({ products, intro, top = '', before = '', note, empty, general = (p) => p.source === 'generic' }) {
  page = { products: [...products].sort((a, b) => a.name.localeCompare(b.name, 'de')), note, empty, general };
  return html`
    <div class="hd"><button class="icon-btn" data-act="back" title="Zurück" aria-label="Zurück">${icon('back')}</button><h2>Produkte</h2></div>
    <p class="row mut">${intro}</p>
    ${top}
    <div class="pad-actions">
      <button class="btn" data-act="scanProduct">${icon('barcode')}Produkt scannen</button>
      <button class="btn secondary" data-act="newProduct">${icon('plus')}Von Hand</button>
    </div>
    ${before}
    ${products.length > 6 ? html`<div class="search">${icon('search')}<input enterkeyhint="search" id="pq" type="search" aria-label="Produkte filtern" placeholder="Produkte filtern …" value="${filter}" data-input="filterProducts"></div>` : ''}
    <div id="pl">${productRows()}</div>`;
}

const productRow = (p) => html`
  <button class="row product" data-act="editProduct" data-id="${p.id}" data-store="${p.store || ''}">
    ${productThumb(p)}
    <span>${productLabel(p)}<small class="note">${page.note(p)}</small></span>
  </button>`;

function productRows() {
  const { products, empty, general } = page;
  const q = filter.trim().toLowerCase();
  if (q) {
    const shown = products.filter((p) => `${p.name} ${p.brand || ''}`.toLowerCase().includes(q));
    return shown.length ? html`<div class="list">${shown.map(productRow)}</div>` : html`<p class="empty">Kein Produkt gefunden.</p>`;
  }
  const own = products.filter((p) => !general(p));
  const generic = products.filter(general);
  return html`
    ${generic.length ? html`<h4>Eigene Produkte</h4>` : ''}
    ${own.length ? html`<div class="list">${own.map(productRow)}</div>` : html`<p class="empty">${empty}</p>`}
    ${generic.length ? html`
      <h4>Allgemeine Lebensmittel</h4>
      <div class="list"><button class="row product" data-act="toggleGeneric" aria-expanded="${showGeneric}">${icon('food')}
        <span>${showGeneric ? 'Weniger anzeigen' : `${generic.length} Lebensmittel ohne Strichcode`}<small class="note">Obst, Gemüse, Brot, Fleisch und mehr · Werte: Bundeslebensmittelschlüssel 4.0, Max Rubner-Institut (CC BY 4.0)</small></span>${showGeneric ? '' : icon('next')}</button>
      ${showGeneric ? generic.map(productRow) : ''}</div>` : ''}`;
}
on('toggleGeneric', () => {
  showGeneric = !showGeneric;
  $('#pl').innerHTML = String(productRows());
});
on('filterProducts', (el) => {
  filter = el.value;
  $('#pl').innerHTML = String(productRows());
});

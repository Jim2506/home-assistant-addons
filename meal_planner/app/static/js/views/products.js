// Products (decision 0034): the household's own products with their values per 100 g, found by
// scanning the barcode (Open Food Facts) or read from photos of the package, and linked to recipe
// ingredients, so recipes count with the Frischkäse light that is really bought.
// Opened from the collections overview; the recipe view opens the link dialog of an ingredient.
import { api } from '../api.js';
import { $, ask, closeDialog, on, openDialog, registerView, render, toast } from '../core.js';
import { html, num, placeholder } from '../format.js';
import { trackerLinked } from '../eaten.js';
import { icon } from '../icons.js';
import { shrinkPhoto, toBase64 } from '../photos.js';

const LOOKUP_MS = 20000; // Open Food Facts
const MODEL_MS = 90000; // reading photos with the model
const PHOTO_PX = 1600;
const NUTRIENTS = [
  ['kcal', 'kcal'], ['protein', 'Eiweiß (g)'], ['carbs', 'Kohlenhydrate (g)'], ['fat', 'Fett (g)'],
  ['sugar', 'davon Zucker (g)'], ['saturated_fat', 'gesättigte Fetts. (g)'], ['fiber', 'Ballaststoffe (g)'], ['salt', 'Salz (g)'],
];
const BARCODE_FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];

let products = [];
let filter = '';
// Set while the dialogs were opened for one ingredient of a recipe: the product found or saved is
// linked to it, then after() shows the recipe again. null when opened from the products page.
let target = null;

export const validEan = (code) => {
  if (!/^(\d{8}|\d{12,14})$/.test(code)) return false;
  const digits = [...code].map(Number);
  const check = digits.pop();
  const sum = digits.reverse().reduce((s, d, i) => s + d * (i % 2 === 0 ? 3 : 1), 0);
  return (10 - (sum % 10)) % 10 === check;
};

// --- Products page ------------------------------------------------------------------------------
registerView('prod', async () => {
  target = null;
  const [list, tracker] = await Promise.all([api('products'), trackerLinked()]);
  products = list;
  return html`
    <div class="hd"><button class="icon-btn" data-act="tab" data-tab="rec" title="Zurück" aria-label="Zurück">${icon('back')}</button><h2>Produkte</h2></div>
    <p class="row mut">Eure Produkte mit den Nährwerten von der Packung. Mit einer Zutat verknüpft, rechnen die Rezepte mit diesen Werten statt mit allgemeinen Schätzungen.</p>
    ${tracker ? html`<p class="notice">${icon('nutrition')}<span>Die Produkte liegen im Ernährungstagebuch: Änderungen hier gelten auch dort, und dort gescannte Produkte stehen hier zur Auswahl.</span></p>` : ''}
    <div class="pad-actions"><button class="btn" data-act="scanProduct">${icon('barcode')}Produkt scannen</button></div>
    ${products.length > 6 ? html`<div class="search">${icon('search')}<input enterkeyhint="search" id="pq" type="search" aria-label="Produkte filtern" placeholder="Produkte filtern …" value="${filter}" data-input="filterProducts"></div>` : ''}
    <div id="pl">${productRows()}</div>`;
}, 'rec');

const kcalText = (p) => (p.kcal == null ? 'ohne Nährwerte' : `${num(p.kcal)} kcal / 100 g`);
const productThumb = (p) => (p.image ? html`<img src="${p.image}" alt="" loading="lazy">` : placeholder(p.name));

function productRows() {
  if (!products.length) return html`<p class="empty">Noch keine Produkte. Scanne den Strichcode eines Produkts, das ihr oft kauft, z. B. Frischkäse oder Hackfleisch.</p>`;
  const q = filter.trim().toLowerCase();
  const shown = q ? products.filter((p) => `${p.name} ${p.brand || ''}`.toLowerCase().includes(q)) : products;
  if (!shown.length) return html`<p class="empty">Kein Produkt gefunden.</p>`;
  return html`<div class="list">${shown.map((p) => html`
    <button class="row product" data-act="editProduct" data-id="${p.id}">
      ${productThumb(p)}
      <span>${p.name}${p.brand ? html` <small>${p.brand}</small>` : ''}
        <small class="note">${kcalText(p)} · ${p.ingredients.length ? `für ${p.ingredients.join(', ')}` : 'mit keiner Zutat verknüpft'}</small></span>
    </button>`)}</div>`;
}

on('filterProducts', (el) => {
  filter = el.value;
  $('#pl').innerHTML = String(productRows());
});

on('editProduct', async (el) => productForm(await api('products/' + el.dataset.id)));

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

export async function scanDialog(forIngredient = null) {
  target = forIngredient;
  const detector = await barcodeDetector();
  const live = !!(detector && navigator.mediaDevices?.getUserMedia);
  openDialog(html`
    <h3>${target ? html`Produkt für „${target.name}“` : 'Produkt scannen'}</h3>
    ${live ? html`<div class="scan" id="scan"><video id="sv" playsinline muted></video><span class="scan-line"></span></div>
      <p class="mut small-print" id="sh">Strichcode vor die Kamera halten.</p>` : ''}
    <label class="btn secondary">${icon('camera')}${live ? 'Foto vom Strichcode' : 'Strichcode fotografieren'}
      <input type="file" accept="image/*" capture="environment" hidden data-change="barcodePhoto"></label>
    <label>EAN-Nummer (unter dem Strichcode)
      <span class="input-row"><input enterkeyhint="done" id="se" inputmode="numeric" autocomplete="off" data-enter="eanEntered">
      <button class="btn secondary" data-act="eanEntered">Suchen</button></span></label>
    <p class="err" id="sm" role="status"></p>
    <button class="chip" data-act="productWithoutCode">${icon('camera')}Kein Strichcode? Packung fotografieren</button>
    <div class="actions">
      <button class="btn secondary" data-act="${target ? 'backToRecipe' : 'closeDialog'}">Abbrechen</button>
    </div>`);
  if (live) startCamera(detector).catch(() => {
    $('#scan')?.remove();
    const hint = $('#sh');
    if (hint) hint.textContent = 'Die Kamera ist nicht freigegeben. Foto aufnehmen oder Nummer eintippen.';
  });
}
on('scanProduct', () => scanDialog());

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

const scanMessage = (text) => { const m = $('#sm'); if (m) m.textContent = text; };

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
  scanMessage('Strichcode wird gelesen …');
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
  if (!validEan(ean)) return scanMessage('Die Nummer stimmt nicht. Bitte die Ziffern unter dem Strichcode prüfen (8 oder 13 Stellen).');
  return found(ean);
});

async function found(ean) {
  stopCamera();
  scanMessage('');
  const hint = $('#sh');
  if (hint) hint.textContent = `${ean} wird gesucht …`;
  let res;
  try {
    res = await api('products/lookup?ean=' + ean, 'GET', undefined, { timeout: LOOKUP_MS });
  } catch (e) {
    if (e.status === 404) return photoDialog(ean);
    if (e.offline) throw e;
    return scanMessage(e.message);
  }
  if (res.product && target) return linkTo(res.product);
  return productForm(res.product || res.draft);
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
  scanMessage('Fotos werden gelesen …');
  try {
    const { draft } = await api('products/read', 'POST', { images }, { timeout: MODEL_MS });
    productForm({ ...draft, ean: shotsEan }, shots.front);
  } catch (e) {
    if (e.offline) throw e;
    el.disabled = false;
    scanMessage(e.message);
  }
});

on('productByHand', () => productForm({ ean: shotsEan, name: '', source: 'manual' }, shots.front));

// --- Product form -------------------------------------------------------------------------------
// p: a saved product (has id) or a draft. photo: base64 JPEG to store as its picture.
let editing = null;

function productForm(p, photo = null) {
  editing = { id: p.id || null, image_url: p.image_url || null, source: p.source || 'manual', portions: p.portions || [], photo };
  const img = photo ? `data:image/jpeg;base64,${photo}` : p.image || p.image_url;
  const field = (id, label, value, attrs = '') => html`<label>${label}<input id="${id}" value="${value ?? ''}" ${attrs}></label>`;
  const decimal = (id, label, value) => field(id, label, value == null ? '' : num(value), html`inputmode="decimal" autocomplete="off"`);
  const from = !p.id && { openfoodfacts: 'Von Open Food Facts', photo: 'Von den Fotos gelesen' }[p.source];
  openDialog(html`
    <h3>${p.id ? 'Produkt bearbeiten' : 'Neues Produkt'}</h3>
    ${from ? html`<p class="notice">${icon('idea')}<span>${from}. Bitte mit der Packung vergleichen.</span></p>` : ''}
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
    ${p.id && p.ingredients?.length ? html`<p class="mut small-print">Verknüpft mit: ${p.ingredients.join(', ')}</p>` : ''}
    <p class="err" id="pm" role="status"></p>
    ${p.id ? html`<div class="row-actions">
      <button class="btn secondary" data-act="linkProduct" data-id="${p.id}">${icon('link')}Zutaten verknüpfen</button>
      <button class="btn danger" data-act="deleteProduct" data-id="${p.id}" data-name="${p.name}">${icon('delete')}Löschen</button></div>` : ''}
    <div class="actions sticky">
      <button class="btn secondary" data-act="${target ? 'backToRecipe' : 'closeDialog'}">Abbrechen</button>
      <button class="btn" data-act="saveProduct">Speichern</button>
    </div>`);
}

on('productPhoto', async (el) => {
  const file = el.files[0];
  el.value = '';
  if (!file) return;
  editing.photo = await toBase64(await shrinkPhoto(file, PHOTO_PX));
  $('#pimg').innerHTML = String(html`<img src="${'data:image/jpeg;base64,' + editing.photo}" alt="">`);
});

// null for an empty field, NaN for something that isn't a number.
const decimalValue = (id) => {
  const v = $('#' + id).value.trim().replace(',', '.');
  return v === '' ? null : Number(v);
};

function readProduct() {
  const body = {
    name: $('#pn').value.trim(), brand: $('#pb').value.trim() || null, quantity: $('#pq2').value.trim() || null,
    ean: $('#pe').value.replace(/\s/g, '') || null, package_grams: decimalValue('ppg'), piece_grams: decimalValue('pps'),
    portions: editing.portions, source: editing.source,
  };
  for (const [k] of NUTRIENTS) body[k] = decimalValue('pv-' + k);
  if (!body.name) return { error: 'Bitte einen Namen angeben.' };
  if (body.ean && !validEan(body.ean)) return { error: 'Die EAN-Nummer stimmt nicht.' };
  if (Object.values(body).some((v) => Number.isNaN(v))) return { error: 'Gewichte und Nährwerte müssen Zahlen sein.' };
  if (editing.photo) body.photo = editing.photo;
  else if (!editing.id && editing.image_url) body.image_url = editing.image_url;
  return { body };
}

on('saveProduct', async (el) => {
  const { body, error } = readProduct();
  if (error) return ($('#pm').textContent = error);
  el.disabled = true;
  let saved;
  try {
    saved = await api(editing.id ? 'products/' + editing.id : 'products', editing.id ? 'PUT' : 'POST', body, { timeout: LOOKUP_MS });
  } catch (e) {
    if (e.offline) throw e;
    el.disabled = false;
    return ($('#pm').textContent = e.message);
  }
  if (target) return linkTo(saved);
  if (!editing.id) return linkDialog(saved); // a new product: for which ingredients?
  closeDialog();
  return render();
});

on('deleteProduct', async (el) => {
  if (!(await ask(`„${el.dataset.name}“ löschen? Verknüpfte Zutaten rechnen dann wieder mit allgemeinen Werten.`, { ok: 'Löschen', danger: true }))) return;
  await api('products/' + el.dataset.id, 'DELETE');
  closeDialog();
  toast('Produkt gelöscht');
  return render();
});

// --- Linking ------------------------------------------------------------------------------------
async function linkTo(product) {
  const { name, after } = target;
  await api('ingredients/product', 'PUT', { name, product_id: product.id });
  target = null;
  await after(); // replaces the dialog content, so the snackbar comes after it
  toast(`„${name}“ rechnet jetzt mit ${product.brand ? `${product.brand} ` : ''}${product.name}.`);
}

on('backToRecipe', () => {
  stopCamera();
  const { after } = target;
  target = null;
  return after();
});

// Ingredient names to link a product to: the ones whose words appear in the product name first.
let linking = null; // { product, names: all ingredient names, linked: Set of names }
let linkFilter = '';

async function linkDialog(product) {
  const all = await api('ingredients');
  const words = product.name.toLowerCase().split(/[\s,.-]+/).filter((w) => w.length > 2);
  const score = (n) => words.filter((w) => n.toLowerCase().includes(w) || w.includes(n.toLowerCase())).length;
  linking = {
    product,
    names: all.map((i) => i.name).sort((a, b) => score(b) - score(a) || a.localeCompare(b, 'de')),
    linked: new Set((product.ingredients || []).map((n) => n.toLowerCase())),
  };
  linkFilter = '';
  openDialog(html`
    <h3>Für welche Zutaten?</h3>
    <p class="mut">Rezepte mit diesen Zutaten rechnen dann mit „${product.name}“.</p>
    <div class="search">${icon('search')}<input enterkeyhint="search" type="search" aria-label="Zutaten filtern" placeholder="Zutaten filtern …" data-input="filterLinks"></div>
    <div id="ll">${linkRows()}</div>
    <div class="actions sticky"><button class="btn" data-act="linksDone">Fertig</button></div>`);
}
on('linkProduct', async (el) => linkDialog(await api('products/' + el.dataset.id)));

function linkRows() {
  const q = linkFilter.trim().toLowerCase();
  const shown = linking.names.filter((n) => !q || n.toLowerCase().includes(q)).slice(0, 30);
  if (!shown.length) return html`<p class="empty">Keine Zutat gefunden.</p>`;
  return html`<div class="list">${shown.map((n) => html`
    <label class="row"><input type="checkbox" data-change="toggleLink" data-name="${n}" ${linking.linked.has(n.toLowerCase()) ? html`checked` : ''}><span>${n}</span></label>`)}</div>`;
}
on('filterLinks', (el) => {
  linkFilter = el.value;
  $('#ll').innerHTML = String(linkRows());
});
on('toggleLink', async (el) => {
  const name = el.dataset.name;
  await api('ingredients/product', 'PUT', { name, product_id: el.checked ? linking.product.id : null });
  linking.linked[el.checked ? 'add' : 'delete'](name.toLowerCase());
});
on('linksDone', () => {
  closeDialog();
  return render();
});

// --- From a recipe: the product of one ingredient ----------------------------------------------
// after(): shows the recipe again (with the new values).
export async function ingredientProductDialog(name, current, after) {
  target = { name, after };
  const own = await api('products');
  openDialog(html`
    <h3>${name}</h3>
    <p class="mut">${current ? 'Die Rezepte rechnen mit diesem Produkt:' : 'Mit welchem Produkt rechnen? Ohne Produkt werden allgemeine Werte geschätzt.'}</p>
    ${current ? html`<div class="list"><div class="row product">${productThumb(current)}
      <span>${current.name}${current.brand ? html` <small>${current.brand}</small>` : ''}</span>
      <button class="btn secondary" data-act="unlinkIngredient">Lösen</button></div></div>` : ''}
    <div class="pad-actions"><button class="btn" data-act="scanForIngredient">${icon('barcode')}Produkt scannen</button></div>
    ${own.filter((p) => p.id !== current?.id).length ? html`
      <h4>Eigene Produkte</h4>
      <div class="list">${own.filter((p) => p.id !== current?.id).map((p) => html`
        <button class="row product" data-act="pickProduct" data-id="${p.id}">${productThumb(p)}
          <span>${p.name}${p.brand ? html` <small>${p.brand}</small>` : ''}<small class="note">${kcalText(p)}</small></span></button>`)}</div>` : ''}
    <div class="actions"><button class="btn secondary" data-act="backToRecipe">Zurück</button></div>`);
}
on('scanForIngredient', () => scanDialog(target));
on('pickProduct', async (el) => linkTo(await api('products/' + el.dataset.id)));
on('unlinkIngredient', async () => {
  const { name, after } = target;
  await api('ingredients/product', 'PUT', { name, product_id: null });
  target = null;
  return after();
});

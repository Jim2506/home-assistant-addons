// The recipe editors of both add-ons are built from these parts (decision 0076), so they look and work the
// same: the photo, the ingredient rows and the buttons under them. Shared and byte-identical
// (tests/test_shared.py). Each app keeps its own data and saving; the parts only make the markup, with the
// app's action names, and the app reads the fields back by row (data-i) and class.
import { html, num, placeholder } from './format.js';
import { icon } from './icons.js';

// The photo: a preview only when there is one (no stand-in tile), "Foto" and "Entfernen".
// src: URL of the picture or null. pick, drop: the app's data-change and data-act names.
export const photoField = (src, { pick, drop }) => html`
  <div class="photo">
    ${src ? html`<img class="photo-preview" src="${src}" alt="">` : ''}
    <label class="btn secondary">${icon('camera')}Foto<input type="file" accept="image/*" hidden data-change="${pick}"></label>
    ${src ? html`<button class="btn danger" data-act="${drop}">${icon('delete')}Entfernen</button>` : ''}
  </div>`;

// One ingredient row. n: its number (data-i on the row and on its controls). image: the product's
// picture, else the first letter of title. label: markup of a product's name; without, a name field
// (class "in", value name). amount: number or null. units: [[value, label]] for the unit select (class
// "iu"), selected unit; none: after the amount comes extra (markup), e.g. "× kcal" of an item without
// product. note: the line under the name (class "note", the app updates it). more: markup under the
// row, e.g. the Essensplaner's variant, preparation and category. acts: { input, remove } action names.
export function ingredientRow({ n, image = null, title = '', label = null, name = '', namePlaceholder = 'Zutat',
  amount = null, units = null, unit = '', extra = '', note = '', more = '', acts }) {
  const input = acts.input ? html`data-input="${acts.input}"` : '';
  return html`
  <div class="row ingredient" data-i="${n}">
    ${image ? html`<img src="${image}" alt="">` : placeholder(title || name || '?')}
    <span class="ing-main">
      ${label ?? html`<input class="in" value="${name}" placeholder="${namePlaceholder}" aria-label="Zutat" maxlength="200" autocomplete="off" data-i="${n}" ${input}>`}
      <small class="note">${note}</small>
      <span class="input-row">
        <input class="ia" inputmode="decimal" autocomplete="off" value="${amount == null ? '' : num(amount)}" placeholder="Menge" aria-label="Menge" data-i="${n}" ${input}>
        ${units ? html`<select class="iu" aria-label="Einheit" data-i="${n}" ${acts.input ? html`data-change="${acts.input}"` : ''}>${units.map(([v, l]) => html`
          <option value="${v}" ${v === unit ? html`selected` : ''}>${l}</option>`)}</select>` : ''}${extra}
      </span>
      ${more}
    </span>
    <button class="icon-btn" data-act="${acts.remove}" data-i="${n}" aria-label="${(label ? title : name) || 'Zutat'} entfernen" title="Entfernen">${icon('close')}</button>
  </div>`;
}

// The buttons under the rows: [act, icon, label] each.
export const ingredientActions = (buttons) => html`<div class="ing-actions">${buttons.map(([act, ic, label]) => html`
  <button class="btn secondary" data-act="${act}">${icon(ic)}${label}</button>`)}</div>`;

// The field of a row: '' when it isn't there.
export const rowField = (row, cls) => row.querySelector('.' + cls)?.value.trim() ?? '';
// A typed number ("1,5" too): null when empty, NaN when it isn't one.
export const decimal = (v) => {
  const t = String(v ?? '').trim().replace(',', '.');
  return t === '' ? null : Number(t);
};

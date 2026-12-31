// Escaping, the html template tag, and German formatting helpers.
import { icon } from './icons.js';

// ' too, so an attribute in single quotes is safe as well (review FE-19).
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

// Markup that is already safe. html`` returns it, and html`` does not escape it again.
class Safe {
  constructor(s) { this.s = s; }
  toString() { return this.s; }
}
export const raw = (s) => new Safe(s);
const encode = (v) => (v == null || v === false ? '' : v instanceof Safe ? v.s : Array.isArray(v) ? v.map(encode).join('') : esc(v));

// Template tag: every interpolated value is escaped unless it is itself html`` (or raw()).
// Arrays are joined, null/undefined/false render as nothing.
export const html = (strings, ...values) => raw(strings.reduce((out, s, i) => out + encode(values[i - 1]) + s));

// Dates
export const iso = (d) => d.toLocaleDateString('sv-SE'); // YYYY-MM-DD in local time
export const monday = (d) => {
  d = new Date(d);
  d.setHours(12); // noon: immune to DST shifts
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d;
};
export const addDays = (d, n) => {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
};
export const dayShort = (isoDay) => new Date(isoDay + 'T12:00').toLocaleDateString('de-DE', { weekday: 'short', day: 'numeric', month: 'numeric' });

// Amounts: 1500 g -> "1,5 kg", null -> "n.B." (nach Belieben)
export const fmt = (a, u) => {
  if (a == null) return 'n.B.';
  if ((u === 'g' || u === 'ml') && a >= 1000) {
    a /= 1000;
    u = u === 'g' ? 'kg' : 'l';
  }
  return (Math.round(a * 10) / 10).toString().replace('.', ',') + (u ? ' ' + u : '');
};
export const num = (a) => (a == null ? '' : String(a).replace('.', ','));
// A typed number, German or not: "1,5" and "1.5" -> 1.5; "1.500" and "12.345,6" -> 1500 and 12345.6 (a "." before
// exactly three digits, after a first group without leading 0, separates thousands); '' -> null; anything else -> NaN.
export const decimal = (v) => {
  let t = String(v ?? '').trim();
  if (/^-?[1-9]\d{0,2}(\.\d{3})+(,\d*)?$/.test(t)) t = t.replace(/\./g, '');
  t = t.replace(',', '.');
  return t === '' ? null : Number(t);
};
// An amount: decimal(), and also "1/2" -> 0.5.
export const parseAmount = (v) => {
  const f = String(v ?? '').trim().match(/^(\d+)\s*\/\s*(\d+)$/);
  return f ? f[1] / f[2] : decimal(v);
};

// Minutes: 75 -> "1 Std. 15 Min." (decision 0033)
export const minutes = (m) => {
  const h = Math.floor(m / 60);
  const rest = m % 60;
  return [h ? `${h} Std.` : '', rest || !h ? `${rest} Min.` : ''].filter(Boolean).join(' ');
};
// Working plus cooking time of a recipe's facts, null if neither is known.
export const totalMinutes = (f) => (f && (f.prep_minutes != null || f.cook_minutes != null) ? (f.prep_minutes || 0) + (f.cook_minutes || 0) : null);
export const recipeCount = (n) => `${n} ${n === 1 ? 'Rezept' : 'Rezepte'}`;
// Recipe picture, or a placeholder in a color derived from the title with its first letter.
const hue = (s) => [...s].reduce((h, c) => (h * 31 + c.codePointAt(0)) % 360, 7);
export const placeholder = (title, cls = 'ph') => {
  const letter = [...(title || '').trim()][0]?.toUpperCase();
  return html`<div class="${cls}" style="--ph-hue: ${hue(title || '')}" aria-hidden="true">${letter || icon('food')}</div>`;
};
// How names are compared, as the server's name_key (decision 0063): case, spaces around and ß/ss don't count.
export const nameKey = (name) => String(name ?? '').trim().toLowerCase().replaceAll('ß', 'ss');
export const thumb = (t, title) => (t ? html`<img src="${t}" loading="lazy" alt="">` : placeholder(title));
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// --- Dates and numbers, mostly for the tracker (format.js is shared, decision 0076) ---------------
// Entry IDs are made here (decision 0038). crypto.randomUUID() needs a secure context, which HA over
// plain http isn't; getRandomValues() works everywhere.
export const newId = () => {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; // version 4
  b[8] = (b[8] & 0x3f) | 0x80; // variant
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
};
export const nowTime = () => new Date().toTimeString().slice(0, 5); // "08:05", local time
export const today = () => iso(new Date());
// The meals of a day, the same words in both apps (decision 0083): the tracker's slots, the planner's meals.
export const SLOTS = [['morning', 'Frühstück'], ['noon', 'Mittag'], ['evening', 'Abend']];
export const slotName = (s) => Object.fromEntries(SLOTS)[s];
// The slot a time falls into, with the person's slot times (from /api/diary or /api/profile).
export const slotAt = (time, { noon_from: noon, evening_from: evening }) => (time >= evening ? 'evening' : time >= noon ? 'noon' : 'morning');
export const round = (v) => (v == null ? null : Math.round(v));
// Whole number with German thousands separator: 1850.4 -> "1.850"; -0.3 -> "0", not "-0" (BUG-103); null -> "–"
export const int = (v) => (v == null ? '–' : (Math.round(v) || 0).toLocaleString('de-DE'));
export const grams = (v) => (v == null ? '–' : `${num(Math.round(v * 10) / 10)} g`);
// "Heute", "Gestern", "Morgen" or "Mo., 21.12."
export const dayLabel = (isoDay) => {
  const diff = Math.round((new Date(isoDay + 'T12:00') - new Date(today() + 'T12:00')) / 864e5);
  return { 0: 'Heute', '-1': 'Gestern', 1: 'Morgen' }[diff] || new Date(isoDay + 'T12:00').toLocaleDateString('de-DE', { weekday: 'short', day: 'numeric', month: 'numeric' });
};

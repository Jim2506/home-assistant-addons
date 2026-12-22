// Dialogs, the in-app question, the snackbar and the action dispatcher (decisions 0012, 0020).
// The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).
import { html } from './format.js';

export const $ = (s) => document.querySelector(s);

// --- Back gesture (review UX-4) ---------------------------------------------------------
// Every open sheet, question and subpage has one history entry (same URL) that knows how many layers
// were open with it, so the phone's back gesture (Companion app, browser) closes the innermost one
// instead of leaving the app; a popstate closes layers until as many are open as its entry says.
// One closed in the app takes its entry off with history.back(), which lands later: its popstate is
// skipped, and entries for layers opened meanwhile are pushed only once it has landed (owed), or after
// SETTLE_MS if a browser merged two of them into one popstate.
const layers = [];
const SETTLE_MS = 1000;
let backs = 0; // history.back() calls that haven't landed yet
let owed = 0; // the newest layers, whose entries wait for them
let settle = null;
function pushOwed() {
  clearTimeout(settle);
  backs = 0;
  for (; owed; owed--) history.pushState({ layers: layers.length - owed + 1 }, '');
}
export function pushLayer(close) {
  const layer = { close };
  layers.push(layer);
  if (backs) owed++;
  else history.pushState({ layers: layers.length }, '');
  return layer;
}
export function dropLayer(layer) {
  const i = layers.indexOf(layer);
  if (i < 0) return; // closed by the back gesture: its entry is gone already
  layers.splice(i, 1);
  if (owed) {
    owed--; // one entry fewer to push
    return;
  }
  backs++;
  history.back();
  clearTimeout(settle);
  settle = setTimeout(pushOwed, SETTLE_MS);
}
window.addEventListener('popstate', (event) => {
  if (backs) {
    if (--backs === 0) pushOwed();
    return;
  }
  const open = event.state?.layers ?? 0;
  while (layers.length > open) layers.pop().close();
});

// Subpages (a collection, Zutaten, Produkte, KI-Nutzung …): root is true on a page of the
// navigation, back() returns there. Called by render() for every page shown.
let pageLayer = null;
export function pageShown(root, back) {
  if (!root && !pageLayer) {
    pageLayer = pushLayer(() => {
      pageLayer = null;
      back();
    });
  } else if (root && pageLayer) {
    const l = pageLayer;
    pageLayer = null;
    dropLayer(l);
  }
}

// --- Dialog ---------------------------------------------------------------------------
// The first heading names the dialog for screen readers; a new dialog starts on its heading (or
// on an [autofocus] field) rather than on its first button (review FE-6).
function nameAfterHeading(d, id) {
  const h = d.querySelector('h1, h2, h3');
  if (!h) return d.removeAttribute('aria-labelledby');
  h.id ||= id;
  d.setAttribute('aria-labelledby', h.id);
  return h;
}

// cls: a class for the dialog, e.g. 'cooking' for the full-screen cooking mode.
let dlgLayer = null;
export function openDialog(markup, { cls = '' } = {}) {
  const d = $('#dlg');
  d.className = cls;
  d.innerHTML = String(markup);
  const heading = nameAfterHeading(d, 'dlg-title');
  if (d.open) return;
  d.showModal();
  if (heading && !d.querySelector('[autofocus]')) {
    heading.tabIndex = -1;
    heading.focus();
  }
  if (!d.dataset.layered) { // once: any close (button, Escape, code) takes the entry off
    d.dataset.layered = '1';
    d.addEventListener('close', () => {
      const l = dlgLayer;
      dlgLayer = null;
      if (l) dropLayer(l);
    });
  }
  dlgLayer = pushLayer(() => d.close());
}
export const closeDialog = () => $('#dlg').close();

// In-app confirmation instead of confirm() (which looks foreign and is blocked in some webviews).
// Resolves true for the confirm button, false for cancel, Escape or the backdrop.
export function ask(message, { ok = 'OK', danger = false } = {}) {
  const d = $('#ask');
  d.innerHTML = String(html`
    <p id="ask-text">${message}</p>
    <div class="actions">
      <button class="btn secondary" value="">Abbrechen</button>
      <button class="btn ${danger ? 'destructive' : ''}" value="ok">${ok}</button>
    </div>`);
  return new Promise((resolve) => {
    d.onclick = (e) => {
      const b = e.target.closest('button');
      if (b && !b.closest('#toast')) d.close(b.value);
      else if (e.target === d) d.close(''); // backdrop
    };
    let layer = null;
    d.onclose = () => {
      if (layer) dropLayer(layer);
      layer = null;
      resolve(d.returnValue === 'ok');
    };
    d.returnValue = '';
    d.setAttribute('aria-labelledby', 'ask-text');
    d.showModal();
    layer = pushLayer(() => { layer = null; d.close(''); });
    d.querySelector('[value=ok]').focus();
  });
}

// Snackbar above the navigation, e.g. "Entfernt · Rückgängig". A new one replaces the old one.
// A popover, so it shows above an open modal dialog. Everything outside a modal dialog is inert,
// so while one is open the snackbar is moved into it (and closes with it).
// The element is kept here: replacing a dialog's content may remove it from the page.
let toastTimer, toastEl;
export function toast(message, { action, run, ms = 5000 } = {}) {
  const t = (toastEl ||= $('#toast'));
  clearTimeout(toastTimer);
  if (t.matches(':popover-open')) t.hidePopover();
  ([...document.querySelectorAll('dialog[open]')].pop() || document.body).append(t); // #ask is after #dlg
  t.innerHTML = String(html`<span>${message}</span>${action ? html`<button>${action}</button>` : ''}`);
  t.showPopover();
  const hide = () => { if (t.matches(':popover-open')) t.hidePopover(); };
  if (action) t.querySelector('button').onclick = () => { hide(); Promise.resolve().then(run).catch(report); };
  toastTimer = setTimeout(hide, ms);
}

// --- Actions --------------------------------------------------------------------------
// Markup declares behaviour with data attributes instead of inline handlers (ES modules
// have no globals): data-act (click), data-change, data-input, data-enter (Enter key),
// data-toggle (<details>). The handler gets the element (arguments in el.dataset) and the event.
// The innermost element with the attribute wins, so a button inside a clickable card
// doesn't also trigger the card. A card with role="button" and data-enter opens with Enter or
// Space like a button (review FE-5); keys on a control inside it stay that control's.
const actions = {};
export const on = (name, fn) => {
  if (actions[name]) throw new Error(`action ${name} registered twice`);
  actions[name] = fn;
};

// Runs fn with the button disabled: a second tap while the first one's request runs does nothing, so a
// slow answer can't plan, copy or record something twice (review 2026-12-22 FE-4).
export async function once(el, fn) {
  if (el.disabled) return undefined;
  el.disabled = true;
  try {
    return await fn();
  } finally {
    el.disabled = false;
  }
}

function report(e) {
  console.error(e);
  toast(e.message, { ms: 8000 });
}

function dispatch(attr) {
  return (event) => {
    const space = event.key === ' ';
    if (attr === 'enter' && event.key !== 'Enter' && !space) return;
    const el = event.target.closest?.(`[data-${attr}]`);
    if (!el) return;
    if (attr === 'enter') {
      if (event.target.closest('[data-enter], button, a, input, select, textarea') !== el) return;
      if (space && el.getAttribute('role') !== 'button') return;
      if (space) event.preventDefault(); // no scrolling
    }
    const fn = actions[el.dataset[attr]];
    if (!fn) return report(new Error(`unknown action ${el.dataset[attr]}`));
    Promise.resolve()
      .then(() => fn(el, event))
      .catch(report);
  };
}

export function installActions() {
  document.addEventListener('click', dispatch('act'));
  document.addEventListener('change', dispatch('change'));
  document.addEventListener('input', dispatch('input'));
  document.addEventListener('keydown', dispatch('enter'));
  document.addEventListener('toggle', dispatch('toggle'), true); // toggle doesn't bubble
  window.addEventListener('unhandledrejection', (e) => report(e.reason));
}

on('closeDialog', closeDialog);

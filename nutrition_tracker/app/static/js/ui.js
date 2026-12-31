// Dialogs, the in-app question, the snackbar, the action dispatcher (decisions 0012, 0020), the page
// renderer and the parts both apps build their screens from (decision 0083).
// The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).
import { html } from './format.js';
import { icon } from './icons.js';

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
// navigation, back() returns there. Called by render() for every page shown. The back arrow of a
// subpage (data-act="back") does the same as the back gesture.
let pageLayer = null;
let pageBack = null;
export function pageShown(root, back) {
  pageBack = root ? null : back;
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

// The focus went with the old content (BUG-124). The same sheet drawn again (its title says so) gives it back to the
// control that had it (e.g. "Weiter", a field being typed in); another sheet starts as a newly opened one. Without
// scrolling: the sheet stays where it was, so a button tapped again is still under the finger. A field keeps its cursor.
const titleOf = (d) => d.querySelector('h1, h2, h3')?.textContent;
// Rows have controls of the same name, told apart by their arguments or the number in their id. That can be the row's index,
// which is another row's after a removal, and a second Enter would remove that one too: so it only counts as the same control
// if the sheet has the same ones of that name as before.
const controlName = (el) => (el.id ? `#${el.id.replace(/\d+$/, '')}`
  : el.dataset.act && `${el.dataset.act} ${el.getAttribute('aria-label') || el.textContent.trim()}`);
const controlArgs = (el) => el.id || JSON.stringify(el.dataset);
const namesakes = (d, name) => [...d.querySelectorAll('[id], [data-act]')].filter((el) => controlName(el) === name);
function focusIn(d) {
  const el = document.activeElement;
  const name = d.contains(el) && controlName(el);
  return { title: titleOf(d), name, arg: name && controlArgs(el), args: name ? namesakes(d, name).map(controlArgs) : [], cursor: cursorOf(el) };
}
function sameControl(d, { title, name, arg, args }) {
  if (!name || title !== titleOf(d) || args.filter((a) => a === arg).length !== 1) return null;
  const now = namesakes(d, name);
  return String(now.map(controlArgs)) === String(args) ? now[args.indexOf(arg)] : null;
}
function refocus(d, heading, before) {
  if (document.activeElement !== document.body) return; // it is in a question on top
  const same = sameControl(d, before);
  if (heading) heading.tabIndex = -1;
  for (const el of [same, d.querySelector('[autofocus]'), heading, d.querySelector('button')]) {
    el?.focus?.({ preventScroll: true });
    if (el && document.activeElement === el) return el === same ? putCursor(el, before.cursor) : undefined;
  }
}
// Where the person was in a text field; other controls have no selection (null). If its text changed with the redraw: behind
// what was in front of it, or else before what came after it (so the end stays the end).
const cursorOf = ({ value, selectionStart: start, selectionEnd: end, scrollTop }) => (start == null ? null : { value, start, end, scrollTop });
function putCursor(el, cursor) {
  if (!cursor || el.selectionStart == null) return;
  const { value, start, end, scrollTop } = cursor;
  const moved = el.value.startsWith(value.slice(0, start)) ? 0 : el.value.length - value.length;
  const at = (n) => Math.max(0, Math.min(n + moved, el.value.length));
  el.setSelectionRange(at(start), at(end));
  el.scrollTop = scrollTop;
}

// cls: a class for the dialog, e.g. 'cooking' for the full-screen cooking mode.
let dlgLayer = null;
export function openDialog(markup, { cls = '' } = {}) {
  const d = $('#dlg');
  d.className = cls;
  const keepToast = toastShows();
  const redrawn = d.open;
  const before = focusIn(d);
  d.innerHTML = String(markup);
  const heading = nameAfterHeading(d, 'dlg-title');
  if (!redrawn) d.showModal();
  watchSizes();
  if (keepToast) placeToast();
  if (redrawn) return refocus(d, heading, before);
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
// Resolves true for the confirm button, false for cancel, Escape or the backdrop. A question asked while
// another is open replaces it, and the first one counts as cancelled (review FE-15).
let asked = null; // the open question: { resolve, layer }
export function ask(message, { ok = 'OK', danger = false } = {}) {
  const d = $('#ask');
  const keepToast = toastShows();
  d.innerHTML = String(html`
    <p id="ask-text">${message}</p>
    <div class="actions">
      <button class="btn secondary" value="">Abbrechen</button>
      <button class="btn ${danger ? 'destructive' : ''}" value="ok">${ok}</button>
    </div>`);
  return new Promise((resolve) => {
    const before = asked;
    asked = { resolve, layer: before?.layer ?? null };
    before?.resolve(false);
    d.onclick = (e) => {
      const b = e.target.closest('button');
      if (b && !b.closest('#toast')) d.close(b.value);
      else if (e.target === d) d.close(''); // backdrop
    };
    d.onclose = () => {
      const q = asked;
      asked = null;
      if (q?.layer) dropLayer(q.layer);
      q?.resolve(d.returnValue === 'ok');
    };
    d.returnValue = '';
    d.setAttribute('aria-labelledby', 'ask-text');
    if (!d.open) {
      d.showModal();
      asked.layer = pushLayer(() => {
        if (asked) asked.layer = null;
        d.close('');
      });
    }
    watchSizes();
    if (keepToast) placeToast();
    d.querySelector('[value=ok]').focus();
  });
}

// Snackbar above the navigation, e.g. "Entfernt · Rückgängig". A new one replaces the old one.
// A popover, so it shows above an open modal dialog. Everything outside a modal dialog is inert,
// so the snackbar sits in the topmost one: it moves in when a sheet or question opens and out again when it closes,
// for the rest of its time (BUG-100).
// The element is kept here: replacing a dialog's content may remove it from the page.
let toastTimer, toastEl;
const toastShows = () => !!toastEl?.matches(':popover-open');
// Where it can be seen and tapped. What opens a dialog or replaces its content asks toastShows() before and calls this
// after it, so the toast stays for its time (BUG-079, BUG-101).
function placeToast() {
  const host = [...document.querySelectorAll('dialog[open]')].pop() || document.body; // #ask is after #dlg
  if (!toastShows() || toastEl.parentNode !== host) {
    host.append(toastEl); // closes the popover if it was open
    toastEl.showPopover();
  }
  keepClear();
}
document.addEventListener('close', () => { if (toastShows()) placeToast(); }, true); // of a dialog; it doesn't bubble

// The buttons of a sheet stay free: a toast that would lie over a row of them sits above it (BUG-141). Their height
// varies (they wrap, and a sticky bar can hold an error line), so it is measured, again whenever something moves.
const GAP = 12; // px, as between the toast and the navigation (#toast in base.css)
function keepClear() {
  if (!toastShows()) return;
  toastEl.style.bottom = '';
  const bars = toastEl.closest('dialog')?.querySelectorAll('.actions') || [];
  for (const bar of [...bars].reverse()) { // from the bottom up: a sheet may have two rows
    const [place, row] = [toastEl.getBoundingClientRect(), bar.getBoundingClientRect()];
    const lift = Math.min(place.bottom - row.top + GAP, place.top - GAP); // never off the top of the screen
    if (lift > 0 && place.top < row.bottom) toastEl.style.bottom = `${parseFloat(getComputedStyle(toastEl).bottom) + lift}px`;
  }
}
// A sticky bar covers the lower end of its sheet: base.css keeps a focused field above it with its height (BUG-166).
function measureBar() {
  document.querySelectorAll('dialog[open]').forEach((d) => {
    d.style.setProperty('--bar-h', `${d.querySelector('.actions.sticky')?.offsetHeight ?? 0}px`);
  });
}
const sizes = new ResizeObserver(() => { measureBar(); keepClear(); });
function watchSizes() {
  sizes.disconnect(); // what a dialog had before
  document.querySelectorAll('dialog[open], dialog[open] > *').forEach((el) => sizes.observe(el));
  measureBar();
}
window.addEventListener('resize', keepClear);
document.addEventListener('scroll', keepClear, { capture: true, passive: true }); // of a sheet; it doesn't bubble

// Resolves once the toast that shows now goes: true when its time was up or its button tapped, false when another one took
// its place (BUG-121).
let whenGone = [];
export const toastGone = () => (toastShows() ? new Promise((resolve) => whenGone.push(resolve)) : Promise.resolve(true));
function gone(byItself) {
  whenGone.forEach((resolve) => resolve(byItself));
  whenGone = [];
}

export function toast(message, { action, run, ms = 5000 } = {}) {
  const t = (toastEl ||= $('#toast'));
  clearTimeout(toastTimer);
  gone(false);
  if (toastShows()) t.hidePopover();
  t.innerHTML = String(html`<span>${message}</span>${action ? html`<button>${action}</button>` : ''}`);
  placeToast();
  const hide = () => { if (toastShows()) t.hidePopover(); gone(true); };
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

// The spinner of something in progress, at the size of an icon and in the text's color (feature 0006).
export const spinner = () => html`<span class="spinner small" aria-hidden="true"></span>`;

// Runs fn with the button disabled: a second tap while the first one's request runs does nothing, so a
// slow answer can't plan, copy or record something twice (review 2026-12-22 FE-4). One that takes longer
// than a page may (LOADING_MS) shows that it works (feature 0006): busy (el, or the element the person
// sees, e.g. the label of a file input) gets aria-busy and a spinner in its icon's place (at the end of a
// row), and screen readers hear "Lädt …".
export async function once(el, fn, { busy = el } = {}) {
  if (el.disabled) return undefined;
  if (taps.has(el)) ran = taps.get(el);
  el.disabled = true;
  const timer = setTimeout(() => showBusy(busy), LOADING_MS);
  try {
    return await fn();
  } catch (e) {
    if (ran?.el === el) ran = null; // it can be tried again at once
    throw e;
  } finally {
    clearTimeout(timer);
    el.disabled = false;
    hideBusy(busy);
  }
}

// With a quick answer the page or sheet is drawn again before the second tap of a double tap, which then hits the new
// button (BUG-139). It is ignored if the action is the same and the arguments or the place on the screen too (a chip
// may have other arguments after its action). Only for actions that run through once(), so plus, minus and ticks
// can be tapped as fast as one likes. Another action in between, or an error, and the same one runs again at once.
const DOUBLE_TAP_MS = 400;
const SAME_PLACE = 24; // px
const taps = new WeakMap(); // element -> its last tap
let ran = null; // the last tap whose action ran through once()
function secondTap(el, event) {
  const tap = { el, args: JSON.stringify(el.dataset), x: event.clientX, y: event.clientY, pointer: event.detail > 0, at: event.timeStamp };
  const again = ran && !ran.el.isConnected && tap.at - ran.at < DOUBLE_TAP_MS && el.dataset.act === ran.el.dataset.act
    && (tap.args === ran.args || (tap.pointer && ran.pointer && Math.hypot(tap.x - ran.x, tap.y - ran.y) < SAME_PLACE));
  if (again) return true;
  taps.set(el, tap);
  if (el !== ran?.el) ran = null; // until this one runs through once()
  return false;
}

const busySpinners = new Map(); // element -> its spinner, while busy
let busyStatus = null; // the one status region that says "Lädt …" while anything is busy

function showBusy(el) {
  if (busySpinners.has(el)) return;
  const s = document.createElement('span');
  s.className = 'spinner small';
  s.setAttribute('aria-hidden', 'true');
  const firstIcon = [...el.children].find((c) => c.classList.contains('i'));
  if (el.classList.contains('row')) el.append(s);
  else if (firstIcon) firstIcon.before(s);
  else el.prepend(s);
  el.setAttribute('aria-busy', 'true');
  busySpinners.set(el, s);
  if (!busyStatus) {
    busyStatus = document.createElement('div');
    busyStatus.className = 'sr-only';
    busyStatus.setAttribute('role', 'status');
  }
  // Inside the topmost open dialog, like the toast: outside a modal dialog it is inert, and screen readers
  // wouldn't hear it (the slow actions run in sheets).
  const host = [...document.querySelectorAll('dialog[open]')].pop() || document.body;
  if (busyStatus.parentNode !== host) host.append(busyStatus);
  busyStatus.textContent = 'Lädt …';
}

function hideBusy(el) {
  const s = busySpinners.get(el);
  if (!s) return;
  busySpinners.delete(el);
  s.remove();
  el.removeAttribute('aria-busy');
  if (!busySpinners.size && busyStatus) busyStatus.textContent = '';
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
    if (attr === 'act' && secondTap(el, event)) return;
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
on('back', () => pageBack?.());

// --- Pages (decision 0083) ----------------------------------------------------------------
// Views register per tab; render() shows the current one. Renders can overlap (a tab tapped while the
// previous one still loads): only the latest one is shown. The app passes its state and what differs:
// pageOf(): the page shown (a new one starts at the top), isRoot(): a page of the navigation (else a
// subpage, which the back gesture leaves), onBack(): after going back, onTab(): after a tab change, wrap(markup): what
// goes around every page (the tracker's status line), offline(): the page when Home Assistant can't be
// reached.
export const setApp = (markup) => { $('#app').innerHTML = String(markup); };
const LOADING_MS = 300; // a new page that takes longer shows "Lädt …" instead of the old one (decision 0048)
const LOADING = () => html`<div class="loading" role="status"><span class="spinner"></span>Lädt …</div>`;
const ERROR_STATE = (e) => html`<div class="error-state" role="alert"><h2>Das hat nicht geklappt</h2><p>${e.message}</p>
  <button class="btn" data-act="reload">${icon('refresh')}Neu laden</button></div>`;
// A page that needs Home Assistant, offline: what still works, with a way out (extra: buttons before "Neu laden").
export const offlineNotice = (text, extra = '') => html`<h2>Keine Verbindung</h2><div class="off">${icon('offline')}<span>${text}</span></div>
  <div class="actions offline-actions">${extra}<button class="btn secondary" data-act="reload">${icon('refresh')}Neu laden</button></div>`;

export function createRenderer({ state, pageOf = () => state.tab, isRoot = () => true, onBack = () => {}, onTab = () => {}, wrap = (m) => m, offline }) {
  const views = {};
  // navTab: the nav button to highlight, for pages opened from a tab (Produkte → Sammlungen or Profil).
  const registerView = (tab, fn, navTab = tab) => { views[tab] = { fn, navTab }; };
  // The back gesture on a subpage returns to the tab it belongs to (its navTab), else to the tab of the
  // navigation last shown (review UX-4).
  const inNav = (tab) => !!document.querySelector(`nav [data-tab="${tab}"]`);
  let rootTab = state.tab;
  let renderSeq = 0;
  let shownPage = null;

  // unless(): asked again once the page is ready; if it says so, the page isn't shown and render() returns
  // false (a redraw in the background that would take away a field someone started typing in, BUG-055).
  async function render({ unless } = {}) {
    const seq = ++renderSeq;
    const view = views[state.tab];
    const page = pageOf();
    const newPage = page !== shownPage;
    const root = inNav(state.tab) && isRoot();
    if (root) rootTab = state.tab;
    pageShown(root, () => {
      const home = views[state.tab].navTab;
      state.tab = inNav(home) ? home : rootTab;
      onBack();
      render();
    });
    document.querySelectorAll('nav button').forEach((b) => b.classList.toggle('on', b.dataset.tab === view.navTab));
    const loading = newPage && setTimeout(() => { if (seq === renderSeq) setApp(LOADING()); }, LOADING_MS);
    let markup;
    try {
      markup = await view.fn();
    } catch (e) {
      console.error(e);
      markup = e.offline ? offline() : ERROR_STATE(e); // a way out instead of an empty or stale page
    } finally {
      clearTimeout(loading);
    }
    if (seq !== renderSeq) return;
    if (unless?.()) return false;
    setApp(wrap(markup));
    if (newPage) {
      shownPage = page;
      window.scrollTo(0, 0); // a new tab or subpage starts at the top
    }
  }

  on('tab', (el) => {
    state.tab = el.dataset.tab;
    onTab();
    return render();
  });
  on('reload', () => render());
  return { registerView, render };
}

// --- Parts both apps build their screens from (decision 0083) --------------------------------------

// Offline or changes still to send (decision 0041): a line on top of the pages that work offline (the
// tracker's, the Essensplaner's shopping list). offlineText: what happens meanwhile.
export function statusLine({ online, waiting, offlineText }) {
  const changes = waiting === 1 ? '1 Änderung' : `${waiting} Änderungen`;
  if (!online) {
    return html`<div class="off status" role="status">${icon('offline')}<span>Offline. ${offlineText}${waiting ? html` <b>(${changes} ${waiting === 1 ? 'wartet' : 'warten'})</b>` : ''}</span></div>`;
  }
  return waiting ? html`<div class="off status sending" role="status">${icon('pending')}<span>${changes} ${waiting === 1 ? 'wird' : 'werden'} übertragen …</span></div>` : '';
}

// Day or week navigation: ‹ the period ›. The relative word bold ("Heute", "Diese Woche"), the date under it,
// both open a date picker; home: { act, label } of a link back to today, when another period is shown.
// prev, next: { act, n, label }; value: the date of the picker; pick: its data-change.
export const periodNav = ({ label, sub, value, pick, prev, next, home = null }) => html`
  <div class="periodnav">
    <button class="icon-btn" data-act="${prev.act}" data-n="${prev.n}" title="${prev.label}" aria-label="${prev.label}">${icon('prev')}</button>
    <div class="period">
      <label class="period-pick"><b>${label}</b><small>${sub}</small>
        <input type="date" value="${value}" data-change="${pick}" aria-label="Datum wählen"></label>
      ${home ? html`<button class="link" data-act="${home.act}">${home.label}</button>` : ''}
    </div>
    <button class="icon-btn" data-act="${next.act}" data-n="${next.n}" title="${next.label}" aria-label="${next.label}">${icon('next')}</button>
  </div>`;

// One of a few, as chips in a row with the chosen one pressed (tabs of a sheet, a period, a kind).
// items: [{ value, label, icon, disabled }]; act gets the value in data-value.
export const segmented = (items, { act, selected, label }) => html`
  <div class="chip-row" role="group" aria-label="${label}">${items.map((x) => {
    const on = String(x.value) === String(selected);
    return html`<button class="chip ${on ? 'on' : ''}" aria-pressed="${on}" data-act="${act}" data-value="${x.value}"
      ${x.disabled ? html`disabled` : ''}>${x.icon ? icon(x.icon) : ''}${x.label}</button>`;
  })}</div>`;
// Presses el in its row without drawing anything again (a sheet keeps what was typed).
export function choose(el) {
  el.parentElement.querySelectorAll('.chip').forEach((b) => {
    b.classList.toggle('on', b === el);
    b.setAttribute('aria-pressed', String(b === el));
  });
}

// A row of a menu (⋮ "Mehr", Profil): icon, label with a line under it, a chevron. attrs: its data-act and data.
export const menuRow = ({ attrs, ic, label, note = '' }) => html`
  <button class="row" ${attrs}>${icon(ic)}<span>${label}${note ? html`<small>${note}</small>` : ''}</span>${icon('next')}</button>`;

// The top of a sheet: lead (a picture, a back button), the title, the app's buttons, and ✕ to close.
export const sheetHeader = ({ title, lead = '', actions = '', close = true }) => html`
  <div class="dlg-hd">${lead}<h3>${title}</h3>${actions}${close
    ? html`<button class="icon-btn" data-act="closeDialog" title="Schließen" aria-label="Schließen">${icon('close')}</button>` : ''}</div>`;

// Floating button for the main "create" of a page (Rezept hinzufügen, Mahlzeit eintragen). It always stays
// in place, also while the page scrolls (decision 0092); the page gets room for it at the end.
export const fab = ({ act, label }) => html`<button class="fab" data-act="${act}"
  title="${label}" aria-label="${label}">${icon('plus')}</button>`;

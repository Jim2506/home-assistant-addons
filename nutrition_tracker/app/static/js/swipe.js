// A left swipe on a row runs its action: data-swipe="<action>" on the row (feature 0003, decision 0094). It is a
// shortcut only; the row's tap and keys stay as they are (decision 0058). The rule is the Kochmodus step swipe's
// (60 px, mostly horizontal; Essensplaner cook.js): the first 10 px decide the direction, a vertical move
// leaves the touch to the page's scrolling, a left move drags the row over a delete layer, and the row goes past
// 40 % of its width (at least 60 px). The click a browser may send after the drag is dropped, so a row doesn't
// open behind its swipe. Nothing here knows the tracker: install(run, under) gets the function that runs an action
// and the constant markup of the layer behind a dragged row.
const DECIDE_PX = 10;
const MIN_PX = 60;
const SHARE = 0.4;
const BACK_MS = 200;

let drag = null; // { row, x, y, dx, dy, locked: null | 'x' | 'y', layer }
let dropClick = 0; // until this time, a click is the drag's, not a tap

// true from a touch on a swipe row until it ends: a background redraw waits (it would take the row away).
export const swiping = () => !!drag;

const blocked = () => document.querySelector('#dlg[open], #ask[open]');

let underMarkup = '';

function layerFor(row) {
  const layer = document.createElement('div');
  layer.className = 'swipe-under';
  layer.setAttribute('aria-hidden', 'true');
  layer.innerHTML = underMarkup;
  layer.style.top = `${row.offsetTop}px`;
  layer.style.height = `${row.offsetHeight}px`;
  row.parentElement.append(layer);
  return layer;
}

function settle(row, layer) {
  row.style.transition = `transform ${BACK_MS}ms ease-out`;
  row.style.transform = '';
  setTimeout(() => {
    row.style.transition = '';
    row.classList.remove('swiping');
    layer?.remove();
  }, BACK_MS + 20);
}

// A render that was already under way when the finger came down (a load, a sync) replaces the row in the middle
// of the drag: carry on with the same row of the new page (its action and data-id), else let go.
function reattach() {
  if (!drag || drag.row.isConnected) return;
  const { swipe, id } = drag.row.dataset;
  const row = id && [...document.querySelectorAll('[data-swipe]')].find((r) => r.dataset.swipe === swipe && r.dataset.id === id);
  if (!row) { drag = null; return; }
  drag.row = row;
  if (drag.locked !== 'x') return;
  row.classList.add('swiping');
  drag.layer = layerFor(row);
  row.style.transform = `translateX(${Math.min(0, drag.dx)}px)`;
}

export function install(run, under = '') {
  underMarkup = String(under);
  const app = document.querySelector('#app');
  if (app) new MutationObserver(reattach).observe(app, { childList: true });
  document.addEventListener('touchstart', (e) => {
    const row = e.touches.length === 1 && e.target.closest?.('[data-swipe]');
    if (!row || blocked()) { drag = null; return; }
    drag = { row, x: e.touches[0].clientX, y: e.touches[0].clientY, dx: 0, dy: 0, locked: null, layer: null };
  }, { passive: true });

  document.addEventListener('touchmove', (e) => {
    reattach();
    if (!drag || drag.locked === 'y') return;
    const t = e.touches[0];
    drag.dx = t.clientX - drag.x;
    drag.dy = t.clientY - drag.y;
    if (!drag.locked) {
      if (Math.max(Math.abs(drag.dx), Math.abs(drag.dy)) < DECIDE_PX) return;
      if (drag.dx >= 0 || Math.abs(drag.dy) >= Math.abs(drag.dx)) { drag.locked = 'y'; return; }
      drag.locked = 'x';
      drag.row.classList.add('swiping');
      drag.layer = layerFor(drag.row);
    }
    drag.row.style.transform = `translateX(${Math.min(0, drag.dx)}px)`;
  }, { passive: true });

  const end = (e, cancelled) => {
    reattach();
    const d = drag;
    drag = null;
    if (!d || d.locked !== 'x') return;
    dropClick = Date.now() + 400;
    const t = e.changedTouches[0];
    const dx = t ? t.clientX - d.x : d.dx;
    const dy = t ? t.clientY - d.y : d.dy;
    const far = -dx >= Math.max(MIN_PX, d.row.offsetWidth * SHARE) && Math.abs(dy) < -dx / 2;
    if (cancelled || !far || !d.row.isConnected) return settle(d.row, d.layer);
    run(d.row.dataset.swipe, d.row, e);
    return undefined;
  };
  document.addEventListener('touchend', (e) => end(e, false), { passive: true });
  document.addEventListener('touchcancel', (e) => end(e, true), { passive: true });

  window.addEventListener('click', (e) => {
    if (Date.now() > dropClick) return;
    dropClick = 0;
    e.preventDefault();
    e.stopPropagation();
  }, true);
}

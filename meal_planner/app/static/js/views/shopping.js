// Shopping list tab: renders cache + pending queue, syncs in the background (decision 0010).
import { api } from '../api.js';
import { $, closeDialog, on, openDialog, registerView, render, setApp, state, statusLine, toast } from '../core.js';
import { dayShort, fmt, html, nameKey, num, parseAmount, recipeCount, sleep } from '../format.js';
import { icon } from '../icons.js';
import * as list from '../shopping-store.js';
import { combineAmounts } from '../units.js';
import { checkDialog } from './check.js';

// A queued change the server refused (or that kept failing) is gone: say so, as the tracker does.
const dropped = new Set(); // their ids
list.onDropped((op, e) => {
  dropped.add(op.id);
  toast(`Nicht gespeichert${op.name ? ` („${op.name}“)` : ''}: ${e.message}`, { ms: 8000 });
});
const FULL = 'Der Speicher auf dem Handy ist voll:'; // what is changed offline is only in this page (BUG-130)

const POLL_MS = 5000;
let shownSig = '';
let shownTicked = new Set(); // itemKey of what is drawn as ticked
const itemKey = (i) => JSON.stringify([i.name, i.unit ?? null]);

// Don't redraw while another tab is shown, the app is hidden, a dialog is open or a tick waits for its moment
// (the row would lose its tick and flicker, review FE-14). Typing in "Artikel hinzufügen" goes on: see drawAround().
const busy = () => state.tab !== 'shop' || document.hidden || $('#dlg').open || checking.size > 0;

async function refresh() {
  await list.sync();
  if (!busy() && list.current().sig !== shownSig) drawAround();
}
const refreshQuietly = () => refresh().catch((e) => console.warn(e));

// Tab switch: wait briefly for fresh data, otherwise show the cache and let the sync update it.
registerView('shop', async () => {
  const syncing = refresh();
  await Promise.race([syncing, sleep(list.hasCache() ? 1500 : 8000)]);
  return build();
});

// What is being typed in "Artikel hinzufügen" survives a redraw: a server request can take seconds (BUG-054).
let typing = null;

// After a redraw: the focus and the caret back in "Artikel hinzufügen" if it had them, so the keyboard stays open.
function restoreTyping() {
  const field = $('#n');
  if (field && typing?.focused) {
    field.focus();
    field.setSelectionRange(typing.start, typing.end);
  }
}

const rowBoxes = () => new Map([...document.querySelectorAll('#app label.row')]
  .map((r) => [r.querySelector('input').dataset.name, r.getBoundingClientRect()]));

// Draws the list around "Artikel hinzufügen": the field stays the same element, so the phone's keyboard, the word being
// typed and the caret stay as they are (BUG-193). What came or went above the screen doesn't move the rows on it, except
// at the top of the page, where new items should show.
function drawAround() {
  const bar = $('#n')?.closest('.bar');
  if (!bar) return setApp(build());
  const page = document.createElement('template');
  page.innerHTML = String(build());
  page.content.querySelector('.bar').remove();
  const before = window.scrollY > 0 ? [...rowBoxes()].filter(([, r]) => r.bottom > 0 && r.top < window.innerHeight) : [];
  while (bar.previousSibling) bar.previousSibling.remove();
  bar.before(page.content);
  const after = rowBoxes();
  const moved = before.filter(([name]) => after.has(name)).map(([name, r]) => after.get(name).top - r.top);
  // the least any of them moved: one may have gone to "Erledigt"
  if (moved.length) window.scrollBy(0, moved.reduce((a, b) => (Math.abs(b) < Math.abs(a) ? b : a)));
  return undefined;
}

function build() {
  const field = $('#n');
  typing = field && { value: field.value, start: field.selectionStart, end: field.selectionEnd, focused: document.activeElement === field };
  const { data, sig } = list.current();
  const { items, recipes } = data;
  const pantry = data.pantry || []; // older cached lists have none
  const onList = new Set(items.map((i) => nameKey(i.name)));
  const frequent = (data.frequent || []).filter((n) => !onList.has(nameKey(n))); // also hides offline adds
  const pending = list.queue().length;
  shownSig = sig;
  shownTicked = new Set(items.filter((i) => i.checked).map(itemKey));

  // A row whose tick waits for its moment keeps it when the list is drawn again (another tick was sent).
  const itemRow = (g) => {
    const ticking = checking.has(JSON.stringify(g.keys));
    return html`
    <label class="row ${g.checked ? 'done' : ''} ${ticking ? 'checking' : ''}">
      <input type="checkbox" data-change="checkItem" data-keys="${JSON.stringify(g.keys)}" data-name="${g.name}" ${g.checked || ticking ? html`checked` : ''}>
      <span>${g.name}${g.pending ? html` <small class="mut pending" title="noch nicht übertragen">${icon('pending')}</small>` : ''}${g.note ? html`<small class="note">${g.note}</small>` : ''}${g.product ? html`
        <small class="product-name">${icon('product')}${productName(g.product)}</small>` : ''}</span>
      <button class="q" data-act="editItem" data-name="${g.name}" aria-label="${g.name} ändern">${g.quantity || icon('edit')}</button>
    </label>`;
  };
  const groups = groupItems(items);
  const open = groups.filter((g) => !g.checked);
  const done = groups.filter((g) => g.checked);
  const waiting = open.filter((g) => g.waiting);
  const sorted = open.filter((g) => !g.waiting);
  const categories = [...new Set(sorted.map((i) => i.category))]; // server sorts in store order

  return html`
    ${statusLine({ online: list.isOnline(), waiting: pending, offlineText: list.anyOnlyHere()
      ? `Die Liste zeigt den letzten Stand. ${FULL} Neue Änderungen bleiben nur, bis die App geschlossen wird.`
      : 'Die Liste zeigt den letzten Stand; Änderungen werden auf dem Handy gespeichert.' })}
    <div class="hd"><h2>Einkaufsliste</h2>${open.length ? html`<button class="icon-btn" data-act="shareList" title="Liste teilen" aria-label="Liste teilen">${icon('share')}</button>` : ''}</div>
    ${recipes.length ? html`
      <details class="list" ${state.recipesOpen ? html`open` : ''} data-toggle="toggleListRecipes">
        <summary>Für ${recipeCount(recipes.length)}</summary>
        ${recipes.map((r) => html`<div class="row list-recipe">
          <button class="pick" data-act="editListRecipe" data-id="${r.id}" title="Zutaten auswählen">${r.title}${r.day ? html`<small class="mut">${dayShort(r.day)}</small>` : ''}<small class="link-text">${
            r.excluded?.length ? `${r.excluded.length === 1 ? '1 Zutat' : `${r.excluded.length} Zutaten`} weggelassen` : 'Zutaten auswählen'}</small></button>
          <span class="stepper" role="group" aria-label="Portionen für ${r.title}">
            <button class="icon-btn" data-act="listServings" data-id="${r.id}" data-delta="-1" ${r.servings <= 1 ? html`disabled` : ''}
              title="Weniger Portionen" aria-label="Weniger Portionen">${icon('minus')}</button>
            <b>${r.servings}</b>
            <button class="icon-btn" data-act="listServings" data-id="${r.id}" data-delta="1" ${r.servings >= 100 ? html`disabled` : ''}
              title="Mehr Portionen" aria-label="Mehr Portionen">${icon('plus')}</button>
          </span>
          <button class="icon-btn" data-act="unlistRecipe" data-id="${r.id}" title="Von der Liste nehmen" aria-label="Von der Liste nehmen">${icon('close')}</button></div>`)}
      </details>` : ''}
    ${items.length ? '' : html`<p class="empty">Die Liste ist leer. Rezepte kommen im Planer über den Einkaufswagen dazu.</p>`}
    ${pantry.length ? html`<p class="notice">${icon('pantry')}<span>Vorrat prüfen: ${pantry.join(', ')}</span></p>` : ''}
    ${waiting.length ? html`<h4>Noch nicht einsortiert</h4><p class="mut small-print">Kommt in ein paar Minuten in die passende Kategorie.</p>
      <div class="list">${waiting.map(itemRow)}</div>` : ''}
    ${categories.map((c) => html`<h4>${c}</h4><div class="list">${sorted.filter((i) => i.category === c).map(itemRow)}</div>`)}
    ${done.length ? html`<h4>Erledigt <button class="icon-btn" data-act="clearChecked" title="Erledigte entfernen" aria-label="Erledigte entfernen">${icon('delete')}</button></h4>
      <div class="list">${done.map(itemRow)}</div>` : ''}
    ${frequent.length ? html`<div class="frequent">${icon('history')}${frequent.map((n) => html`
      <button class="chip" data-act="addFrequent" data-name="${n}" aria-label="${n} hinzufügen">${n}</button>`)}</div>` : ''}
    ${recipes.length || items.length ? html`<button class="btn danger block" data-act="clearList">${icon('delete')}Liste leeren</button>` : ''}
    <div class="bar"><input id="n" value="${typing?.value || ''}" placeholder="Artikel hinzufügen …" aria-label="Artikel hinzufügen" autocapitalize="sentences" enterkeyhint="done" data-enter="addItem"><button class="btn round" data-act="addItem" title="Hinzufügen" aria-label="Hinzufügen">${icon('plus')}</button></div>`;
}

// "Liste teilen" (decision 0064): what is still to buy as plain text, by category, for someone without
// Home Assistant. The phone's share sheet where there is one, else the clipboard.
const productName = (p) => (p.brand ? `${p.brand} ${p.name}` : p.name);

export function listText(items) {
  const open = groupItems(items).filter((g) => !g.checked);
  const categories = [...new Set(open.map((g) => g.category))];
  return ['Einkaufsliste', ...categories.flatMap((c) => ['', c, ...open.filter((g) => g.category === c)
    .map((g) => `• ${g.name}${g.note ? ` (${g.note})` : ''}${g.quantity ? ` – ${g.quantity}` : ''}${g.product ? ` · ${productName(g.product)}` : ''}`)])].join('\n');
}
on('shareList', async () => {
  const text = listText(list.current().data.items);
  if (navigator.share) {
    try {
      return await navigator.share({ title: 'Einkaufsliste', text });
    } catch (e) {
      if (e.name === 'AbortError') return undefined; // closed the share sheet
    }
  }
  try {
    await navigator.clipboard.writeText(text);
    return toast('Liste kopiert: in eine Nachricht einfügen.');
  } catch {
    return toast('Teilen geht in diesem Browser nicht.');
  }
});

// Items with the same name (case ignored) but different units are one row with one checkbox for
// all of them; spoons are folded into ml, or into g for ingredients with a known weight
// (units.js), otherwise shown as "50 g + 2 EL". The server keeps them apart; a row counts as
// done once all its items are checked.
function groupItems(items) {
  const groups = new Map();
  for (const i of items) {
    const key = nameKey(i.name); // as the server compares names: "Weißwein" and "Weisswein" are one row
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(i);
  }
  return [...groups.values()].map((members) => {
    const lead = members.find((i) => !i.manual) || members[0]; // recipe items carry the real category
    return {
      name: lead.name,
      category: lead.category,
      waiting: members.some((i) => i.category_pending), // added by hand, sorted in a little later (decision 0077)
      members,
      // to_taste: some recipe wants "n.B." of it on top of the amount (decision 0032)
      quantity: [...new Set(combineAmounts(lead.name, [
        ...members.filter((i) => !(i.manual && i.amount == null)),
        ...(members.some((i) => i.to_taste) ? [{ amount: null, unit: null }] : []),
      ]).map((i) => fmt(i.amount, i.unit)).filter(Boolean))].join(' + '),
      keys: members.map((i) => [i.name, i.unit ?? null]),
      checked: members.every((i) => i.checked),
      note: [...new Set(members.flatMap((i) => (i.note ? i.note.split(', ') : [])))].join(', '),
      pending: members.some((i) => i.pending),
      product: members.find((i) => i.product)?.product || null, // the linked product to buy (decision 0066)
    };
  });
}

// Offline-capable changes: show immediately, sync in the background. Returns their ids.
function change(...ops) {
  const ids = ops.map((op) => list.enqueue(op));
  if (state.tab === 'shop') {
    setApp(build());
    restoreTyping(); // a delayed tick can land while the user types in "Artikel hinzufügen" (BUG-060)
  }
  refreshQuietly();
  return ids;
}
// The success toasts in the order of what they are about: one that waited doesn't replace a later one (BUG-108).
let turns = 0;
let shownTurn = 0;
function toastInTurn(turn, message, options) {
  if (turn < shownTurn) return;
  shownTurn = turn;
  toast(message, options);
}
// The success toast of changes (their ids); without options only when they are lost with the page (BUG-130). One that is
// only in the page is tried first, and a refused one keeps its "Nicht gespeichert".
async function toastKept(ids, message, options) {
  const turn = ++turns;
  const onlyHere = () => ids.some(list.onlyHere);
  if (onlyHere() && list.isOnline()) await list.flush();
  if (ids.some((id) => dropped.has(id))) return;
  if (onlyHere()) toastInTurn(turn, `${message}. ${FULL} Die Änderung bleibt nur erhalten, bis die App geschlossen wird.`, { ...options, ms: 8000 });
  else if (options) toastInTurn(turn, message, options);
}
// A checked item stays where it is for a moment before it moves to "Erledigt", so rows don't shift under the
// thumb during fast check-offs; ticking it again meanwhile takes it back without a change (review UX-13).
const CHECK_DELAY_MS = 600;
const UNDO = 'Rückgängig';
const checking = new Map(); // data-keys -> { el, timer }
const checkOps = (el, checked) => JSON.parse(el.dataset.keys).map(([name, unit]) => ({ k: 'check', name, unit, checked }));
// A tick that went through can be taken back from the toast, also a mistap noticed later (decision 0067).
const checkNow = (el) => {
  const checked = el.checked;
  const ids = change(...checkOps(el, checked));
  if (checked) toastKept(ids, `„${el.dataset.name}“ abgehakt`, { action: UNDO, run: () => change(...checkOps(el, false)) });
};
on('checkItem', (el) => {
  const id = el.dataset.keys;
  if (checking.has(id)) {
    clearTimeout(checking.get(id).timer);
    checking.delete(id);
    el.closest('.row')?.classList.remove('checking');
    if (!el.checked) return; // taken back in time: nothing was sent
  }
  if (!el.checked) return checkNow(el);
  el.closest('.row')?.classList.add('checking');
  checking.set(id, { el, timer: setTimeout(() => {
    checking.delete(id);
    checkNow(el);
  }, CHECK_DELAY_MS) });
});
// Send the ticks waiting for their moment at once: leaving the app must not lose them, and a removal takes them along
// and shows its toast after theirs (BUG-108).
const flushChecks = () => {
  for (const [id, { el, timer }] of checking) {
    clearTimeout(timer);
    checking.delete(id);
    checkNow(el);
  }
};
document.addEventListener('visibilitychange', () => { if (document.hidden) flushChecks(); });
addEventListener('pagehide', () => list.leave(flushChecks));
const addByName = (name) => toastKept(change({ k: 'add', name }), `„${name}“ hinzugefügt`);
on('addItem', () => {
  const name = $('#n').value.trim();
  if (!name) return;
  $('#n').value = '';
  addByName(name);
  $('#n')?.focus(); // the keyboard stays open for the next item
});
// "Clear checked" removes what the list shows as ticked, also a tick still waiting for its moment, but nothing another
// phone has ticked or unticked meanwhile (BUG-167). It is kept for undo, which works offline too (decision 0048).
on('clearChecked', () => {
  const ticking = [...checking.keys()].flatMap((keys) => JSON.parse(keys).map(([name, unit]) => itemKey({ name, unit })));
  const shown = new Set([...shownTicked, ...ticking]);
  flushChecks();
  const items = list.current().data.items.filter((i) => i.checked && shown.has(itemKey(i))).map(({ id, pending, ...item }) => item);
  if (!items.length) return change(); // removed or unticked on another phone: draws the newer list
  return toastKept(change({ k: 'clear', items: items.map(({ name, unit }) => ({ name, unit })) }), items.length === 1 ? '1 Artikel entfernt' : `${items.length} Artikel entfernt`, {
    action: UNDO, run: () => change({ k: 'restore', items }),
  });
});
on('addFrequent', (el) => addByName(el.dataset.name));

// An item's quantity and category (decision 0077): the category goes for the name everywhere, also in the
// recipes; a new quantity replaces what the recipes ask for (all units of the row). Needs the server.
let meta = null;
on('editItem', async (el, event) => {
  event?.preventDefault(); // the button sits in the row's label: no tick
  const g = groupItems(list.current().data.items).find((x) => x.name === el.dataset.name);
  if (!g) return undefined;
  try {
    meta ||= await api('meta');
  } catch (e) {
    if (!e.offline) throw e;
    return toast('Dafür ist eine Verbindung zu Home Assistant nötig.');
  }
  const one = g.members.length === 1 && !g.members[0].to_taste ? g.members[0] : null;
  const option = (v, label, selected) => html`<option value="${v}" ${v === selected ? html`selected` : ''}>${label}</option>`;
  editing = { name: g.name, category: g.category, amount: one ? num(one.amount) : '', unit: one?.unit || '' };
  return openDialog(html`
    <h3>${g.name}</h3>
    ${one ? '' : html`<p class="mut">Jetzt: ${g.quantity || 'ohne Menge'}. Eine neue Menge ersetzt alles.</p>`}
    <div class="input-row"><input id="iq" inputmode="decimal" aria-label="Menge" placeholder="Menge" value="${editing.amount}">
      <select id="iun" aria-label="Einheit">${option('', '–', editing.unit)}${meta.units.map((u) => option(u, u, editing.unit))}</select></div>
    <label>Kategorie<select id="icat">${meta.categories.map((c) => option(c, c, g.category))}</select></label>
    ${g.members.some((i) => !i.manual) ? html`<p class="mut small-print">Die Kategorie gilt auch in den Rezepten.</p>` : ''}
    <div class="actions sticky">
      <p class="err" id="iem" role="status"></p>
      <button class="btn secondary" data-act="closeDialog">Abbrechen</button>
      <button class="btn" data-act="saveItem">Speichern</button>
    </div>`);
});
let editing = null;
on('saveItem', async () => {
  const body = { name: editing.name };
  const category = $('#icat').value;
  if (category !== editing.category) body.category = category;
  const typed = $('#iq').value.trim();
  const unit = $('#iun').value;
  if (typed !== editing.amount || unit !== editing.unit) {
    const amount = parseAmount(typed);
    if (Number.isNaN(amount) || amount < 0) return ($('#iem').textContent = 'Die Menge ist keine Zahl.');
    Object.assign(body, { amount, unit: unit || null });
  }
  closeDialog();
  if (Object.keys(body).length > 1) await needsServer(() => api('shopping/item', 'PUT', body));
  return undefined;
});
on('toggleListRecipes', (el) => { state.recipesOpen = el.open; });

// The list is drawn again with the focus and the caret kept in a field being typed in.
async function redraw() {
  await render();
  restoreTyping();
}
// Removing recipes or emptying the list needs the server (the list is rebuilt there).
// Resolves with the server's answer, or undefined without a connection.
async function needsServer(request) {
  try {
    await list.flush();
    const answer = await request();
    await list.fetchList();
    await redraw();
    return answer;
  } catch (e) {
    if (!e.offline) throw e;
    list.markOffline();
    toast('Dafür ist eine Verbindung zu Home Assistant nötig.');
    await redraw(); // the status line says offline, the servings stepper shows the saved count again
  }
}
// Removed recipes and items come back with undo (the delete answers what it removed).
async function removeWithUndo(request, message) {
  flushChecks();
  const removed = await needsServer(request);
  if (!removed) return;
  flushChecks(); // ticked while the server was asked
  const turn = ++turns; // the last toast, so it speaks for a tick only the page has
  if (list.anyOnlyHere() && list.isOnline()) await list.flush();
  const text = list.anyOnlyHere() ? `${message}. ${FULL} Eine Änderung bleibt nur erhalten, bis die App geschlossen wird.` : message;
  toastInTurn(turn, text, { action: UNDO, run: () => needsServer(() => api('shopping/restore', 'POST', removed)) });
}
on('clearList', () => removeWithUndo(() => api('shopping', 'DELETE'), 'Einkaufsliste geleert'));
// Counts from the number shown and updates it at once, so fast taps add up; requests run in order.
let servingsQueue = Promise.resolve();
on('listServings', (el) => {
  const stepper = el.closest('.stepper');
  const shown = stepper.querySelector('b');
  const servings = Math.min(100, Math.max(1, +shown.textContent + +el.dataset.delta));
  shown.textContent = servings;
  const [less, more] = stepper.querySelectorAll('button');
  less.disabled = servings <= 1;
  more.disabled = servings >= 100;
  servingsQueue = servingsQueue.catch(() => {}).then(() => needsServer(() => api('shopping/recipes/' + el.dataset.id, 'PUT', { servings })));  // a failed request doesn't block the next
  return servingsQueue;
});
on('unlistRecipe', (el) => removeWithUndo(() => api('shopping/recipes/' + el.dataset.id, 'DELETE'), 'Von der Liste genommen'));
// Change which ingredients of a recipe on the list are left off (decision 0027).
on('editListRecipe', async (el) => {
  const entry = list.current().data.recipes.find((r) => r.id === +el.dataset.id);
  let recipe;
  try {
    recipe = await api('recipes/' + entry.recipe_id);
  } catch (e) {
    if (!e.offline) throw e;
    return toast('Dafür ist eine Verbindung zu Home Assistant nötig.');
  }
  return checkDialog({
    recipe,
    servings: entry.servings,
    excluded: entry.excluded || [],
    ok: 'Speichern',
    save: async (excluded) => {
      closeDialog();
      await needsServer(() => api('shopping/recipes/' + entry.id, 'PUT', { excluded }));
    },
  });
});

// Keep the list live (several phones) and the queue flushed.
export function startSync() {
  setInterval(() => { if (!busy()) refreshQuietly(); }, POLL_MS);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshQuietly(); });
  window.addEventListener('online', refreshQuietly);
  window.addEventListener('pageshow', (e) => { if (e.persisted) refreshQuietly(); }); // from the back/forward cache
  if (list.queue().length) list.flush(); // changes left over from an earlier session
}

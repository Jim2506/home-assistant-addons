// Shopping list data with offline support (decision 0010). No DOM code here.
//
// The last server state is cached in localStorage. Check-offs, added items, "clear checked" and its
// undo go into a persistent queue: they are applied to the displayed list immediately and replayed
// in order once Home Assistant is reachable. Check-offs are addressed by (name, unit) because
// item ids change on every server-side list rebuild. A sent change goes into the cached list, so it stays shown until
// the list is fetched again, also when the connection drops before (BUG-160).
// With the storage full, the queue comes before the cached list, and what still doesn't fit is kept in the page (BUG-130).
import { api, refused, RETRIES } from './api.js';
import { nameKey, newId, sleep } from './format.js';

const PREFIX = 'meal_planner.';
const parse = (text, fallback) => {
  try {
    return JSON.parse(text) ?? fallback;
  } catch {
    return fallback;
  }
};
const read = (key) => localStorage.getItem(PREFIX + key);
// Returns whether it is in the storage. The browser gives about 5 MB per address, shared with Home Assistant's own
// pages and the Ernährungstagebuch.
const write = (key, value) => {
  const text = JSON.stringify(value);
  try {
    if (read(key) !== text) localStorage.setItem(PREFIX + key, text);
    return true;
  } catch (e) {
    console.warn('Speicher auf dem Handy voll', e);
    return false;
  }
};

let online = true;
let flushing = null;
let sent = 0; // ops sent so far; detects fetches that raced with a send

// --- The list from the server ---
let list = read('shop'); // as this page last had it: another tab may take it out of the storage to make room
let listStored = true; // else the storage has none or an older one
function cachedList() {
  if (listStored) list = read('shop') ?? list;
  return parse(list, null);
}
function keepList(data) {
  list = JSON.stringify(data);
  listStored = write('shop', data);
}

// --- The queue ---
// Each op has an id and the time it was made (at). The queue is what the storage has and what only fits into a page,
// by that time. Open tabs tell each other the latter and what is done, so each of them knows the whole queue, sends
// it in the same order, and none brings back a sent op.
const memory = new Map(); // id -> op that isn't in the storage, or not with its counted tries
const done = new Set(); // ids of ops sent or refused, here or in another tab
const own = new Set(); // ids of the ops made in this page
let tabs = null;
try {
  tabs = new BroadcastChannel(PREFIX + 'queue');
} catch (e) {
  console.warn('Andere Tabs erfahren nichts von dieser Seite', e); // it works on alone
}
const tell = (message) => tabs?.postMessage(message);
const tellWaiting = () => { if (memory.size) tell({ waiting: [...memory.values()] }); };

const writeFirst = (ops) => {
  if (write('queue', ops)) return true;
  cachedList(); // this page keeps it
  localStorage.removeItem(PREFIX + 'shop');
  return write('queue', ops);
};

function storedQueue() {
  const ops = parse(read('queue'), []);
  if (ops.every((op) => op.id)) return ops;
  let at = 0; // queued by the version before, in the order made
  const named = ops.map((op) => ({ ...op, id: op.id || newId(), at: (at = op.at || at + 1) }));
  if (writeFirst(named)) return named;
  localStorage.removeItem(PREFIX + 'queue');
  named.forEach((op) => memory.set(op.id, op));
  return [];
}

export function queue() {
  const ops = new Map(storedQueue().map((op) => [op.id, op]));
  memory.forEach((op, id) => ops.set(id, op));
  return [...ops.values()].filter((op) => !done.has(op.id)).sort((a, b) => a.at - b.at || (a.id < b.id ? -1 : 1));
}

// Without room the stored ops stay as they are, except those not in the queue any more.
function keep(ops) {
  let stored = ops;
  if (!writeFirst(ops)) {
    stored = storedQueue().filter((op) => ops.some((o) => o.id === op.id));
    if (!write('queue', stored)) {
      localStorage.removeItem(PREFIX + 'queue');
      stored = [];
    }
  }
  const texts = new Set(stored.map((op) => JSON.stringify(op)));
  memory.clear();
  ops.filter((op) => !texts.has(JSON.stringify(op))).forEach((op) => memory.set(op.id, op));
  tellWaiting();
}

// A sent (or refused) op leaves the queue. stored: whether a tab that reads the list from the storage sees it there.
function finish(op, wasRefused = false) {
  done.add(op.id);
  keep(queue());
  if (!wasRefused) applySent(op);
  tell({ done: op.id, op: wasRefused ? null : op, stored: listStored });
}
function applySent(op) {
  const data = cachedList();
  if (!data) return;
  apply(data, op);
  keepList(data);
}

if (tabs) tabs.onmessage = ({ data }) => {
  if (data.done) {
    done.add(data.done);
    sent++;
    if (memory.delete(data.done)) keep(queue()); // this page may have stored it meanwhile
    if (data.op && !(data.stored && listStored)) applySent(data.op);
  } else if (data.waiting) {
    data.waiting.filter((op) => !done.has(op.id)).forEach((op) => memory.set(op.id, op));
  } else {
    tellWaiting(); // a tab was opened
  }
};
tell({ opened: true });

// Whether the op with this id is lost when the app is closed; anyOnlyHere: whether any is.
export const onlyHere = (id) => memory.has(id) && !storedQueue().some((op) => op.id === id);
export const anyOnlyHere = () => [...memory.keys()].some(onlyHere);
export const isOnline = () => online;
export const markOffline = () => { online = false; };
export const hasCache = () => cachedList() !== null;
let droppedFn = (op, e) => console.warn('Änderung verworfen', op, e);
export const onDropped = (fn) => { droppedFn = fn; };

// The server's name_key (decision 0063): case and ß/ss don't make another item.
const sameItem = (item, op) => nameKey(item.name) === nameKey(op.name) && (item.unit || null) === (op.unit || null);

// Changes the list as the server does. mark: { pending: 1 } while the op waits. A list fetched while an op was on its way
// may already have it: applying it again changes nothing.
function apply(data, op, mark = {}) {
  if (op.k === 'check') {
    data.items.forEach((i) => { if (sameItem(i, op)) i.checked = op.checked ? 1 : 0; });
  } else if (op.k === 'add') {
    if (!mark.pending && data.items.some((i) => !i.checked && sameItem(i, op))) return;
    data.items.push({ id: null, name: op.name, amount: null, unit: null, category: 'Sonstiges', category_pending: 1, checked: 0, manual: 1, ...mark });
  } else if (op.k === 'clear') {
    data.items = data.items.filter((i) => !(i.checked && (!op.items || op.items.some((k) => sameItem(i, k)))));
  } else if (op.k === 'restore') {
    data.items.push(...op.items.filter((r) => !data.items.some((i) => sameItem(i, r))).map((r) => ({ ...r, ...mark })));
  }
}

// Cached list with the pending queue applied. sig changes whenever the visible state does.
export function current() {
  const data = cachedList() || { recipes: [], items: [] };
  const ops = queue();
  ops.forEach((op) => apply(data, op, { pending: 1 }));
  return { data, sig: JSON.stringify([data, online, ops.length, anyOnlyHere()]) };
}

// Queue a change: { k: 'check', name, unit, checked } | { k: 'add', name }
// | { k: 'clear', items } (their name and unit; those ticked go, BUG-167; without items, from the version before: all
// ticked) | { k: 'restore', items } (undo of 'clear': the items it removed, decision 0048). Returns its id.
export function enqueue(op) {
  const ops = queue();
  const id = newId();
  own.add(id);
  keep([...ops, { ...op, id, at: Math.max(Date.now(), (ops.at(-1)?.at ?? 0) + 1) }]);
  return id;
}

// change_id: the server applies a change once, however often it is sent (decision 0103).
const send = (op, request = api) =>
  op.k === 'check' ? request('shopping/check', 'POST', { name: op.name, unit: op.unit, checked: op.checked, change_id: op.id })
    : op.k === 'add' ? request('shopping', 'POST', { name: op.name, change_id: op.id })
      : op.k === 'restore' ? request('shopping/restore', 'POST', { items: op.items, change_id: op.id })
        : op.items ? request('shopping/clear', 'POST', { items: op.items, change_id: op.id })
          : request('shopping/checked', 'DELETE');

// Every tab knows the whole queue: where the browser has Web Locks (only over HTTPS) one sends at a time.
const exclusive = (fn) => (navigator.locks ? navigator.locks.request(PREFIX + 'flush', fn) : fn());
const TELL_MS = 100; // what another tab has just told arrives within it

// Replay the queue in order; stop at the first connection problem or server error (the op stays and is
// tried again with the next flush, at most RETRIES times), drop ops the server refuses.
export function flush() {
  if (flushing) return flushing;
  const run = exclusive(sendWaiting).finally(() => { if (flushing === run) flushing = null; });
  flushing = run;
  return run;
}

// --- The page goes away ---
// A flush often still gets through when a tab is closed, but not always: what waits (for the lock, another tab's word,
// an answer) may not go on, and the browser may break off a request without keepalive. What is stored then goes out in
// its order when the app is opened again; what would be lost with the page goes out at once, with keepalive (BUG-130).
// So do stored ticks if nothing but ticks waits (BUG-138): ahead of another change one could do harm, e.g. a waiting
// "clear" would remove the item, and ahead of an older tick of its item the older one would count in the end. They stay
// queued until their answer, which a page that is gone never sees: they go out again with the next opening, and the
// server knows by their id that they are done (decision 0103).
const LAST_MS = 8000;
const last = new Map(); // id -> promise of its request: a flush that still runs, or the page coming back, doesn't send it again
const lastRequest = async (path, method, body) => {
  const r = await fetch('api/' + path, {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true, signal: AbortSignal.timeout(LAST_MS),
  });
  if (!r.ok) throw new Error(`Fehler im Add-on (${r.status})`);
};
function sendLast() {
  const ops = queue();
  const onlyTicks = ops.every((op) => op.k === 'check');
  const single = (op) => ops.filter((o) => sameItem(o, op)).length === 1;
  ops.filter((op) => own.has(op.id) && !last.has(op.id) && (onlyHere(op.id) || (onlyTicks && single(op))))
    .forEach((op) => last.set(op.id, send(op, lastRequest)
      .then(() => { sent++; finish(op); }, (e) => console.warn(e)) // still queued, should the page come back
      .finally(() => last.delete(op.id))));
}
// changes: makes the page's last changes.
export function leave(changes) {
  changes();
  sendLast();
}

async function sendWaiting() {
  if (memory.size) {
    await sleep(TELL_MS);
    await Promise.all(last.values()); // stored now, one that arrives would go out again with the next opening
    keep(queue()); // the storage may have room again
  }
  for (let op; (op = queue()[0]);) {
    if (last.has(op.id)) { // also of a page left while this runs
      await last.get(op.id);
      continue;
    }
    try {
      await send(op);
      online = true;
      sent++;
    } catch (e) {
      if (e.offline) {
        online = false;
        break;
      }
      if (e.unavailable) { // the add-on answered, a service behind it didn't: keep the op, no try used up
        online = true;
        break;
      }
      const tries = (op.tries || 0) + 1;
      if (!refused(e) && tries < RETRIES) {
        keep(queue().map((o) => (o.id === op.id ? { ...o, tries } : o)));
        break;
      }
      droppedFn(op, e);
      finish(op, true);
      continue;
    }
    finish(op);
  }
  flushing = null; // at once, not when the lock is back: a change made meanwhile is sent by a new flush
}

// Server state into the cache. A response that raced with a sent op is stale: fetch again.
export async function fetchList() {
  const before = sent;
  try {
    const data = await api('shopping');
    if (before !== sent) return fetchList();
    keepList(data);
    online = true;
  } catch (e) {
    if (!e.offline) throw e;
    online = false;
  }
}

export async function sync() {
  await flush();
  await fetchList();
}

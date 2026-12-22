// Shopping list data with offline support (decision 0010). No DOM code here.
//
// The last server state is cached in localStorage. Check-offs, added items, "clear checked" and its
// undo go into a persistent queue: they are applied to the displayed list immediately and replayed
// in order once Home Assistant is reachable. Check-offs are addressed by (name, unit) because
// item ids change on every server-side list rebuild.
import { api, refused, RETRIES } from './api.js';
import { nameKey } from './format.js';

const PREFIX = 'meal_planner.';
const store = {
  get(key, fallback) {
    try {
      return JSON.parse(localStorage.getItem(PREFIX + key)) ?? fallback;
    } catch {
      return fallback;
    }
  },
  set: (key, value) => localStorage.setItem(PREFIX + key, JSON.stringify(value)),
};

let online = true;
let flushing = null;
let sent = 0; // ops sent so far; detects fetches that raced with a send

export const queue = () => store.get('queue', []);
export const isOnline = () => online;
export const markOffline = () => { online = false; };
export const hasCache = () => store.get('shop', null) !== null;
let droppedFn = (op, e) => console.warn('Änderung verworfen', op, e);
export const onDropped = (fn) => { droppedFn = fn; };

// The server's name_key (decision 0063): case and ß/ss don't make another item.
const sameItem = (item, op) => nameKey(item.name) === nameKey(op.name) && (item.unit || null) === (op.unit || null);

// Cached server state with the pending queue applied. sig changes whenever the visible state does.
export function current() {
  const data = structuredClone(store.get('shop', { recipes: [], items: [] }));
  for (const op of queue()) {
    if (op.k === 'check') {
      data.items.forEach((i) => { if (sameItem(i, op)) i.checked = op.checked ? 1 : 0; });
    } else if (op.k === 'add') {
      data.items.push({ id: null, name: op.name, amount: null, unit: null, category: 'Sonstiges', category_pending: 1, checked: 0, manual: 1, pending: 1 });
    } else if (op.k === 'clear') {
      data.items = data.items.filter((i) => !i.checked);
    } else if (op.k === 'restore') {
      data.items.push(...op.items.filter((r) => !data.items.some((i) => sameItem(i, r))).map((r) => ({ ...r, pending: 1 })));
    }
  }
  return { data, sig: JSON.stringify([data, online, queue().length]) };
}

// Queue a change: { k: 'check', name, unit, checked } | { k: 'add', name } | { k: 'clear' }
// | { k: 'restore', items } (undo of 'clear': the items it removed, decision 0048)
export const enqueue = (op) => store.set('queue', [...queue(), op]);

const send = (op) =>
  op.k === 'check' ? api('shopping/check', 'POST', { name: op.name, unit: op.unit, checked: op.checked })
    : op.k === 'add' ? api('shopping', 'POST', { name: op.name })
      : op.k === 'restore' ? api('shopping/restore', 'POST', { items: op.items })
        : api('shopping/checked', 'DELETE');

// Replay the queue in order; stop at the first connection problem or server error (the op stays and is
// tried again with the next flush, at most RETRIES times), drop ops the server refuses.
export function flush() {
  flushing ||= (async () => {
    while (queue().length) {
      const op = queue()[0];
      try {
        await send(op);
        online = true;
        sent++;
      } catch (e) {
        if (e.offline) {
          online = false;
          return;
        }
        if (e.unavailable) { // the add-on answered, a service behind it didn't: keep the op, no try used up
          online = true;
          return;
        }
        const tries = (op.tries || 0) + 1;
        if (!refused(e) && tries < RETRIES) {
          store.set('queue', [{ ...op, tries }, ...queue().slice(1)]);
          return;
        }
        droppedFn(op, e);
      }
      store.set('queue', queue().slice(1));
    }
  })().finally(() => { flushing = null; });
  return flushing;
}

// Server state into the cache. A response that raced with a sent op is stale: fetch again.
export async function fetchList() {
  const before = sent;
  try {
    const data = await api('shopping');
    if (before !== sent) return fetchList();
    store.set('shop', data);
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

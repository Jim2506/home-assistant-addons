// Data on the phone (decision 0041): the person's diary, profile, products, recipes, favourites and
// recent items are kept in localStorage, so the app keeps working in a dead spot. No DOM code here.
//
// - Entries: the server's entries by day (entries[day]) plus a queue of changes. Each queued change has
//   the request to send and its effects on the entries ({set: entry} or {remove: id}); views see the
//   server state with the effects of everything not yet sent. Sums are computed here, so the diary,
//   Übersicht and week strip work the same with and without connection.
// - Other reads (cached()): the last response per path; offline that is shown instead.
// - Barcodes scanned offline that the phone doesn't know are parked with their amount and entered once
//   Home Assistant can look them up.
// Everything is kept per HA user (the key has the person id), as a phone may be shared. Whose phone it is
// the page asks Home Assistant first (review 2026-12-22 SEC-4): until a fresh profile named the person,
// nothing is sent, and a copy is shown only when Home Assistant can't be asked. Each change carries its
// owner, and the cached reads of another person are removed. What was changed before the phone knew anyone goes to the
// first person it gets to know (BUG-132).
// With the storage full, a change comes before the copies, and what still doesn't fit is kept in this page (BUG-105).
import { api, refused, RETRIES } from './api.js';
import { addDays, iso, monday, newId, slotAt, today } from './format.js';

const ROOT = 'nutrition_tracker.';
const KEEP_DAYS = 62; // days of entries kept on the phone (before today)
const FRESH_MS = 1500; // a view waits this long for fresh data when it has a copy
export const NUTRIENTS = ['kcal', 'protein', 'carbs', 'fat', 'saturated_fat', 'sugar', 'fiber', 'salt'];

const NOBODY = 'local'; // no person known on this phone yet; also the id of the person without ingress headers
let person = localStorage.getItem(ROOT + 'person') || NOBODY;
const key = (k, who = person) => `${ROOT}${who}.${k}`;

// --- Storage ------------------------------------------------------------------------------------
// It may be full (BUG-105): the browser gives about 5 MB per address, shared with Home Assistant's own pages and the
// Essensplaner. What doesn't fit is kept in this page, so the app works on until it is closed.
const memory = new Map(); // storage key -> JSON of a copy (cached reads, days) that is missing or older in the storage
const unsaved = new Map(); // storage key -> { items, seen }: the items of a list (queue, parked) as only this page has them
const get = (k, fallback, who = person) => {
  try {
    return JSON.parse(memory.get(key(k, who)) ?? localStorage.getItem(key(k, who))) ?? fallback;
  } catch {
    return fallback;
  }
};
const write = (full, text) => {
  try {
    if (localStorage.getItem(full) !== text) localStorage.setItem(full, text);
    return true;
  } catch (e) {
    console.warn('Speicher auf dem Handy voll', e);
    return false;
  }
};
// A copy of what Home Assistant has; returns whether it is in the storage.
const put = (k, value) => {
  const text = JSON.stringify(value);
  const fits = write(key(k), text);
  if (fits) memory.delete(key(k));
  else memory.set(key(k), text);
  return fits;
};
// What only the phone has comes before the copies: they make room for it, first the cached reads, then the days. This
// page keeps them.
const COPIES = [/^get:/, /^(entries|fetched)$/];
function dropCopies(which) {
  if (confirmed) forgetOthers();
  for (const full of Object.keys(localStorage)) {
    if (!full.startsWith(key('')) || !which.test(full.slice(key('').length))) continue;
    if (!memory.has(full)) memory.set(full, localStorage.getItem(full));
    localStorage.removeItem(full);
  }
}
const writeFirst = (full, text) => write(full, text) || COPIES.some((which) => {
  dropCopies(which);
  return write(full, text);
});

// The lists of what isn't sent yet, as this page sees them: the stored items and those only this page has, in the order
// of their time (at), which is the same in every tab whoever stored what. An item both have carries what either knows
// (a counted try, a waiting undo). One that was stored when this page last wrote (seen: the ids) and isn't any more was
// sent by another tab.
const hasItem = (items, x) => items.some((y) => sameOp(x, y));
const inBoth = (stored, own) => {
  const tries = Math.max(stored.tries || 0, own.tries || 0);
  return { ...stored, ...own, ...(tries && { tries }) }; // only a waiting change has an undo, and it is never taken back
};
// The times of a list. An item an older version stored has none: its place is right after the one before it.
const timesOf = (list, last = 0) => list.map((x) => (last = x.at || last + 1));
function kept(k, who = person) {
  const stored = get(k, [], who);
  const { items, seen } = unsaved.get(key(k, who)) || {};
  if (!items) return stored;
  const all = stored.map((x) => {
    const own = items.find((y) => sameOp(x, y));
    return own ? inBoth(x, own) : x;
  });
  const times = timesOf(all);
  // An own item without a time has no id either (before 0.15.2). With a counted try it doesn't match its stored copy any
  // more, and only the first one waiting is ever tried: it stays the first.
  const own = items.filter((x) => !hasItem(stored, x) && !seen.includes(x.id));
  return [...all.map((x, i) => [times[i], x]), ...own.map((x) => [x.at || 0, x])].sort((a, b) => a[0] - b[0]).map(([, x]) => x);
}
// The time of a new item: later than all this page knows, also when the clock was set back.
const nextTime = (items) => Math.max(Date.now(), ...timesOf(items).map((at) => at + 1));
// Always counts for this page, so a sent change never comes back. Without room the stored items stay as they are,
// except those not in the list any more.
function keep(k, list) {
  const full = key(k);
  unsaved.delete(full);
  const times = timesOf(list);
  const items = list.map((x, i) => (x.at || !x.id ? x : { ...x, at: times[i] })); // without an id only its content tells which it is
  if (writeFirst(full, JSON.stringify(items))) return;
  let stored = get(k, []).filter((x) => hasItem(items, x));
  if (!write(full, JSON.stringify(stored))) {
    localStorage.removeItem(full);
    stored = [];
  }
  const asStored = new Set(stored.map((x) => JSON.stringify(x)));
  unsaved.set(full, { items: items.filter((x) => !asStored.has(JSON.stringify(x))), seen: stored.map((x) => x.id).filter(Boolean) });
}
// Whether the change or parked barcode with this id is lost when the app is closed; anyOnlyHere: whether the storage
// lacks anything of the lists, also an undo that waits with a stored change.
export const onlyHere = (id) => ownLists.some((k) => kept(k).some((x) => x.id === id) && !get(k, []).some((x) => x.id === id));
export const anyOnlyHere = () => ownLists.some((k) => JSON.stringify(kept(k)) !== JSON.stringify(get(k, [])));

let online = true;
let flushing = null;
let sent = 0; // requests sent so far: a fetch that raced with one is stale
const listeners = new Set();
const updated = () => listeners.forEach((fn) => fn());
// fn: called when data changed in the background (fresh data arrived, a change was sent or rejected).
export const onUpdate = (fn) => listeners.add(fn);
export const isOnline = () => online;

const reachable = () => {
  if (!online) {
    online = true;
    updated();
  }
};
// An error with an HTTP status is an answer too: Home Assistant is reachable (BUG-067). One with neither
// offline nor status (the connection broke in the body, or it isn't JSON) says nothing about that.
const answeredWithError = (e) => { if (e.status) reachable(); };
const offline = (e) => {
  if (!e.offline) {
    answeredWithError(e);
    throw e;
  }
  if (online) {
    online = false;
    updated();
  }
};
// A failed request in the background: offline, or an error that is only logged.
const failedQuietly = (e) => {
  if (e.offline) return offline(e);
  console.warn(e);
  answeredWithError(e);
};

// --- Whose phone -----------------------------------------------------------------------------------
// The person is checked once per page load, with a fresh profile (an HA session is one user). Changes made
// before that (Home Assistant not reachable at start) carry this page's tag and go to the person it names.
const PAGE = newId();
let confirmed = false;
let checking = null;
let personError = null; // the error Home Assistant answered the last check with (an HTTP status, not being offline)
const offlineError = () => Object.assign(new Error('Keine Verbindung zu Home Assistant'), { offline: true });

function checkPerson() {
  if (confirmed) return Promise.resolve(true);
  checking ||= api('profile').then((p) => {
    fromServer(p);
    return true;
  }, (e) => {
    personError = !e.offline && e.status ? e : null;
    failedQuietly(e);
    return false;
  }).finally(() => { checking = null; });
  return checking;
}
// Whether the person is known; waits for Home Assistant while it is reachable, else asks in the background.
// Once that background answer names the person, the person's queue is sent at once (after a flush still
// running returns), not at the next sync (BUG-057): one follow-up per check, and only for queued changes
// (with an empty queue sync() asks for the profile itself).
let followed = null;
async function personKnown() {
  if (confirmed) return true;
  if (online) return checkPerson();
  const check = checkPerson();
  if (followed !== check) {
    followed = check;
    check.then((ok) => {
      if (ok && queue().some(ownedHere)) Promise.resolve(flushing).then(sync).catch(() => {});
    });
  }
  return false;
}

// A profile from Home Assistant: its person is the one on the phone from now on.
function fromServer(p) {
  reachable();
  confirmed = true;
  become(p.person.id);
  forgetOthers();
  put('get:profile', p);
}

const ownLists = ['queue', 'parked']; // a person's changes, kept until they open the app again
// The changes earlier pages made while nobody was known on this phone (no owner) go to the person id, before their later
// ones; what the local person owns stays. Their new place gets the room of the old one, and what doesn't fit there
// stays stored where it is until the next start. Returns whether there were any.
function takeOver(id) {
  let taken = false;
  if (id === NOBODY) return taken;
  for (const k of ownLists) {
    const from = key(k, NOBODY);
    const items = kept(k, NOBODY).filter((x) => !x.owner && x.page !== PAGE);
    if (!items.length) continue;
    const mine = get(k, [], id);
    const moving = items.map((x) => ({ ...x, owner: id, page: undefined })).filter((x) => !hasItem(mine, x));
    const times = [...timesOf(moving), ...timesOf(mine, moving.length)];
    const all = [...moving, ...mine].map((x, i) => [times[i], x]).sort((a, b) => a[0] - b[0]).map(([, x]) => x);
    const before = localStorage.getItem(from);
    if (!write(from, JSON.stringify(get(k, [], NOBODY).filter((x) => !hasItem(items, x))))) continue;
    if (writeFirst(key(k, id), JSON.stringify(all))) taken = true;
    else write(from, before);
  }
  return taken;
}
function become(id) {
  const taken = takeOver(id);
  const mineHere = (k) => kept(k).filter((x) => x.page === PAGE);
  if (id !== person) {
    const moving = Object.fromEntries(ownLists.map((k) => [k, mineHere(k)]));
    for (const k of ownLists) if (moving[k].length) keep(k, kept(k).filter((x) => x.page !== PAGE));
    person = id;
    // No room for it: the next start doesn't show another person's copies while Home Assistant can't be asked.
    if (!writeFirst(ROOT + 'person', person)) localStorage.removeItem(ROOT + 'person');
    for (const k of ownLists) if (moving[k].length) keep(k, [...kept(k), ...moving[k]]);
    updated();
  }
  for (const k of ownLists) {
    if (mineHere(k).length) keep(k, kept(k).map((x) => (x.page === PAGE ? { ...x, owner: id, page: undefined } : x)));
  }
  if (taken) updated();
}
// Removes what the phone keeps of other persons, except their changes not sent yet.
function forgetOthers() {
  const own = ROOT + person + '.';
  const others = Object.keys(localStorage).filter((k) => k.startsWith(ROOT) && k !== ROOT + 'person' && !k.startsWith(own));
  for (const k of others) if (!ownLists.some((x) => k.endsWith('.' + x))) localStorage.removeItem(k);
  for (const k of memory.keys()) if (!k.startsWith(own)) memory.delete(k);
}
const ownedHere = (op) => !op.owner || op.owner === person;

// --- Cached reads -------------------------------------------------------------------------------
// A measurement whose undo waits may be on the server already (its answer was lost): the queue goes out before a
// fresh Bericht of its kind is loaded, else that shows the undone value (BUG-125). While it can't be sent, none is loaded.
const undoWaits = (path) => queue().some((op) => op.undo && ownedHere(op) && path.startsWith(`report?kind=${op.req.path.split('/')[1]}&`));
const undoSent = (path) => flush(false).then((failed) => { if (undoWaits(path)) throw failed || offlineError(); });

// The response of path, fresh if Home Assistant answers in time, else the copy on the phone. Without
// a copy it waits for the answer (and throws when offline).
export async function cached(path, { wait = FRESH_MS } = {}) {
  if (!(await personKnown())) { // Home Assistant can't say whose phone it is: the copy, as last time
    const copy = get('get:' + path, undefined);
    if (copy === undefined) throw (online && personError) || offlineError(); // its error answer isn't being offline (BUG-090)
    return copy;
  }
  const copy = get('get:' + path, undefined);
  const fresh = (undoWaits(path) ? undoSent(path) : Promise.resolve()).then(() => api(path)).then((v) => {
    reachable();
    const before = JSON.stringify(copy);
    put('get:' + path, v);
    if (before !== JSON.stringify(v) && copy !== undefined) updated();
    return v;
  });
  if (copy === undefined) return fresh.catch((e) => { offline(e); throw e; });
  fresh.catch(failedQuietly); // the copy stays (BUG-061)
  if (!online) return copy;
  return Promise.race([fresh.catch(() => copy), new Promise((r) => setTimeout(() => r(copy), wait))]);
}
export const copyOf = (path, fallback = null) => get('get:' + path, fallback);

// The person's profile; also decides whose data is on the phone.
export async function profile() {
  const p = await cached('profile');
  if (confirmed && p.person.id !== person) become(p.person.id);
  return p;
}

// --- Entries ------------------------------------------------------------------------------------
export const queue = () => kept('queue');
const known = () => get('fetched', {});

function allEntries() {
  const map = new Map();
  for (const list of Object.values(get('entries', {}))) for (const e of list) map.set(e.id, e);
  for (const op of queue()) {
    for (const ef of op.effects || []) {
      if (ef.remove) map.delete(ef.remove);
      if (ef.set) map.set(ef.set.id, { ...ef.set, pending: true });
    }
  }
  return map;
}

// Loads the entries from..to (ISO days) into the phone's copy.
async function fetchRange(from, to) {
  const before = sent;
  const list = await api(`entries?from=${from}&to=${to}`);
  if (before !== sent) return fetchRange(from, to); // a change was sent meanwhile: this answer may miss it
  reachable();
  const entries = get('entries', {});
  const fetched = known();
  const oldSig = JSON.stringify(days(from, to).map((d) => entries[d] || []));
  for (const d of days(from, to)) {
    entries[d] = list.filter((e) => e.day === d);
    fetched[d] = true;
  }
  // Older days are dropped to keep the copy small, but not the ones just asked for (BUG-035): they stay
  // until another range is loaded.
  const oldest = iso(addDays(new Date(today() + 'T12:00'), -KEEP_DAYS));
  for (const d of Object.keys(entries)) {
    if (d < oldest && (d < from || d > to)) {
      delete entries[d];
      delete fetched[d];
    }
  }
  if (put('entries', entries)) put('fetched', fetched);
  else memory.set(key('fetched'), JSON.stringify(fetched)); // stored without its entries, a day would show as empty
  return oldSig !== JSON.stringify(days(from, to).map((d) => entries[d]));
}

const days = (from, to) => {
  const out = [];
  for (let d = new Date(from + 'T12:00'); iso(d) <= to; d = addDays(d, 1)) out.push(iso(d));
  return out;
};
export const weekOf = (day) => days(iso(monday(new Date(day + 'T12:00'))), iso(addDays(monday(new Date(day + 'T12:00')), 6)));

// Makes sure the week around day is on the phone; returns true when the day is, false when it was never
// loaded (offline), or the Error when Home Assistant answered but the week (BUG-056) or the profile that
// names the person (BUG-067) couldn't be loaded.
export async function loadWeek(day) {
  const week = weekOf(day);
  if (!(await personKnown())) return known()[day] ? true : (online && personError) || false; // the copy, as last time
  const have = week.every((d) => known()[d]);
  let failed = null;
  const fresh = fetchRange(week[0], week[6]).then((changed) => { if (changed && have) updated(); }, (e) => {
    if (!e.offline) failed = e;
    failedQuietly(e);
  });
  if (have && !online) return true;
  await (have ? Promise.race([fresh, new Promise((r) => setTimeout(r, FRESH_MS))]) : fresh);
  return known()[day] ? true : failed || false;
}
export const hasDay = (day) => !!known()[day];

const sum = (list) => Object.fromEntries(NUTRIENTS.map((k) => [k, Math.round(list.reduce((s, e) => s + (e[k] || 0), 0) * 10) / 10]));

// One day as /api/diary gives it, from the phone's copy with the waiting changes.
export function dayData(day, p = copyOf('profile')) {
  const entries = [...allEntries().values()].filter((e) => e.day === day).sort((a, b) => a.time.localeCompare(b.time));
  const parkedHere = parked().filter((x) => x.day === day);
  return {
    day, entries, parked: parkedHere,
    slots: Object.fromEntries(['morning', 'noon', 'evening'].map((s) => [s, sum(entries.filter((e) => e.slot === s))])),
    totals: sum(entries),
    goals: p?.goals || { kcal: null, protein: null, carbs: null, fat: null },
    noon_from: p?.noon_from || '11:00', evening_from: p?.evening_from || '15:00',
  };
}

// The week around day as /api/week gives it; known: whether the day is on the phone (offline, a past day
// that isn't is shown as unknown, not as a day with nothing eaten).
export function weekData(day, p = copyOf('profile')) {
  const all = [...allEntries().values()];
  const week = weekOf(day);
  const list = week.map((d) => all.filter((e) => e.day === d));
  return {
    start: week[0],
    days: week.map((d, i) => ({ day: d, known: hasDay(d), count: list[i].length, ...sum(list[i]) })),
    totals: sum(list.flat()),
    goals: p?.goals || { kcal: null },
  };
}

// --- Values of an entry, as the server computes them ---------------------------------------------
export const r1 = (v) => Math.round(v * 10) / 10;
export function unitGrams(basis, unit, portion) {
  if (unit === 'g' || unit === 'ml') return 1;
  if (unit === 'portion') return (basis.portions || []).find((x) => x.name === portion)?.grams ?? null;
  if (unit === 'piece') return basis.piece_grams || null;
  if (unit === 'package') return basis.package_grams || null;
  return null;
}
const BASIS_KEYS = [...NUTRIENTS, 'portions', 'piece_grams', 'package_grams', 'per_portion'];
export const basisOf = (p) => Object.fromEntries(BASIS_KEYS.map((k) => [k, p[k] ?? null]));

// The entry an entry body (PUT api/entries/{id}) gives. from: { name, brand, image, basis } of the
// product or recipe (or the entry being changed, with its plan_id); none for a quick entry.
export function entryOf(id, body, from = null) {
  const p = copyOf('profile');
  const base = { id, day: body.day, time: body.time, slot: body.slot || slotAt(body.time, p || { noon_from: '11:00', evening_from: '15:00' }),
    product_id: body.product_id ?? null, recipe_id: body.recipe_id ?? null, deleted: false };
  if (!from) {
    return { ...base, name: body.name, brand: null, image: null, amount: null, unit: null, portion: null, grams: null, basis: null,
      ...Object.fromEntries(NUTRIENTS.map((k) => [k, body[k] == null ? null : r1(body[k])])) };
  }
  const grams = r1(body.amount * unitGrams(from.basis, body.unit, body.portion));
  // per_portion (an Essensplaner recipe): its "100 g" are a portion, whose weight isn't known.
  return { ...base, planner_recipe_id: body.planner_recipe_id ?? null, plan_id: from.plan_id ?? null, name: from.name, brand: from.brand ?? null, image: from.image ?? null,
    amount: body.amount, unit: body.unit, portion: body.unit === 'portion' ? body.portion : null,
    grams: from.basis.per_portion ? null : grams, basis: from.basis,
    ...Object.fromEntries(NUTRIENTS.map((k) => [k, from.basis[k] == null ? null : r1((from.basis[k] * grams) / 100)])) };
}
export const entry = (id) => allEntries().get(id) || null;

// New slot times moved these entries on the server ([{id, day, from, to}] of PUT api/profile, decision 0096):
// the phone's copy takes the new meals, so the Tagebuch shows them at once, offline too. Days not on the
// phone get them when they are loaded.
export function reslotted(moved) {
  if (!moved?.length) return;
  const to = new Map(moved.map((m) => [m.id, m.to]));
  const entries = get('entries', {});
  for (const d of new Set(moved.map((m) => m.day))) {
    if (entries[d]) entries[d] = entries[d].map((e) => (to.has(e.id) ? { ...e, slot: to.get(e.id) } : e));
  }
  put('entries', entries);
}

// --- Changes ------------------------------------------------------------------------------------
// req: { path, method, body } as for api(); effects: what it does to the entries on the phone.
// Shown at once; sent in order in the background.
// Each change has an id (two tabs remove what they sent by id, review FE-12) and its owner.
// Returns a promise of the server's answer once the change is sent (null when it is refused); offline it
// waits. It lives in this page only: a change sent after a reload or by another tab leaves it open (BUG-016);
// an undo that has to wait for the answer is kept with the change instead (undoWhenSent). Its tried: a promise
// that resolves once sending the change was tried, whether it worked or not.
const answers = new Map(); // change id -> resolve of the promise change() returned
const answered = (op, answer) => { answers.get(op.id)?.(answer); answers.delete(op.id); };
export function change(req, effects = []) {
  const who = confirmed ? { owner: person } : { page: PAGE };
  const id = newId();
  const answer = Object.assign(new Promise((resolve) => answers.set(id, resolve)), { id });
  keep('queue', [...queue(), { id, req, effects, ...who, at: nextTime(queue()) }]);
  // A flush that is ending may be past the queue already (a change made when an answer came): send after it.
  answer.tried = flushing ? flushing.then(flush, flush) : flush();
  return answer;
}

// Sends the queue in order; stops at the first connection problem. A change the server refuses is
// dropped (its effect disappears) and reported to the listeners via rejected().
let rejectedFn = (op, e) => console.warn('Änderung abgelehnt', op, e);
export const onRejected = (fn) => { rejectedFn = fn; };

// The entry as the server last sent it (not with the waiting changes).
const serverEntry = (id) => Object.values(get('entries', {})).flat().find((e) => e.id === id) || null;

// A change of an entry says which state it was made from ("updated" of the server's copy when it is
// sent), so the server refuses it if the entry was changed on another device meanwhile (decision 0045).
// An entry of a product or recipe (own or the Essensplaner's) also carries the values the phone shows, which
// the server keeps if that was deleted before the change arrived (BUG-017, BUG-043). A measurement carries
// the change's id, so a change sent again (its answer was lost) answers the same earlier value (BUG-045).
function bodyOf(op) {
  const req = op.req;
  if (req.method === 'PUT' && req.path.startsWith('measurements/') && op.id) return { ...req.body, change: op.id };
  const m = req.method === 'PUT' && /^entries\/([^/]+)$/.exec(req.path);
  if (!m) return req.body;
  const was = serverEntry(m[1]);
  const shown = (op.effects || []).find((x) => x.set?.id === m[1])?.set;
  const fallback = (req.body.product_id != null || req.body.recipe_id != null || req.body.planner_recipe_id != null) && shown?.basis
    ? { name: shown.name, brand: shown.brand ?? null, basis: { ...shown.basis, per_portion: !!shown.basis.per_portion } } : null;
  return { ...req.body, ...(was?.updated && { base: was.updated }), ...(fallback && { fallback }) };
}

// Two tabs of the app share the queue: where the browser has Web Locks (only over HTTPS) one tab sends at a
// time; either way a sent change is removed by its id, not by its place (review FE-12).
const sameOp = (a, b) => (a.id || b.id ? a.id === b.id : JSON.stringify(a) === JSON.stringify(b));
const exclusive = (fn) => (navigator.locks ? navigator.locks.request(ROOT + 'flush', fn) : fn());

// Returns the last error, if any. A server error uses up one of the change's tries, but not when only a page
// being drawn asked for it (counts false): the person can open pages faster than the server recovers (BUG-125).
let counting = false; // whether any caller of the running flush counts
export function flush(counts = true) {
  counting ||= counts;
  flushing ||= exclusive(async () => {
    if (!(await personKnown())) return; // nothing goes out before Home Assistant named the person (SEC-4)
    let did = false;
    let failed;
    for (let op; (op = queue().find(ownedHere));) {
      try {
        const answer = await api(op.req.path, op.req.method, bodyOf(op));
        reachable();
        settle(op, answer);
        answered(op, answer);
        const { undo, at } = queue().find((o) => sameOp(o, op)) || {}; // marked while it was being sent, too
        if (undo) { // right after its change, so before later ones: an edit made since then wins (BUG-074)
          const back = measureUndo(op.req, answer.was, undo.from_value)
            .map((req, i) => ({ id: newId(), req, effects: [], owner: person, ...(at && { at: at + (i + 1) / 10 }) }));
          keep('queue', queue().flatMap((o) => (sameOp(o, op) ? [o, ...back] : [o])));
        }
      } catch (e) {
        failed = e;
        if (e.offline) {
          offline(e);
          break;
        }
        answeredWithError(e); // BUG-091
        if (e.unavailable) break; // the add-on answered, a service behind it didn't: keep the change, no try used up
        const tries = (op.tries || 0) + (counting ? 1 : 0);
        if (!refused(e) && tries < RETRIES) { // a server error: keep the change, try again later (FE-1)
          if (counting) keep('queue', queue().map((o) => (sameOp(o, op) ? { ...o, tries } : o)));
          break;
        }
        rejectedFn(op, e);
        answered(op, null);
        if (e.status === 409) refetchFor(op); // show the newer state from the other device
      } finally {
        sent++; // after the answer: a fetch answered before it may miss it (review FE-11)
      }
      keep('queue', queue().filter((o) => !sameOp(o, op)));
      dropParked(op.req.path.replace(/^entries\//, '')); // a barcode whose entry was only in this page (enterParked)
      did = true;
    }
    if (did) updated();
    return failed;
  }).finally(() => { flushing = null; counting = false; });
  return flushing;
}

// After a change was sent: write its effects into the server copy, so nothing flickers until the next fetch.
// The server's answer (an entry, or {entries} of a bulk change) has the entries as stored, with their new
// "updated"; they replace the effects computed on the phone. A restore the server skipped (the planned meal
// was recorded again meanwhile) isn't in its answer, so the entry stays deleted (review FE-9).
function settle(op, answer) {
  if (!op.effects?.length) return;
  const stored = new Map([...(answer?.entries || []), ...(answer?.id ? [answer] : [])].map((e) => [e.id, e]));
  const onlyStored = op.req.body?.action === 'restore';
  const entries = get('entries', {});
  for (const ef of op.effects) {
    const id = ef.remove || ef.set.id;
    const set = ef.set && (stored.get(id) || (onlyStored ? null : ef.set));
    for (const d of Object.keys(entries)) entries[d] = entries[d].filter((e) => e.id !== id);
    if (set && known()[set.day]) (entries[set.day] ||= []).push(set);
  }
  put('entries', entries);
}

// Loads again the days a refused change was about.
function refetchFor(op) {
  const days = new Set();
  for (const ef of op.effects || []) {
    const id = ef.remove || ef.set.id;
    if (ef.set) days.add(ef.set.day);
    const was = serverEntry(id);
    if (was) days.add(was.day);
  }
  for (const d of days) fetchRange(d, d).then((changed) => { if (changed) updated(); })
    .catch(failedQuietly); // BUG-061
}

// --- Measurements -------------------------------------------------------------------------------
// The requests that undo a measurement's PUT (req), given what the day had before (was, null for nothing)
// and, for a move (from_day), the old day's value: a move onto an empty day is moved back as one change.
export function measureUndo(req, was, fromValue = null) {
  const day = req.path.split('/').pop();
  const at = (d) => req.path.slice(0, -day.length) + d;
  const restore = (d, value) => (value == null ? { path: at(d), method: 'DELETE' } : { path: at(d), method: 'PUT', body: { value } });
  const from = req.body?.from_day;
  if (from && was == null) return [{ path: at(from), method: 'PUT', body: { value: fromValue, from_day: day } }];
  return [restore(day, was), ...(from ? [restore(from, fromValue)] : [])];
}

// Undoes a measurement change once its answer (was) is known, also after a reload (BUG-059): the mark is
// kept with the change in the queue and the undo queued right after it when the answer arrives; a refused
// change needs none. The Bericht shows the change as undone from now on (withWaiting). False when the change
// isn't waiting here any more (sent, or by another tab).
export function undoWhenSent(id, fromValue = null) {
  if (!queue().some((o) => o.id === id)) return false;
  keep('queue', queue().map((o) => (o.id === id ? { ...o, undo: { from_value: fromValue } } : o)));
  updated();
  return true;
}

// The Bericht of one kind (GET api/report) with the measurements still waiting in ops, so the card, the
// chart and the list show a value entered offline at once (review FE-7). The server's report has only the
// period's values, the last one before it (before, BUG-122), the first and the latest. startWeight: the
// profile's, else the first weight is the start (as on the server). Waiting values are marked pending. A
// change whose undo waits too (undoWhenSent) doesn't count, so a later edit starts from the value before
// it, and so does that edit's own undo (BUG-074); its days are still marked pending.
// Between first and before may be days the report doesn't name: with first, before or latest deleted or moved, a figure
// that would rest on one of them is left out until the change is sent (latestUnknown: there are values; BUG-162).
// A copy an older version stored has no before: there the first row's change says what the value before it was, but not
// its day, so all that rests on days before the period is left out while a change of such a day waits (BUG-122).
const r2 = (v) => Math.round(v * 100) / 100;
const bmiOf = (w, heightCm) => (w && heightCm ? Math.round((w / (heightCm / 100) ** 2) * 10) / 10 : null);
export function withWaiting(r, ops, startWeight = null) {
  const prefix = `measurements/${r.kind}/`;
  const mine = ops.filter((op) => op.req.path.startsWith(prefix));
  if (!mine.length) return r;
  const values = new Map([r.first, r.before, ...r.values, r.latest].filter(Boolean).map((v) => [v.day, v.value]));
  const waiting = new Set();
  const pending = new Set();
  for (const op of mine) {
    const day = op.req.path.slice(prefix.length);
    pending.add(day);
    if (op.undo) continue;
    if (op.req.method === 'DELETE') values.delete(day);
    else values.set(day, op.req.body.value);
    waiting.add(day);
  }
  const days = [...values.keys()].sort();
  const lastBefore = days.filter((d) => d < r.since).at(-1);
  const gap = r.before && r.before.day !== r.first.day;
  const older = r.before === undefined;
  const olderUnknown = older && [...waiting].some((d) => d < r.since);
  const lastUnknown = olderUnknown || (gap && !(lastBefore >= r.before.day));
  const firstUnknown = olderUnknown || (gap && !(days[0] <= r.first.day));
  const row = older && r.values[0];
  const rowBefore = row && row.change != null ? row.value - row.change : null;
  let prev = lastUnknown ? null : row ? rowBefore : lastBefore ? values.get(lastBefore) : null;
  const inPeriod = days.filter((d) => d >= r.since).map((day) => {
    const value = values.get(day);
    const v = { day, value, change: prev == null ? null : r2(value - prev), bmi: r.kind === 'weight' ? bmiOf(value, r.height_cm) : null,
      ...(pending.has(day) ? { pending: true } : {}) };
    prev = value;
    return v;
  });
  const point = (day) => (day ? { day, value: values.get(day), ...(pending.has(day) ? { pending: true } : {}) } : null);
  const latestUnknown = !inPeriod.length && (lastUnknown || rowBefore != null);
  const out = { ...r, values: inPeriod, latest: latestUnknown ? null : point(days.at(-1)), first: firstUnknown ? null : point(days[0]),
    ...(latestUnknown && { latestUnknown }) };
  if (r.kind !== 'weight') return out;
  const start = startWeight || (out.first ? out.first.value : null);
  const current = out.latest?.value ?? null;
  const progress = start != null && r.target != null && current != null && start !== r.target
    ? Math.round(Math.max(0, Math.min(1, (start - current) / (start - r.target))) * 100) : null;
  return { ...out, start, bmi: bmiOf(current, r.height_cm), progress,
    since_start: start == null || current == null ? null : r2(current - start),
    to_target: r.target == null || current == null ? null : r2(current - r.target) };
}

// --- Barcodes scanned offline ---------------------------------------------------------------------
// { id (the entry id to use), ean, day, time, slot, amount, unknown (Open Food Facts doesn't know it),
//   tries (failed lookups so far), product ({ id, name } of its product without kcal, enterParked) }
// One whose entry is only in this page (storage full) stays stored until that is sent, but isn't listed.
export const parked = () => {
  const paths = new Set(queue().map((op) => op.req.path));
  return kept('parked').filter((x) => !paths.has('entries/' + x.id));
};
export const park = (item) => { keep('parked', [...kept('parked'), { ...item, ...(confirmed ? { owner: person } : { page: PAGE }), at: nextTime(kept('parked')) }]); updated(); };
function dropParked(id) {
  const items = kept('parked');
  if (items.some((x) => x.id === id)) keep('parked', items.filter((x) => x.id !== id));
}
export const unpark = (id) => { dropParked(id); updated(); };

// Enters parked barcodes: the product from Open Food Facts (saved for everyone), then the entry.
// One lookup at a time: two syncs at once would look up a barcode twice and could enter it twice. Two tabs
// share the list (BUG-075): with Web Locks one tab looks up, the other waits for it and shows the result;
// what is left then waits for the next sync. The lock is not flush()'s, so a slow lookup holds back no change.
let resolving = null;
// As LOOKUP_MS in product-form.js, which can't be imported here (it imports core.js, core.js this file): more
// than the server waits for Open Food Facts (OFF_DEADLINE_S in off.py, BUG-078; tests/test_frontend.py).
const LOOKUP_MS = 57000;
const resolveParked = () => (resolving ||= resolveInOneTab().finally(() => { resolving = null; }));
async function resolveInOneTab() {
  if (!navigator.locks) return lookUpParked();
  const name = ROOT + 'parked';
  const mine = await navigator.locks.request(name, { ifAvailable: true }, async (lock) => {
    if (lock) await lookUpParked();
    return !!lock;
  });
  if (mine) return;
  await navigator.locks.request(name, () => {});
  await flush(); // the other tab's new entries are sent, so they aren't drawn as waiting
  updated();
}
async function lookUpParked() {
  if (!confirmed) return;
  const open = () => parked().filter((p) => !p.unknown && ownedHere(p));
  for (const { id } of open()) {
    const still = () => open().find((p) => p.id === id); // not entered by another tab or discarded meanwhile
    const x = still();
    if (!x) continue;
    let product;
    try {
      product = await api('products/off', 'POST', { ean: x.ean }, { timeout: LOOKUP_MS });
    } catch (e) {
      if (e.offline) return offline(e);
      // Open Food Facts not reachable, or the add-on's limit a minute reached (429): the barcodes wait for
      // the next sync (BUG-018).
      if (e.unavailable || e.status === 429) return;
      // Only a refusal (404: Open Food Facts doesn't know it) marks it unknown; another error (a server
      // error) keeps it for the next sync, up to RETRIES tries as in the queue. One whose product is known (it waits
      // for the kcal) has no such limit (BUG-153).
      const tries = (x.tries || 0) + 1;
      const unknown = x.product ? [404, 422].includes(e.status) : refused(e) || tries >= RETRIES;
      keep('parked', kept('parked').map((p) => (p.id === x.id ? { ...p, ...(unknown ? { unknown: true } : { tries }) } : p)));
      updated();
      if (unknown) continue;
      return;
    }
    if (still()) enterParked(x, product);
    else updated();
  }
}
// Returns change()'s promise; null for a product without kcal, whose entry the server would refuse: the barcode stays,
// with the product to complete, and each sync looks whether it has them now (BUG-153). The barcode is taken off the
// list as soon as its entry is stored, as another tab could look it up again; one whose entry is only in this page stays
// until that is sent (flush).
export function enterParked(x, product) {
  if (product.kcal == null) {
    if (x.unknown || x.product?.id !== product.id || x.product.name !== product.name) {
      const { id, name } = product;
      keep('parked', kept('parked').map((p) => (p.id === x.id ? { ...p, unknown: false, tries: 0, product: { id, name } } : p)));
      updated();
    }
    return null;
  }
  const body = { day: x.day, time: x.time, slot: x.slot, product_id: product.id, amount: x.amount, unit: 'g', portion: null };
  const saved = change({ path: 'entries/' + x.id, method: 'PUT', body }, [{ set: entryOf(x.id, body, { ...product, basis: basisOf(product) }) }]);
  if (!onlyHere(saved.id)) dropParked(x.id);
  updated();
  return saved;
}

// --- Sync ---------------------------------------------------------------------------------------
export const waiting = () => queue().filter(ownedHere).length + parked().filter(ownedHere).length;

export async function sync() {
  await flush();
  if (!online && !queue().length) {
    // Try once: a light request tells whether Home Assistant is back.
    try {
      fromServer(await api('profile'));
    } catch (e) {
      offline(e);
    }
  }
  if (online) await resolveParked();
}

// At start: the person's data for the last two weeks and what search needs offline.
export async function prefetch() {
  const p = await profile().catch(() => null);
  if (!p) return;
  const end = today();
  const start = iso(addDays(new Date(end + 'T12:00'), -13));
  await Promise.all([
    fetchRange(start, end).catch(failedQuietly), // the sync below still runs
    ...['products', 'recipes', 'planner/recipes', 'favorites', 'recent?slot=morning', 'recent?slot=noon', 'recent?slot=evening'].map((path) => cached(path).catch(() => {})),
  ]);
  await sync();
}

// A search word and, for a German plural, the word without its ending: "Tomaten" finds "Tomate" (as on the
// server, routes/products.py).
export function wordForms(word) {
  return [word, ...['en', 'n', 'e', 's'].filter((end) => word.endsWith(end) && word.length - end.length >= 4)
    .map((end) => word.slice(0, -end.length))];
}

// Offline search over the products on the phone (all words in name or brand).
export function searchCopy(list, words) {
  const ws = words.toLowerCase().split(/\s+/).filter(Boolean);
  return list.filter((p) => ws.every((w) => wordForms(w).some((form) => `${p.name} ${p.brand || ''}`.toLowerCase().includes(form))));
}

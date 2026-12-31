// JSON API client. Paths are relative ("api/..."): the app runs under HA's ingress prefix.
import { toast } from './ui.js';

// Connection problems (no network, timeout, HA proxy errors, expired ingress session)
// throw an Error with offline = true; callers can fall back instead of showing an error. An expired
// session (401) also says so, with "Neu laden": it doesn't come back by waiting (review FE-15).
// A 502/503/504 the add-on sent itself (it carries X-Addon-Version, which HA's proxy errors don't) is not
// a connection problem: a service behind the add-on (Claude, Open Food Facts, the other add-on) failed,
// and its German message is shown. Such an error has unavailable = true: it may work later.
const OFFLINE_STATUS = [401, 502, 503, 504];
const UNAVAILABLE_STATUS = [502, 503, 504];
const TIMEOUT_MS = 8000; // short, so offline copies (the shopping list, the diary) take over quickly
const offlineError = () => Object.assign(new Error('Keine Verbindung zu Home Assistant'), { offline: true });

// A queued change the server refused for good: invalid, gone, not allowed, changed elsewhere. Any other
// error (a server error, a busy or locked database, an answer that isn't JSON) may work on a later try,
// so the offline queues keep the change (review 2026-12-22 FE-1); after RETRIES failed tries they give up.
const REFUSED = [400, 403, 404, 409, 410, 413, 422];
export const refused = (e) => REFUSED.includes(e.status);
export const RETRIES = 5;

// timeout: override for slow calls (recipe import fetches the post and asks the model).
// A Blob body (photo upload) is sent as is, with its own type; anything else as JSON.
// A page left open across an add-on update would run old modules against the new API: the first
// answer's X-Addon-Version is the page's, a different one offers "Neu laden" (review FE-10), at most
// once a minute in case another message replaced it.
let pageVersion = null;
let offeredAt = 0;
const RELOAD_OFFER_MS = 60000;
function checkVersion(r) {
  const v = r.headers.get('X-Addon-Version');
  if (!v) return;
  pageVersion ||= v;
  if (v === pageVersion || Date.now() - offeredAt < RELOAD_OFFER_MS) return;
  offeredAt = Date.now();
  toast('Das Add-on wurde aktualisiert.', { action: 'Neu laden', run: () => location.reload(), ms: RELOAD_OFFER_MS });
}

let expiredAt = 0;
function expired() {
  if (Date.now() - expiredAt < RELOAD_OFFER_MS) return;
  expiredAt = Date.now();
  toast('Die Sitzung ist abgelaufen.', { action: 'Neu laden', run: () => location.reload(), ms: RELOAD_OFFER_MS });
}

export async function api(path, method = 'GET', body, { timeout = TIMEOUT_MS } = {}) {
  const blob = body instanceof Blob;
  let r;
  try {
    r = await fetch('api/' + path, {
      method,
      headers: { 'Content-Type': blob ? body.type : 'application/json' },
      body: body === undefined || blob ? body : JSON.stringify(body),
      signal: AbortSignal.timeout(timeout),
    });
  } catch {
    throw offlineError();
  }
  if (r.status === 401) expired();
  const fromAddon = r.headers.has('X-Addon-Version');
  if (OFFLINE_STATUS.includes(r.status) && !(fromAddon && UNAVAILABLE_STATUS.includes(r.status))) throw offlineError();
  checkVersion(r);
  if (!r.ok) {
    // Server errors carry a German "detail" string (validation errors included); the framework's own
    // size limit answers 413 in English (decision 0082).
    let detail = (await r.json().catch(() => ({}))).detail;
    if (r.status === 413 && (!detail || detail === 'Content Too Large')) detail = 'Das ist zu groß für das Add-on.';
    // status: callers can react to e.g. 409 (import of a link that is already saved).
    throw Object.assign(new Error(Array.isArray(detail) ? detail.map((x) => x.msg).join('; ') : detail || `Fehler im Add-on (${r.status})`),
      { status: r.status, unavailable: UNAVAILABLE_STATUS.includes(r.status) });
  }
  try {
    return await r.json();
  } catch (e) {
    if (e instanceof SyntaxError) throw new Error('Keine brauchbare Antwort von Home Assistant.'); // e.g. a Wi-Fi's login page
    throw offlineError(); // the connection broke, or the time was up, while the answer was read (BUG-099)
  }
}

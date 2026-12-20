// JSON API client. Paths are relative ("api/..."): the app runs under HA's ingress prefix.

// Connection problems (no network, timeout, HA proxy errors, expired ingress session)
// throw an Error with offline = true; callers can fall back instead of showing an error.
const OFFLINE_STATUS = [401, 502, 503, 504];
const TIMEOUT_MS = 8000; // short, so offline copies (the shopping list, the diary) take over quickly
const offlineError = () => Object.assign(new Error('Keine Verbindung zu Home Assistant'), { offline: true });

// timeout: override for slow calls (recipe import fetches the post and asks the model).
// A Blob body (photo upload) is sent as is, with its own type; anything else as JSON.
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
  if (OFFLINE_STATUS.includes(r.status)) throw offlineError();
  if (!r.ok) {
    // Server errors carry a German "detail" string (validation errors included).
    const detail = (await r.json().catch(() => ({}))).detail;
    // status: callers can react to e.g. 409 (import of a link that is already saved).
    throw Object.assign(new Error(Array.isArray(detail) ? detail.map((x) => x.msg).join('; ') : detail || r.status), { status: r.status });
  }
  return r.json();
}

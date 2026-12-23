// Background imports (decision 0026): the import dialog closes at once, the server imports in
// the background. This polls while imports run and announces each one started on this device;
// views listen to importEvents ('done', 'failed', 'changed'). Running imports from elsewhere
// (another phone, a link shared to HA) count in the banner too (decision 0030).
import { api } from './api.js';

const KEY = 'importJobs'; // ids of this device's running imports; survive a reload and closing the app (0090)
const POLL_MS = 3000;
export const importEvents = new EventTarget();
let running = []; // all running jobs, as last seen
let timer = null;

const mine = () => {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || [];
  } catch {
    return [];
  }
};
const remember = (ids) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(ids));
  } catch { /* private mode: not kept across a reload */ }
};
const emit = (type, job) => importEvents.dispatchEvent(new CustomEvent(type, { detail: job }));
const schedule = () => { timer ||= setTimeout(poll, POLL_MS); };

export const runningImports = () => running;

export function trackImport(job) {
  remember([...mine(), job.id]);
  running = [...running, job];
  emit('changed');
  schedule();
}

async function poll() {
  timer = null;
  const ids = mine();
  let jobs;
  try {
    jobs = await api('imports');
  } catch {
    return schedule(); // offline for a moment: try again
  }
  const left = [];
  running = jobs.filter((j) => j.status === 'running');
  for (const id of ids) {
    const job = jobs.find((j) => j.id === id);
    if (!job) continue; // dismissed meanwhile
    if (job.status === 'running') {
      left.push(id);
      continue;
    }
    api('imports/' + id, 'DELETE').catch(() => {});
    emit(job.status, job);
  }
  const added = mine().filter((id) => !ids.includes(id)); // started while this poll was waiting
  remember([...left, ...added]);
  running.push(...added.filter((id) => !running.some((j) => j.id === id)).map((id) => ({ id, status: 'running' })));
  emit('changed');
  if (running.length) schedule();
}

// Once when the collections are shown: starts polling if imports run elsewhere.
export function checkImports() {
  if (!timer) poll();
}

// At start: imports started before a reload or before the app was closed are still announced.
export const resumeImports = () => { if (mine().length) schedule(); };

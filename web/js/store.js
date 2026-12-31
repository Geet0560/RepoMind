import { api } from './util.js';

const KEY = 'repomind.history';
const LIMIT = 25;
const listeners = new Set();
const workspaces = new Map();
const polling = new Set();

let history = load();

function load() {
  try {
    const value = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(value) ? value : [];
  } catch {
    return [];
  }
}

function save() {
  // Drop the oldest reports first if the browser storage quota is hit.
  for (let size = Math.min(history.length, LIMIT); size >= 0; size -= 1) {
    try {
      localStorage.setItem(KEY, JSON.stringify(history.slice(0, size)));
      return;
    } catch { /* try a smaller slice */ }
  }
}

export const runs = () => history;
export const getRun = (id) => history.find((run) => run.id === id);
export const latestComplete = () => history.find((run) => run.status === 'complete');
export const getWorkspace = (id) => workspaces.get(id);

export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit(id) {
  listeners.forEach((listener) => listener(id));
}

function update(id, patch) {
  const run = getRun(id);
  if (!run) return;
  Object.assign(run, patch);
  save();
  emit(id);
}

export function removeRun(id) {
  history = history.filter((run) => run.id !== id);
  workspaces.delete(id);
  save();
  emit(id);
}

export function clearRuns() {
  history = history.filter((run) => run.status === 'running');
  save();
  emit(null);
}

function apply(id, job) {
  if (job.workspace) workspaces.set(id, job.workspace);
  update(id, {
    status: job.status,
    stage: job.stage,
    commit: job.commit_sha,
    repoUrl: job.repo_url,
    report: job.report,
    error: job.error,
    stats: job.workspace?.stats ?? getRun(id)?.stats,
    startedAt: job.started_at * 1000,
    finishedAt: job.finished_at ? job.finished_at * 1000 : null,
  });
}

function poll(id) {
  if (polling.has(id)) return;
  polling.add(id);
  let failures = 0;
  const tick = async () => {
    if (!getRun(id)) return polling.delete(id);
    try {
      const job = await api(`/api/investigations/${id}`);
      failures = 0;
      apply(id, job);
      if (job.status !== 'running') return polling.delete(id);
    } catch (error) {
      failures += 1;
      if (error.status === 404 || failures > 20) {
        update(id, { status: 'failed', error: 'The server restarted before this investigation finished. Run it again.' });
        return polling.delete(id);
      }
    }
    return setTimeout(tick, 1000);
  };
  tick();
}

export async function startRun(repo, question) {
  const { id } = await api('/api/investigations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ repo, question }),
  });
  history.unshift({ id, repo, question, status: 'running', stage: 'clone', startedAt: Date.now() });
  history = history.slice(0, LIMIT);
  save();
  poll(id);
  return id;
}

/** Fetches file tree and graph; they live only as long as the server process. */
export async function loadWorkspace(id) {
  if (workspaces.has(id)) return workspaces.get(id);
  const job = await api(`/api/investigations/${id}`);
  if (!job.workspace) throw new Error('This workspace is not ready yet.');
  workspaces.set(id, job.workspace);
  return job.workspace;
}

export function resumePolling() {
  history.filter((run) => run.status === 'running').forEach((run) => poll(run.id));
}

export const displayName = (run) =>
  (run.repo || '').replace(/^https?:\/\/(www\.)?github\.com\//, '').replace(/\.git$|\/$/g, '') || 'repository';

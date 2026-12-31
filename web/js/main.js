import { renderForm, renderHistory, renderProgress } from './investigate.js';
import { renderLanding } from './landing.js';
import { renderResults } from './results.js';
import { displayName, getRun, getWorkspace, latestComplete, resumePolling, runs, subscribe } from './store.js';
import { esc, reducedMotion, toast } from './util.js';

const view = document.getElementById('view');
const nav = document.querySelector('.nav');
let cleanup = () => {};
let current = { name: '' };
let askDraft = '';

function parse() {
  const [path, search = ''] = location.hash.replace(/^#\/?/, '').split('?');
  const [name = '', id, tab] = path.split('/');
  return { name: name || 'home', id, tab, query: new URLSearchParams(search) };
}

function notFound(target) {
  target.innerHTML = `<section class="page narrow"><div class="card empty"><h1>Page not found</h1>
    <p>That page or investigation does not exist in this browser.</p><a class="btn btn-primary" href="#/investigate">Start an investigation</a></div></section>`;
}

function renderRun(route) {
  const run = getRun(route.id);
  if (!run) return notFound(view);
  if (run.status === 'running') return renderProgress(view, run.id);
  if (run.status === 'failed' || !run.report) {
    view.innerHTML = `<section class="page narrow"><div class="card empty">
      <p class="eyebrow">${esc(displayName(run))}</p><h1>The investigation did not finish</h1>
      <p>${esc(run.error || 'No result was returned.')}</p>
      <a class="btn btn-primary" href="#/investigate?repo=${encodeURIComponent(run.repo)}&question=${encodeURIComponent(run.question)}">Edit and retry</a></div></section>`;
    return undefined;
  }
  return renderResults(view, run.id, route.tab, route.query);
}

function route() {
  const next = parse();
  if (next.name === 'explorer' || next.name === 'graph') {
    const run = latestComplete();
    if (run) {
      location.replace(`#/run/${run.id}/${next.name === 'graph' ? 'dependencies' : 'explorer'}`);
    } else {
      toast('Run an investigation first to explore a repository');
      location.replace('#/investigate');
    }
    return;
  }

  cleanup();
  cleanup = () => {};
  current = next;
  closeMenu();
  closePalette();

  let result;
  if (next.name === 'home') result = renderLanding(view);
  else if (next.name === 'investigate') {
    result = renderForm(view, { repo: next.query.get('repo') ?? '', question: next.query.get('question') ?? askDraft });
    askDraft = '';
  } else if (next.name === 'history') result = renderHistory(view);
  else if (next.name === 'run') result = renderRun(next);
  else notFound(view);
  if (typeof result === 'function') cleanup = result;

  let section = next.name;
  if (next.name === 'run') section = { explorer: 'explorer', dependencies: 'graph' }[next.tab] ?? 'investigate';
  document.querySelectorAll('[data-nav]').forEach((link) => {
    if (link.dataset.nav === section) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });

  view.classList.remove('enter');
  void view.offsetWidth; // restart the page transition
  view.classList.add('enter');
  window.scrollTo(0, 0);
  revealOnScroll();
}

const observer = new IntersectionObserver((entries) => {
  entries.filter((e) => e.isIntersecting).forEach((entry) => {
    entry.target.classList.add('visible');
    observer.unobserve(entry.target);
  });
}, { threshold: 0.12 });

function revealOnScroll() {
  view.querySelectorAll('.reveal').forEach((node) => observer.observe(node));
}

/* Command menu */
const palette = document.getElementById('palette');
const paletteInput = document.getElementById('palette-input');
const paletteList = document.getElementById('palette-list');
let commands = [];
let cursor = 0;
let returnFocus;

function allCommands() {
  const list = [
    ['Page', 'Home', '#/'],
    ['Action', 'New investigation', '#/investigate'],
    ['Page', 'History', '#/history'],
    ['Page', 'Repository explorer', '#/explorer'],
    ['Page', 'Dependency graph', '#/graph'],
  ];
  const run = current.name === 'run' ? getRun(current.id) : latestComplete();
  for (const item of runs()) list.push(['Investigation', `${displayName(item)} — ${item.question}`, `#/run/${item.id}`]);
  for (const file of (run && getWorkspace(run.id)?.files) || []) {
    list.push(['File', file.path, `#/run/${run.id}/explorer?file=${encodeURIComponent(file.path)}`]);
  }
  return list;
}

function drawPalette() {
  const words = paletteInput.value.toLowerCase().split(/\s+/).filter(Boolean);
  commands = allCommands().filter(([kind, label]) => words.every((w) => `${kind} ${label}`.toLowerCase().includes(w))).slice(0, 12);
  cursor = Math.min(cursor, Math.max(0, commands.length - 1));
  paletteList.innerHTML = commands.length
    ? commands.map(([kind, label], i) => `<li role="option" aria-selected="${i === cursor}" data-index="${i}"><span>${esc(label)}</span><em>${kind}</em></li>`).join('')
    : '<li class="none">No results</li>';
  paletteList.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' });
}

function openPalette() {
  returnFocus = document.activeElement;
  palette.hidden = false;
  paletteInput.value = '';
  cursor = 0;
  drawPalette();
  paletteInput.focus();
}

function closePalette() {
  if (palette.hidden) return;
  palette.hidden = true;
  returnFocus?.focus?.();
}

function runCommand(index) {
  const command = commands[index];
  if (!command) return;
  closePalette();
  if (location.hash === command[2]) route();
  else location.hash = command[2];
}

paletteInput.addEventListener('input', () => { cursor = 0; drawPalette(); });
paletteInput.addEventListener('keydown', (event) => {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    const step = event.key === 'ArrowDown' ? 1 : -1;
    cursor = (cursor + step + commands.length) % (commands.length || 1);
    drawPalette();
  } else if (event.key === 'Enter') runCommand(cursor);
  else if (event.key === 'Tab') event.preventDefault();
});
palette.addEventListener('click', (event) => {
  if (event.target === palette) closePalette();
  const item = event.target.closest('[data-index]');
  if (item) runCommand(Number(item.dataset.index));
});

/* Global interactions */
const menuToggle = document.querySelector('[data-action=menu]');
function closeMenu() {
  nav.classList.remove('menu-open');
  menuToggle.setAttribute('aria-expanded', 'false');
}

document.addEventListener('click', (event) => {
  if (event.target.closest('[data-action=palette]')) openPalette();
  if (event.target.closest('[data-action=menu]')) {
    menuToggle.setAttribute('aria-expanded', String(nav.classList.toggle('menu-open')));
  }
  const scroll = event.target.closest('[data-scroll]');
  if (scroll) document.getElementById(scroll.dataset.scroll)?.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth' });
  const ask = event.target.closest('[data-ask]');
  if (ask) {
    askDraft = ask.dataset.ask;
    location.hash = '#/investigate';
  }
});

document.addEventListener('keydown', (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    if (palette.hidden) openPalette();
    else closePalette();
  } else if (event.key === 'Escape') {
    closePalette();
    closeMenu();
  }
});

document.addEventListener('pointermove', (event) => {
  const card = event.target.closest?.('.spot');
  if (!card) return;
  const box = card.getBoundingClientRect();
  card.style.setProperty('--mx', `${event.clientX - box.left}px`);
  card.style.setProperty('--my', `${event.clientY - box.top}px`);
});

window.addEventListener('scroll', () => nav.classList.toggle('scrolled', window.scrollY > 8), { passive: true });
window.addEventListener('hashchange', route);

// Swap the progress screen for the result as soon as the investigation ends.
subscribe((id) => {
  if (current.name === 'run' && current.id === id && view.querySelector('.progress-page') && getRun(id)?.status !== 'running') route();
});

resumePolling();
route();

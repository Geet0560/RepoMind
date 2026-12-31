import { clearRuns, displayName, getRun, removeRun, runs, startRun, subscribe } from './store.js';
import { duration, esc, timeAgo, toast } from './util.js';

const EXAMPLES = [
  'Does this project have chat history persistence in it?',
  'Why does the authentication flow fail?',
  'Where is user input validated?',
  'How is configuration loaded and used?',
  'What happens when an external API call fails?',
];

export const VERDICTS = {
  confirmed: ['Confirmed by the code', 'good'],
  not_present: ['Not found in this codebase', 'neutral'],
  partially_present: ['Partly supported by the code', 'warn'],
  insufficient_evidence: ['Not conclusive yet', 'warn'],
};

export const verdictOf = (report) => VERDICTS[report?.final_verdict] ?? VERDICTS.insufficient_evidence;

function badge(run) {
  if (run.status === 'running') return '<span class="badge live"><i class="dot"></i>Investigating</span>';
  if (run.status === 'failed') return '<span class="badge bad">Did not finish</span>';
  const [label, tone] = verdictOf(run.report);
  return `<span class="badge ${tone}">${label}</span>`;
}

function runRow(run) {
  return `
    <li class="run spot" data-id="${esc(run.id)}">
      <a href="#/run/${esc(run.id)}">
        <span class="run-repo">${esc(displayName(run))}</span>
        <span class="run-question">${esc(run.question)}</span>
        <span class="run-meta">${badge(run)}<time>${timeAgo(run.startedAt)}</time></span>
      </a>
      <button type="button" class="icon-btn" data-remove="${esc(run.id)}" aria-label="Remove investigation" ${run.status === 'running' ? 'disabled' : ''}>✕</button>
    </li>`;
}

export function renderForm(view, prefill = {}) {
  view.innerHTML = `
  <section class="page narrow">
    <header class="page-head">
      <p class="eyebrow">Workspace</p>
      <h1>Investigate a repository</h1>
      <p class="muted">Ask about behaviour, bugs or architecture in any Python repository.</p>
    </header>

    <form class="card form" novalidate>
      <label for="repo">Repository</label>
      <div class="field">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h12a2 2 0 0 1 2 2v14H7a2 2 0 0 1-2-2V4Zm0 14a2 2 0 0 1 2-2h12"/></svg>
        <input id="repo" name="repo" placeholder="owner/repo or https://github.com/owner/repo" autocomplete="off" spellcheck="false" value="${esc(prefill.repo)}">
      </div>

      <div class="label-row">
        <label for="question">Question</label>
        <div class="dropdown">
          <button type="button" class="btn btn-ghost btn-sm" data-examples aria-expanded="false">Examples ▾</button>
          <ul class="dropdown-menu">${EXAMPLES.map((q) => `<li><button type="button" data-example="${esc(q)}">${esc(q)}</button></li>`).join('')}</ul>
        </div>
      </div>
      <textarea id="question" name="question" rows="4" maxlength="2000" placeholder="What do you want to understand?">${esc(prefill.question)}</textarea>

      <p class="form-error" role="alert"></p>
      <div class="form-foot">
        <span class="muted small"><kbd>Ctrl</kbd> <kbd>Enter</kbd> to run · Code is never executed</span>
        <button type="submit" class="btn btn-primary">Investigate <span aria-hidden="true">→</span></button>
      </div>
    </form>

    <div data-recent></div>
  </section>`;

  const form = view.querySelector('form');
  const error = view.querySelector('.form-error');
  const dropdown = view.querySelector('.dropdown');
  const toggle = dropdown.querySelector('[data-examples]');
  const setOpen = (open) => {
    dropdown.classList.toggle('open', open);
    toggle.setAttribute('aria-expanded', String(open));
  };

  form.addEventListener('click', (event) => {
    if (event.target.closest('[data-examples]')) setOpen(!dropdown.classList.contains('open'));
    const example = event.target.closest('[data-example]');
    if (example) {
      form.question.value = example.dataset.example;
      setOpen(false);
      form.question.focus();
    }
  });
  const outside = (event) => { if (!dropdown.contains(event.target)) setOpen(false); };
  const escape = (event) => { if (event.key === 'Escape') setOpen(false); };
  document.addEventListener('click', outside);
  document.addEventListener('keydown', escape);

  form.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) form.requestSubmit();
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const repo = form.repo.value.trim();
    const question = form.question.value.trim();
    if (!repo || !question) {
      error.textContent = 'Enter both a repository and a question.';
      form.elements[repo ? 'question' : 'repo'].focus();
      return;
    }
    const submit = form.querySelector('[type=submit]');
    submit.disabled = true;
    submit.classList.add('busy');
    error.textContent = '';
    try {
      const id = await startRun(repo, question);
      location.hash = `#/run/${id}`;
    } catch (failure) {
      error.textContent = failure.message;
      submit.disabled = false;
      submit.classList.remove('busy');
    }
  });

  const recent = view.querySelector('[data-recent]');
  const drawRecent = () => {
    const items = runs().slice(0, 4);
    recent.innerHTML = items.length
      ? `<div class="label-row"><h2 class="h-small">Recent</h2><a class="link" href="#/history">View all</a></div><ul class="run-list">${items.map(runRow).join('')}</ul>`
      : '';
  };
  recent.addEventListener('click', onRemove);
  drawRecent();
  const unsubscribe = subscribe(drawRecent);

  return () => {
    unsubscribe();
    document.removeEventListener('click', outside);
    document.removeEventListener('keydown', escape);
  };
}

function onRemove(event) {
  const button = event.target.closest('[data-remove]');
  if (!button) return;
  removeRun(button.dataset.remove);
  toast('Investigation removed');
}

export function renderHistory(view) {
  view.innerHTML = `
  <section class="page">
    <header class="page-head">
      <p class="eyebrow">Dashboard</p>
      <h1>Investigation history</h1>
      <p class="muted">Saved in this browser.</p>
    </header>
    <div class="stat-row" data-stats></div>
    <div class="toolbar">
      <input type="search" placeholder="Search repository or question…" aria-label="Search investigations">
      <select aria-label="Filter by outcome">
        <option value="">All outcomes</option>
        ${Object.entries(VERDICTS).map(([key, [label]]) => `<option value="${key}">${label}</option>`).join('')}
        <option value="running">Investigating</option>
        <option value="failed">Did not finish</option>
      </select>
      <button type="button" class="btn btn-ghost" data-clear>Clear history</button>
    </div>
    <ul class="run-list" data-list></ul>
  </section>`;

  const search = view.querySelector('input[type=search]');
  const filter = view.querySelector('select');
  const list = view.querySelector('[data-list]');
  const clear = view.querySelector('[data-clear]');

  const draw = () => {
    const all = runs();
    const needle = search.value.trim().toLowerCase();
    const shown = all.filter((run) => {
      if (needle && !`${run.repo} ${run.question}`.toLowerCase().includes(needle)) return false;
      if (!filter.value) return true;
      if (filter.value === 'running' || filter.value === 'failed') return run.status === filter.value;
      return run.status === 'complete' && run.report?.final_verdict === filter.value;
    });
    view.querySelector('[data-stats]').innerHTML = [
      ['Investigations', all.length],
      ['Repositories', new Set(all.map(displayName)).size],
      ['Completed', all.filter((run) => run.status === 'complete').length],
    ].map(([label, value]) => `<div class="card stat"><b>${value}</b><span>${label}</span></div>`).join('');
    list.innerHTML = shown.length
      ? shown.map(runRow).join('')
      : `<li class="empty card">${all.length ? 'Nothing matches those filters.' : 'No investigations yet.'} <a class="link" href="#/investigate">Start one</a></li>`;
    clear.disabled = !all.some((run) => run.status !== 'running');
  };

  search.addEventListener('input', draw);
  filter.addEventListener('change', draw);
  list.addEventListener('click', onRemove);
  clear.addEventListener('click', () => {
    if (window.confirm('Remove all finished investigations from this browser?')) clearRuns();
  });
  draw();
  return subscribe(draw);
}

const STAGES = [
  ['clone', 'Cloning repository', 'Fetching the code and pinning it to one commit'],
  ['graph', 'Mapping dependencies', 'Parsing modules and linking calls and imports'],
  ['index', 'Indexing symbols', 'Splitting code into functions, classes and modules'],
  ['investigate', 'Investigating', 'Searching, following call links, reasoning and checking citations'],
];

export function renderProgress(view, id) {
  const run = getRun(id);
  view.innerHTML = `
  <section class="page narrow progress-page">
    <div class="orb" aria-hidden="true"><i></i><i></i><i></i><b></b></div>
    <p class="eyebrow">${esc(displayName(run))}</p>
    <h1>${esc(run.question)}</h1>
    <p class="muted" aria-live="polite" data-status></p>
    <div class="bar" role="progressbar" aria-label="Investigation progress"><i></i></div>
    <ol class="timeline card">
      ${STAGES.map(([key, title, text]) => `<li data-stage="${key}"><span class="node"></span><div><b>${title}</b><small>${text}</small></div></li>`).join('')}
    </ol>
    <p class="muted small" data-hint></p>
    <a class="btn btn-ghost" href="#/history">Keep running in the background</a>
  </section>`;

  const status = view.querySelector('[data-status]');
  const hint = view.querySelector('[data-hint]');
  const bar = view.querySelector('.bar i');
  let lastStage = '';
  const draw = () => {
    const current = getRun(id);
    if (!current) return;
    const index = Math.max(0, STAGES.findIndex(([key]) => key === current.stage));
    view.querySelectorAll('[data-stage]').forEach((node, i) => {
      node.classList.toggle('done', i < index);
      node.classList.toggle('active', i === index);
    });
    bar.style.width = `${((index + 0.5) / STAGES.length) * 100}%`;
    if (lastStage !== current.stage) {
      lastStage = current.stage;
      status.dataset.stage = STAGES[index][1];
    }
    const elapsed = (Date.now() - current.startedAt) / 1000;
    status.textContent = `${status.dataset.stage} · ${duration(elapsed)}`;
    hint.textContent = elapsed > 60
      ? 'Large repositories can take several minutes. You can leave this page; the investigation keeps running.'
      : '';
  };
  draw();
  const timer = setInterval(draw, 1000);
  const unsubscribe = subscribe(draw);
  return () => {
    clearInterval(timer);
    unsubscribe();
  };
}

import { renderExplorer } from './explorer.js';
import { renderGraph } from './graph.js';
import { verdictOf } from './investigate.js';
import { displayName, getRun, loadWorkspace, startRun } from './store.js';
import { codeBlock, copy, duration, esc, githubLink, inlineText, naturalise, prose, toast } from './util.js';

const TABS = [['findings', 'Findings'], ['evidence', 'Evidence'], ['dependencies', 'Dependencies'], ['explorer', 'Explorer']];
const CONFIDENCE = { high: [3, 'High confidence'], medium: [2, 'Medium confidence'], low: [1, 'Low confidence'] };

// The backend keeps a generic placeholder claim when the model returns no hypothesis of its own.
const isRealClaim = (claim) =>
  claim && !/^\s*insufficient[_ ]evidence\.?\s*$|^The behavior described by the question may be related to /i.test(claim);
const usedModel = (report) => !report.warnings.some((w) => w.startsWith('No LLM claim generation'));

function citedIds(report) {
  const text = [
    report.summary,
    report.explanation,
    ...report.root_cause_hypotheses.flatMap((h) => [h.claim, ...h.supporting_evidence, ...h.disconfirming_evidence]),
  ].join(' ');
  return new Set(text.match(/\bE\d{1,3}\b/g) ?? []);
}

const location_ = (item) => `${item.path}:${item.start_line}-${item.end_line}`;

function claimCards(hypotheses, ids) {
  return hypotheses.map((h) => {
    const support = h.supporting_evidence.map((s) => inlineText(s, ids)).join(' ');
    const against = h.disconfirming_evidence.map((s) => inlineText(s, ids)).join(' ');
    return `
      <div class="claim">
        <p>${inlineText(h.claim, ids)}</p>
        ${support ? `<p class="claim-meta"><span>Based on</span> ${support}</p>` : ''}
        ${against ? `<p class="claim-meta"><span>Counter-evidence</span> ${against}</p>` : ''}
        ${h.missing_evidence.length ? `<p class="claim-meta"><span>Would settle it</span> ${h.missing_evidence.map((s) => inlineText(s, ids)).join(' · ')}</p>` : ''}
      </div>`;
  }).join('');
}

const fold = (title, body) => (body ? `<details class="card fold"><summary>${title}</summary><div class="fold-body">${body}</div></details>` : '');
const bullets = (items, ids) => (items.length ? `<ul>${items.map((i) => `<li>${inlineText(i, ids)}</li>`).join('')}</ul>` : '');

function findings(run) {
  const { report } = run;
  const ids = new Set(report.evidence.map((e) => e.evidence_id));
  const [verdict, tone] = verdictOf(report);
  const [level, confidence] = CONFIDENCE[report.confidence] ?? CONFIDENCE.low;
  const claims = report.root_cause_hypotheses.filter((h) => isRealClaim(h.claim));
  const model = usedModel(report);
  // Without the model the backend's only claim is a generic placeholder, so it is not shown.
  const supported = model ? claims.filter((h) => h.status === 'supported') : [];
  const open = model ? claims.filter((h) => h.status === 'uncertain') : [];
  const ruledOut = model ? claims.filter((h) => h.status === 'disconfirmed') : [];
  const cited = citedIds(report);
  const key = [...report.evidence].sort((a, b) => cited.has(b.evidence_id) - cited.has(a.evidence_id)).slice(0, 3);

  return `
  <section class="card verdict ${tone}">
    <div class="verdict-head">
      <div><p class="eyebrow">Answer</p><h2>${verdict}</h2></div>
      <div class="meter" data-level="${level}" role="img" aria-label="${confidence}"><i></i><i></i><i></i><span>${confidence}</span></div>
    </div>
    <div class="prose lead">${prose(report.explanation, ids)}</div>
  </section>

  ${model ? '' : '<p class="notice">The AI write-up was not available for this run, so this shows the most relevant code directly. Running it again may help.</p>'}
  ${report.evidence.length ? '' : '<p class="notice">No Python source relevant to this question was found, so there is nothing to cite. RepoMind currently analyses <code>.py</code> files.</p>'}

  ${supported.length ? `<section class="card block accent"><h3>Root cause &amp; key findings</h3>${claimCards(supported, ids)}</section>` : ''}

  <section class="card block"><h3>Technical explanation</h3><div class="prose">${prose(report.summary, ids)}</div></section>

  ${open.length ? `<section class="card block"><h3>Possible explanations, not yet proven</h3>${claimCards(open, ids)}</section>` : ''}

  ${key.length ? `<section class="block">
    <div class="label-row"><h3>Key evidence</h3><a class="link" href="#/run/${run.id}/evidence">All ${report.evidence.length} sources →</a></div>
    <div class="evidence-cards">${key.map((item) => `
      <button type="button" class="card spot evidence-card" data-evidence="${esc(item.evidence_id)}">
        <span class="eid">${esc(item.evidence_id)}</span>
        <b>${esc(item.symbol || item.path.split('/').pop())}</b>
        <small>${esc(location_(item))}</small>
      </button>`).join('')}</div>
  </section>` : ''}

  ${report.recommended_debugging_steps.length ? `<section class="card block"><h3>Suggested next steps</h3>
    <ol class="checklist">${report.recommended_debugging_steps.map((step) => `
      <li><label><input type="checkbox"><span>${inlineText(step, ids)}</span></label></li>`).join('')}</ol></section>` : ''}

  ${fold('Ruled out', ruledOut.length ? claimCards(ruledOut, ids) : '')}
  ${fold('Alternative explanations', bullets(report.alternative_explanations, ids))}
  ${fold('About this analysis', `
    ${bullets(report.limitations, ids)}
    ${report.warnings.some((w) => /^E\d+:/.test(w)) ? '<p>Some sources were left out because their location could not be verified.</p>' : ''}
    <p class="muted small">Source locations are checked against commit <code>${esc(report.commit_sha.slice(0, 10))}</code>. This confirms the cited lines exist, not that every statement about them is correct.</p>
    ${run.stats ? `<p class="muted small">${run.stats.files} files · ${run.stats.modules} Python modules · ${run.stats.symbols} symbols indexed</p>` : ''}`)}`;
}

function evidenceTab(run, selectedId) {
  const { report } = run;
  if (!report.evidence.length) return '<p class="card empty">No source was retrieved for this question.</p>';
  const cited = citedIds(report);
  const selected = report.evidence.find((e) => e.evidence_id === selectedId)
    ?? report.evidence.find((e) => cited.has(e.evidence_id)) ?? report.evidence[0];
  return `
  <div class="split">
    <aside class="card side">
      <input type="search" data-evidence-search placeholder="Filter sources…" aria-label="Filter sources">
      <ul class="evidence-list">${report.evidence.map((item) => `
        <li data-search="${esc(`${item.path} ${item.symbol ?? ''} ${item.excerpt}`.toLowerCase())}">
          <button type="button" data-pick="${esc(item.evidence_id)}" class="${item === selected ? 'active' : ''}">
            <span class="eid">${esc(item.evidence_id)}</span>
            <span><b>${esc(item.symbol || item.path.split('/').pop())}</b><small>${esc(location_(item))}</small></span>
            ${cited.has(item.evidence_id) ? '<em>Cited</em>' : item.edge_type ? '<em>Via graph</em>' : ''}
          </button>
        </li>`).join('')}
      </ul>
    </aside>
    <div class="card viewer" data-viewer></div>
  </div>`;
}

function showEvidence(container, run, id) {
  const item = run.report.evidence.find((e) => e.evidence_id === id);
  if (!item) return;
  const shown = item.excerpt.split('\n').length;
  const truncated = item.start_line + shown - 1 < item.end_line;
  const link = githubLink(run.repoUrl, run.commit, item.path, item.start_line, item.end_line);
  container.querySelector('[data-viewer]').innerHTML = `
    <header class="viewer-head">
      <div><b>${esc(item.symbol || item.path.split('/').pop())}</b><small>${esc(location_(item))}</small></div>
      <div class="actions">
        <button type="button" class="btn btn-ghost btn-sm" data-copy-code>Copy</button>
        <a class="btn btn-ghost btn-sm" href="#/run/${run.id}/explorer?file=${encodeURIComponent(item.path)}&from=${item.start_line}&to=${item.end_line}">Open file</a>
        ${link ? `<a class="btn btn-ghost btn-sm" href="${esc(link)}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>` : ''}
      </div>
    </header>
    ${codeBlock(item.excerpt, { path: item.path, start: item.start_line })}
    ${truncated ? '<p class="muted small pad">Preview shortened. Open the file to see the full range.</p>' : ''}`;
  container.querySelector('[data-copy-code]').addEventListener('click', () => copy(item.excerpt));
  container.querySelectorAll('[data-pick]').forEach((b) => b.classList.toggle('active', b.dataset.pick === id));
}

function toMarkdown(run) {
  const { report } = run;
  const list = (title, items) => (items.length ? `\n## ${title}\n${items.map((i) => `- ${naturalise(i)}`).join('\n')}\n` : '');
  return `# ${displayName(run)}\n\n**Question:** ${run.question}\n**Commit:** ${report.commit_sha}\n**Answer:** ${verdictOf(report)[0]} (${report.confidence} confidence)\n\n${naturalise(report.explanation)}\n\n## Technical explanation\n${naturalise(report.summary)}\n`
    + list('Evidence', report.evidence.map((e) => `${e.evidence_id}: ${location_(e)} ${e.symbol ?? ''}`))
    + list('Suggested next steps', report.recommended_debugging_steps)
    + list('Limitations', report.limitations);
}

export function renderResults(view, id, tab, query) {
  const run = getRun(id);
  const active = TABS.some(([key]) => key === tab) ? tab : 'findings';
  view.innerHTML = `
  <section class="page ${active === 'findings' ? 'medium' : ''}">
    <header class="result-head">
      <div>
        <p class="eyebrow">${esc(displayName(run))} · <code>${esc((run.commit ?? '').slice(0, 7))}</code>${run.finishedAt ? ` · ${duration((run.finishedAt - run.startedAt) / 1000)}` : ''}</p>
        <h1>${esc(run.question)}</h1>
      </div>
      <div class="actions">
        <button type="button" class="btn btn-ghost btn-sm" data-export>Copy report</button>
        <button type="button" class="btn btn-ghost btn-sm" data-rerun>Run again</button>
        <a class="btn btn-primary btn-sm" href="#/investigate?repo=${encodeURIComponent(run.repo)}">New question</a>
      </div>
    </header>
    <nav class="tabs" aria-label="Result sections">
      ${TABS.map(([key, label]) => `<a href="#/run/${run.id}/${key}" ${key === active ? 'aria-current="page"' : ''}>${label}${key === 'evidence' ? `<span>${run.report.evidence.length}</span>` : ''}</a>`).join('')}
    </nav>
    <div data-tab></div>
  </section>`;

  const body = view.querySelector('[data-tab]');
  let cleanup = () => {};
  let disposed = false;

  view.querySelector('[data-export]').addEventListener('click', () => copy(toMarkdown(run)));
  view.querySelector('[data-rerun]').addEventListener('click', async (event) => {
    event.currentTarget.disabled = true;
    try {
      location.hash = `#/run/${await startRun(run.repo, run.question)}`;
    } catch (failure) {
      toast(failure.message);
      view.querySelector('[data-rerun]').disabled = false;
    }
  });

  body.addEventListener('click', (event) => {
    const cite = event.target.closest('[data-evidence]');
    if (cite) location.hash = `#/run/${run.id}/evidence?e=${cite.dataset.evidence}`;
    const pick = event.target.closest('[data-pick]');
    if (pick) showEvidence(body, run, pick.dataset.pick);
  });

  if (active === 'findings') body.innerHTML = findings(run);
  else if (active === 'evidence') {
    body.innerHTML = evidenceTab(run, query.get('e'));
    const first = body.querySelector('[data-pick].active');
    if (first) showEvidence(body, run, first.dataset.pick);
    body.querySelector('[data-evidence-search]')?.addEventListener('input', (event) => {
      const needle = event.target.value.trim().toLowerCase();
      body.querySelectorAll('[data-search]').forEach((li) => { li.hidden = !li.dataset.search.includes(needle); });
    });
  } else {
    body.innerHTML = '<div class="card empty"><span class="spinner"></span> Loading workspace…</div>';
    loadWorkspace(run.id).then((workspace) => {
      if (disposed) return;
      cleanup = active === 'explorer'
        ? renderExplorer(body, run, workspace, query)
        : renderGraph(body, run, workspace);
    }).catch((failure) => {
      if (disposed) return;
      body.innerHTML = `<div class="card empty"><p>${failure.status === 404
        ? 'The file tree and graph are kept only while the server is running. Use “Run again” to rebuild them; your findings are still saved.'
        : esc(failure.message)}</p></div>`;
    });
  }

  return () => {
    disposed = true;
    cleanup();
  };
}

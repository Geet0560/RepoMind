import { api, codeBlock, copy, esc, githubLink, reducedMotion } from './util.js';

function buildTree(files) {
  const root = { dirs: new Map(), files: [] };
  for (const file of files) {
    const parts = file.path.split('/');
    let node = root;
    for (const part of parts.slice(0, -1)) {
      if (!node.dirs.has(part)) node.dirs.set(part, { dirs: new Map(), files: [] });
      node = node.dirs.get(part);
    }
    node.files.push({ name: parts.at(-1), path: file.path });
  }
  return root;
}

function fileButton(path, label, marked, extra = '') {
  return `<button type="button" class="file" data-file="${esc(path)}" title="${esc(path)}">${esc(label)}${marked.has(path) ? '<i class="dot" title="Used as evidence"></i>' : ''}${extra}</button>`;
}

function treeHtml(node, marked, open, prefix = '') {
  const dirs = [...node.dirs].sort(([a], [b]) => a.localeCompare(b)).map(([name, child]) => {
    const path = `${prefix}${name}/`;
    const expanded = open.some((file) => file.startsWith(path));
    return `<li><details ${expanded ? 'open' : ''}><summary>${esc(name)}</summary>${treeHtml(child, marked, open, path)}</details></li>`;
  });
  const files = node.files.map((file) => `<li>${fileButton(file.path, file.name, marked)}</li>`);
  return `<ul>${dirs.join('')}${files.join('')}</ul>`;
}

export function renderExplorer(container, run, workspace, query) {
  const { files } = workspace;
  if (!files.length) {
    container.innerHTML = '<p class="card empty">This repository has no files of a supported type.</p>';
    return () => {};
  }
  const evidence = run.report.evidence;
  const marked = new Set(evidence.map((e) => e.path));
  const tree = treeHtml(buildTree(files), marked, [...marked, query.get('file') ?? '']);

  container.innerHTML = `
  <div class="split explorer">
    <aside class="card side">
      <input type="search" placeholder="Search files and symbols…" aria-label="Search files and symbols">
      <div class="tree" data-tree>${tree}</div>
      <p class="muted small pad">${files.length} files · <i class="dot"></i> used as evidence</p>
    </aside>
    <div class="card viewer" data-viewer></div>
  </div>`;

  const viewer = container.querySelector('[data-viewer]');
  const treeNode = container.querySelector('[data-tree]');
  const search = container.querySelector('input[type=search]');
  let request = 0;

  async function open(path, from = 0, to = 0) {
    const file = files.find((f) => f.path === path);
    if (!file) return;
    const current = ++request;
    container.querySelectorAll('[data-file]').forEach((b) => b.classList.toggle('active', b.dataset.file === path));
    viewer.innerHTML = '<div class="empty"><span class="spinner"></span> Loading file…</div>';
    try {
      const { content } = await api(`/api/investigations/${run.id}/file?path=${encodeURIComponent(path)}`);
      if (current !== request) return;
      const link = githubLink(run.repoUrl, run.commit, path);
      const hit = evidence.find((e) => e.path === path && e.symbol);
      const start = from || hit?.start_line || 0;
      const end = to || hit?.end_line || 0;
      viewer.innerHTML = `
        <header class="viewer-head">
          <div><b>${esc(path.split('/').pop())}</b><small>${esc(path)}</small></div>
          <div class="actions">
            <button type="button" class="btn btn-ghost btn-sm" data-copy-file>Copy</button>
            ${link ? `<a class="btn btn-ghost btn-sm" href="${esc(link)}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>` : ''}
          </div>
        </header>
        ${file.symbols.length ? `<div class="outline">${file.symbols.map((s) => `
          <button type="button" data-jump="${s.start_line}" data-end="${s.end_line}"><em>${esc(s.kind)}</em>${esc(s.name)}</button>`).join('')}</div>` : ''}
        ${codeBlock(content, { path, from: start, to: end })}`;
      viewer.querySelector('[data-copy-file]').addEventListener('click', () => copy(content));
      if (start) scrollToLine(start);
    } catch (failure) {
      if (current === request) viewer.innerHTML = `<p class="empty">${esc(failure.message)}</p>`;
    }
  }

  function scrollToLine(line) {
    const code = viewer.querySelector('.code');
    const row = viewer.querySelector(`tr[data-line="${line}"]`);
    if (!code || !row) return;
    const top = row.getBoundingClientRect().top - code.getBoundingClientRect().top + code.scrollTop - 60;
    code.scrollTo({ top, behavior: reducedMotion() ? 'auto' : 'smooth' });
  }

  container.addEventListener('click', (event) => {
    const file = event.target.closest('[data-file]');
    if (file) open(file.dataset.file, Number(file.dataset.from || 0), Number(file.dataset.to || 0));
    const jump = event.target.closest('[data-jump]');
    if (jump) {
      const from = Number(jump.dataset.jump);
      const to = Number(jump.dataset.end);
      viewer.querySelectorAll('tr[data-line]').forEach((row) => {
        row.classList.toggle('hl', row.dataset.line >= from && Number(row.dataset.line) <= to);
      });
      scrollToLine(from);
    }
  });

  search.addEventListener('input', () => {
    const needle = search.value.trim().toLowerCase();
    if (!needle) {
      treeNode.innerHTML = tree;
      return;
    }
    const results = [];
    for (const file of files) {
      if (file.path.toLowerCase().includes(needle)) results.push(fileButton(file.path, file.path, marked));
      for (const s of file.symbols) {
        if (s.name.toLowerCase().includes(needle)) {
          results.push(`<button type="button" class="file symbol" data-file="${esc(file.path)}" data-from="${s.start_line}" data-to="${s.end_line}"><b>${esc(s.name)}</b><small>${esc(file.path)}</small></button>`);
        }
      }
      if (results.length >= 200) break;
    }
    treeNode.innerHTML = results.length ? results.join('') : '<p class="muted small pad">No matches.</p>';
  });

  const initial = query.get('file')
    || evidence.find((e) => files.some((f) => f.path === e.path))?.path
    || files[0].path;
  open(initial, Number(query.get('from') || 0), Number(query.get('to') || 0));
  return () => { request += 1; };
}

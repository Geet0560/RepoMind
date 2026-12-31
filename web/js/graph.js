import { esc, reducedMotion } from './util.js';

const SVG = 'http://www.w3.org/2000/svg';
const KINDS = { module: 'Module', class: 'Class', function: 'Function', method: 'Method', import: 'Import' };
const EDGE_TYPES = { CALLS: 'Calls', CONTAINS: 'Contains', IMPORTS: 'Imports', REFERENCE: 'Uses', INHERITS: 'Inherits' };
const VERBS = { CALLS: 'calls', CONTAINS: 'contains', IMPORTS: 'imports', REFERENCE: 'uses', INHERITS: 'inherits' };

const short = (label) => {
  const text = label.includes('/') ? label.split('/').pop() : label;
  return text.length > 30 ? `${text.slice(0, 29)}…` : text;
};

function layout(nodes, edges) {
  nodes.forEach((node, i) => {
    const angle = i * 2.399963;
    const radius = 40 * Math.sqrt(i + 1);
    Object.assign(node, { x: radius * Math.cos(angle), y: radius * Math.sin(angle), vx: 0, vy: 0 });
  });
  return function step(alpha) {
    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        const a = nodes[i];
        const b = nodes[j];
        let dx = b.x - a.x || 0.1;
        const dy = b.y - a.y || 0.1;
        const d2 = dx * dx + dy * dy;
        const force = (9000 * alpha) / d2;
        dx *= force / Math.sqrt(d2);
        const fy = (dy * force) / Math.sqrt(d2);
        a.vx -= dx; a.vy -= fy; b.vx += dx; b.vy += fy;
      }
    }
    for (const edge of edges) {
      const dx = edge.to.x - edge.from.x;
      const dy = edge.to.y - edge.from.y;
      const distance = Math.hypot(dx, dy) || 1;
      const pull = ((distance - 120) / distance) * 0.06 * alpha;
      edge.from.vx += dx * pull; edge.from.vy += dy * pull;
      edge.to.vx -= dx * pull; edge.to.vy -= dy * pull;
    }
    for (const node of nodes) {
      node.vx -= node.x * 0.012 * alpha;
      node.vy -= node.y * 0.018 * alpha;
      if (!node.pinned) {
        node.x += Math.max(-30, Math.min(30, node.vx));
        node.y += Math.max(-30, Math.min(30, node.vy));
      }
      node.vx *= 0.6;
      node.vy *= 0.6;
    }
  };
}

function traceList(run, nodes, edges) {
  const calls = edges.filter((e) => ['CALLS', 'REFERENCE', 'INHERITS'].includes(e.type) && (e.from.seed || e.to.seed)).slice(0, 14);
  if (!calls.length) {
    return '<p class="muted">No static call links were found between the evidence and other symbols. The graph below shows containment and imports.</p>';
  }
  const chip = (node) => `<button type="button" class="chip ${node.seed ? 'seed' : ''}" data-node="${esc(node.id)}"><b>${esc(node.label)}</b><small>${esc(node.path ?? '')}</small></button>`;
  return `<ul class="call-list">${calls.map((e) => `<li>${chip(e.from)}<span class="arrow">${VERBS[e.type]}${e.confidence === 'low' ? ' (likely)' : ''}</span>${chip(e.to)}</li>`).join('')}</ul>`;
}

export function renderGraph(container, run, workspace) {
  const nodes = workspace.graph.nodes.map((n) => ({ ...n }));
  if (!nodes.length) {
    container.innerHTML = '<p class="card empty">There are no symbols to graph for this investigation.</p>';
    return () => {};
  }
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const edges = workspace.graph.edges.map((e) => ({ ...e, from: byId.get(e.source), to: byId.get(e.target) }));

  container.innerHTML = `
  <section class="card block">
    <h3>Call trace around the evidence</h3>
    ${traceList(run, nodes, edges)}
  </section>
  <section class="card graph-card">
    <div class="graph-toolbar">
      <input type="search" placeholder="Find a symbol…" aria-label="Find a symbol in the graph">
      <div class="filters">${Object.entries(EDGE_TYPES).map(([key, label]) =>
        `<button type="button" class="filter ${key}" data-edge="${key}" aria-pressed="true">${label}</button>`).join('')}</div>
      <div class="zoom">
        <button type="button" class="icon-btn" data-zoom="1.25" aria-label="Zoom in">+</button>
        <button type="button" class="icon-btn" data-zoom="0.8" aria-label="Zoom out">−</button>
        <button type="button" class="btn btn-ghost btn-sm" data-fit>Fit</button>
      </div>
    </div>
    <div class="graph-stage">
      <svg role="group" aria-label="Dependency graph">
        <defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 8 4 0 8z"/></marker></defs>
        <g></g>
      </svg>
      <aside class="graph-info" hidden></aside>
    </div>
    <div class="legend">${Object.entries(KINDS).map(([key, label]) => `<span><i class="k-${key}"></i>${label}</span>`).join('')}<span><i class="k-seed"></i>Evidence</span></div>
    <p class="muted small pad">The neighbourhood of the retrieved evidence (up to 60 symbols). Links come from static analysis; those marked “likely” are matched by name only.</p>
  </section>`;

  const svg = container.querySelector('svg');
  const world = svg.querySelector('g');
  const info = container.querySelector('.graph-info');
  const create = (tag, attributes, parent) => {
    const element = document.createElementNS(SVG, tag);
    Object.entries(attributes).forEach(([k, v]) => element.setAttribute(k, v));
    parent.append(element);
    return element;
  };

  for (const edge of edges) {
    edge.element = create('line', { class: `edge ${edge.type}`, 'marker-end': 'url(#arrow)' }, world);
  }
  for (const node of nodes) {
    node.element = create('g', { class: `gnode k-${node.kind}${node.seed ? ' seed' : ''}`, tabindex: '0', role: 'button', 'aria-label': `${node.kind} ${node.label}` }, world);
    node.element.dataset.node = node.id;
    node.radius = node.seed ? 10 : 7;
    if (node.seed) create('circle', { class: 'halo', r: 17 }, node.element);
    create('circle', { class: 'core', r: node.radius }, node.element);
    create('text', { y: node.radius + 15 }, node.element).textContent = short(node.label);
  }

  const view = { x: 0, y: 0, k: 1 };
  const applyView = () => world.setAttribute('transform', `translate(${view.x} ${view.y}) scale(${view.k})`);
  const draw = () => {
    for (const edge of edges) {
      const dx = edge.to.x - edge.from.x;
      const dy = edge.to.y - edge.from.y;
      const d = Math.hypot(dx, dy) || 1;
      const r = edge.to.radius + 3;
      edge.element.setAttribute('x1', edge.from.x);
      edge.element.setAttribute('y1', edge.from.y);
      edge.element.setAttribute('x2', edge.to.x - (dx / d) * r);
      edge.element.setAttribute('y2', edge.to.y - (dy / d) * r);
    }
    for (const node of nodes) node.element.setAttribute('transform', `translate(${node.x} ${node.y})`);
  };

  const fit = () => {
    const { width, height } = svg.getBoundingClientRect();
    const xs = nodes.map((n) => n.x);
    const ys = nodes.map((n) => n.y);
    const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    view.k = Math.max(0.25, Math.min(1.4, (width - 90) / (maxX - minX || 1), (height - 90) / (maxY - minY || 1)));
    view.x = width / 2 - ((minX + maxX) / 2) * view.k;
    view.y = height / 2 - ((minY + maxY) / 2) * view.k;
    applyView();
  };

  const step = layout(nodes, edges);
  let alpha = 1;
  let frame = 0;
  // Settle most of the way before fitting, so the opening animation does not drift off-screen.
  for (let i = 0; i < 320; i += 1) { step(alpha); alpha *= 0.985; }
  draw();
  fit();
  alpha = 0;
  const animate = () => {
    step(alpha);
    alpha *= 0.96;
    draw();
    frame = alpha > 0.02 ? requestAnimationFrame(animate) : 0;
  };
  const reheat = (value = 0.3) => {
    alpha = Math.max(alpha, value);
    if (!frame) frame = requestAnimationFrame(animate);
  };
  if (!reducedMotion()) reheat(0.08);

  let selected = null;
  const focus = (node) => {
    const near = new Set(node ? [node] : []);
    for (const edge of edges) {
      const on = node && (edge.from === node || edge.to === node);
      edge.element.classList.toggle('on', Boolean(on));
      if (on) { near.add(edge.from); near.add(edge.to); }
    }
    for (const n of nodes) n.element.classList.toggle('on', near.has(n));
    svg.classList.toggle('focused', Boolean(node));
  };

  const select = (node) => {
    selected = node;
    focus(node);
    info.hidden = !node;
    if (!node) return;
    const related = (list, key) => list.map((e) => `<li><button type="button" data-node="${esc(e[key].id)}">${esc(short(e[key].label))}</button><em>${e.type.toLowerCase()}</em></li>`).join('');
    const incoming = edges.filter((e) => e.to === node);
    const outgoing = edges.filter((e) => e.from === node);
    const hasFile = node.path && workspace.files.some((f) => f.path === node.path);
    info.innerHTML = `
      <button type="button" class="icon-btn close" data-close aria-label="Close details">✕</button>
      <p class="eyebrow">${KINDS[node.kind] ?? esc(node.kind)}${node.seed ? ' · evidence' : ''}</p>
      <h4>${esc(node.label)}</h4>
      ${node.path ? `<small>${esc(node.path)}${node.start_line ? `:${node.start_line}-${node.end_line}` : ''}</small>` : ''}
      ${hasFile ? `<a class="btn btn-primary btn-sm" href="#/run/${run.id}/explorer?file=${encodeURIComponent(node.path)}&from=${node.start_line ?? 0}&to=${node.end_line ?? 0}">Open code</a>` : ''}
      ${incoming.length ? `<p class="eyebrow">Incoming</p><ul>${related(incoming, 'from')}</ul>` : ''}
      ${outgoing.length ? `<p class="eyebrow">Outgoing</p><ul>${related(outgoing, 'to')}</ul>` : ''}`;
  };

  let drag = null;
  svg.addEventListener('pointerdown', (event) => {
    const node = byId.get(event.target.closest('.gnode')?.dataset.node);
    drag = { node, x: event.clientX, y: event.clientY, moved: false };
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener('pointermove', (event) => {
    if (!drag) {
      if (!selected) focus(byId.get(event.target.closest('.gnode')?.dataset.node));
      return;
    }
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    drag.x = event.clientX;
    drag.y = event.clientY;
    if (drag.node) {
      drag.node.pinned = true;
      drag.node.x += dx / view.k;
      drag.node.y += dy / view.k;
      draw();
      reheat(0.15);
    } else {
      view.x += dx;
      view.y += dy;
      applyView();
    }
  });
  const release = () => {
    if (drag?.node) drag.node.pinned = false;
    if (drag && !drag.moved) select(drag.node ?? null);
    drag = null;
  };
  svg.addEventListener('pointerup', release);
  svg.addEventListener('pointercancel', release);

  const zoom = (factor, cx, cy) => {
    const k = Math.max(0.2, Math.min(3, view.k * factor));
    view.x = cx - ((cx - view.x) / view.k) * k;
    view.y = cy - ((cy - view.y) / view.k) * k;
    view.k = k;
    applyView();
  };
  svg.addEventListener('wheel', (event) => {
    event.preventDefault();
    const box = svg.getBoundingClientRect();
    zoom(event.deltaY < 0 ? 1.12 : 0.89, event.clientX - box.left, event.clientY - box.top);
  }, { passive: false });
  svg.addEventListener('keydown', (event) => {
    const node = byId.get(event.target.closest('.gnode')?.dataset.node);
    if (node && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      select(node);
    }
  });

  container.addEventListener('click', (event) => {
    const zoomButton = event.target.closest('[data-zoom]');
    if (zoomButton) {
      const box = svg.getBoundingClientRect();
      zoom(Number(zoomButton.dataset.zoom), box.width / 2, box.height / 2);
    }
    if (event.target.closest('[data-fit]')) { select(null); fit(); }
    if (event.target.closest('[data-close]')) select(null);
    const filter = event.target.closest('[data-edge]');
    if (filter) {
      const on = filter.getAttribute('aria-pressed') !== 'true';
      filter.setAttribute('aria-pressed', String(on));
      svg.classList.toggle(`hide-${filter.dataset.edge}`, !on);
    }
    const pick = event.target.closest('button[data-node]');
    if (pick) {
      const node = byId.get(pick.dataset.node);
      select(node);
      const box = svg.getBoundingClientRect();
      view.x = box.width / 2 - node.x * view.k;
      view.y = box.height / 2 - node.y * view.k;
      applyView();
      container.querySelector('.graph-card').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  });

  container.querySelector('input[type=search]').addEventListener('input', (event) => {
    const needle = event.target.value.trim().toLowerCase();
    select(null);
    if (!needle) return;
    const matches = nodes.filter((n) => n.label.toLowerCase().includes(needle));
    nodes.forEach((n) => n.element.classList.toggle('on', matches.includes(n)));
    svg.classList.add('focused');
  });

  return () => cancelAnimationFrame(frame);
}

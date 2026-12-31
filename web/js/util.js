const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

// Repository content and model output are untrusted: everything rendered goes through esc().
export const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ENTITIES[c]);

const LABELS = {
  insufficient_evidence: 'not enough evidence',
  'insufficient evidence': 'not enough evidence',
  not_present: 'not present',
  partially_present: 'partially present',
};

export const naturalise = (text) =>
  String(text ?? '').replace(/\b(insufficient[_ ]evidence|not_present|partially_present)\b/gi, (m) => LABELS[m.toLowerCase()]);

function inline(text, evidenceIds) {
  return text
    .split(/(`[^`\n]+`)/)
    .map((part) => {
      if (part.length > 2 && part.startsWith('`') && part.endsWith('`')) {
        return `<code>${esc(part.slice(1, -1))}</code>`;
      }
      return esc(naturalise(part))
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/\bE(\d{1,3})\b/g, (match) =>
          evidenceIds.has(match)
            ? `<button type="button" class="cite" data-evidence="${match}" title="Show evidence ${match}">${match}</button>`
            : match);
    })
    .join('');
}

export function prose(text, evidenceIds = new Set()) {
  const blocks = String(text ?? '').split(/```[\w-]*\n?/);
  return blocks
    .map((block, index) => {
      if (index % 2) return `<pre class="snippet">${esc(block.replace(/\n$/, ''))}</pre>`;
      let html = '';
      let list = [];
      const flush = () => {
        if (list.length) html += `<ul>${list.map((item) => `<li>${item}</li>`).join('')}</ul>`;
        list = [];
      };
      for (const line of block.split('\n')) {
        const bullet = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
        if (bullet) list.push(inline(bullet[1], evidenceIds));
        else {
          flush();
          if (line.trim()) html += `<p>${inline(line.trim(), evidenceIds)}</p>`;
        }
      }
      flush();
      return html;
    })
    .join('');
}

export const inlineText = (text, evidenceIds = new Set()) => inline(String(text ?? ''), evidenceIds);

const TOKEN = /(#[^\n]*)|((?:\b[rRbBuUfF]{1,2})?(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?))|(^[ \t]*@[\w.]+)|\b(False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield)\b|\b(\d[\d_]*(?:\.\d+)?)\b|\b([A-Za-z_]\w*)(?=\s*\()/gm;
const CLASSES = ['com', 'str', 'dec', 'kw', 'num', 'fn'];

/** Highlighted HTML, one string per source line. */
export function highlight(source, path = '') {
  if (path && !path.endsWith('.py')) return source.split('\n').map(esc);
  const lines = [''];
  const push = (text, cls) => {
    text.split('\n').forEach((piece, i) => {
      if (i) lines.push('');
      if (piece) lines[lines.length - 1] += cls ? `<span class="t-${cls}">${esc(piece)}</span>` : esc(piece);
    });
  };
  let last = 0;
  for (const match of source.matchAll(TOKEN)) {
    push(source.slice(last, match.index));
    push(match[0], CLASSES[match.slice(1).findIndex((group) => group !== undefined)]);
    last = match.index + match[0].length;
  }
  push(source.slice(last));
  return lines;
}

export function codeBlock(source, { path = '', start = 1, from = 0, to = 0 } = {}) {
  const rows = highlight(source.replace(/\r\n?/g, '\n').replace(/\n$/, ''), path)
    .map((html, i) => {
      const n = start + i;
      return `<tr data-line="${n}"${n >= from && n <= to ? ' class="hl"' : ''}><td class="ln">${n}</td><td class="lc">${html || ' '}</td></tr>`;
    })
    .join('');
  return `<div class="code"><table><tbody>${rows}</tbody></table></div>`;
}

export function githubLink(repoUrl, commit, path, start, end) {
  if (!repoUrl || !/^https:\/\/github\.com\//.test(repoUrl)) return '';
  const encoded = path.split('/').map(encodeURIComponent).join('/');
  const anchor = start ? `#L${start}-L${end}` : '';
  return `${repoUrl}/blob/${commit}/${encoded}${anchor}`;
}

export async function api(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    const error = new Error('Cannot reach the RepoMind server. Check that it is running.');
    error.status = 0;
    throw error;
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return body;
}

export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast('Copied to clipboard');
  } catch {
    toast('Copying is not available in this browser');
  }
}

let toastTimer;
export function toast(message) {
  const node = document.getElementById('toast');
  node.textContent = message;
  node.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove('show'), 2600);
}

export const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export const timeAgo = (ms) => {
  const seconds = Math.max(0, (Date.now() - ms) / 1000);
  if (seconds < 60) return 'just now';
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
};

export const duration = (seconds) => {
  const s = Math.max(0, Math.round(seconds));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`;
};

import { codeBlock, reducedMotion } from './util.js';

const FEATURES = [
  ['wide', 'Evidence, not guesswork', 'Answers come with the file paths and line ranges they were drawn from, pinned to the exact commit, so you can check them yourself.', 'M4 7h16M4 12h10M4 17h7m6-3 3 3-3 3'],
  ['', 'Dependency graph', 'See which symbols call, contain and import each other around the code that matters.', 'M6 6h.01M18 8h.01M12 18h.01M6 6l12 2M6 6l6 12m6-10-6 10'],
  ['', 'Symbol-aware search', 'Code is split by function, method and class using the Python syntax tree, not arbitrary text windows.', 'M11 19a8 8 0 1 1 0-16 8 8 0 0 1 0 16Zm10 2-4.3-4.3'],
  ['', 'Read-only by design', 'Repositories are cloned and parsed. Their code is never executed.', 'M12 3 4 6v6c0 5 3.4 8 8 9 4.600-1 8-4 8-9V6l-8-3Zm-3 9 2 2 4-4'],
  ['wide', 'Honest confidence', 'Every answer carries a confidence level. When the code does not settle a question, RepoMind says so and shows what to check next.', 'M4 19a8 8 0 1 1 16 0M12 19l4-6'],
];

const STEPS = [
  ['Snapshot', 'Point RepoMind at a GitHub repository. It is cloned and pinned to one commit.'],
  ['Map', 'Python files are parsed into modules, classes and functions, then linked into a dependency graph.'],
  ['Retrieve', 'Keyword and semantic search find the relevant source, then call links pull in the code around it.'],
  ['Explain', 'A language model reasons over that evidence and cites it. Citation locations are checked against the snapshot.'],
];

const DEMO_CODE = `def refresh(token):
    claims = decode(token)
    if claims.expires_at < now():
        raise TokenExpired()
    return issue(claims.user_id)`;

export function renderLanding(view) {
  view.innerHTML = `
  <section class="hero">
    <span class="pill"><i class="dot"></i> Code investigation agent for Python repositories</span>
    <h1>Your codebase.<br><span class="grad">Understood.</span></h1>
    <p class="lede">An autonomous AI agent that understands your repository, traces dependencies, investigates bugs, and explains your code with evidence.</p>
    <div class="cta-row">
      <a class="btn btn-primary btn-lg" href="#/investigate">Start investigating <span aria-hidden="true">→</span></a>
      <button type="button" class="btn btn-ghost btn-lg" data-scroll="how">See how it works</button>
    </div>

    <figure class="preview reveal" data-preview>
      <div class="preview-bar"><span></span><span></span><span></span><em>Illustrative example</em></div>
      <div class="preview-body">
        <div class="preview-side">
          <p class="eyebrow">Question</p>
          <p class="typed"><span data-typed></span><i class="caret"></i></p>
          <ol class="mini-timeline">
            <li>Cloning snapshot</li><li>Mapping dependencies</li><li>Indexing symbols</li><li>Reasoning over evidence</li>
          </ol>
        </div>
        <div class="preview-main">
          <div class="preview-answer">
            <p class="eyebrow">Finding</p>
            <h3>Expired tokens are rejected before a new one is issued</h3>
            <div class="meter" data-level="3"><i></i><i></i><i></i><span>High confidence</span></div>
          </div>
          <p class="file-tag">auth/session.py · lines 12–16</p>
          ${codeBlock(DEMO_CODE, { start: 12, from: 14, to: 15 })}
        </div>
      </div>
    </figure>
  </section>

  <section class="section" id="features">
    <header class="section-head reveal"><p class="eyebrow">Features</p><h2>Built for people who need to be sure</h2></header>
    <div class="bento">
      ${FEATURES.map(([size, title, text, icon]) => `
        <article class="card feature spot reveal ${size}">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icon}"/></svg>
          <h3>${title}</h3><p>${text}</p>
        </article>`).join('')}
    </div>
  </section>

  <section class="section" id="how">
    <header class="section-head reveal"><p class="eyebrow">How it works</p><h2>From repository to answer in four steps</h2></header>
    <ol class="steps">
      ${STEPS.map(([title, text], i) => `
        <li class="card spot reveal"><span class="step-no">0${i + 1}</span><h3>${title}</h3><p>${text}</p></li>`).join('')}
    </ol>
  </section>

  <section class="section showcase">
    <div class="reveal">
      <p class="eyebrow">AI-powered investigation</p>
      <h2>Ask the question you would ask a senior engineer</h2>
      <p class="muted">Pick an example to open it in the workspace.</p>
      <div class="question-list">
        ${['Why does the authentication flow fail?', 'Does this project persist chat history?', 'Where is user input validated?', 'How is configuration loaded?']
          .map((q) => `<button type="button" class="question-chip" data-ask="${q}">${q}<span aria-hidden="true">↗</span></button>`).join('')}
      </div>
    </div>
    <div class="trace card reveal" aria-label="Illustrative dependency trace">
      <p class="eyebrow">Illustrative dependency trace</p>
      ${[['login_route', 'api/routes.py'], ['authenticate', 'auth/service.py'], ['refresh', 'auth/session.py'], ['decode', 'auth/tokens.py']]
        .map(([name, path], i) => `${i ? '<div class="trace-link"><span>calls</span></div>' : ''}<div class="trace-node"><b>${name}</b><small>${path}</small></div>`).join('')}
    </div>
  </section>

  <section class="section">
    <div class="cta card reveal">
      <h2>Stop guessing how your code works.</h2>
      <p>Point RepoMind at a repository and ask.</p>
      <a class="btn btn-primary btn-lg" href="#/investigate">Start your first investigation <span aria-hidden="true">→</span></a>
    </div>
  </section>

  <footer class="footer">
    <div><strong>RepoMind</strong><p>Evidence-grounded code investigation.</p></div>
    <nav aria-label="Product"><p>Product</p><a href="#/investigate">Investigate</a><a href="#/history">History</a><a href="#/graph">Dependency graph</a></nav>
    <nav aria-label="Learn"><p>Learn</p><button type="button" data-scroll="features">Features</button><button type="button" data-scroll="how">How it works</button></nav>
    <nav aria-label="Developers"><p>Developers</p><a href="/docs" target="_blank" rel="noopener">API reference</a></nav>
  </footer>`;

  return animatePreview(view.querySelector('[data-preview]'));
}

function animatePreview(preview) {
  const typed = preview.querySelector('[data-typed]');
  const steps = [...preview.querySelectorAll('.mini-timeline li')];
  const question = 'What happens when a refresh token has expired?';
  if (reducedMotion()) {
    typed.textContent = question;
    steps.forEach((li) => li.classList.add('done'));
    preview.classList.add('answered');
    return () => {};
  }
  let tick = 0;
  const typingEnd = question.length;
  const total = typingEnd + 110;
  const timer = setInterval(() => {
    const t = tick % total;
    typed.textContent = question.slice(0, Math.min(t, typingEnd));
    const stage = t < typingEnd ? -1 : Math.floor((t - typingEnd) / 12);
    steps.forEach((li, i) => {
      li.classList.toggle('done', stage > i);
      li.classList.toggle('active', stage === i);
    });
    preview.classList.toggle('answered', stage >= steps.length);
    tick += 1;
  }, 60);
  return () => clearInterval(timer);
}

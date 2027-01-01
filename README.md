# RepoMind

RepoMind is a Python-first, commit-pinned code investigation prototype based on the supplied implementation roadmap. It ingests a local or public Git repository, parses Python AST symbols, builds a typed dependency graph, retrieves evidence, and produces bounded, evidence-grounded investigation reports.

RepoMind never executes repository code.

## Quick start

```powershell
git clone https://github.com/Geet0560/RepoMind.git
cd RepoMind
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
python -m pytest -q
streamlit run app\streamlit_app.py
```

For Groq-backed report generation, set `LLM_API_KEY` and `LLM_MODEL` in `.env`. The tested fallback model is `openai/gpt-oss-20b`. Without a key, RepoMind uses a deterministic evidence summary fallback.

## How an investigation works

1. Python files are parsed into functions, classes and top-level code, keeping every line. README and config files are indexed too.
2. Calls, references and inheritance are resolved through scope and imports. Name-only matches are marked low confidence.
3. Keyword (BM25) and local embedding search (`bge-small`) are fused. Small repositories are sent whole.
4. A LangGraph workflow retrieves, follows graph links, asks the model, and can fetch more code once if the model says it needs it.
5. Citations of unknown evidence are removed and cited line ranges are checked.

The embedding model (about 130 MB) downloads on first use. Set `EMBEDDING_MODEL=` to use keyword search only, and `MAX_CONTEXT_CHARS` to fit your model's rate limit. Source excerpts are sent to the configured LLM provider; common credential patterns are redacted first, which is not a guarantee.

Measured results and their limits are in [evaluation/README.md](evaluation/README.md).

## Web UI

```powershell
uvicorn app.api:app
```

Open `http://127.0.0.1:8000/`. The UI provides investigation with live progress, results, evidence viewer, repository explorer, dependency graph, history and a `Ctrl+K` command menu. It is plain HTML, CSS and JavaScript in `web/`, with no build step.

It runs the same pipeline as `POST /investigate`, through these additional endpoints in `app/ui_api.py`:

- `POST /api/investigations` starts an investigation.
- `GET /api/investigations/{id}` returns progress, report, file list and graph.
- `GET /api/investigations/{id}/file?path=` returns a file from that snapshot.

Workspaces are held in memory, so the file tree and graph are lost when the server restarts. History and findings are saved in the browser. The server has no authentication: keep it bound to `127.0.0.1`.

The Streamlit prototype (`streamlit run app\streamlit_app.py`) still works.

## API

```powershell
uvicorn app.api:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Streamlit Community deployment

Public demo: https://geet0560-repomind-streamlit-app-uspcgb.streamlit.app/

The deployable entrypoint is [streamlit_app.py](streamlit_app.py). It runs the existing Streamlit prototype and uses Streamlit secrets for credentials.

1. Push this repository to GitHub.
2. Open Streamlit Community Cloud and deploy `streamlit_app.py`.
3. In **App settings → Secrets**, add values in TOML format. Use [`.streamlit/secrets.toml.example`](.streamlit/secrets.toml.example) as the template.
4. Set `EMBEDDING_MODEL = ""` for a fast first deployment. Semantic search can be enabled only after resource limits are confirmed.
5. Use `LLM_API_KEY` and `LLM_MODEL`; never put either value in source or commit history.
6. Restart the app after adding secrets and validate a public, small Python repository.

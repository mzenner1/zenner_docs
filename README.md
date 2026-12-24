# Zenner Docs

Ask plain-English questions about your own PDF, Markdown and TXT files. Answers come only
from those files, each with the file, page or section, and exact excerpt it relies on.
See [SPEC.md](SPEC.md) for scope.

## Setup

Needs Python 3.11+ and Node 20+.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env        # then set ANTHROPIC_API_KEY

cd ../frontend
npm ci
npm run build
```

## Run

```bash
cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001
cd frontend && npm run dev  # development UI, proxies /api to port 8001
```

Put files in `data/docs/` (subfolders work) and press **Re-index Docs**.

To deploy, install `deploy/zenner-docs.service` in `/etc/systemd/system/` and
`deploy/zenner_docs.local.conf` in `/etc/apache2/sites-available/`. Apache needs
`proxy` and `proxy_http`.

There is no login: anyone who can reach the site can query the documents.

## Check

```bash
cd backend && .venv/bin/python -m pytest
cd frontend && npm run build
python3 eval/run_eval.py    # needs the backend running; makes paid API calls
```

## How it works

- **Ingest** (`backend/app/ingest.py`): splits files into overlapping chunks that never cross
  a page or section. Unchanged files are skipped by content hash.
- **Retrieve** (`backend/app/retrieval.py`): SQLite FTS5 keyword search ranked by BM25. It
  matches word stems, not synonyms. Words found in most files are ignored, and short files
  that match are sent in full.
- **Answer** (`backend/app/llm.py`): sends the retrieved chunks to Claude with API citations
  turned on. The backend checks every quote against its chunk, and a reply without a
  verified citation becomes `Not found in docs`.

The question and the retrieved excerpts are sent to the Anthropic API. Everything else
stays on this machine.

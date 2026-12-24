# Zenner Docs — CLAUDE.md

## Environment & Deployment

* **Host:** WSL2 Ubuntu, managed in VS Code.
* **Root Path:** `/var/www/html/zenner-docs`
* **Web Server:** Apache serves the built TypeScript frontend (`frontend/dist`) and reverse-proxies `/api` to the local Python backend (`http://127.0.0.1:8001/api`).
* **Process:** Keep v1 runnable without Docker (use a Python `venv` and `uvicorn`, ready for a `systemd` unit).

## Tech Stack

* **Backend:** Python 3.11+, FastAPI, SQLite (`data/index.sqlite`), `pypdf`/`pdfplumber` (PDFs), `python-docx` (optional v2), plain Markdown/TXT readers.
* **Frontend:** Vite + React + TypeScript. Build output goes to `frontend/dist/`.
* **AI / Search:** Anthropic or OpenAI API (configured via `.env`). Use simple local search/embeddings (SQLite FTS5 or cosine similarity on local embeddings) before introducing heavy vector databases.

## Non-Negotiable Grounding Rules

1. **Grounded Answers Only:** Answer questions *exclusively* from chunks retrieved from `data/docs/`.
2. **Strict Citations:** Every answer must return structured citations with `file`, `page` (or `section` for Markdown/TXT), and a short `snippet`.
3. **Explicit Refusal:** If the retrieved documents do not contain enough information to answer the question, respond with `"Not found in docs"` and an empty citations array. Do not guess or use outside knowledge.

## Security & Hygiene

* Read all API keys and config from `.env` (never hardcode secrets or commit `.env`).
* Never expose `data/docs/` or `data/index.sqlite` directly through Apache `DocumentRoot`.
* Sanitize filenames on upload/ingestion to prevent path traversal.

## Verification Checklist

After making code changes:

1. Run Python syntax/smoke tests (`pytest` or the backend test script).
2. Run TypeScript typecheck and production build (`cd frontend && npm run build`).
3. Verify the API contract returns valid JSON with `{ "answer": "...", "citations": [...] }`.
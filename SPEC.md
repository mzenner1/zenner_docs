# Zenner Docs — v1 Specification

## Overview

**Zenner Docs** is a self-hosted personal knowledge search app (lightweight RAG) that answers plain-English questions using *only* documents placed in a local folder, returning exact file and page/section citations.

## Directory Structure

```text
/var/www/html/zenner_docs/
├── backend/           # Python FastAPI service + venv
│   ├── app/           # API routes, ingest, retrieval, LLM client
│   ├── requirements.txt
│   └── .env           # API keys & model config (gitignored)
├── frontend/          # Vite + React + TypeScript UI
│   ├── src/
│   └── dist/          # Built static files served by Apache
├── data/
│   ├── docs/          # Source PDFs, Markdown, and TXT files
│   └── index.sqlite   # Parsed text chunks, metadata, and search index
├── eval/
│   └── questions.json # Golden test questions for verifying citations
├── CLAUDE.md
└── SPEC.md
```

## v1 Core Features (In Scope)

1. **Document Ingestion**
   * Reads `.pdf`, `.md`, and `.txt` files from `data/docs/`.
   * Splits text into overlapping chunks while preserving exact `file`, `page` (for PDFs), or `section` heading (for Markdown).
   * Stores chunks in `data/index.sqlite` and skips unchanged files on re-index.
2. **Search & Grounded Q&A API**
   * `GET /api/health` — Returns service status and indexed document count.
   * `POST /api/reindex` — Scans `data/docs/` and updates `data/index.sqlite`.
   * `GET /api/docs` — Lists indexed filenames, page/chunk counts, and last indexed time.
   * `POST /api/ask` — Accepts `{ "question": "..." }` and returns:

     ```json
     {
       "answer": "Plain-English answer grounded in docs.",
       "citations": [
         { "file": "manual.pdf", "page": 4, "snippet": "Exact excerpt..." }
       ],
       "found": true
     }
     ```
3. **Browser UI (TypeScript / React)**
   * Clean chat/search box for asking questions.
   * Collapsible citation cards showing filename, page/section number, and exact snippet.
   * Sidebar or header showing indexed documents and a **Re-index Docs** button.
   * Clear visual state when an answer is `"Not found in docs"`.

## Out of Scope for v1 (Save for v2)

* User authentication / multi-tenant permissions.
* Browser-based drag-and-drop file uploads (drop files into `data/docs/` directly for v1).
* OCR for scanned image-only PDFs.
* Heavy external vector databases (Pinecone, Qdrant, etc.).

## Apache VirtualHost Reference

```apache
<VirtualHost *:80>
    ServerName docs.zenner.local

    DocumentRoot /var/www/html/zenner_docs/frontend/dist
    <Directory /var/www/html/zenner_docs/frontend/dist>
        AllowOverride All
        Require all granted
        FallbackResource /index.html
    </Directory>

    ProxyPreserveHost On
    ProxyPass /api http://127.0.0.1:8001/api
    ProxyPassReverse /api http://127.0.0.1:8001/api
</VirtualHost>
```
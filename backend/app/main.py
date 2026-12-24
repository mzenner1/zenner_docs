"""Zenner Docs HTTP API."""

import threading
from typing import Annotated

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, StringConstraints

from . import ingest, llm, retrieval
from .config import load_settings
from .db import connect

settings = load_settings()
reindex_lock = threading.Lock()

app = FastAPI(
    title="Zenner Docs",
    docs_url="/api/swagger",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)


class Health(BaseModel):
    status: str
    documents: int


class Document(BaseModel):
    file: str
    pages: int | None
    chunks: int
    indexed_at: str
    error: str | None


class DocumentList(BaseModel):
    documents: list[Document]
    last_indexed: str | None


class FileError(BaseModel):
    file: str
    error: str


class ReindexResult(BaseModel):
    added: int
    updated: int
    unchanged: int
    removed: int
    errors: list[FileError]


class Question(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]


class CitationOut(BaseModel):
    file: str
    page: int | None = None
    section: str | None = None
    snippet: str


class AnswerOut(BaseModel):
    answer: str
    citations: list[CitationOut]
    found: bool


# Handlers are plain functions, so FastAPI runs their blocking work in threads.


@app.get("/api/health")
def health() -> Health:
    with connect(settings.index_path) as conn:
        count = conn.execute("SELECT count(*) FROM documents").fetchone()[0]
    return Health(status="ok", documents=count)


@app.post("/api/reindex")
def reindex() -> ReindexResult:
    if not reindex_lock.acquire(blocking=False):
        raise HTTPException(409, "A re-index is already running.")
    try:
        with connect(settings.index_path) as conn:
            return ReindexResult(**ingest.reindex(conn, settings.docs_dir))
    except FileNotFoundError as exc:
        raise HTTPException(500, "The docs folder does not exist.") from exc
    finally:
        reindex_lock.release()


@app.get("/api/docs")
def list_documents() -> DocumentList:
    with connect(settings.index_path) as conn:
        rows = conn.execute(
            """
            SELECT d.file, d.pages, d.indexed_at, d.error, count(c.id) AS chunks
            FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
            GROUP BY d.id ORDER BY d.file COLLATE NOCASE
            """
        ).fetchall()
        last = conn.execute("SELECT value FROM meta WHERE key = 'last_indexed'").fetchone()
    return DocumentList(
        documents=[Document(**dict(row)) for row in rows],
        last_indexed=last["value"] if last else None,
    )


@app.post("/api/ask", response_model_exclude_none=True)
def ask(body: Question) -> AnswerOut:
    with connect(settings.index_path) as conn:
        chunks = retrieval.search(conn, body.question, settings.top_k)
    try:
        result = llm.answer_question(body.question, chunks, settings)
    except llm.LLMError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return AnswerOut(
        answer=result.answer,
        citations=[CitationOut(**vars(citation)) for citation in result.citations],
        found=result.found,
    )

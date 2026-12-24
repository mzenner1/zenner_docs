"""Keyword retrieval over the FTS5 index, ranked by BM25."""

import re
import sqlite3
from dataclasses import dataclass

STOPWORDS = frozenset(
    "a about an and are as at be been but by can could did do does for from had has have "
    "how i if in into is it its me my of on or our should so tell that the their them then "
    "there these they this to us use used uses using was we were what when where which who whom whose why will "
    "with would you your".split()
)


@dataclass(frozen=True)
class RetrievedChunk:
    file: str
    page: int | None
    section: str | None
    text: str


# A matching file with at most this many chunks is sent whole, so a match on its
# title or category also brings in the rest (such as a recipe's ingredients).
SHORT_FILE_CHUNKS = 6


def query_terms(question: str) -> list[str]:
    words = list(dict.fromkeys(re.findall(r"[^\W_]+", question.lower())))
    terms = [word for word in words if word not in STOPWORDS] or words
    # Form names are written both ways ("W-2" and "W2"), so search for both.
    for compound in re.findall(r"[^\W_]+(?:-[^\W_]+)+", question.lower()):
        terms += [compound, compound.replace("-", "")]
    return list(dict.fromkeys(terms))


def drop_common_terms(conn: sqlite3.Connection, terms: list[str]) -> list[str]:
    """Drop words found in over half the files ("recipes"): they select nothing."""
    total = conn.execute("SELECT count(*) FROM documents").fetchone()[0]
    rare = [
        term
        for term in terms
        if 0
        < conn.execute(
            "SELECT count(DISTINCT c.document_id) FROM chunks_fts"
            " JOIN chunks c ON c.id = chunks_fts.rowid WHERE chunks_fts MATCH ?",
            (f'"{term}"',),
        ).fetchone()[0]
        <= total / 2
    ]
    return rare or terms


def search(conn: sqlite3.Connection, question: str, limit: int) -> list[RetrievedChunk]:
    """Return up to `limit` matches, best file first, with short files in full."""
    terms = drop_common_terms(conn, query_terms(question))
    if not terms:
        return []
    # Every file's best chunk ranks ahead of any file's second best, so one file
    # cannot crowd out the others. Body text outweighs the file name.
    matches = conn.execute(
        """
        WITH scored AS MATERIALIZED (
            SELECT rowid AS id, bm25(chunks_fts, 1.0, 1.0, 0.5) AS score
            FROM chunks_fts WHERE chunks_fts MATCH ?
        ), ranked AS (
            SELECT s.id, s.score, c.document_id,
                   row_number() OVER (PARTITION BY c.document_id ORDER BY s.score, s.id) AS place
            FROM scored s JOIN chunks c ON c.id = s.id
        )
        SELECT id, document_id FROM ranked ORDER BY place, score, id LIMIT ?
        """,
        (" OR ".join(f'"{term}"' for term in terms), limit),
    ).fetchall()

    by_document: dict[int, list[int]] = {}
    for row in matches:
        by_document.setdefault(row["document_id"], []).append(row["id"])

    result = []
    for document_id, matched in by_document.items():
        rows = conn.execute(
            """
            SELECT c.id, d.file, c.page, c.section, c.text
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE d.id = ? ORDER BY c.id
            """,
            (document_id,),
        ).fetchall()
        result += [
            RetrievedChunk(row["file"], row["page"], row["section"], row["text"])
            for row in rows
            if len(rows) <= SHORT_FILE_CHUNKS or row["id"] in matched
        ]
    return result

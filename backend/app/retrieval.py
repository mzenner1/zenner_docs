"""Keyword retrieval over the FTS5 index, ranked by BM25."""

import re
import sqlite3
from dataclasses import dataclass

STOPWORDS = frozenset(
    "a about an and are as at be been but by can could did do does for from had has have "
    "how i if in into is it its me my of on or our should so tell that the their them then "
    "there these they this to was we were what when where which who whom whose why will "
    "with would you your".split()
)


@dataclass(frozen=True)
class RetrievedChunk:
    file: str
    page: int | None
    section: str | None
    text: str


def build_query(question: str) -> str:
    """Turn free text into a safe FTS5 query: quoted terms joined with OR."""
    words = list(dict.fromkeys(re.findall(r"[^\W_]+", question.lower())))
    terms = [word for word in words if word not in STOPWORDS] or words
    # Form names are written both ways ("W-2" and "W2"), so search for both.
    for compound in re.findall(r"[^\W_]+(?:-[^\W_]+)+", question.lower()):
        terms += [compound, compound.replace("-", "")]
    return " OR ".join(f'"{term}"' for term in terms)


def search(conn: sqlite3.Connection, question: str, limit: int) -> list[RetrievedChunk]:
    query = build_query(question)
    if not query:
        return []
    rows = conn.execute(
        """
        SELECT d.file, c.page, c.section, c.text
        FROM chunks_fts
        JOIN chunks c ON c.id = chunks_fts.rowid
        JOIN documents d ON d.id = c.document_id
        WHERE chunks_fts MATCH ?
        ORDER BY bm25(chunks_fts, 1.0, 2.0, 1.5)
        LIMIT ?
        """,
        (query, limit),
    )
    return [RetrievedChunk(**dict(row)) for row in rows]

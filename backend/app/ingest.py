"""Read data/docs, split files into citable chunks, and keep the index in sync.

A chunk is always an exact slice of one page (PDF), one section (Markdown) or
one line range (TXT), so whatever is quoted from it can be cited precisely.
"""

import hashlib
import io
import logging
import re
import sqlite3
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException

log = logging.getLogger(__name__)

SUPPORTED = {".pdf", ".md", ".txt"}
CHUNK_CHARS = 1500
OVERLAP_CHARS = 250
# A line in over half the files is site navigation or a footer, not content.
# Small collections are exempt: a few similar forms can share real lines.
BOILERPLATE_MIN_FILES = 10
# Bump when parsing or chunking changes, so unchanged files are re-indexed.
INDEX_VERSION = 3

HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
# pdfplumber writes (cid:N) for characters whose font has no usable text mapping.
UNREADABLE = re.compile(r"(?:\(cid:\d+\))+")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class Chunk:
    text: str
    page: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class Parsed:
    chunks: list[Chunk]
    pages: int | None = None
    error: str | None = None


def split_text(text: str) -> Iterator[tuple[int, str]]:
    """Yield (offset, slice) windows that overlap and break at natural points."""
    start = 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            # Prefer a paragraph, then line, sentence or word break, but only
            # in the second half of the window so chunks never get tiny.
            floor = start + CHUNK_CHARS // 2
            for separator in ("\n\n", "\n", ". ", " "):
                cut = text.rfind(separator, floor, end)
                if cut != -1:
                    end = cut + len(separator)
                    break
        piece = text[start:end]
        if piece.strip():
            lead = len(piece) - len(piece.lstrip())
            yield start + lead, piece.strip()
        if end == len(text):
            return
        start = end - OVERLAP_CHARS
        # Start the overlap on a word boundary.
        space = re.compile(r"\s").search(text, start, end)
        if space:
            start = space.end()


def parse_pdf(data: bytes) -> Parsed:
    # pdfplumber reads text by position on the page, which keeps the labels on
    # forms such as a W-2 next to their values.
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except PdfminerException as exc:
        if exc.args and isinstance(exc.args[0], PDFPasswordIncorrect):
            return Parsed([], error="PDF is password-protected")
        raise
    chunks = []
    with pdf:
        count = len(pdf.pages)
        for number, page in enumerate(pdf.pages, start=1):
            # A gap relative to font size separates words in both small and large print.
            # Below 0.25, letter-spaced capitals break apart ("P ORK").
            text = page.extract_text(x_tolerance_ratio=0.25).replace("\x00", "")
            text = UNREADABLE.sub("\ufffd", text)
            chunks += [Chunk(piece, page=number) for _, piece in split_text(text)]
            page.close()  # frees the page's cached layout
    error = None if chunks else "No extractable text (scanned PDF? OCR is not supported)"
    return Parsed(chunks, pages=count, error=error)


def markdown_sections(text: str) -> Iterator[tuple[str, str]]:
    """Yield (heading path, body including its heading line) for each section."""
    path: list[tuple[int, str]] = []
    label = "Top of document"
    body: list[str] = []
    fence = ""

    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        marker = FENCE.match(bare)
        if fence:
            closes = marker and marker[1].startswith(fence) and not marker[2].strip()
            if closes:
                fence = ""
        elif marker:
            fence = marker[1]
        elif heading := HEADING.match(bare):
            level = len(heading[1])
            # A bare parent heading adds nothing: its subsections carry its title.
            if not (path and level > path[-1][0] and not "".join(body[1:]).strip()):
                yield label, "".join(body)
            path = [entry for entry in path if entry[0] < level]
            path.append((level, heading[2].strip()))
            label = " > ".join(title for _, title in path)
            body = []
        body.append(line)
    yield label, "".join(body)


def parse_markdown(text: str) -> Parsed:
    return Parsed(
        [
            Chunk(piece, section=label)
            for label, body in markdown_sections(text)
            for _, piece in split_text(body)
        ]
    )


def parse_txt(text: str) -> Parsed:
    chunks = []
    for offset, piece in split_text(text):
        first = text.count("\n", 0, offset) + 1
        last = first + piece.count("\n")
        label = f"Line {first}" if first == last else f"Lines {first}-{last}"
        chunks.append(Chunk(piece, section=label))
    return Parsed(chunks)


def parse(suffix: str, data: bytes) -> Parsed:
    if suffix == ".pdf":
        return parse_pdf(data)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    text = text.replace("\r\n", "\n").replace("\x00", "")
    parsed = parse_markdown(text) if suffix == ".md" else parse_txt(text)
    return parsed if parsed.chunks else Parsed([], error="File is empty")


def find_files(docs_dir: Path) -> dict[str, Path]:
    """Map relative name to path, ignoring hidden files and symlink escapes."""
    root = docs_dir.resolve()
    found = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root)
        if path.suffix.lower() not in SUPPORTED or not path.is_file():
            continue
        if any(part.startswith(".") for part in name.parts):
            continue
        if not path.resolve().is_relative_to(root):
            log.warning("Skipping %s: it points outside the docs folder", name)
            continue
        found[name.as_posix()] = path
    return found


def remove_document(conn: sqlite3.Connection, document_id: int) -> None:
    conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
    conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))


def store_document(
    conn: sqlite3.Connection, file: str, fingerprint: str, parsed: Parsed
) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    document_id = conn.execute(
        "INSERT INTO documents (file, fingerprint, pages, indexed_at, error)"
        " VALUES (?, ?, ?, ?, ?)",
        (file, fingerprint, parsed.pages, now, parsed.error),
    ).lastrowid
    for chunk in parsed.chunks:
        conn.execute(
            "INSERT INTO chunks (document_id, page, section, text) VALUES (?, ?, ?, ?)",
            (document_id, chunk.page, chunk.section, chunk.text),
        )


def rebuild_search(conn: sqlite3.Connection) -> None:
    """Refill the search index, leaving out lines repeated across most files.

    Only searching is affected: chunks keep their full text for citations.
    """
    rows = conn.execute(
        "SELECT c.id, c.document_id, c.section, c.text, d.file"
        " FROM chunks c JOIN documents d ON d.id = c.document_id ORDER BY c.id"
    ).fetchall()
    lines_by_file: dict[int, set[str]] = {}
    for row in rows:
        lines = (line.strip() for line in row["text"].splitlines())
        lines_by_file.setdefault(row["document_id"], set()).update(lines)
    counts = Counter(line for lines in lines_by_file.values() for line in lines)
    total = len(lines_by_file)
    repeated = {
        line for line, n in counts.items() if total >= BOILERPLATE_MIN_FILES and n > total / 2
    }

    conn.execute("DELETE FROM chunks_fts")
    conn.executemany(
        "INSERT INTO chunks_fts (rowid, text, section, file) VALUES (?, ?, ?, ?)",
        (
            (
                row["id"],
                "\n".join(x for x in row["text"].splitlines() if x.strip() not in repeated),
                row["section"] or "",
                row["file"],
            )
            for row in rows
        ),
    )


def reindex(conn: sqlite3.Connection, docs_dir: Path) -> dict:
    """Bring the index in line with docs_dir. One bad file never stops the run."""
    if not docs_dir.is_dir():
        # Treating a missing folder as "every file was deleted" would wipe the index.
        raise FileNotFoundError(f"Docs folder not found: {docs_dir}")

    known = {
        row["file"]: row
        for row in conn.execute("SELECT id, file, fingerprint FROM documents")
    }
    files = find_files(docs_dir)
    result: dict = {"added": 0, "updated": 0, "unchanged": 0, "removed": 0, "errors": []}

    for file in known.keys() - files.keys():
        remove_document(conn, known[file]["id"])
        result["removed"] += 1

    for file, path in files.items():
        old = known.get(file)
        try:
            data = path.read_bytes()
            fingerprint = f"{INDEX_VERSION}:{hashlib.sha256(data).hexdigest()}"
            if old and old["fingerprint"] == fingerprint:
                result["unchanged"] += 1
                continue
            parsed = parse(path.suffix.lower(), data)
        except OSError as exc:
            # Possibly temporary, so do not record a fingerprint: retry next run.
            log.warning("Could not read %s: %s", file, exc)
            fingerprint, parsed = "", Parsed([], error="File could not be read")
        except Exception as exc:  # PDF parsing raises many types on malformed files
            log.warning("Could not parse %s: %s", file, exc)
            parsed = Parsed([], error=f"Could not parse file ({type(exc).__name__})")

        if old:
            remove_document(conn, old["id"])
        store_document(conn, file, fingerprint, parsed)
        result["updated" if old else "added"] += 1
        if parsed.error:
            result["errors"].append({"file": file, "error": parsed.error})

    if result["added"] or result["updated"] or result["removed"]:
        rebuild_search(conn)
    conn.execute(
        "INSERT OR REPLACE INTO meta VALUES ('last_indexed', ?)",
        (datetime.now(timezone.utc).isoformat(timespec="seconds"),),
    )
    return result

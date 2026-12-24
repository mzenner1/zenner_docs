from fpdf import FPDF

from app.db import connect
from app.ingest import CHUNK_CHARS, find_files, parse, split_text


def test_split_text_gives_exact_overlapping_slices_that_cover_everything():
    text = " ".join(f"word{i}" for i in range(2000))
    pieces = list(split_text(text))
    assert len(pieces) > 5
    for offset, piece in pieces:
        assert text[offset : offset + len(piece)] == piece
        assert len(piece) <= CHUNK_CHARS
    for (a, piece), (b, _) in zip(pieces, pieces[1:]):
        assert a < b < a + len(piece)
    assert pieces[-1][0] + len(pieces[-1][1]) == len(text)


def test_split_text_terminates_without_any_whitespace():
    assert len(list(split_text("x" * 10_000))) < 20


def test_markdown_sections_use_heading_paths_and_ignore_code_fences():
    source = b"intro\n# Guide\nhello\n```sh\n# not a heading\n```\n## Setup ##\nrun it\n# Other\nbye\n"
    chunks = parse(".md", source).chunks
    assert [c.section for c in chunks] == ["Top of document", "Guide", "Guide > Setup", "Other"]
    assert "# not a heading" in chunks[1].text


def test_bare_parent_headings_are_dropped_but_bare_leaf_headings_are_kept():
    chunks = parse(".md", b"# House\n\n## Boiler\nfine\n## Call 555-0100\n").chunks
    assert [c.section for c in chunks] == ["House > Boiler", "House > Call 555-0100"]


def test_txt_chunks_cite_line_ranges():
    chunks = parse(".txt", b"\none\ntwo\n").chunks
    assert [(c.section, c.text) for c in chunks] == [("Lines 2-3", "one\ntwo")]


def test_pdf_keeps_page_numbers(docs, make_pdf):
    make_pdf(docs / "m.pdf", ["alpha page", "", "gamma page"])
    parsed = parse(".pdf", (docs / "m.pdf").read_bytes())
    assert parsed.pages == 3
    assert [(c.page, c.text) for c in parsed.chunks] == [(1, "alpha page"), (3, "gamma page")]


def test_pdf_form_labels_stay_next_to_their_values(docs):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=10)
    pdf.add_page()
    # Drawn out of reading order, as form-filling software does.
    for x, y, text in [(20, 25, "111.11"), (90, 25, "222.22"), (90, 20, "Tax"), (20, 20, "Wages")]:
        pdf.text(x, y, text)
    parsed = parse(".pdf", bytes(pdf.output()))
    assert parsed.chunks[0].text == "Wages Tax\n111.11 222.22"


def test_letter_spaced_capitals_stay_one_word():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=10)
    pdf.set_char_spacing(2.2)
    pdf.add_page()
    pdf.text(20, 20, "PORK")
    assert parse(".pdf", bytes(pdf.output())).chunks[0].text == "PORK"


def test_password_protected_pdf_is_reported(docs):
    pdf = FPDF()
    pdf.set_encryption(owner_password="owner", user_password="user")
    pdf.add_page()
    assert parse(".pdf", bytes(pdf.output())).error == "PDF is password-protected"


def test_find_files_skips_hidden_unsupported_and_escaping_symlinks(tmp_path, docs):
    (tmp_path / "secret.txt").write_text("secret")
    (docs / "link.txt").symlink_to(tmp_path / "secret.txt")
    (docs / ".hidden.md").write_text("x")
    (docs / "image.png").write_text("x")
    (docs / "sub").mkdir()
    (docs / "sub" / "ok.TXT").write_text("x")
    assert list(find_files(docs)) == ["sub/ok.TXT"]


def test_reindex_adds_skips_updates_and_removes(client, docs):
    def run():
        body = client.post("/api/reindex").json()
        return tuple(body[k] for k in ("added", "updated", "unchanged", "removed"))

    (docs / "a.md").write_text("# A\napple")
    (docs / "b.txt").write_text("banana")
    assert run() == (2, 0, 0, 0)
    assert run() == (0, 0, 2, 0)
    (docs / "a.md").write_text("# A\napricot")
    (docs / "b.txt").unlink()
    assert run() == (0, 1, 0, 1)

    from app import main

    with connect(main.settings.index_path) as conn:
        texts = [row["text"] for row in conn.execute("SELECT text FROM chunks_fts")]
    assert texts == ["# A\napricot"]


def test_bad_files_are_reported_without_stopping_the_run(client, docs, make_pdf):
    (docs / "broken.pdf").write_bytes(b"not a pdf")
    make_pdf(docs / "scan.pdf", [""])
    (docs / "good.txt").write_text("fine")
    body = client.post("/api/reindex").json()
    assert {e["file"] for e in body["errors"]} == {"broken.pdf", "scan.pdf"}
    listed = {d["file"]: d for d in client.get("/api/docs").json()["documents"]}
    assert listed["good.txt"]["chunks"] == 1
    assert "OCR" in listed["scan.pdf"]["error"]


def test_missing_docs_folder_does_not_wipe_the_index(client, docs):
    (docs / "a.txt").write_text("apple")
    client.post("/api/reindex")
    docs.rename(docs.with_name("moved"))
    assert client.post("/api/reindex").status_code == 500
    assert client.get("/api/health").json() == {"status": "ok", "documents": 1}

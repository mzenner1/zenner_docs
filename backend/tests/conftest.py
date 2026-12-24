from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from app import main


@pytest.fixture
def docs(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    return folder


@pytest.fixture
def client(tmp_path, docs, monkeypatch):
    settings = replace(main.settings, docs_dir=docs, index_path=tmp_path / "index.sqlite")
    monkeypatch.setattr(main, "settings", settings)
    return TestClient(main.app)


@pytest.fixture
def make_pdf():
    def make(path, pages):
        pdf = FPDF()
        pdf.set_font("Helvetica", size=12)
        for text in pages:
            pdf.add_page()
            if text:
                pdf.multi_cell(0, 8, text)
        pdf.output(str(path))

    return make

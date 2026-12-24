import pytest

from app import main
from app.db import connect
from app.retrieval import search


@pytest.mark.parametrize("question", ["Show my W-2", "Show my W2"])
def test_hyphenated_form_names_match_the_joined_spelling(client, docs, question):
    (docs / "W2-2024.txt").write_text("Wages and withholding")
    client.post("/api/reindex")
    with connect(main.settings.index_path) as conn:
        assert [chunk.file for chunk in search(conn, question, 5)] == ["W2-2024.txt"]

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


def test_ingredient_matches_are_not_crowded_out_by_file_names(client, docs):
    folder = docs / "Recipes"
    folder.mkdir()
    (folder / "pork.md").write_text("".join(f"# Pork {i}\npork list\n" for i in range(12)))
    (folder / "wontons.md").write_text("# Ingredients\n1 lb ground pork\n")
    (folder / "pasta.md").write_text("# Category\nPORK\n# Ingredients\n1 lb bacon\n")
    for i in range(5):
        (folder / f"salad{i}.md").write_text("# Ingredients\nlettuce\n")
    client.post("/api/reindex")
    with connect(main.settings.index_path) as conn:
        chunks = search(conn, "what recipes use pork", 3)
    assert {c.file for c in chunks} == {f"Recipes/{n}.md" for n in ("pork", "wontons", "pasta")}
    # The category matched, and the ingredients came along with it.
    assert any("1 lb bacon" in c.text for c in chunks)


def test_a_footer_repeated_on_every_page_does_not_match(client, docs):
    for i in range(12):
        (docs / f"r{i}.md").write_text(f"# Dish {i}\nflour\n\nTags: Shrimp Pasta\n")
    (docs / "scampi.md").write_text("# Scampi\n1 lb shrimp\n\nTags: Shrimp Pasta\n")
    client.post("/api/reindex")
    with connect(main.settings.index_path) as conn:
        chunks = search(conn, "which dish has shrimp", 1)
    assert [c.file for c in chunks] == ["scampi.md"]
    assert "Tags: Shrimp Pasta" in chunks[0].text  # still there to cite

from types import SimpleNamespace as NS

import pytest

from app import llm


def response(*blocks, stop_reason="end_turn"):
    content = [
        NS(
            type="text",
            text=text,
            citations=[NS(document_index=i, cited_text=quote) for i, quote in cites],
        )
        for text, cites in blocks
    ]
    return NS(stop_reason=stop_reason, content=content)


@pytest.fixture
def model(monkeypatch):
    """Replace the network call. Set .reply; read .requests."""
    fake = NS(reply=None, requests=[])

    def call(request):
        fake.requests.append(request)
        return fake.reply

    monkeypatch.setattr(llm, "call_model", call)
    return fake


@pytest.fixture
def indexed(client, docs, make_pdf):
    make_pdf(docs / "manual.pdf", ["Safety first.", "The warranty lasts 24 months."])
    (docs / "notes.md").write_text("# Garden\n## Roses\nPrune roses in March.")
    client.post("/api/reindex")
    return client


def ask(client, question):
    return client.post("/api/ask", json={"question": question})


def test_pdf_answer_matches_the_spec_contract(indexed, model):
    model.reply = response(("It lasts 24 months.", [(1, "The warranty lasts 24 months.")]))
    assert ask(indexed, "How long is the warranty?").json() == {
        "answer": "It lasts 24 months.",
        "citations": [
            {"file": "manual.pdf", "page": 2, "snippet": "The warranty lasts 24 months."}
        ],
        "found": True,
    }
    sent = model.requests[0]["messages"][0]["content"]
    assert [d["title"] for d in sent[:2]] == ["manual.pdf, page 1", "manual.pdf, page 2"]
    assert sent[0]["citations"] == {"enabled": True}


def test_markdown_answer_cites_section_and_dedupes(indexed, model):
    quote = (0, "Prune roses in March.")
    model.reply = response(("In March", [quote]), (", every year.", [quote]))
    body = ask(indexed, "When do I prune roses?").json()
    assert body["answer"] == "In March, every year."
    assert body["citations"] == [
        {"file": "notes.md", "section": "Garden > Roses", "snippet": "Prune roses in March."}
    ]


def test_markdown_bold_is_removed_but_other_asterisks_stay(indexed, model):
    model.reply = response(("In **March**, 2**3 days", [(0, "Prune roses in March.")]))
    assert ask(indexed, "When do I prune roses?").json()["answer"] == "In March, 2**3 days"


NOT_FOUND = {"answer": "Not found in docs", "citations": [], "found": False}


@pytest.mark.parametrize(
    "reply",
    [
        response(("Not found in docs", [])),
        response(("Not found in docs.", [(0, "Prune roses in March.")])),
        response(("Roses are red.", [])),
        response(("Prune in May.", [(0, "Prune roses in May.")])),
        response(("Prune in March.", [(99, "Prune roses in March.")])),
        response(),
    ],
    ids=["refused", "refused-with-citation", "uncited", "invented-quote", "bad-index", "empty"],
)
def test_ungrounded_replies_become_not_found(indexed, model, reply):
    model.reply = reply
    assert ask(indexed, "When do I prune roses?").json() == NOT_FOUND


@pytest.mark.parametrize("question", ["zebra?", "???", '" OR NEAR( * :'])
def test_no_matching_chunks_skips_the_model(indexed, model, question):
    assert ask(indexed, question).json() == NOT_FOUND
    assert model.requests == []


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_incomplete_replies_are_errors_not_answers(indexed, model, reason):
    model.reply = response(("Prune", []), stop_reason=reason)
    assert ask(indexed, "When do I prune roses?").status_code == 502


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
def test_invalid_questions_are_rejected(client, question):
    assert ask(client, question).status_code == 422


def test_missing_credentials_give_a_clear_503(indexed, monkeypatch, tmp_path):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    result = ask(indexed, "When do I prune roses?")
    assert result.status_code == 503
    assert "ANTHROPIC_API_KEY" in result.json()["detail"]

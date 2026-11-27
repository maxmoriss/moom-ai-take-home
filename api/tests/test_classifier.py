"""Tests for the classification service."""

import pytest

from app.services import classifier, offline
from app.prompts import build_classification_prompt, DOC_TYPES


def test_offline_classify_returns_a_result():
    """The offline classifier should return something for any document."""
    doc_type, confidence = offline.classify(
        "ACME PAYROLL Pay Period 01/01 Gross 2400.00"
    )
    assert doc_type is not None


def test_prompt_includes_the_document_content():
    prompt = build_classification_prompt("scan.pdf", "FIRST MERIDIAN BANK balance 100")
    assert "FIRST MERIDIAN BANK" in prompt
    assert "scan.pdf" in prompt


def test_all_doc_types_appear_in_the_prompt():
    """Every type the classifier may return should be described in the prompt."""
    prompt = build_classification_prompt("x.pdf", "content")
    for doc_type in DOC_TYPES:
        assert doc_type in prompt


def test_needs_review_is_available():
    """The review gate should be importable from the classifier module."""
    assert callable(classifier.needs_review)


def _fake_client(reply):
    from types import SimpleNamespace

    def create(**kwargs):
        return SimpleNamespace(content=[SimpleNamespace(text=reply)])

    return SimpleNamespace(messages=SimpleNamespace(create=create))


DOC = {"id": 1, "filename": "scan.pdf", "content": "ACME PAYROLL Gross 2400.00"}


def test_model_classification_reads_a_fenced_reply_with_preamble(monkeypatch):
    reply = 'This looks like a pay stub.\n```json\n{"doc_type": "pay_stub", "confidence": 0.93}\n```'
    monkeypatch.setattr(classifier, "client", _fake_client(reply))
    assert classifier._classify_with_model(DOC) == {"doc_type": "pay_stub", "confidence": 0.93}


@pytest.mark.parametrize(
    "reply",
    [
        "I could not classify this document.",
        '{"confidence": 0.9}',
        '{"doc_type": "mortgage_note", "confidence": 0.9}',
        '{"doc_type": "pay_stub", "confidence": "high"}',
        '{"doc_type": "pay_stub", "confidence": 1.5}',
        '{"doc_type": "pay_stub", "confidence": true}',
        '{"doc_type": "pay_stub"}',
    ],
)
def test_model_classification_rejects_unusable_replies(monkeypatch, reply):
    monkeypatch.setattr(classifier, "client", _fake_client(reply))
    assert classifier._classify_with_model(DOC) is None


def test_numeric_string_confidence_is_accepted():
    assert classifier.validate_classification({"doc_type": "w2", "confidence": "0.8"}) == {
        "doc_type": "w2",
        "confidence": 0.8,
    }


def test_classify_pending_reports_failures(monkeypatch):
    monkeypatch.setattr(
        classifier.db, "query", lambda sql, params=(): [{"id": 3}, {"id": 4}]
    )
    monkeypatch.setattr(
        classifier,
        "classify_document",
        lambda doc_id: {"doc_type": "w2", "confidence": 0.9} if doc_id == 3 else None,
    )
    assert classifier.classify_pending() == {
        "classified": [{"doc_type": "w2", "confidence": 0.9}],
        "failed": [4],
    }


def test_classify_pending_endpoint_returns_classified_and_failed(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setattr(
        classifier.db, "query", lambda sql, params=(): [{"id": 3}, {"id": 4}]
    )
    monkeypatch.setattr(
        classifier,
        "classify_document",
        lambda doc_id: {"doc_type": "w2", "confidence": 0.9} if doc_id == 3 else None,
    )
    response = TestClient(app).post("/documents/classify-pending")
    assert response.status_code == 200
    assert response.json() == {
        "classified": [{"doc_type": "w2", "confidence": 0.9}],
        "failed": [4],
    }

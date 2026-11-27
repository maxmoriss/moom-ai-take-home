"""Tests for the extraction service."""

from types import SimpleNamespace

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.prompts import build_extraction_prompt
from app.services import extractor

PAY_STUB = {"id": 1, "doc_type": "pay_stub", "content": "ACME PAYROLL Gross 2,400.00"}


def fake_client(reply):
    def create(**kwargs):
        return SimpleNamespace(content=[SimpleNamespace(text=reply)])

    return SimpleNamespace(messages=SimpleNamespace(create=create))


def test_extraction_prompt_lists_the_right_fields():
    prompt = build_extraction_prompt("pay_stub", "some content")
    assert "gross_pay" in prompt
    assert "employer" in prompt


def test_extraction_prompt_for_unknown_type():
    prompt = build_extraction_prompt("something_new", "content")
    assert prompt is not None


def test_model_extraction_reads_a_fenced_reply(monkeypatch):
    reply = 'Here are the fields:\n```json\n{"employer": "ACME", "gross_pay": "2400.00"}\n```'
    monkeypatch.setattr(extractor, "_client", fake_client(reply))
    assert extractor._extract_with_model(PAY_STUB) == {
        "employer": "ACME",
        "gross_pay": "2400.00",
    }


def test_model_extraction_raises_instead_of_returning_empty(monkeypatch):
    monkeypatch.setattr(extractor, "_client", fake_client("I could not read this document."))
    with pytest.raises(extractor.ExtractionFailed):
        extractor._extract_with_model(PAY_STUB)


def test_model_extraction_turns_an_api_error_into_extraction_failed(monkeypatch):
    def create(**kwargs):
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.test"))

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    monkeypatch.setattr(extractor, "_client", client)
    with pytest.raises(extractor.ExtractionFailed):
        extractor._extract_with_model(PAY_STUB)


def test_extract_endpoint_returns_502_and_writes_nothing_on_failure(monkeypatch):
    writes = []
    monkeypatch.setattr(extractor, "USE_LIVE_MODEL", True)
    monkeypatch.setattr(extractor, "_client", fake_client("no json here"))
    monkeypatch.setattr(extractor.db, "query", lambda sql, params=(): [PAY_STUB])
    monkeypatch.setattr(extractor.db, "execute", lambda sql, params=(): writes.append(params))

    response = TestClient(app).post("/documents/1/extract")

    assert response.status_code == 502
    assert writes == []


def _stub_db(monkeypatch, rows, writes):
    monkeypatch.setattr(extractor.db, "query", lambda sql, params=(): rows)
    monkeypatch.setattr(extractor.db, "execute", lambda sql, params=(): writes.append(params))


def test_extract_endpoint_returns_404_for_missing_document(monkeypatch):
    writes = []
    _stub_db(monkeypatch, [], writes)
    assert TestClient(app).post("/documents/999/extract").status_code == 404
    assert writes == []


def test_extract_endpoint_returns_409_for_unclassified_document(monkeypatch):
    writes = []
    _stub_db(monkeypatch, [{**PAY_STUB, "doc_type": None}], writes)
    response = TestClient(app).post("/documents/1/extract")
    assert response.status_code == 409
    assert "classif" in response.json()["detail"]
    assert writes == []


def test_extract_endpoint_returns_200_empty_only_when_nothing_was_found(monkeypatch):
    writes = []
    monkeypatch.setattr(extractor, "USE_LIVE_MODEL", False)
    _stub_db(monkeypatch, [{"id": 1, "doc_type": "other", "content": "Dear Applicant"}], writes)
    response = TestClient(app).post("/documents/1/extract")
    assert response.status_code == 200
    assert response.json() == {}

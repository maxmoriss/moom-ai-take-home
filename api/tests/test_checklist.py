import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routes import loans
from app.services import checklist

REVERSE = ["bank_statement", "photo_id", "homeowners_insurance"]


def doc(id, doc_type, filename=None):
    return {"id": id, "filename": filename or f"doc{id}.pdf", "doc_type": doc_type}


def statuses(report):
    return {i["doc_type"]: i["status"] for i in report["items"]}


def test_all_required_present_is_complete():
    report = checklist.evaluate(
        "reverse",
        REVERSE,
        [doc(1, "bank_statement"), doc(2, "photo_id"), doc(3, "homeowners_insurance")],
    )
    assert report["status"] == "complete"
    assert report["missing"] == []
    assert report["unresolved"] == []
    assert set(statuses(report).values()) == {"satisfied"}


def test_required_document_absent_is_incomplete():
    report = checklist.evaluate(
        "reverse", REVERSE, [doc(1, "bank_statement"), doc(2, "photo_id")]
    )
    assert report["status"] == "incomplete"
    assert report["missing"] == ["homeowners_insurance"]
    assert statuses(report)["homeowners_insurance"] == "missing"


def test_product_unset_cannot_be_evaluated():
    report = checklist.evaluate(None, [], [doc(1, "pay_stub"), doc(2, None, "file2.pdf")])
    assert report["status"] == "cannot_evaluate"
    assert report["items"] == []
    assert report["unresolved"] == [
        {"reason": "product_unset"},
        {"reason": "unclassified", "document_id": 2, "filename": "file2.pdf"},
    ]


def test_product_without_checklist_cannot_be_evaluated():
    report = checklist.evaluate("heloc", [], [doc(1, "pay_stub")])
    assert report["status"] == "cannot_evaluate"
    assert report["unresolved"] == [{"reason": "no_checklist_for_product"}]


def test_unmet_requirement_with_unclassified_document_is_unknown():
    report = checklist.evaluate(
        "reverse", REVERSE, [doc(1, "bank_statement"), doc(2, "photo_id"), doc(3, None)]
    )
    assert report["status"] == "cannot_evaluate"
    assert statuses(report)["homeowners_insurance"] == "unknown"
    assert report["missing"] == ["homeowners_insurance"]
    assert report["unresolved"][0]["document_id"] == 3


def test_extra_unclassified_document_does_not_block_a_complete_file():
    report = checklist.evaluate(
        "reverse",
        REVERSE,
        [
            doc(1, "bank_statement"),
            doc(2, "photo_id"),
            doc(3, "homeowners_insurance"),
            doc(4, None),
        ],
    )
    assert report["status"] == "complete"
    assert report["unresolved"] == [
        {"reason": "unclassified", "document_id": 4, "filename": "doc4.pdf"}
    ]


def test_document_classified_as_other_does_not_satisfy_anything():
    report = checklist.evaluate("reverse", ["photo_id"], [doc(1, "other")])
    assert report["status"] == "incomplete"


def test_satisfied_item_lists_every_matching_document():
    report = checklist.evaluate(
        "reverse", ["bank_statement"], [doc(1, "bank_statement"), doc(5, "bank_statement")]
    )
    assert report["items"][0]["document_ids"] == [1, 5]


@pytest.fixture
def fake_db(monkeypatch):
    tables = {}

    def query(sql, params=()):
        if "FROM loan_file" in sql:
            return tables["loan_file"]
        if "FROM checklist_item" in sql:
            assert params[0] is not None
            return tables["checklist_item"]
        if "FROM document" in sql:
            return tables["document"]
        raise AssertionError(sql)

    monkeypatch.setattr(loans.db, "query", query)
    return tables


def test_missing_endpoint_reports_lf_10027_as_cannot_evaluate(fake_db):
    fake_db["loan_file"] = [{"id": 7, "reference": "LF-10027", "product": None}]
    fake_db["document"] = [doc(23, "pay_stub", "file1.pdf"), doc(24, None, "file2.pdf")]

    body = TestClient(app).get("/loans/7/missing").json()

    assert body["reference"] == "LF-10027"
    assert body["status"] == "cannot_evaluate"
    assert {"reason": "product_unset"} in body["unresolved"]
    assert {"reason": "unclassified", "document_id": 24, "filename": "file2.pdf"} in body[
        "unresolved"
    ]


def test_missing_endpoint_returns_404_for_unknown_loan(fake_db):
    fake_db["loan_file"] = []
    assert TestClient(app).get("/loans/999/missing").status_code == 404

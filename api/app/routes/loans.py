"""Routes for loan files and the missing-document report."""

from fastapi import APIRouter, HTTPException

from app import db
from app.services import checklist

router = APIRouter(prefix="/loans", tags=["loans"])


@router.get("")
def list_loans():
    """List every loan file with a count of its documents."""
    return db.query(
        """SELECT lf.id, lf.reference, lf.borrower_name, lf.product,
                  lf.status, lf.opened_at,
                  count(d.id) AS document_count
             FROM loan_file lf
             LEFT JOIN document d ON d.loan_file_id = lf.id
            GROUP BY lf.id
            ORDER BY lf.opened_at DESC"""
    )


@router.get("/{loan_id}")
def get_loan(loan_id: int):
    """Return one loan file with its documents."""
    rows = db.query("SELECT * FROM loan_file WHERE id = %s", (loan_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="loan file not found")

    loan = rows[0]
    loan["documents"] = db.query(
        """SELECT id, filename, doc_type, confidence, uploaded_at
             FROM document WHERE loan_file_id = %s ORDER BY uploaded_at""",
        (loan_id,),
    )
    return loan


@router.get("/{loan_id}/missing")
def missing_documents(loan_id: int):
    """Evaluate this loan file against its product checklist.

    status is complete, incomplete, or cannot_evaluate. Each required item is
    satisfied, missing, or unknown (unmet while unclassified documents could
    still fill it). unresolved lists why the file could not be fully judged.
    """
    rows = db.query("SELECT * FROM loan_file WHERE id = %s", (loan_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="loan file not found")

    loan = rows[0]

    required = []
    if loan["product"] is not None:
        required = db.query(
            """SELECT doc_type FROM checklist_item
                WHERE product = %s AND required = true ORDER BY id""",
            (loan["product"],),
        )
    documents = db.query(
        "SELECT id, filename, doc_type FROM document WHERE loan_file_id = %s ORDER BY id",
        (loan_id,),
    )

    report = checklist.evaluate(
        loan["product"], [r["doc_type"] for r in required], documents
    )

    return {
        "loan_file_id": loan_id,
        "reference": loan["reference"],
        "product": loan["product"],
        **report,
    }

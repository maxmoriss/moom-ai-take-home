COMPLETE = "complete"
INCOMPLETE = "incomplete"
CANNOT_EVALUATE = "cannot_evaluate"

SATISFIED = "satisfied"
MISSING = "missing"
UNKNOWN = "unknown"


def evaluate(product: str | None, required_types: list[str], documents: list[dict]) -> dict:
    unclassified = [d for d in documents if d.get("doc_type") is None]
    unresolved = [
        {"reason": "unclassified", "document_id": d["id"], "filename": d["filename"]}
        for d in unclassified
    ]

    if product is None:
        return {
            "status": CANNOT_EVALUATE,
            "items": [],
            "missing": [],
            "unresolved": [{"reason": "product_unset"}, *unresolved],
        }

    if not required_types:
        return {
            "status": CANNOT_EVALUATE,
            "items": [],
            "missing": [],
            "unresolved": [{"reason": "no_checklist_for_product"}, *unresolved],
        }

    items = []
    for doc_type in required_types:
        matches = [d["id"] for d in documents if d.get("doc_type") == doc_type]
        if matches:
            status = SATISFIED
        elif unclassified:
            status = UNKNOWN
        else:
            status = MISSING
        items.append({"doc_type": doc_type, "status": status, "document_ids": matches})

    statuses = {i["status"] for i in items}
    if MISSING in statuses:
        verdict = INCOMPLETE
    elif UNKNOWN in statuses:
        verdict = CANNOT_EVALUATE
    else:
        verdict = COMPLETE

    return {
        "status": verdict,
        "items": items,
        "missing": [i["doc_type"] for i in items if i["status"] != SATISFIED],
        "unresolved": unresolved,
    }

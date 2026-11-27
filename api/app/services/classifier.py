"""
Document classification service.

Decides which of the known document types an uploaded file is, and writes the
answer back to the document row along with a confidence.

Two paths. The offline classifier in app/services/offline.py runs by default
and needs no credentials. When ANTHROPIC_API_KEY is set, the live path sends
the document text to the model instead.
"""

import logging

import anthropic

from app.config import (
    ANTHROPIC_API_KEY,
    CLASSIFIER_MODEL,
    CONFIDENCE_THRESHOLD,
    USE_LIVE_MODEL,
)
from app.prompts import DOC_TYPES, build_classification_prompt
from app.services import offline
from app.services.model_json import ModelResponseError, parse_model_json
from app import db

logger = logging.getLogger(__name__)

# The client is constructed once at import time and reused for every call.
client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if USE_LIVE_MODEL else None


def classify_document(doc_id: int) -> dict | None:
    """Classify a single document and persist the result.

    Args:
        doc_id: the primary key of the document to classify.

    Returns:
        A dict with doc_type, confidence and needs_review, or None if
        classification failed. The result is stored either way; there is no
        review queue yet for needs_review to feed.
    """
    rows = db.query(
        "SELECT id, filename, content FROM document WHERE id = %s", (doc_id,)
    )
    if not rows:
        logger.warning("Document %s not found", doc_id)
        return None

    doc = rows[0]

    if USE_LIVE_MODEL:
        result = _classify_with_model(doc)
    else:
        doc_type, confidence = offline.classify(doc["content"])
        result = {"doc_type": doc_type, "confidence": confidence}

    if result is None:
        return None

    db.execute(
        """UPDATE document
              SET doc_type = %s, confidence = %s, classified_at = now()
            WHERE id = %s""",
        (result["doc_type"], result["confidence"], doc_id),
    )
    flagged = needs_review(result["confidence"])
    if flagged:
        logger.info(
            "Document %s needs review: %s at confidence %s",
            doc_id, result["doc_type"], result["confidence"],
        )
    return {**result, "needs_review": flagged}


def _classify_with_model(doc: dict) -> dict | None:
    """Ask the model to classify one document.

    Returns None when the call fails, the reply has no JSON object, or the
    object is not a valid classification. The document is then left
    unclassified and classify_pending reports it as failed.
    """
    prompt = build_classification_prompt(doc["filename"], doc["content"])

    try:
        response = client.messages.create(
            model=CLASSIFIER_MODEL,
            max_tokens=256,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text
    except Exception as e:
        logger.error("Classification call failed for document %s: %s", doc["id"], e)
        return None

    try:
        return validate_classification(parse_model_json(text))
    except ModelResponseError as e:
        logger.error(
            "Could not parse model response for document %s: %s", doc["id"], e
        )
        return None


def validate_classification(parsed: dict) -> dict:
    doc_type = parsed.get("doc_type")
    if doc_type not in DOC_TYPES:
        raise ModelResponseError(f"unknown doc_type {doc_type!r}")

    confidence = parsed.get("confidence")
    if isinstance(confidence, bool):
        raise ModelResponseError(f"invalid confidence {confidence!r}")
    try:
        confidence = float(confidence)
    except (TypeError, ValueError):
        raise ModelResponseError(f"invalid confidence {confidence!r}")
    if not 0 <= confidence <= 1:
        raise ModelResponseError(f"confidence out of range {confidence!r}")

    return {"doc_type": doc_type, "confidence": confidence}


def classify_pending(limit: int = 50) -> dict:
    """Classify every document that has not yet been classified.

    Returns the successful results and the ids of documents that failed and
    are still unclassified.
    """
    pending = db.query(
        "SELECT id FROM document WHERE doc_type IS NULL ORDER BY id LIMIT %s",
        (limit,),
    )

    results = []
    failed = []
    for row in pending:
        result = classify_document(row["id"])
        if result is None:
            failed.append(row["id"])
        else:
            results.append(result)

    return {"classified": results, "failed": failed}


def needs_review(confidence: float | None) -> bool:
    """Return True if a classification should be queued for human review.

    A classification is accepted automatically when the model's confidence is
    above the configured threshold. Anything at or below it, or a missing
    confidence, gets reviewed.
    """
    return confidence is None or confidence <= CONFIDENCE_THRESHOLD

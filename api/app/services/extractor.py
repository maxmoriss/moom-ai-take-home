"""
Field extraction service.

Once a document has been classified, this pulls the handful of structured
fields the checklist cares about out of the document text and writes them to
the extraction table.

Historically this ran as a nightly batch job over every document in the
system. It now runs on demand, one document at a time, triggered from the
document detail route.
"""

import logging

import anthropic

from app.config import ANTHROPIC_API_KEY, CLASSIFIER_MODEL, USE_LIVE_MODEL
from app.prompts import build_extraction_prompt
from app.services import offline
from app.services.model_json import ModelResponseError, parse_model_json
from app import db

logger = logging.getLogger(__name__)

_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if USE_LIVE_MODEL else None


class ExtractionFailed(Exception):
    pass


class DocumentNotFound(LookupError):
    pass


class DocumentNotClassified(Exception):
    pass


def extract_fields(doc_id: int) -> dict:
    """Extract the configured fields for one document.

    Returns the fields found, which is an empty dict only when extraction ran
    and found nothing. Raises DocumentNotFound, DocumentNotClassified (which
    fields to ask for depends on the type) or ExtractionFailed otherwise.
    """
    rows = db.query(
        "SELECT id, doc_type, content FROM document WHERE id = %s", (doc_id,)
    )
    if not rows:
        raise DocumentNotFound(doc_id)

    doc = rows[0]
    if not doc["doc_type"]:
        raise DocumentNotClassified(doc_id)

    if USE_LIVE_MODEL:
        fields = _extract_with_model(doc)
    else:
        fields = offline.extract(doc["doc_type"], doc["content"])

    for name, value in fields.items():
        db.execute(
            """INSERT INTO extraction (document_id, field_name, field_value)
                    VALUES (%s, %s, %s)""",
            (doc_id, name, None if value is None else str(value)),
        )

    return fields


def _extract_with_model(doc: dict) -> dict:
    """Ask the model for the fields configured for this document type.

    Raises ExtractionFailed when the call fails or the reply has no JSON
    object, so a failure is never mistaken for a document with no fields.
    """
    prompt = build_extraction_prompt(doc["doc_type"], doc["content"])

    try:
        response = _client.messages.create(
            model=CLASSIFIER_MODEL,
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}],
        )
        return parse_model_json(response.content[0].text)
    except ModelResponseError as e:
        logger.error("Could not parse extraction for document %s: %s", doc["id"], e)
        raise ExtractionFailed(str(e)) from e
    except anthropic.APIError as e:
        logger.error("Extraction call failed for document %s: %s", doc["id"], e)
        raise ExtractionFailed(str(e)) from e

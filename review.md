# Code review: moom-ai-take-home

This review covers the whole of moom-ai-take-home at HEAD `644d39e`. All 44 tracked files (about 2.2k lines across FastAPI, Postgres, React and compose) were reviewed together, not as a diff.

- Task: whole-project
- Round: 01-initial
- Profile: comprehensive
- Duration: 9m37s

## Completeness

4 of 4 agents reported and none degraded.

| Agent | Raw findings |
|---|---|
| bugs+impl | 9 |
| arch+quality | 8 |
| docs+tests | 5 |
| Codex adversarial | 16 |

That's 38 raw findings, 22 after merging, and 18 kept after verification.

## Counts

| Category | Severity | Count |
|---|---|---|
| code | major | 4 |
| config | major | 1 |
| code | minor | 9 |
| tests | minor | 2 |
| comments | minor | 2 |

## Major

### [code, major] Checklist counts low-confidence (needs_review) documents as satisfied

`api/app/services/checklist.py:34`, conf 99 (3 sources)

- **What happens:** needs_review is never stored, and `evaluate` matches on doc_type alone. Offline, bank_statement always scores 0.71 and homeowners insurance 0.74, both under the 0.75 threshold. Yet LF-10030 shows a green "Complete".
- **Fix:** select confidence in `missing_documents` and mark a low-confidence match as unknown.
- **Context:** this is the item the API-05 notes deliberately left as the next step.

### [code, major] Running extraction again appends duplicate rows and doesn't write them in one transaction

`api/app/services/extractor.py:62`, conf 99 (3 sources)

- **What happens:** every field is a plain INSERT, and there's no `UNIQUE(document_id, field_name)`. Doc 1 gets a second gross_pay row on its first extract. Each insert commits on its own, so a failure partway leaves a partial set.
- **Fix:** in one transaction, DELETE that document's rows and then insert. Add a test that extracts twice.

### [code, major] Live calls read `response.content[0].text`

`api/app/services/extractor.py:80` (and `classifier.py:92`), conf 99 (3 sources)

- **What happens:** if the reply starts with a thinking block or comes back empty, you get IndexError or AttributeError. Extract returns a 500, and classify reports "failed" even though valid JSON came back later in the reply. The test fakes always put text first.
- **Fix:** take the first `type == "text"` block, and route a reply with none to `ModelResponseError`.

### [config, major] `03_confidence_numeric.sql` never runs on an existing pgdata volume

`docker-compose.yml:9`, conf 99 (2 sources)

- **What happens:** initdb.d only runs when the data directory is empty, so an old volume keeps confidence as TEXT ("88%"). A fresh clone is fine.
- **Fix:** apply the idempotent migration at API startup, or add a "`docker compose down -v` after pulling" line to the README.

### [code, major] `with_retry` re-raises on the first failure and never retries

`api/app/utils/retry.py:44`, conf 99 (all 4 sources)

- **What happens:** a bare `raise` follows the first sleep, so `raise last_error` is unreachable. Nothing imports the helper, even though its docstring says the services use it, and no test covers it.
- **Fix:** remove the `raise` and only sleep when another attempt is left. Either wire it into the model calls or fix the docstring. Add a test where the call fails once and then succeeds.

## Minor

- **[code, minor] Classifying a nonexistent document returns 502, not 404.** `routes/documents.py:45` / `classifier.py:47`, conf 90. Two agents filed this separately. `classify_document` returns None both for a missing row and for a model failure. Fix: raise `DocumentNotFound`, map it to 404, and handle it in `classify_pending`.
- **[code, minor] Reset and reclassify leave extractions from the old type.** `routes/admin.py:34`, conf 70. After a reset, doc 10 is `other` but still shows pay-stub fields. Fix: delete its extractions when doc_type changes or is reset.
- **[code, minor] `limit=-1` reaches SQL and returns 500.** `routes/documents.py:68`, conf 95. Fix: `Query(ge=1)`.
- **[code, minor] Live extraction stores any JSON keys.** `extractor.py:86`, conf 95. `{"error": …}` is stored as a field, and NaN is written and then 500s when the response is serialized. Fix: check keys and values against the fields expected for that type before writing anything.
- **[code, minor] Checklist says cannot_evaluate when a gap is already certain.** `checklist.py:44`, conf 95. LF-10022 has two unmet requirements and only one unclassified document. Fix: report incomplete when unmet requirements outnumber unresolved documents.
- **[code, minor] Errors loading a loan or its checklist show as "Select a loan file."** `web/src/App.tsx:34`, conf 90 (2 sources). Fix: call `setError(String(e))` in both catches, guarded by `!stale`.
- **[code, minor] `ClassifyResult` lacks needs_review and classify-pending results carry no document id.** `web/src/lib/api.ts:60`, conf 85 (2 sources). Fix: make the fields non-null, add needs_review, and return `{document_id, ...result}`.
- **[code, minor] The `getLoan` type promises fields the detail route doesn't return.** `api.ts:57`, conf 95. These are document_count, loan_file_id and classified_at. Fix: give the detail response its own `Pick<>` type.
- **[tests, minor] Two tests can't fail.** `tests/test_classifier.py:10`, `test_extractor.py:30`, conf 90. They check `is not None` on values that can never be None. Fix: assert `== "pay_stub"`, and assert that `"summary"` appears in the prompt.
- **[tests, minor] The W-2 precedence test has no pay-stub marker.** `tests/test_offline.py:6`, conf 95. Fix: add "Payroll" to the fixture.
- **[comments, minor] Extractor docstring says the detail route triggers extraction.** `extractor.py:8`, conf 75. Only `POST /documents/{id}/extract` does. Fix: correct the docstring and add the endpoint to the README.
- **[comments, minor] Threshold comment promises a review queue that doesn't exist.** `config.py:26`, conf 80. It also calls the value a "minimum required", but a confidence equal to it is still flagged. Fix: say "≤ this → needs_review=true".

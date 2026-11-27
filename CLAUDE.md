# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Loan intake triage: documents arrive against a loan file, get classified by type, have fields extracted, and the file is checked against a per-product checklist. FastAPI + Postgres + React/TS, all run through docker compose.

## Commands

```bash
docker compose up --build                       # db :55432 (host), api :8000 (/docs), web :5173
docker compose down -v && docker compose up --build   # reseed from scratch (wipes pgdata)

docker compose exec api pytest                  # all tests
docker compose exec api pytest tests/test_offline.py::test_classifies_a_driver_license
docker compose exec api pytest -k checklist

docker compose exec web npx tsc                 # type-check the frontend (no linter is configured)
docker compose exec web npm run build
```

`tsc` currently fails with `Property 'env' does not exist on type 'ImportMeta'` (`web/src/lib/api.ts:1`) because there is no `vite-env.d.ts`, so `npm run build` fails too; `npm run dev` is unaffected.

The api and web containers bind-mount their source with reload, so code edits take effect without a rebuild; `requirements.txt` or `package.json` changes need `--build`.

## Architecture

**Offline is the default path.** With no `ANTHROPIC_API_KEY`, `classifier.py` and `extractor.py` call `services/offline.py` (keyword rules + regexes with fixed per-type confidences). Setting the key switches both to the live Anthropic path, which uses prompts from `app/prompts.py` and parses replies with `services/model_json.parse_model_json` (handles fences, preamble, trailing prose). Nothing requires a key; fixes to the live path are verified with unit tests that fake the client, never with network calls.

**Config and clients are bound at import time.** `app/config.py` reads env once into module constants, and each service builds its Anthropic client at import (`classifier.client`, `extractor._client`). Tests therefore `monkeypatch.setattr` module attributes (`USE_LIVE_MODEL`, the client, `db.query`, `db.execute`) rather than env vars. Tests never touch Postgres.

**DB access** is `app/db.py`: raw SQL via psycopg, a new connection per call, dict rows. `db.execute` commits each statement on its own, so multi-statement writes are not transactional unless you open a connection yourself.

**Checklist evaluation** is the pure function `services/checklist.evaluate(product, required_types, documents)`; `routes/loans.py` gathers the rows and passes them in. Statuses: file is `complete` / `incomplete` / `cannot_evaluate`; each item is `satisfied` / `missing` / `unknown` (unmet while unclassified documents exist). The web types in `web/src/lib/api.ts` mirror these shapes by hand, so change both together.

**Review threshold:** `classifier.needs_review` flags confidence `<= CONFIDENCE_THRESHOLD` (0.75). It is returned in the classify response but not stored, and there is no review queue yet.

## Database and migrations

- `db/*.sql` is mounted into `/docker-entrypoint-initdb.d` and runs in filename order **only when the pgdata volume is empty**. There is no migration runner: a new numbered file must be idempotent, and existing volumes need `down -v` to pick it up.
- `document.confidence` started as TEXT and is converted to DOUBLE PRECISION in `0..1` by `03_confidence_numeric.sql`.
- `DOC_TYPES` in `app/prompts.py` and the `checklist_item` table must agree; a type missing from the checklist is invisible to the missing-docs report.
- `loan_file.status` has inconsistent casing and NULLs by design (see the note in `02_seed.sql`); nobody has picked a canonical form.
- All seed data is synthetic. Never add real borrower data.

## Context

`review.md` holds the latest whole-project code review with open findings, including known bugs in `utils/retry.py` (never retries and is unused), duplicate rows from re-extraction, and the checklist treating low-confidence documents as satisfied. Check it before fixing something that looks wrong.

# AGENTS.md — TrialMatch AI Agent Guidelines

This file tells AI coding agents (Claude Code, Codex, Gemini CLI, etc.) how to work
effectively and safely in this repository.

---

## Project at a glance

**TrialMatch** is a clinical trial participant matching platform built for the
Codex Hackathon 2026. It uses Claude AI to parse eligibility criteria from trial
protocols and automatically screen patients from an EHR-style MySQL database.

```
trialmatch-backend/   FastAPI + SQLAlchemy 2.0 async + MySQL 8.4
trialmatch-frontend/  React 19 + Vite 7  (Meridian dark theme)
```

The system is treated as **regulated software** (21 CFR Part 11 / HIPAA scope).
Every mutation must produce an audit log entry. No PHI in logs.

---

## Repository layout

| Path | What lives there |
|---|---|
| `trialmatch-backend/app/` | FastAPI application |
| `trialmatch-backend/app/db/models/` | 44 SQLAlchemy 2.0 ORM models (one file per domain) |
| `trialmatch-backend/app/schemas/` | Pydantic v2 schemas — Create / Update / Read per entity |
| `trialmatch-backend/app/api/v1/` | REST route handlers (thin — call services, no logic) |
| `trialmatch-backend/app/services/` | Business logic (nlp / matching / audit / ontology) |
| `trialmatch-backend/app/workers/` | arq async background worker |
| `trialmatch-backend/tests/unit/` | No-DB unit tests (35 passing) |
| `trialmatch-backend/tests/integration/` | Live-DB integration tests |
| `trialmatch-backend/alembic/versions/0001_initial_schema.sql` | Full MySQL DDL + seed data |
| `trialmatch-frontend/src/App.jsx` | React app — all views in one file |
| `trialmatch-frontend/src/styles.css` | Full Nexus design-system CSS |
| `trialmatch-frontend/src/data/mockData.js` | Demo data — includes `dbId` mapping to MySQL PKs |

---

## Running the project

```bash
# Backend (requires MySQL running at localhost:3306, root/root)
cd trialmatch-backend
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# Frontend (in a second terminal)
cd trialmatch-frontend
npm run dev          # http://127.0.0.1:5173

# Unit tests (no DB)
cd trialmatch-backend
python -m pytest tests/unit/ -v

# Integration tests (requires running backend)
python -m pytest tests/integration/ -v
```

---

## Architecture decisions agents must respect

### 1 · No business logic in API handlers

Route handlers in `app/api/v1/` must only:
- Parse the request
- Call a service function
- Return the response

All logic belongs in `app/services/`.

### 2 · Audit every mutation

Every write that changes clinical or matching data must call:

```python
from app.services.audit.logger import record_event

await record_event(
    db=db,
    actor_user_id=None,          # or the authenticated user
    actor_type="api",            # "api" | "worker" | "system" | "user"
    action="entity.verb",        # e.g. "trial.create", "patient.read"
    entity_type="trials",
    entity_id=trial_id,
    summary="Human-readable description (max 700 chars)",
)
```

`record_event` calls the MySQL stored procedure `sp_log_audit_event` which
computes and chains SHA-256 hashes. **Never bypass it.**

Patient reads (`GET /v1/patients/{id}`) must also be logged — PHI access tracking
is a HIPAA requirement.

### 3 · NLP uses Claude CLI subprocess, not API key

The NLP service (`app/services/nlp/claude_client.py`) invokes:

```bash
claude --print   # stdin = prompt, stdout = JSON response
```

On Windows it resolves to `cmd /c C:\...\claude.cmd --print`.
The `_CLAUDE_ARGV` list is resolved once at import time.

**Do not** add `ANTHROPIC_API_KEY` to config or imports — it was intentionally
removed. The local Claude Code installation handles auth.

Prompts are version-pinned files in `app/services/nlp/prompts/`:
```
criteria_parser_v1.0.0.md   ← current
```
Never edit a published prompt file. Create `criteria_parser_v1.1.0.md` instead.

### 4 · All datetimes are UTC — no naive datetimes

```python
from datetime import datetime, timezone
now = datetime.now(tz=timezone.utc).replace(tzinfo=None)  # MySQL DATETIME is naive
```

MySQL `DATETIME` stores no timezone. Always compute in UTC before inserting.

### 5 · Database access is raw SQL, not ORM queries

The service layer uses `sqlalchemy.text()` for all DB writes and most reads.
ORM models exist for schema documentation and type safety, not for `.query()` calls.

```python
# Correct
result = await db.execute(text("SELECT * FROM patients WHERE patient_id = :id"), {"id": pid})

# Avoid in services
stmt = select(Patient).where(Patient.patient_id == pid)  # ORM query — only if justified
```

### 6 · Frontend API calls go through the Vite proxy

```js
// Correct — goes through /api proxy → localhost:8000, no CORS
fetch('/api/v1/patients/')

// WRONG — direct call causes CORS errors
fetch('http://localhost:8000/v1/patients/')
```

The proxy is configured in `vite.config.js`.

### 7 · mockData.js `dbId` must match MySQL `patient_id`

`trialmatch-frontend/src/data/mockData.js` contains `dbId` on each patient object.
This integer must match the actual `patients.patient_id` in MySQL.
Current mapping: PT-1001 → 1, PT-1002 → 2, PT-1003 → 3, PT-2001 → 4, etc.

If you add patients to the DB, add the corresponding `dbId` to mockData.

---

## Testing guidelines

### Unit tests
- Live in `tests/unit/`
- **No DB, no network** — all external calls must be mocked or skipped
- Run in <5 seconds: `python -m pytest tests/unit/ -v`
- Target: ≥85% coverage on business logic

### Integration tests
- Live in `tests/integration/`
- Require the backend running at `http://localhost:8000`
- Use `httpx` (sync) for HTTP calls
- Group into classes: `TestSmoke`, `TestTrials`, `TestPatients`, `TestMatching`, `TestAudit`
- 404-test IDs: always use `9999` (guaranteed not to exist)

### Running full suite
```bash
python -m pytest tests/ -v --tb=short
```

---

## Key conventions

| Convention | Rule |
|---|---|
| Types | Full type hints everywhere; `from __future__ import annotations` at top |
| Formatting | `black --line-length 100`; `ruff` for lint |
| Docstrings | Google style on all public functions |
| Logging | `structlog.get_logger(__name__)` — never `print()`, never log PHI |
| Error handling | Raise typed exceptions from `app/core/exceptions.py`; handlers in `main.py` return RFC 7807 JSON |
| Secrets | Never commit `.env`; `ANTHROPIC_API_KEY` goes in the OS environment, not in code or config |
| Migrations | Forward-only after first production deploy; new schema changes = new SQL file |

---

## Compliance-sensitive areas — handle with care

| Area | Risk | Rule |
|---|---|---|
| `audit_events` table | Immutable — DB triggers block UPDATE/DELETE | Never attempt to update or delete audit rows |
| `electronic_signatures` | Same — append-only | Same |
| `sp_log_audit_event` | Hash chain — tampering detectable | Don't change hash inputs without updating `signer.py` and all unit tests |
| Patient records | PHI | No raw patient names/DOBs in log messages; use `patient_id` only |
| NLP outputs | Must be validated | All Claude outputs must pass through `validators.validate_parsed_criterion()` before persistence |

---

## Common tasks

### Add a new API endpoint
1. Add route handler to the appropriate `app/api/v1/*.py` file
2. Add Pydantic schemas (Create/Update/Read) to `app/schemas/*.py`
3. Call audit `record_event()` for any write
4. Write an integration test

### Add a new service function
1. Create or extend a file in `app/services/`
2. Import `from app.services.audit.logger import record_event` and call it for mutations
3. Write a unit test (mock the DB session)

### Add a database table
1. Write the `CREATE TABLE` in `alembic/versions/` as a new SQL file (e.g. `0002_add_foo.sql`)
2. Add the SQLAlchemy model to the appropriate `app/db/models/*.py`
3. Add Pydantic schemas to `app/schemas/*.py`
4. Export the model from `app/db/models/__init__.py`

### Add a patient to the demo dataset
1. Insert into MySQL via `scripts/seed_dev_data.py`
2. Add the patient to `trialmatch-frontend/src/data/mockData.js` with the correct `dbId`

---

## What NOT to do

- **Don't add features beyond the current step.** This project follows a 9-step build sequence (see root README). Don't implement Step 6 logic while working on a Step 3 bug.
- **Don't roll your own auth.** JWT/SSO is planned but not yet implemented. `app/core/security.py` is a stub.
- **Don't send PHI to Claude.** Phase 1 parses trial criteria only (no patient data). `patient_structurer.py` requires a PHI redaction layer before it can be used.
- **Don't use `docker-compose`.** Docker is not available in this environment. Use local MySQL and start uvicorn directly.
- **Don't change `0001_initial_schema.sql`** after the database has been loaded. Write a new migration file instead.
- **Don't use Inter, Roboto, or Arial** in the frontend. The design system uses Syne + Karla + DM Mono exclusively.

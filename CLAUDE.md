# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**TrialMatch** — AI-powered clinical trial participant matching platform (Codex Hackathon 2026). Claude CLI parses eligibility criteria from trial protocols and screens patients from an EHR-style MySQL database. Treated as regulated software (21 CFR Part 11 / HIPAA scope).

```
trialmatch-backend/   FastAPI 0.115 + SQLAlchemy 2.0 async + MySQL 8.4 + arq worker
trialmatch-frontend/  React 19 + Vite 7  (Meridian dark/light theme)
```

## Commands

### Backend
```bash
cd trialmatch-backend
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# Unit tests (no DB required, ~35 tests)
python -m pytest tests/unit/ -v

# Integration tests (requires running backend + MySQL)
python -m pytest tests/integration/ -v

# Single test
python -m pytest tests/unit/test_audit.py::TestHashChain::test_deterministic -v

# Full suite with coverage
python -m pytest tests/ -v --tb=short --cov=app --cov-report=term-missing

# Seed demo data
python scripts/seed_dev_data.py

# Lint / format
ruff check app/ && black --check app/
```

### Frontend
```bash
cd trialmatch-frontend
npm install
npm run dev      # http://127.0.0.1:5173
npm run build
```

### Database
```bash
# Load schema (first time)
mysql -u root -p < trialmatch-backend/alembic/versions/0001_initial_schema.sql
```

### Background worker (optional — requires Redis on localhost:6379)
```bash
pip install -e ".[worker]"
python -m arq app.workers.celery_app.WorkerSettings
```

## Architecture

### Request flow
```
Browser (5173) → /api proxy (Vite) → FastAPI (8000) → MySQL 8.4
                                            ↓
                                     claude --print (subprocess)
```

### Key directories
| Path | Purpose |
|---|---|
| `app/api/v1/` | Thin route handlers — parse request, call service, return response. No logic here. |
| `app/services/` | All business logic (nlp / matching / audit) |
| `app/services/nlp/claude_client.py` | Subprocess wrapper for `claude --print` |
| `app/services/nlp/prompts/` | Version-pinned prompt templates (`criteria_parser_v1.0.0.md`) |
| `app/services/audit/logger.py` | `record_event()` → calls `sp_log_audit_event` stored procedure |
| `app/services/matching/engine.py` | Orchestrates full match run (deterministic, sorted) |
| `app/db/models/` | SQLAlchemy 2.0 ORM models — schema docs only, not used for queries |
| `alembic/versions/0001_initial_schema.sql` | Source-of-truth DDL (46 tables, triggers, stored procs, seed data) |
| `trialmatch-frontend/src/App.jsx` | All React views in one file |
| `trialmatch-frontend/src/data/mockData.js` | Demo data with `dbId` matching MySQL `patient_id` |

## Critical Rules

### NLP — no API key, use Claude CLI subprocess
`app/services/nlp/claude_client.py` calls `claude --print` via subprocess. On Windows it resolves to `cmd /c claude.cmd --print`. **Never add `ANTHROPIC_API_KEY` to config** — the local Claude Code CLI handles auth. `_CLAUDE_ARGV` is resolved once at import time.

### Audit every mutation
Every write to clinical or matching data must call:
```python
from app.services.audit.logger import record_event
await record_event(db=db, actor_user_id=None, actor_type="api",
    action="entity.verb", entity_type="trials", entity_id=id,
    summary="Human-readable summary (max 700 chars)")
```
Patient reads (`GET /v1/patients/{id}`) must also be logged — HIPAA PHI access tracking.

### Audit table is append-only
`audit_events`, `electronic_signatures`, `data_snapshots` are protected by MySQL `BEFORE UPDATE/DELETE` triggers (SQLSTATE 45000). Never attempt to update or delete these rows. Never change hash inputs in `sp_log_audit_event` without updating `app/services/audit/signer.py` and all unit tests.

### Database access uses raw SQL
Services use `sqlalchemy.text()` for all DB operations. ORM models exist for schema documentation, not `.query()` calls.

### Frontend API calls go through the Vite proxy
All `fetch()` calls must use `/api/v1/...` — never `http://localhost:8000/...` directly. Proxy configured in `vite.config.js`.

### mockData.js `dbId` must match MySQL `patient_id`
Current mapping: PT-1001→1, PT-1002→2, PT-1003→3, PT-2001→4 through PT-2005→8. If you add DB patients, add matching `dbId` entries to mockData.

### All datetimes UTC, no naive datetimes
```python
from datetime import datetime, timezone
now = datetime.now(tz=timezone.utc).replace(tzinfo=None)  # MySQL DATETIME has no tz
```

### Prompt versioning
Never edit a published prompt file. Create `criteria_parser_v1.1.0.md` instead.

## Environment Variables (`.env`)

```bash
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=root
DB_NAME=clinical_trial_matching_nlp
CLAUDE_CLI_TIMEOUT=120
DEBUG=false
SECRET_KEY=change-this-in-production
CORS_ORIGINS=http://localhost:3000,http://localhost:5173
REDIS_URL=redis://localhost:6379/0   # worker only
```

## Frontend Design System

Fonts: **Syne** (display) · **Karla** (body) · **DM Mono** (data). Never use Inter, Roboto, or Arial.  
Brand accent: `--teal: #00d4b4`. Status colors: emerald (eligible), amber (needs review), rose (excluded).  
Theme toggle sets `data-theme="light"` on `<html>`; dark is default (`:root`).

# TrialMatch — Clinical Trial Intelligence Platform

> **Codex Hackathon 2026** — AI-powered clinical trial participant matching and eligibility screener

---

## What We Built

TrialMatch is a full-stack life sciences platform that uses Claude AI to parse complex clinical trial eligibility criteria and automatically screen patients from an EHR-style database. It delivers an end-to-end compliance-ready workflow: from raw protocol text → structured rules → ranked candidate list → immutable audit trail.

**Key capabilities:**
| # | Capability | Status |
|---|---|---|
| 1 | NLP criteria parsing via Claude CLI (no API key needed) | ✅ |
| 2 | Patient eligibility scoring against structured rules | ✅ |
| 3 | Exclusion conflict detection with severity flags | ✅ |
| 4 | Hash-chained audit log (21 CFR Part 11 compliant) | ✅ |
| 5 | Clinical Intelligence dashboard (React/Vite) | ✅ |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  React Dashboard (Vite · port 5173)                             │
│  Syne + Karla + DM Mono · Dark "Meridian" theme                 │
└────────────────────┬────────────────────────────────────────────┘
                     │  /api proxy
┌────────────────────▼────────────────────────────────────────────┐
│  FastAPI Backend  (uvicorn · port 8000)                         │
│  ┌───────────────┬────────────────┬──────────────────────────┐  │
│  │  NLP Service  │ Matching Engine│  Audit Service           │  │
│  │  claude CLI   │ rules-v1       │  SHA-256 hash chain      │  │
│  │  subprocess   │ deterministic  │  append-only triggers    │  │
│  └───────┬───────┴────────┬───────┴──────────┬───────────────┘  │
└──────────┼────────────────┼──────────────────┼──────────────────┘
           │                │                  │
┌──────────▼────────────────▼──────────────────▼──────────────────┐
│  MySQL 8.4  ·  clinical_trial_matching_nlp                      │
│  46 tables · triggers · stored procedures · views               │
└─────────────────────────────────────────────────────────────────┘
           │
┌──────────▼──────────┐
│  Claude Code CLI    │
│  claude --print     │
│  (local, no key)    │
└─────────────────────┘
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Language** | Python 3.11+ (3.14 tested) |
| **Web framework** | FastAPI 0.115 + uvicorn |
| **Database** | MySQL 8.4 via aiomysql 0.3 |
| **ORM** | SQLAlchemy 2.0 async |
| **Migrations** | Plain SQL (`0001_initial_schema.sql`) |
| **NLP** | Claude Code CLI (`claude --print` subprocess) |
| **Validation** | Pydantic v2 |
| **Background worker** | arq (async-native Redis worker) |
| **Logging** | structlog (JSON, no PHI) |
| **Frontend** | React 19 + Vite 7 |
| **UI icons** | lucide-react |
| **Fonts** | Syne · Karla · DM Mono (Google Fonts) |

---

## Project Structure

```
Codex_Hackathon/
├── trialmatch-backend/          # Python FastAPI backend
│   ├── alembic/
│   │   └── versions/
│   │       └── 0001_initial_schema.sql   ← 46 tables, triggers, seed data
│   ├── app/
│   │   ├── main.py              # FastAPI app, exception handlers
│   │   ├── config.py            # Pydantic Settings (env/.env)
│   │   ├── db/
│   │   │   ├── base.py          # DeclarativeBase
│   │   │   ├── session.py       # Async engine + session
│   │   │   └── models/          # 44 SQLAlchemy ORM classes
│   │   │       ├── iam.py       # users, roles, orgs, sites
│   │   │       ├── patients.py  # patients, conditions, labs…
│   │   │       ├── trials.py    # trials, versions, criteria
│   │   │       ├── matching.py  # match runs, results, flags
│   │   │       ├── nlp.py       # model versions, parser runs
│   │   │       └── audit.py     # audit_events, signatures
│   │   ├── schemas/             # Pydantic v2 (Create/Update/Read)
│   │   ├── api/v1/
│   │   │   ├── health.py        # GET /v1/health
│   │   │   ├── trials.py        # Trials CRUD + parse trigger
│   │   │   ├── patients.py      # Patients + clinical facts
│   │   │   ├── matching.py      # Cohorts, runs, results
│   │   │   └── audit.py         # Events, verify chain, access logs
│   │   ├── services/
│   │   │   ├── nlp/
│   │   │   │   ├── claude_client.py     # Calls `claude --print` subprocess
│   │   │   │   ├── criteria_parser.py   # Protocol → criterion rules
│   │   │   │   ├── validators.py        # Pydantic ParsedCriterion schema
│   │   │   │   └── prompts/
│   │   │   │       └── criteria_parser_v1.0.0.md  ← versioned prompt
│   │   │   ├── matching/
│   │   │   │   ├── engine.py            # Orchestrates full match run
│   │   │   │   ├── rule_evaluator.py    # Per-criterion evaluation
│   │   │   │   ├── scoring.py           # 0-100 score + status
│   │   │   │   └── conflict_detector.py # Flags exclusions/missing data
│   │   │   └── audit/
│   │   │       ├── logger.py    # record_event() → sp_log_audit_event
│   │   │       ├── signer.py    # SHA-256 hash computation
│   │   │       └── verifier.py  # verify_chain() → chain integrity
│   │   └── workers/
│   │       ├── celery_app.py    # arq WorkerSettings
│   │       └── tasks.py         # run_match_task async job
│   ├── tests/
│   │   ├── unit/
│   │   │   ├── test_audit.py          # 26 tests — hash chain
│   │   │   └── test_claude_client.py  # 9 tests — CLI subprocess
│   │   └── integration/
│   │       └── test_api.py            # CRUD + smoke + integration
│   ├── pyproject.toml
│   ├── .env.example
│   └── alembic.ini
│
└── trialmatch-frontend/         # React + Vite dashboard
    ├── src/
    │   ├── App.jsx              # Main app — tabs, routing, layout
    │   ├── styles.css           # Meridian dark theme design system
    │   ├── main.jsx             # React 19 entry point
    │   ├── data/mockData.js     # Demo data (trial, patients, criteria)
    │   └── services/api.js      # HTTP client (proxied via /api)
    ├── index.html               # Google Fonts: Syne, Karla, DM Mono
    └── vite.config.js           # Proxy: /api → localhost:8000
```

---

## Database Schema (46 tables)

```
IAM / Organization          Clinical Data             NLP / Parser
─────────────────           ──────────────            ────────────
organizations               patients                  model_versions
sites                       patient_identifiers       parser_runs
users                       encounters                parser_outputs
roles                       conditions
user_roles                  observations              Screening / Matching
data_sources                medications               ─────────────────────
                            procedures                screening_cohorts
Terminology                 allergies                 cohort_patients
───────────                 clinical_documents        match_runs
code_systems                document_mentions         patient_matches
concepts                                              criterion_evaluations
concept_mappings            Trials                    evidence_links
unit_mappings               ──────                    missing_data_items
                            trials                    screening_flags
                            trial_versions            review_tasks
                            trial_sites               reviewer_decisions
                            trial_documents           patient_consents
                            trial_document_sections
                            eligibility_criteria      Compliance / Audit
                            criterion_rules           ──────────────────
                            criterion_concepts        audit_events ← append-only
                                                      electronic_signatures
                                                      data_snapshots
                                                      access_logs
```

**Key schema features:**
- `audit_events` is **append-only** enforced by MySQL triggers (UPDATE/DELETE raise SQLSTATE 45000)
- `electronic_signatures` and `data_snapshots` also append-only
- Stored procedure `sp_log_audit_event` computes SHA-256 hash chains on insert
- Views: `v_patient_match_dashboard`, `v_criterion_evidence`, `v_table_dependency_map`
- Demo seed data included (3 patients, 1 trial, full match results)

---

## API Endpoints

### Health
| Method | Path | Description |
|---|---|---|
| GET | `/v1/health` | Liveness check → `{"status":"ok"}` |

### Trials
| Method | Path | Description |
|---|---|---|
| GET | `/v1/trials/` | List trials (paginated, filter by status) |
| POST | `/v1/trials/` | Create trial + initial version |
| GET | `/v1/trials/{id}` | Trial with latest version |
| PATCH | `/v1/trials/{id}` | Update trial status |
| POST | `/v1/trials/{id}/parse` | Trigger NLP parse via Claude CLI |
| GET | `/v1/trials/{id}/criteria` | List eligibility criteria |

### Patients
| Method | Path | Description |
|---|---|---|
| GET | `/v1/patients/` | List patients (paginated) |
| POST | `/v1/patients/` | Create patient record |
| GET | `/v1/patients/{id}` | Patient + clinical summary (logs PHI access) |
| POST | `/v1/patients/{id}/conditions` | Add diagnosis fact |
| POST | `/v1/patients/{id}/observations` | Add lab/vital fact |
| POST | `/v1/patients/{id}/medications` | Add medication fact |

### Matching
| Method | Path | Description |
|---|---|---|
| POST | `/v1/matching/cohorts` | Create screening cohort |
| POST | `/v1/matching/cohorts/{id}/patients` | Add patient to cohort |
| POST | `/v1/matching/runs` | Start match run (returns run_id immediately) |
| GET | `/v1/matching/runs/{id}` | Run status + progress |
| GET | `/v1/matching/runs/{id}/results` | Paginated patient_matches |
| GET | `/v1/matching/runs/{id}/results/{patient_id}` | Full result with criterion evaluations + flags |

### Audit
| Method | Path | Description |
|---|---|---|
| GET | `/v1/audit/verify` | Verify hash chain integrity |
| GET | `/v1/audit/events` | List audit events (filter by action, date) |
| GET | `/v1/audit/events/{id}` | Single audit event |
| GET | `/v1/audit/access-logs` | PHI access log |

**Interactive docs:** http://localhost:8000/docs

---

## NLP — Claude CLI Integration

Instead of calling the Anthropic API directly (no API key required at runtime), the backend invokes the local `claude` CLI as an async subprocess:

```python
proc = await asyncio.create_subprocess_exec(
    "cmd", "/c", "C:\\...\\claude.cmd", "--print",
    stdin=asyncio.subprocess.PIPE,
    stdout=asyncio.subprocess.PIPE,
    stderr=asyncio.subprocess.PIPE,
)
stdout, _ = await proc.communicate(input=prompt.encode())
```

**Flow:**
1. Load versioned prompt template from `prompts/criteria_parser_v1.0.0.md`
2. Pipe `{system_prompt}\n---\n{criterion_text}` to Claude stdin
3. Extract JSON from stdout (handles fenced blocks and bare JSON)
4. Validate against `ParsedCriterion` Pydantic model
5. Cache by `sha256(text + prompt_version)` in `parser_runs` table

**Prompt versioning:** Templates are pinned files — never edit a published version, always bump to `v1.1.0`, etc.

---

## Audit Trail (21 CFR Part 11)

Every mutation calls `record_event()`:

```python
await record_event(
    db, actor_user_id=1, actor_type="api",
    action="trial.parse", entity_type="trials", entity_id=1,
    summary="Parsed 5 eligibility criteria"
)
```

Which calls MySQL stored procedure `sp_log_audit_event` that:
1. Reads the last `event_hash` from `audit_events`
2. Computes `SHA2(CONCAT_WS('|', actor_id, action, entity_type, entity_id, summary, old_values, new_values, metadata, previous_hash, timestamp), 256)`
3. Inserts the new row

**Chain verification:** `GET /v1/audit/verify` walks every row, recomputes hashes, confirms linkage.

---

## Frontend — Meridian Design System

Dark clinical intelligence dashboard built with React 19 + Vite 7.

**Design tokens:**
```css
--bg-deepest:  #040a13   /* near-black navy */
--teal:        #00d4b4   /* brand accent */
--emerald:     #22d98a   /* eligible status */
--amber:       #f6a921   /* needs review */
--rose:        #ff4d6d   /* excluded */
--font-display: 'Syne'   /* geometric, futuristic */
--font-body:    'Karla'  /* humanist sans */
--font-mono:    'DM Mono'/* data values */
```

**Views:**
- **Matches** — Patient queue with SVG score rings (animated stroke-dashoffset), per-criterion evidence, flag alerts
- **Criteria** — Parsed criterion rules with confidence scores, progress bars
- **Audit** — Hash-chained event timeline with compliance checklist

---

## Quick Start

### Prerequisites
- Python 3.11+
- MySQL 8.0+ (running, credentials: root/root)
- Node.js 18+
- Claude Code CLI (`claude --print` available in PATH)

### 1. Load the database

```bash
# Option A: MySQL Workbench
# Open and run: trialmatch-backend/alembic/versions/0001_initial_schema.sql

# Option B: CLI
mysql -u root -p < trialmatch-backend/alembic/versions/0001_initial_schema.sql
```

### 2. Backend

```bash
cd trialmatch-backend

# Install dependencies
pip install -e ".[dev]"

# Configure
cp .env.example .env
# Edit .env — verify DB_USER/DB_PASSWORD match your MySQL

# Start
uvicorn app.main:app --reload --port 8000
```

API: http://localhost:8000  
Docs: http://localhost:8000/docs

### 3. Frontend

```bash
cd trialmatch-frontend
npm install
npm run dev
```

Dashboard: http://localhost:5173

### 4. Background worker (optional)

```bash
# Requires Redis running on localhost:6379
pip install -e ".[worker]"
python -m arq app.workers.celery_app.WorkerSettings
```

---

## Running Tests

```bash
cd trialmatch-backend

# Unit tests (no DB required)
python -m pytest tests/unit/ -v

# Integration tests (requires backend at localhost:8000)
python -m pytest tests/integration/ -v

# Full suite
python -m pytest tests/ -v --tb=short

# With coverage
python -m pytest tests/unit/ --cov=app --cov-report=term-missing
```

### Test results (as of build)

```
tests/unit/test_audit.py            26 passed  — hash chain determinism + tamper detection
tests/unit/test_claude_client.py     9 passed  — JSON extraction + live CLI round-trip
tests/integration/test_api.py       ~30 tests  — CRUD + smoke + error handling
```

---

## Environment Variables

```bash
# .env (copy from .env.example)

# MySQL
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=root
DB_NAME=clinical_trial_matching_nlp

# Claude CLI
# No API key needed — Claude Code CLI handles auth
# Set model in config if needed (currently uses default)
CLAUDE_CLI_TIMEOUT=120    # seconds per parse call

# App
DEBUG=false
SECRET_KEY=change-this-in-production
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

# Worker (optional)
REDIS_URL=redis://localhost:6379/0
```

---

## Compliance Notes

| Requirement | Implementation |
|---|---|
| Audit trail immutability | MySQL `BEFORE UPDATE/DELETE` triggers raise SQLSTATE 45000 |
| Hash chain integrity | SHA-256 CONCAT_WS chain via `sp_log_audit_event` stored procedure |
| PHI access logging | `GET /v1/patients/{id}` writes to `access_logs` on every read |
| NLP reproducibility | `parser_runs.input_hash + model_version` cache prevents re-billing and enables replay |
| Criterion versioning | `trial_versions` table; never edit an approved version |
| Prompt versioning | Prompt templates pinned by filename (`criteria_parser_v1.0.0.md`) |
| Electronic signatures | `electronic_signatures` table with SHA-256 sig hash |

---

## Known Limitations / Next Steps

- [ ] Auth is not yet implemented (JWT endpoints are stubbed in `core/security.py`)
- [ ] PHI redaction layer before Claude CLI calls (architecture supports it — see `patient_structurer.py`)
- [ ] WebSocket streaming for long match runs (arq worker enqueues; API returns `match_run_id`)
- [ ] FHIR/HL7 import adapters (`data_source` table records EHR connections)
- [ ] Frontend connected to live API (currently uses mock data; proxy is configured)

---

## Team

Built at **Codex Hackathon 2026** with Claude Code + Claude Agent SDK.

Backend scaffold, 44 ORM models, 7 parallel service agents, NLP integration, audit chain, and frontend redesign completed in a single session using Claude Code's parallel agent dispatch capability.

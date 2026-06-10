# TrialMatch Backend

FastAPI + MySQL backend for the TrialMatch clinical trial matching platform.

See the root [README.md](../README.md) for the full project overview, architecture, and setup guide.

---

## Quick start

```bash
# 1. Load schema (MySQL Workbench or CLI)
mysql -u root -p < alembic/versions/0001_initial_schema.sql

# 2. Install deps
pip install -e ".[dev]"

# 3. Configure
cp .env.example .env

# 4. Start
uvicorn app.main:app --reload --port 8000
```

API: http://localhost:8000 · Docs: http://localhost:8000/docs

## Tests

```bash
python -m pytest tests/unit/ -v          # 35 unit tests, no DB needed
python -m pytest tests/integration/ -v   # requires running server + DB
```

## Worker

```bash
pip install -e ".[worker]"
python -m arq app.workers.celery_app.WorkerSettings
```

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError as SAOperationalError
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.core.exceptions import AppError
from app.db.session import engine

# ── structlog configuration ────────────────────────────────────────────────
_processors: list[Any] = [
    structlog.contextvars.merge_contextvars,
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso"),
]
if settings.DEBUG:
    _processors.append(structlog.dev.ConsoleRenderer())
else:
    _processors.append(structlog.processors.JSONRenderer())

structlog.configure(
    processors=_processors,
    wrapper_class=structlog.make_filtering_bound_logger(
        logging.DEBUG if settings.DEBUG else logging.INFO
    ),
    logger_factory=structlog.PrintLoggerFactory(),
)

log = structlog.get_logger()


# ── lifespan ───────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[type-arg]
    """Manage startup / shutdown: open and dispose the DB connection pool."""
    log.info("startup", app=settings.APP_NAME, version=settings.APP_VERSION)
    yield
    await engine.dispose()
    log.info("shutdown")


# ── FastAPI app ────────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Exception handlers (RFC 7807 problem+json) ─────────────────────────────
@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "type": f"https://trialmatch.local/errors/{exc.error_type}",
            "title": exc.error_type.replace("_", " ").title(),
            "status": exc.status_code,
            "detail": exc.detail,
            **exc.extras,
        },
    )


@app.exception_handler(SAOperationalError)
async def db_operational_error_handler(request: Request, exc: SAOperationalError) -> JSONResponse:
    """Return 503 for DB connection / unknown-database errors instead of 500."""
    msg = str(exc.orig) if exc.orig else str(exc)
    log.error("db_unavailable", path=str(request.url), detail=msg[:200])
    return JSONResponse(
        status_code=503,
        content={
            "type": "https://trialmatch.local/errors/service_unavailable",
            "title": "Service Unavailable",
            "status": 503,
            "detail": (
                "Database is unreachable. "
                "Ensure MySQL is running and the schema has been loaded "
                "(run alembic/versions/0001_initial_schema.sql in MySQL Workbench)."
            ),
        },
    )


@app.exception_handler(SQLAlchemyError)
async def db_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Return 500 with a clean message for all other SQLAlchemy errors."""
    log.error("db_error", path=str(request.url), exc=str(exc)[:200])
    return JSONResponse(
        status_code=500,
        content={
            "type": "https://trialmatch.local/errors/database_error",
            "title": "Database Error",
            "status": 500,
            "detail": "A database error occurred.",
        },
    )


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled_error", path=str(request.url), exc=str(exc))
    return JSONResponse(
        status_code=500,
        content={
            "type": "https://trialmatch.local/errors/internal_error",
            "title": "Internal Server Error",
            "status": 500,
            "detail": "An unexpected error occurred.",
        },
    )


# ── Routers ────────────────────────────────────────────────────────────────
from app.api.v1 import audit, health, matching, patients, trials  # noqa: E402

app.include_router(health.router, prefix="/v1", tags=["health"])
app.include_router(trials.router, prefix="/v1/trials", tags=["trials"])
app.include_router(patients.router, prefix="/v1/patients", tags=["patients"])
app.include_router(matching.router, prefix="/v1/matching", tags=["matching"])
app.include_router(audit.router, prefix="/v1/audit", tags=["audit"])

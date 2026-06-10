"""arq WorkerSettings — async background worker configuration for TrialMatch.

Using arq (async-native) instead of Celery so the worker shares the same
SQLAlchemy async engine/session layer as the FastAPI application without
requiring a separate synchronous DB engine.

Run the worker with::

    python -m arq app.workers.celery_app.WorkerSettings
"""

from __future__ import annotations

import structlog
from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.workers.tasks import run_match_task

logger: structlog.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Lifecycle hooks
# ---------------------------------------------------------------------------


async def startup(ctx: dict) -> None:
    """Create the SQLAlchemy async engine pool and attach it to the arq context.

    Args:
        ctx: arq worker context dict — mutated in-place so that every task
             function receives the engine and session factory.
    """
    log = logger.bind(event="worker_startup")
    log.info("Initialising database connection pool")

    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        echo=settings.DEBUG,
        pool_pre_ping=True,
        pool_recycle=3600,
    )

    session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    ctx["engine"] = engine
    ctx["session_factory"] = session_factory

    log.info("Database connection pool ready")


async def shutdown(ctx: dict) -> None:
    """Dispose the SQLAlchemy engine pool on worker shutdown.

    Args:
        ctx: arq worker context dict populated during ``startup``.
    """
    log = logger.bind(event="worker_shutdown")
    log.info("Disposing database connection pool")

    engine = ctx.get("engine")
    if engine is not None:
        await engine.dispose()
        log.info("Database connection pool disposed")


# ---------------------------------------------------------------------------
# arq WorkerSettings
# ---------------------------------------------------------------------------


class WorkerSettings:
    """arq worker configuration class.

    arq discovers this class via the module path supplied to the CLI:
    ``python -m arq app.workers.celery_app.WorkerSettings``
    """

    functions = [run_match_task]
    redis_settings: RedisSettings = RedisSettings.from_dsn(settings.REDIS_URL)

    # Concurrency / timeout
    max_jobs: int = 10
    job_timeout: int = 3600  # 1 hour max per match run

    # Lifecycle
    on_startup = startup
    on_shutdown = shutdown

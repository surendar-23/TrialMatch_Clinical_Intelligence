"""arq task definitions for the TrialMatch background worker.

Each public coroutine decorated (or listed in WorkerSettings.functions) is
an arq *task function*.  The first argument is always ``ctx`` — the worker
context dict populated by the ``startup`` lifecycle hook in
``app.workers.celery_app``.

Usage (enqueue from API or elsewhere)::

    from arq import create_pool
    from arq.connections import RedisSettings
    from app.config import settings
    from app.workers.tasks import enqueue_match_run

    pool = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))
    job_id = await enqueue_match_run(pool, match_run_id=42)
"""

from __future__ import annotations

from typing import Any

import structlog
from arq import ArqRedis
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

logger: structlog.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _mark_run_failed(session: AsyncSession, match_run_id: int) -> None:
    """Set match_runs.run_status = 'failed' for the given run ID.

    Args:
        session: Active SQLAlchemy async session.
        match_run_id: Primary key of the match run record to mark failed.
    """
    # Import here to avoid circular imports at module load time and to keep
    # the model import optional until a DB model for match_runs is registered.
    try:
        from sqlalchemy import text  # noqa: PLC0415

        await session.execute(
            text(
                "UPDATE match_runs SET run_status = 'failed' "
                "WHERE match_run_id = :run_id"
            ),
            {"run_id": match_run_id},
        )
        await session.commit()
    except Exception:  # noqa: BLE001
        logger.warning(
            "Could not update match_runs.run_status to 'failed'",
            match_run_id=match_run_id,
            exc_info=True,
        )


# ---------------------------------------------------------------------------
# Task functions
# ---------------------------------------------------------------------------


async def run_match_task(ctx: dict[str, Any], match_run_id: int) -> dict[str, Any]:
    """arq task: execute a full match run identified by *match_run_id*.

    Retrieves a database session from the worker context, delegates to
    ``app.services.matching.engine.run_match``, and returns a summary dict
    on success.  On failure the match run record is marked ``'failed'`` in
    the database and the exception is re-raised so arq records a job failure.

    Args:
        ctx: arq worker context dict.  Must contain ``session_factory``
             (an ``async_sessionmaker[AsyncSession]``) populated by the
             ``startup`` lifecycle hook.
        match_run_id: Primary key of the ``match_runs`` row to process.

    Returns:
        A summary dictionary with at least ``match_run_id`` and ``status``
        keys, plus any additional statistics returned by ``run_match``.

    Raises:
        Exception: Re-raises any exception from ``run_match`` after updating
                   the match run status to ``'failed'``.
    """
    log = logger.bind(task="run_match_task", match_run_id=match_run_id)
    log.info("Starting match run")

    # Lazily import to avoid circular imports at module load time.
    from app.services.matching.engine import run_match  # noqa: PLC0415

    session_factory = ctx["session_factory"]

    async with session_factory() as db:
        try:
            result: dict[str, Any] = await run_match(db, match_run_id)
            log.info("Match run completed", result=result)
            return {
                "match_run_id": match_run_id,
                "status": "completed",
                **result,
            }
        except Exception as exc:
            log.error(
                "Match run failed — marking run as failed",
                exc_info=True,
            )
            await _mark_run_failed(db, match_run_id)
            raise


# ---------------------------------------------------------------------------
# Enqueue helper (used by the API layer)
# ---------------------------------------------------------------------------


async def enqueue_match_run(pool: ArqRedis, match_run_id: int) -> str:
    """Enqueue a match run job onto the arq Redis queue.

    This is a thin convenience wrapper so the API layer does not need to
    know the arq function-name string or queue parameters directly.

    Args:
        pool: An active ``ArqRedis`` connection pool (created with
              ``arq.create_pool``).
        match_run_id: Primary key of the ``match_runs`` row to process.

    Returns:
        The arq job ID (a UUID string) that can be stored and later used to
        query job status via ``pool.job(job_id)``.

    Example::

        from arq import create_pool
        from arq.connections import RedisSettings
        from app.config import settings
        from app.workers.tasks import enqueue_match_run

        pool = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))
        job_id = await enqueue_match_run(pool, match_run_id=42)
        print(f"Enqueued job {job_id}")
    """
    log = logger.bind(task="enqueue_match_run", match_run_id=match_run_id)

    job = await pool.enqueue_job("run_match_task", match_run_id)
    if job is None:
        # arq returns None when deduplication prevents a second enqueue of an
        # identical job that is already queued.
        log.warning(
            "Job not enqueued — a duplicate job may already be queued",
            match_run_id=match_run_id,
        )
        return ""

    log.info("Job enqueued", job_id=job.job_id)
    return job.job_id

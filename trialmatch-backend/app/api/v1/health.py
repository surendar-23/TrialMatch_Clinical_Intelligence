from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/health", summary="Liveness check")
async def health_check() -> dict[str, str]:
    """Return service liveness status.

    Returns:
        JSON body ``{"status": "ok"}`` with HTTP 200.
    """
    return {"status": "ok"}

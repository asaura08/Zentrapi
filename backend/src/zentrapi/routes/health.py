from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text

from ..challenges import ChallengeStore
from ..dependencies import SessionDep
from ..schemas import HealthResponse
from .activation import get_challenge_store

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=HealthResponse)
def live() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready", response_model=HealthResponse)
async def ready(
    request: Request,
    session: SessionDep,
    store: Annotated[ChallengeStore, Depends(get_challenge_store)],
) -> HealthResponse:
    database = "ok"
    redis = "ok"
    try:
        session.execute(text("SELECT 1")).scalar_one()
    except Exception as exc:
        database = "unavailable"
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unavailable", "database": database, "redis": "unknown"},
        ) from exc
    try:
        await store.ping()
    except Exception as exc:
        redis = "unavailable"
        if request.app.state.settings.is_deployed:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"status": "unavailable", "database": database, "redis": redis},
            ) from exc
    return HealthResponse(status="ok", database=database, redis=redis)

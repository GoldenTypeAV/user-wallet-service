"""Liveness and readiness probes."""

from typing import Literal

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text

from app.api.deps import SessionDep
from app.api.errors import error_response

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Probe result."""

    status: Literal["ok"]


@router.get("/health/live", response_model=HealthResponse, summary="Liveness probe")
async def live() -> HealthResponse:
    """Return OK as long as the process can serve requests."""
    return HealthResponse(status="ok")


@router.get(
    "/health/ready",
    response_model=HealthResponse,
    summary="Readiness probe",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database unreachable."}},
)
async def ready(session: SessionDep) -> HealthResponse | JSONResponse:
    """Verify the database connection before declaring the service ready."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        return error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            code="DATABASE_UNAVAILABLE",
            message="Database is not reachable.",
        )
    return HealthResponse(status="ok")

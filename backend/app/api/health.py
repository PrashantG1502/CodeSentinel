"""Health and database readiness endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.db.session import check_database_readiness

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str
    database: str


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    """Return service and PostgreSQL database readiness status."""
    check_database_readiness(request)
    return HealthResponse(status="ok", database="ok")

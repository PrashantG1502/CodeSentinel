"""FastAPI application factory for CodeSentinel backend."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from typing import Optional
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.v1.auth import router as auth_router
from app.api.v1.findings import router as findings_router
from app.api.v1.github import router as github_router
from app.api.v1.patches import router as patches_router
from app.api.v1.runner import router as runner_router
from app.api.v1.runs import router as runs_router
from app.api.v1.security import router as security_router
from app.api.v1.test_intelligence import router as test_intelligence_router
from app.core.config import Settings, get_settings, validate_startup_configuration
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimitDecision
from app.services import runner_service

logger = logging.getLogger(__name__)


async def _stale_lease_sweeper_loop(app: FastAPI, interval_seconds: int) -> None:
    """Periodically transition expired active runner leases to timed_out."""
    while True:
        await asyncio.sleep(interval_seconds)
        session_factory = getattr(app.state, "session_factory", None)
        if session_factory is None:
            continue
        session = session_factory()
        try:
            swept = runner_service.sweep_stale_leases(session)
            if swept:
                logger.info("Swept %d stale runner lease(s).", len(swept))
        except Exception as exc:
            session.rollback()
            logger.warning("Stale lease sweep skipped: %s", type(exc).__name__)
        finally:
            session.close()


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    """Create and configure the CodeSentinel FastAPI application."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    validate_startup_configuration(resolved_settings, log=logger)

    @asynccontextmanager
    async def lifespan(application: FastAPI):  # type: ignore[no-untyped-def]
        sweeper_task: Optional[asyncio.Task[None]] = None
        if resolved_settings.stale_lease_sweep_enabled:
            sweeper_task = asyncio.create_task(
                _stale_lease_sweeper_loop(
                    application,
                    resolved_settings.stale_lease_sweep_interval_seconds,
                )
            )
        try:
            yield
        finally:
            if sweeper_task is not None:
                sweeper_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sweeper_task

    app = FastAPI(
        title="CodeSentinel Verification API",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    allow_credentials = "*" not in resolved_settings.cors_origins_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins_list,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.path.startswith("/api/") or request.url.path == "/health":
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        decision: Optional[RateLimitDecision] = getattr(
            request.state, "rate_limit_decision", None
        )
        if decision is not None:
            response.headers["X-RateLimit-Limit"] = str(decision.limit)
            response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
        return response

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(github_router)
    app.include_router(runs_router)
    app.include_router(findings_router)
    app.include_router(patches_router)
    app.include_router(runner_router)
    app.include_router(security_router)
    app.include_router(test_intelligence_router)

    return app


app = create_app()

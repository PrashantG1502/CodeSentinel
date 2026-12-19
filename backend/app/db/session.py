"""SQLAlchemy engine creation, session dependency, and readiness checks."""

from __future__ import annotations

import logging
from collections.abc import Generator
from typing import Optional

from fastapi import Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    ConfigurationError,
    Settings,
    describe_database_configuration,
    redact_database_url,
)
from app.core.errors import DatabaseUnavailableError

logger = logging.getLogger(__name__)


def build_engine(settings: Settings) -> Engine:
    """Create a configured PostgreSQL SQLAlchemy engine."""
    normalized_url = settings.get_normalized_database_url()
    logger.info(
        "Configuring PostgreSQL engine for %s",
        redact_database_url(normalized_url),
    )
    return create_engine(
        normalized_url,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        connect_args={"connect_timeout": settings.database_connect_timeout_seconds},
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a SQLAlchemy sessionmaker bound to the provided engine."""
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def ensure_session_factory(request: Request) -> sessionmaker[Session]:
    """Retrieve or lazily initialize the app's sessionmaker."""
    session_factory: Optional[sessionmaker[Session]] = getattr(
        request.app.state, "session_factory", None
    )
    if session_factory is not None:
        return session_factory

    settings: Settings = request.app.state.settings
    try:
        engine = build_engine(settings)
    except ConfigurationError as exc:
        diag = describe_database_configuration(settings)
        logger.error(
            "Database configuration error (source=%s, present_env_files=%s): %s",
            diag["database_url_source"],
            diag["env_files_present"],
            exc,
        )
        raise DatabaseUnavailableError(str(exc)) from exc

    session_factory = build_session_factory(engine)
    request.app.state.engine = engine
    request.app.state.session_factory = session_factory
    return session_factory


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a database session per request with rollback on failure."""
    session_factory = ensure_session_factory(request)
    session = session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_readiness(request: Request) -> None:
    """Verify PostgreSQL connectivity via SELECT 1."""
    settings: Settings = request.app.state.settings
    session_factory = ensure_session_factory(request)
    session = session_factory()
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        diag = describe_database_configuration(settings)
        logger.error(
            "Database readiness check failed (source=%s, host=%s, port=%s, db=%s): %s",
            diag["database_url_source"],
            diag["host"],
            diag["port"],
            diag["database"],
            type(exc).__name__,
        )
        raise DatabaseUnavailableError(
            "PostgreSQL readiness check failed. Verify DATABASE_URL and database availability."
        ) from exc
    finally:
        session.close()

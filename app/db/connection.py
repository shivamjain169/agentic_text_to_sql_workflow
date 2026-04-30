"""Async SQLAlchemy engine — single shared instance per process."""
from __future__ import annotations

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_engine: AsyncEngine | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.db_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_pre_ping=True,   # recycle dead connections
            pool_recycle=3600,    # recycle after 1 h
            echo=settings.debug,
        )
        logger.info("Database engine created", host=settings.db_host, db=settings.db_name)
    return _engine


async def get_connection() -> AsyncGenerator[AsyncConnection, None]:
    """Dependency-injectable async DB connection."""
    engine = get_engine()
    async with engine.connect() as conn:
        yield conn


async def check_db_connection() -> bool:
    """Return True if the database is reachable."""
    from sqlalchemy import text

    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database health check failed", error=str(exc))
        return False


async def dispose_engine() -> None:
    """Gracefully close the connection pool (called on shutdown)."""
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        logger.info("Database engine disposed")

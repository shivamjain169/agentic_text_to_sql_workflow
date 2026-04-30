"""
Query Executor — the only place in the codebase that talks to the database.

Security notes
──────────────
* SQL arrives here ONLY after passing SQLValidator — never execute raw strings.
* The DB connection uses a read-only user (infrastructure-level guard).
* Each query runs inside asyncio.timeout() to enforce the wall-clock limit.
* Results are capped at max_rows in memory even if the LIMIT clause was
  somehow absent (belt-and-suspenders).
"""
from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from datetime import date, datetime
from typing import Any, Dict, List

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError, OperationalError, SQLAlchemyError

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    DatabaseConnectionError,
    QueryTimeoutError,
    SQLExecutionError,
)
from app.core.logging import get_logger
from app.db.connection import get_engine

logger = get_logger(__name__)


def _serialize_value(v: Any) -> Any:
    """Convert non-JSON-serialisable DB types to Python primitives."""
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, memoryview):
        return v.tobytes().hex()
    return v


class QueryExecutor:

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self.timeout: int = cfg.db_query_timeout
        self.max_rows: int = cfg.max_query_limit

    async def execute(self, sql: str) -> List[Dict[str, Any]]:
        """
        Execute a validated SELECT statement and return rows as a list of dicts.

        Raises
        ------
        QueryTimeoutError       — wall-clock limit exceeded
        SQLExecutionError       — DB returned an error (bad column/table names, etc.)
        DatabaseConnectionError — could not reach the DB at all
        """
        logger.debug("Executing SQL", sql_preview=sql[:120])

        try:
            async with asyncio.timeout(self.timeout):
                return await self._run(sql)
        except asyncio.TimeoutError as exc:
            raise QueryTimeoutError(
                f"Query exceeded the {self.timeout}s timeout",
                detail=sql[:200],
            ) from exc

    async def _run(self, sql: str) -> List[Dict[str, Any]]:
        engine = get_engine()
        try:
            async with engine.connect() as conn:
                result = await conn.execute(text(sql))
                columns = list(result.keys())
                rows = result.fetchmany(self.max_rows)

                serialised = [
                    {col: _serialize_value(val) for col, val in zip(columns, row)}
                    for row in rows
                ]
                logger.info("Query executed", row_count=len(serialised))
                return serialised

        except ProgrammingError as exc:
            # SQL syntax / unknown table or column
            raise SQLExecutionError(
                f"SQL error: {self._clean_db_error(str(exc))}",
                sql=sql,
            ) from exc
        except OperationalError as exc:
            raise DatabaseConnectionError(
                f"Database connection error: {self._clean_db_error(str(exc))}"
            ) from exc
        except SQLAlchemyError as exc:
            raise SQLExecutionError(
                f"Database error: {self._clean_db_error(str(exc))}",
                sql=sql,
            ) from exc

    @staticmethod
    def _clean_db_error(raw: str) -> str:
        """Strip internal asyncpg stack traces; keep only the readable message."""
        # asyncpg wraps the real message in the first sentence
        first_line = raw.split("\n")[0]
        # Remove DETAIL / HINT lines that may leak schema info
        for prefix in ("DETAIL:", "HINT:", "CONTEXT:"):
            if prefix in first_line:
                first_line = first_line[: first_line.index(prefix)].strip()
        return first_line[:400]

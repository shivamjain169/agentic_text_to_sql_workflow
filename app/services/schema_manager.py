"""
Schema Manager — dynamically fetches, caches, and formats the database schema
for inclusion in LLM prompts.

Design notes
────────────
* All schema data is read from PostgreSQL's information_schema, so no manual
  definition is required.
* The schema is cached with a configurable TTL to avoid hammering the DB on
  every request.
* `get_relevant_tables` implements a two-pass relevance heuristic:
    1. Keyword overlap between the user query and table/column names.
    2. Fall back to all tables if nothing matched.
* The formatted schema is intentionally concise — large schemas are trimmed to
  avoid LLM context-window exhaustion.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from typing import Dict, List, Optional, Any

from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.exceptions import SchemaError
from app.core.logging import get_logger
from app.db.connection import get_engine
from app.utils.cache import get_schema_cache

logger = get_logger(__name__)

# information_schema query — fetches columns + PK/FK constraint type
_SCHEMA_QUERY = """
SELECT
    c.table_name,
    c.column_name,
    c.data_type,
    c.is_nullable,
    c.column_default,
    c.ordinal_position,
    tc.constraint_type
FROM information_schema.columns c
JOIN information_schema.tables t
    ON c.table_schema = t.table_schema AND c.table_name = t.table_name
LEFT JOIN information_schema.key_column_usage kcu
    ON  c.table_schema  = kcu.table_schema
    AND c.table_name    = kcu.table_name
    AND c.column_name   = kcu.column_name
LEFT JOIN information_schema.table_constraints tc
    ON  kcu.constraint_name  = tc.constraint_name
    AND kcu.table_schema     = tc.table_schema
    AND tc.constraint_type   IN ('PRIMARY KEY', 'FOREIGN KEY')
WHERE
    c.table_schema = 'public'
    AND t.table_type = 'BASE TABLE'
ORDER BY c.table_name, c.ordinal_position
"""

SchemaDict = Dict[str, Dict[str, Any]]


class SchemaManager:

    def __init__(self, settings: Optional[Settings] = None) -> None:
        cfg = settings or get_settings()
        self._allowed_tables: List[str] = cfg.allowed_tables_list
        self._cache = get_schema_cache(cfg.schema_cache_ttl)
        self._db_name = cfg.db_name
        self._lock = asyncio.Lock()
        self._schema_version: Optional[str] = None

    # ── Public interface ──────────────────────────────────────────────────────

    async def get_schema(self) -> SchemaDict:
        """Return the cached schema, fetching from the DB if stale."""
        cache_key = self._cache.make_schema_key(self._db_name)
        cached = await self._cache.get(cache_key)
        if cached is not None:
            logger.debug("Schema served from cache")
            return cached

        async with self._lock:
            # Re-check inside lock (another coroutine may have populated it)
            cached = await self._cache.get(cache_key)
            if cached is not None:
                return cached

            schema = await self._fetch_schema()
            await self._cache.set(cache_key, schema)
            self._schema_version = self._compute_version(schema)
            logger.info("Schema fetched from database", table_count=len(schema))
            return schema

    async def invalidate_cache(self) -> None:
        cache_key = self._cache.make_schema_key(self._db_name)
        await self._cache.delete(cache_key)
        logger.info("Schema cache invalidated")

    def get_schema_version(self, schema: SchemaDict) -> str:
        return self._compute_version(schema)

    def format_for_prompt(
        self,
        schema: SchemaDict,
        relevant_tables: Optional[List[str]] = None,
    ) -> str:
        """
        Render schema as a compact, LLM-friendly text block.

        Example output:
            Table: orders
              - id: integer [PK] NOT NULL
              - customer_id: integer [FK]
              - total_amount: numeric
              - created_at: timestamp without time zone NOT NULL
        """
        lines: List[str] = []
        tables_to_show = relevant_tables if relevant_tables else list(schema.keys())

        for table_name in tables_to_show:
            if table_name not in schema:
                continue
            lines.append(f"Table: {table_name}")
            for col in schema[table_name]["columns"]:
                parts = [f"  - {col['name']}: {col['type']}"]
                if col.get("constraint") == "PRIMARY KEY":
                    parts.append("[PK]")
                elif col.get("constraint") == "FOREIGN KEY":
                    parts.append("[FK]")
                if not col.get("nullable", True):
                    parts.append("NOT NULL")
                lines.append(" ".join(parts))
            lines.append("")  # blank line between tables

        return "\n".join(lines).strip()

    def get_relevant_tables(
        self, schema: SchemaDict, user_query: str
    ) -> List[str]:
        """
        Heuristic: return tables whose names or column names appear in the
        user query.  Falls back to the full table list if no match is found.
        """
        query_tokens = set(
            re.split(r"\W+", user_query.lower())
        )
        # Remove stop words
        query_tokens -= {"the", "a", "an", "of", "in", "for", "and", "or",
                         "to", "is", "are", "was", "were", "how", "many",
                         "what", "which", "show", "me", "list", "give"}

        scored: Dict[str, int] = {}
        for table_name, table_info in schema.items():
            score = 0
            # Direct table name match (singular/plural)
            table_tokens = set(re.split(r"_", table_name.lower())) | {table_name.lower()}
            score += len(table_tokens & query_tokens) * 3

            # Column name match
            for col in table_info["columns"]:
                col_tokens = set(re.split(r"_", col["name"].lower())) | {col["name"].lower()}
                score += len(col_tokens & query_tokens)

            if score > 0:
                scored[table_name] = score

        if scored:
            # Return tables sorted by relevance score descending
            return sorted(scored, key=lambda t: scored[t], reverse=True)

        # Nothing matched — return all tables so the LLM can figure it out
        logger.debug("No tables matched query tokens; using full schema")
        return list(schema.keys())

    # ── Private helpers ───────────────────────────────────────────────────────

    async def _fetch_schema(self) -> SchemaDict:
        try:
            engine = get_engine()
            async with engine.connect() as conn:
                result = await conn.execute(text(_SCHEMA_QUERY))
                rows = result.fetchall()
        except Exception as exc:
            raise SchemaError(f"Failed to fetch schema: {exc}") from exc

        schema: SchemaDict = {}
        for row in rows:
            tname = row.table_name
            if self._allowed_tables and tname not in self._allowed_tables:
                continue
            if tname not in schema:
                schema[tname] = {"columns": []}
            schema[tname]["columns"].append(
                {
                    "name": row.column_name,
                    "type": row.data_type,
                    "nullable": row.is_nullable == "YES",
                    "default": row.column_default,
                    "constraint": row.constraint_type,
                }
            )
        return schema

    @staticmethod
    def _compute_version(schema: SchemaDict) -> str:
        payload = json.dumps(schema, sort_keys=True, default=str)
        return hashlib.md5(payload.encode()).hexdigest()[:8]

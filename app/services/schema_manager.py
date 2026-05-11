"""
Schema Manager — dynamically fetches, caches, and formats the database schema
for inclusion in LLM prompts.

Design notes
────────────
* Uses pg_catalog instead of information_schema — 10-100× faster on large DBs.
* Covers domain, usr, ref, and public schemas; excludes partition tables,
  archive tables, and test tables automatically.
* Schema keys are fully qualified: "domain.claim", "usr.User", etc., so the
  LLM always generates schema-prefixed SQL (required for non-public schemas).
* get_relevant_tables implements a two-pass heuristic:
    1. Keyword overlap between the user query and table/column names,
       with camelCase and snake_case splitting for both sides.
    2. Fall back to a capped set of core tables (never dumps all 500+ tables).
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

# pg_catalog-based query — avoids slow information_schema views.
# Covers domain / usr / ref / public; strips partition/archive/test tables.
_SCHEMA_QUERY = """
SELECT
    n.nspname                                           AS table_schema,
    c.relname                                           AS table_name,
    a.attname                                           AS column_name,
    a.attnum                                            AS ordinal_position,
    format_type(a.atttypid, a.atttypmod)                AS data_type,
    CASE WHEN a.attnotnull THEN 'NO' ELSE 'YES' END     AS is_nullable,
    pg_get_expr(d.adbin, d.adrelid)                     AS column_default,
    CASE
        WHEN pk.contype = 'p' THEN 'PRIMARY KEY'
        WHEN fk.contype = 'f' THEN 'FOREIGN KEY'
    END                                                 AS constraint_type
FROM pg_attribute a
JOIN pg_class     c   ON c.oid = a.attrelid
JOIN pg_namespace n   ON n.oid = c.relnamespace
LEFT JOIN pg_attrdef    d   ON d.adrelid = a.attrelid AND d.adnum = a.attnum
LEFT JOIN pg_constraint pk  ON pk.conrelid = c.oid AND pk.contype = 'p'
                            AND a.attnum = ANY(pk.conkey)
LEFT JOIN pg_constraint fk  ON fk.conrelid = c.oid AND fk.contype = 'f'
                            AND a.attnum = ANY(fk.conkey)
WHERE a.attnum > 0
  AND NOT a.attisdropped
  AND c.relkind = 'r'
  AND n.nspname IN ('domain', 'usr', 'ref', 'public')
  AND c.relname NOT SIMILAR TO '%_20[0-9]{6}'
  AND c.relname NOT LIKE '%_default'
  AND c.relname NOT LIKE 'archive_%'
  AND c.relname NOT LIKE '%TEST'
  AND c.relname NOT LIKE 'test_%'
  AND c.relname NOT IN ('my_new_table', 'test_table', 'result',
                        'schema_migrations', 'claim_complete')
ORDER BY n.nspname, c.relname, a.attnum
"""

# Fallback tables shown when no keyword match is found.
# Ordered by business importance — most queries touch these tables.
_CORE_TABLES: List[str] = [
    "domain.claim", "domain.file", "domain.document", "domain.page",
    "domain.users", "domain.batchAudit", "domain.batchFile",
    "domain.caseNote", "domain.caseTracking", "domain.audit",
    "domain.audit_log", "domain.event_logs", "domain.dssClaimDecision",
    "domain.failedReason", "domain.notification", "domain.extraction_tracking",
    "usr.User", "usr.UserRole", "usr.UserGroup", "ref.Client",
]

_MAX_RELEVANT_TABLES = 12  # keep prompt tokens manageable on free-tier LLMs
_MAX_COLS_PER_TABLE  = 15  # trim very wide tables to avoid token bloat

SchemaDict = Dict[str, Dict[str, Any]]


def _split_identifier(name: str) -> set:
    """
    Split a snake_case or camelCase identifier into lowercase tokens.
    Examples:
      'caseTracking'   → {'case', 'tracking', 'casetracking'}
      'claimProcessStatus' → {'claim', 'process', 'status', 'claimprocessstatus'}
      'file_split_tracking' → {'file', 'split', 'tracking', 'file_split_tracking'}
    """
    tokens: set = {name.lower()}
    # Split snake_case first
    parts = name.split("_")
    for part in parts:
        tokens.add(part.lower())
        # Then split camelCase within each part
        sub = re.sub(r"([a-z])([A-Z])", r"\1 \2", part).lower().split()
        tokens.update(sub)
    return tokens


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

    @staticmethod
    def _quote_if_mixed(name: str) -> str:
        """Return name double-quoted if it contains uppercase letters."""
        return f'"{name}"' if name != name.lower() else name

    def format_for_prompt(
        self,
        schema: SchemaDict,
        relevant_tables: Optional[List[str]] = None,
    ) -> str:
        """
        Render schema as a compact, LLM-friendly text block.

        - Table refs use schema-prefix + quoting where needed:
            domain.claim         (all lowercase — no quotes needed)
            domain."caseNote"    (mixed case — must be quoted in SQL)
        - Column names with uppercase are shown pre-quoted so the LLM
          copies the quoting style directly.
        - Wide tables are trimmed to _MAX_COLS_PER_TABLE to save tokens;
          a trailing comment notes how many columns were omitted.

        Example output:
            Table: domain."caseNote"
              - "noteId": integer [PK] NOT NULL
              - "claimId": integer [FK]
              - note: text
        """
        lines: List[str] = []
        tables_to_show = relevant_tables if relevant_tables else list(schema.keys())

        for table_key in tables_to_show:
            if table_key not in schema:
                continue

            # Build the correctly-quoted table reference for the prompt
            schema_part, table_part = table_key.split(".", 1)
            quoted_table = f"{schema_part}.{self._quote_if_mixed(table_part)}"
            lines.append(f"Table: {quoted_table}")

            cols = schema[table_key]["columns"]
            trimmed = len(cols) > _MAX_COLS_PER_TABLE
            visible_cols = cols[:_MAX_COLS_PER_TABLE]

            for col in visible_cols:
                col_name = self._quote_if_mixed(col["name"])
                parts = [f"  - {col_name}: {col['type']}"]
                if col.get("constraint") == "PRIMARY KEY":
                    parts.append("[PK]")
                elif col.get("constraint") == "FOREIGN KEY":
                    parts.append("[FK]")
                if not col.get("nullable", True):
                    parts.append("NOT NULL")
                lines.append(" ".join(parts))

            if trimmed:
                lines.append(f"  -- ... +{len(cols) - _MAX_COLS_PER_TABLE} more columns")
            lines.append("")

        return "\n".join(lines).strip()

    def get_relevant_tables(
        self, schema: SchemaDict, user_query: str
    ) -> List[str]:
        """
        Return schema-qualified table keys relevant to the user query.

        Strategy:
          1. Tokenise the query (lowercase words, strip stop words).
          2. Score each table: +3 per matching table-name token,
             +1 per matching column-name token.
             Both table/column names are split on snake_case AND camelCase.
          3. If nothing scores above 0, fall back to _CORE_TABLES
             (capped at _MAX_RELEVANT_TABLES).
        """
        stop_words = {
            "the", "a", "an", "of", "in", "for", "and", "or", "to", "is",
            "are", "was", "were", "how", "many", "what", "which", "show",
            "me", "list", "give", "all", "get", "with", "from", "by",
            "where", "have", "has", "been", "their", "its", "per", "each",
        }
        query_tokens = {
            t for t in re.split(r"\W+", user_query.lower())
            if t and t not in stop_words and len(t) > 1
        }

        scored: Dict[str, int] = {}
        for table_key, table_info in schema.items():
            # table_key is e.g. "domain.caseTracking"
            table_name = table_key.split(".")[-1]
            score = 0

            table_tokens = _split_identifier(table_name)
            score += len(table_tokens & query_tokens) * 3

            for col in table_info["columns"]:
                col_tokens = _split_identifier(col["name"])
                score += len(col_tokens & query_tokens)

            if score > 0:
                scored[table_key] = score

        if scored:
            ranked = sorted(scored, key=lambda t: scored[t], reverse=True)
            return ranked[:_MAX_RELEVANT_TABLES]

        # Nothing matched — use core tables rather than dumping all 500+
        logger.debug("No tables matched query tokens; using core table fallback")
        core = [t for t in _CORE_TABLES if t in schema]
        # Supplement with schema tables up to the cap
        remaining = [t for t in schema if t not in core]
        return (core + remaining)[:_MAX_RELEVANT_TABLES]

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
            table_key = f"{row.table_schema}.{row.table_name}"
            if self._allowed_tables and row.table_name not in self._allowed_tables:
                continue
            if table_key not in schema:
                schema[table_key] = {"columns": [], "table_name": row.table_name, "schema": row.table_schema}
            schema[table_key]["columns"].append(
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

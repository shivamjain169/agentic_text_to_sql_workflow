"""
SQL safety validation layer.

This is the most security-critical module.  Every LLM-generated SQL string
passes through here before it is ever sent to the database.

Defence-in-depth strategy
──────────────────────────
1. sqlparse structural analysis  → catches statement-type violations
2. Flat token scan               → catches dangerous DML/DDL in any position
3. Multiple-statement guard      → blocks semicolon-based injection
4. LIMIT enforcement             → caps row count even if LLM forgets
5. Read-only DB user             → last line of defence at the infrastructure layer
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

import sqlparse
import sqlparse.tokens as T

from app.core.config import Settings, get_settings
from app.core.exceptions import SQLValidationError
from app.core.logging import get_logger

logger = get_logger(__name__)

# ── Deny-lists ────────────────────────────────────────────────────────────────

_DANGEROUS_DML: Set[str] = {
    "INSERT", "UPDATE", "DELETE", "MERGE", "UPSERT", "REPLACE",
}
_DANGEROUS_DDL: Set[str] = {
    "CREATE", "DROP", "ALTER", "TRUNCATE", "RENAME", "COMMENT",
}
_DANGEROUS_DCL: Set[str] = {
    "GRANT", "REVOKE", "DENY",
}
_DANGEROUS_PROC: Set[str] = {
    "EXEC", "EXECUTE", "CALL", "PRAGMA",
}
_DANGEROUS_IO: Set[str] = {
    "COPY", "LOAD", "IMPORT", "EXPORT",
}

ALL_DANGEROUS: Set[str] = (
    _DANGEROUS_DML | _DANGEROUS_DDL | _DANGEROUS_DCL
    | _DANGEROUS_PROC | _DANGEROUS_IO
)

# Token types that can carry dangerous verbs
_SENSITIVE_TTYPES = {T.DML, T.DDL, T.Keyword, T.Keyword.DML, T.Keyword.DDL}

# Regex used to cap an existing LIMIT value
_LIMIT_RE = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)


@dataclass
class ValidationResult:
    is_valid: bool
    error: Optional[str] = None
    sanitized_sql: str = ""
    warnings: List[str] = field(default_factory=list)


class SQLValidator:
    """Validates and sanitises an LLM-generated SQL string."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        cfg = settings or get_settings()
        self.default_limit: int = cfg.default_query_limit
        self.max_limit: int = cfg.max_query_limit
        self.allowed_tables: List[str] = cfg.allowed_tables_list  # empty = all

    # ── Public API ────────────────────────────────────────────────────────────

    def validate(self, sql: str) -> ValidationResult:
        """
        Full validation pipeline.

        Returns a ValidationResult.  Never raises; callers inspect `.is_valid`.
        """
        if not sql or not sql.strip():
            return ValidationResult(is_valid=False, error="Empty SQL string")

        sql = self._preprocess(sql)

        # 1. Block multiple statements
        if self._has_multiple_statements(sql):
            logger.warning("Multiple SQL statements blocked", sql_preview=sql[:120])
            return ValidationResult(
                is_valid=False,
                error="Multiple SQL statements are not allowed (possible injection attempt)",
                sanitized_sql=sql,
            )

        # 2. Parse
        parsed_list = sqlparse.parse(sql)
        if not parsed_list or not str(parsed_list[0]).strip():
            return ValidationResult(is_valid=False, error="SQL could not be parsed", sanitized_sql=sql)

        stmt = parsed_list[0]

        # 3. Statement-type check
        stmt_type = stmt.get_type()
        if stmt_type != "SELECT":
            logger.warning("Non-SELECT statement blocked", stmt_type=stmt_type, sql_preview=sql[:120])
            return ValidationResult(
                is_valid=False,
                error=f"Only SELECT queries are permitted. Detected: {stmt_type or 'UNKNOWN'}",
                sanitized_sql=sql,
            )

        # 4. Token-level dangerous keyword scan
        dangerous = self._find_dangerous_tokens(stmt)
        if dangerous:
            logger.warning("Dangerous keyword blocked", keyword=dangerous, sql_preview=sql[:120])
            return ValidationResult(
                is_valid=False,
                error=f"Forbidden keyword detected: '{dangerous}'",
                sanitized_sql=sql,
            )

        # 5. Table allow-list
        if self.allowed_tables:
            violation = self._check_table_allowlist(sql)
            if violation:
                return ValidationResult(
                    is_valid=False,
                    error=f"Table not in allow-list: '{violation}'",
                    sanitized_sql=sql,
                )

        # 6. Enforce LIMIT
        sql, warnings = self._enforce_limit(sql)

        logger.debug("SQL validation passed", sql_preview=sql[:120])
        return ValidationResult(is_valid=True, sanitized_sql=sql, warnings=warnings)

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _preprocess(sql: str) -> str:
        """Strip trailing semi-colons and whitespace."""
        sql = sql.strip()
        # Remove trailing semicolons (we're executing one statement)
        while sql.endswith(";"):
            sql = sql[:-1].rstrip()
        return sql

    @staticmethod
    def _has_multiple_statements(sql: str) -> bool:
        """Detect semicolons that delimit additional statements."""
        statements = [s for s in sqlparse.parse(sql) if str(s).strip()]
        return len(statements) > 1

    @staticmethod
    def _find_dangerous_tokens(stmt) -> Optional[str]:
        """Walk the flattened token stream looking for dangerous verbs."""
        for token in stmt.flatten():
            if token.ttype in _SENSITIVE_TTYPES:
                val = token.value.upper()
                if val in ALL_DANGEROUS:
                    return val
        return None

    def _check_table_allowlist(self, sql: str) -> Optional[str]:
        """
        Very coarse table-name extraction from the SQL string.
        Flags any identifier that looks like a table name outside the allow-list.
        Note: this is a best-effort check; the DB-level permissions are authoritative.
        """
        # Extract identifiers after FROM / JOIN keywords
        table_re = re.compile(
            r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_.]*)",
            re.IGNORECASE,
        )
        for match in table_re.finditer(sql):
            table = match.group(1).lower().split(".")[-1]  # strip schema prefix
            if table not in self.allowed_tables:
                return table
        return None

    def _enforce_limit(self, sql: str) -> Tuple[str, List[str]]:
        """Ensure a LIMIT clause is present and within the maximum."""
        warnings: List[str] = []
        match = _LIMIT_RE.search(sql)

        if match:
            current_limit = int(match.group(1))
            if current_limit > self.max_limit:
                sql = _LIMIT_RE.sub(f"LIMIT {self.max_limit}", sql)
                warnings.append(
                    f"LIMIT reduced from {current_limit} to {self.max_limit}"
                )
        else:
            sql = f"{sql} LIMIT {self.default_limit}"
            warnings.append(f"LIMIT {self.default_limit} added automatically")

        return sql, warnings

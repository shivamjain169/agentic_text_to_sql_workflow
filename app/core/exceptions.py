"""Domain exception hierarchy for the Text-to-SQL agent."""
from __future__ import annotations


class TextSQLBaseError(Exception):
    """Root of every domain exception — catch this to handle all agent errors."""

    def __init__(self, message: str, detail: str | None = None) -> None:
        self.message = message
        self.detail = detail
        super().__init__(message)


# ── Validation ────────────────────────────────────────────────────────────────

class SQLValidationError(TextSQLBaseError):
    """SQL failed safety or structural validation before execution."""

    def __init__(self, message: str, sql: str | None = None, detail: str | None = None) -> None:
        self.sql = sql
        super().__init__(message, detail)


# ── Execution ─────────────────────────────────────────────────────────────────

class SQLExecutionError(TextSQLBaseError):
    """The database rejected or failed to execute the SQL."""

    def __init__(self, message: str, sql: str | None = None, detail: str | None = None) -> None:
        self.sql = sql
        super().__init__(message, detail)


class QueryTimeoutError(TextSQLBaseError):
    """Query exceeded the configured wall-clock timeout."""


# ── LLM ───────────────────────────────────────────────────────────────────────

class LLMError(TextSQLBaseError):
    """The LLM service returned an error or unusable response."""


class LLMParseError(LLMError):
    """Could not extract valid SQL from the LLM response."""

    def __init__(self, message: str, raw_response: str | None = None) -> None:
        self.raw_response = raw_response
        super().__init__(message)


# ── Schema ────────────────────────────────────────────────────────────────────

class SchemaError(TextSQLBaseError):
    """Could not fetch or parse the database schema."""


# ── Agent ─────────────────────────────────────────────────────────────────────

class MaxRetriesExceededError(TextSQLBaseError):
    """All retry attempts were exhausted without producing a valid result."""

    def __init__(self, message: str, attempts: list[dict] | None = None) -> None:
        self.attempts = attempts or []
        super().__init__(message)


class AmbiguousQueryError(TextSQLBaseError):
    """The query is too ambiguous to answer without clarification."""


# ── Infrastructure ────────────────────────────────────────────────────────────

class DatabaseConnectionError(TextSQLBaseError):
    """Could not connect to or reach the database."""

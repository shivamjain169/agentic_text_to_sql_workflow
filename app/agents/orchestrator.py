"""
Agent Orchestrator — the main PLAN → VALIDATE → ACT → OBSERVE → REFLECT loop.

Workflow
─────────
  PLAN    : Build prompts and ask the LLM to generate SQL.
  VALIDATE: Run SQLValidator on the output (safety + syntax).
  ACT     : Execute the validated SQL against the database.
  OBSERVE : Inspect the result — success, empty, or exception?
  REFLECT : On failure, feed the error back to the LLM and retry
            (up to max_retries times).

All components are injected at construction time, making the orchestrator
unit-testable without a live DB or LLM.
"""
from __future__ import annotations

import re
import time
from typing import List, Optional

import structlog

from app.agents.retry_engine import FailureReason, RetryState
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AmbiguousQueryError,
    DatabaseConnectionError,
    LLMParseError,
    MaxRetriesExceededError,
    QueryTimeoutError,
    SQLExecutionError,
    SQLValidationError,
    TextSQLBaseError,
)
from app.models.response import AgentAttempt, ChatResponse
from app.services.llm_service import BaseLLMService, create_llm_service
from app.services.prompt_builder import PromptBuilder
from app.services.query_executor import QueryExecutor
from app.services.response_formatter import ResponseFormatter
from app.services.schema_manager import SchemaManager
from app.services.sql_validator import SQLValidator
from app.utils.cache import get_query_cache
from app.utils.sanitizer import sanitize_user_input

logger = structlog.get_logger(__name__)

# Detects write/DDL intent in natural-language user queries before hitting the LLM.
# Catches both SQL-style commands ("CREATE TABLE ...") and plain-English requests
# ("create a new table", "add a column", "delete all records").
_WRITE_INTENT_RE = re.compile(
    r"""
    (?:
        # SQL DDL/DML verb at the very start of the query
        ^\s*(?:create|drop|alter|truncate|rename)\b
      | ^\s*insert\s+(?:into\s+)?\w
      | ^\s*delete\s+(?:from\s+)?\w
      | ^\s*update\s+\w+\s+set\b
      |
        # Natural-language write phrases anywhere in the query
        \b(?:
            create\s+(?:a\s+|an\s+|the\s+|new\s+)*(?:table|database|index|view|schema|column)
          | drop\s+(?:a\s+|the\s+)*(?:table|database|index|view|schema|column)
          | alter\s+(?:a\s+|the\s+)*(?:table|database|schema|column)
          | add\s+(?:a\s+|an\s+|new\s+)*(?:table|column|index)
          | remove\s+(?:a\s+|the\s+)*(?:table|column|index)
          | insert\s+(?:a\s+|an\s+|new\s+)*(?:row|record|entry)
          | delete\s+(?:a\s+|the\s+|all\s+)*(?:row|record|entry|table|data)
        )
    )
    """,
    re.IGNORECASE | re.VERBOSE | re.MULTILINE,
)

_WRITE_INTENT_MESSAGE = (
    "This system is read-only and only supports SELECT queries. "
    "Requests to create, modify, or delete tables, columns, indexes, or data are not supported."
)


class AgentOrchestrator:
    """
    Stateless orchestrator; every `.run()` call is an independent agent episode.
    """

    def __init__(
        self,
        llm_service: Optional[BaseLLMService] = None,
        schema_manager: Optional[SchemaManager] = None,
        sql_validator: Optional[SQLValidator] = None,
        query_executor: Optional[QueryExecutor] = None,
        prompt_builder: Optional[PromptBuilder] = None,
        response_formatter: Optional[ResponseFormatter] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        cfg = settings or get_settings()
        self._settings = cfg
        self._llm = llm_service or create_llm_service(cfg)
        self._schema_manager = schema_manager or SchemaManager(cfg)
        self._validator = sql_validator or SQLValidator(cfg)
        self._executor = query_executor or QueryExecutor(cfg)
        self._prompt_builder = prompt_builder or PromptBuilder(cfg.default_query_limit)
        self._formatter = response_formatter or ResponseFormatter(self._llm)
        self._cache = get_query_cache(cfg.cache_ttl)

    # ── Public entry point ────────────────────────────────────────────────────

    async def run(
        self,
        user_query: str,
        session_id: Optional[str] = None,
        conversation_history: Optional[list] = None,
    ) -> ChatResponse:
        start_ms = time.monotonic() * 1000

        # ── Sanitise input ────────────────────────────────────────────────────
        try:
            clean_query = sanitize_user_input(user_query)
        except ValueError as exc:
            return ResponseFormatter.format_error(
                user_query=user_query,
                error_message=str(exc),
                attempts=[],
                execution_time_ms=self._elapsed(start_ms),
            )

        # ── Write-intent guard (pre-LLM) ──────────────────────────────────────
        if _WRITE_INTENT_RE.search(clean_query):
            logger.warning("Write intent detected — rejecting before LLM call", query=clean_query[:80])
            return ResponseFormatter.format_error(
                user_query=clean_query,
                error_message=_WRITE_INTENT_MESSAGE,
                attempts=[],
                execution_time_ms=self._elapsed(start_ms),
            )

        structlog.contextvars.bind_contextvars(
            session_id=session_id or "anon",
            query_preview=clean_query[:80],
        )
        logger.info("Agent run started")

        # ── Cache lookup ──────────────────────────────────────────────────────
        schema = await self._schema_manager.get_schema()
        schema_version = self._schema_manager.get_schema_version(schema)
        cache_key = self._cache.make_query_key(clean_query, schema_version)
        cached_result = await self._cache.get(cache_key)
        if cached_result is not None:
            logger.info("Cache hit — returning cached response")
            cached_result.cached = True
            return cached_result

        # ── Agent loop ────────────────────────────────────────────────────────
        retry_state = RetryState(
            user_query=clean_query,
            max_retries=self._settings.max_retries,
        )

        relevant_tables = self._schema_manager.get_relevant_tables(schema, clean_query)
        schema_text = self._schema_manager.format_for_prompt(schema, relevant_tables)
        system_prompt = self._prompt_builder.build_system_prompt(schema_text)

        last_sql: Optional[str] = None
        last_error: Optional[str] = None

        while retry_state.has_retries_left:
            attempt_no = retry_state.current_attempt_number
            logger.info("Agent attempt", attempt=attempt_no)

            # ── PLAN: generate SQL ─────────────────────────────────────────
            try:
                if retry_state.is_first_attempt:
                    user_prompt = self._prompt_builder.build_user_prompt(
                        clean_query, conversation_history
                    )
                else:
                    user_prompt = self._prompt_builder.build_correction_prompt(
                        clean_query,
                        last_sql or "",
                        last_error or "",
                        attempt_no - 1,
                    )

                raw_sql = await self._llm.generate_sql(system_prompt, user_prompt)
                last_sql = raw_sql

            except LLMParseError as exc:
                last_error = f"Could not extract SQL from LLM response: {exc.message}"
                retry_state.record_failure(FailureReason.PARSE_ERROR, last_error, None)
                if not retry_state.has_retries_left:
                    break
                continue
            except TextSQLBaseError as exc:
                last_error = exc.message
                retry_state.record_failure(FailureReason.PARSE_ERROR, last_error, None)
                break

            # ── VALIDATE: safety check ─────────────────────────────────────
            validation = self._validator.validate(raw_sql)
            if not validation.is_valid:
                last_error = validation.error or "SQL failed validation"
                retry_state.record_failure(
                    FailureReason.VALIDATION_ERROR, last_error, raw_sql
                )
                if not retry_state.should_retry(FailureReason.VALIDATION_ERROR):
                    break
                last_sql = raw_sql
                continue

            validated_sql = validation.sanitized_sql
            last_sql = validated_sql

            # ── ACT: execute SQL ───────────────────────────────────────────
            try:
                results = await self._executor.execute(validated_sql)
            except QueryTimeoutError as exc:
                last_error = exc.message
                retry_state.record_failure(FailureReason.TIMEOUT, last_error, validated_sql)
                break  # never retry timeouts
            except (SQLExecutionError, DatabaseConnectionError) as exc:
                last_error = exc.message
                retry_state.record_failure(
                    FailureReason.EXECUTION_ERROR, last_error, validated_sql
                )
                if not retry_state.should_retry(FailureReason.EXECUTION_ERROR):
                    break
                continue

            # ── OBSERVE: inspect results ───────────────────────────────────
            retry_state.record_success(validated_sql)
            agent_attempts = self._to_agent_attempts(retry_state)
            elapsed = self._elapsed(start_ms)

            if not results:
                response = await self._formatter.format_empty_result(
                    clean_query, validated_sql, agent_attempts, elapsed
                )
            else:
                response = await self._formatter.format_success(
                    clean_query, validated_sql, results, agent_attempts, elapsed
                )

            # Store in cache and return
            await self._cache.set(cache_key, response)
            logger.info("Agent run completed", rows=response.row_count, elapsed_ms=elapsed)
            return response

        # ── All retries exhausted ─────────────────────────────────────────────
        agent_attempts = self._to_agent_attempts(retry_state)
        elapsed = self._elapsed(start_ms)
        error_msg = self._build_final_error(last_error, retry_state.attempts)
        logger.warning("Agent exhausted retries", final_error=error_msg)
        return ResponseFormatter.format_error(
            user_query=clean_query,
            error_message=error_msg,
            attempts=agent_attempts,
            execution_time_ms=elapsed,
            sql=last_sql,
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _elapsed(start_ms: float) -> float:
        return round(time.monotonic() * 1000 - start_ms, 2)

    @staticmethod
    def _to_agent_attempts(state: RetryState) -> List[AgentAttempt]:
        return [
            AgentAttempt(
                attempt_number=a.number,
                sql=a.sql,
                validation_error=a.error_message if a.reason == FailureReason.VALIDATION_ERROR else None,
                execution_error=a.error_message if a.reason in (FailureReason.EXECUTION_ERROR, FailureReason.TIMEOUT) else None,
                success=a.success,
            )
            for a in state.attempts
        ]

    @staticmethod
    def _build_final_error(last_error: Optional[str], attempts: list) -> str:
        if last_error:
            return (
                f"Could not answer the question after {len(attempts)} attempt(s). "
                f"Last error: {last_error}"
            )
        return f"Could not generate a valid SQL query after {len(attempts)} attempt(s)."

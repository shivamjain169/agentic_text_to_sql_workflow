"""
Response Formatter — transforms raw query results into the final API payload.

Responsibilities
────────────────
* Truncate the result preview sent to the LLM to avoid token waste.
* Delegate explanation generation to the LLM service.
* Build the final ChatResponse Pydantic model.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.core.logging import get_logger
from app.models.response import AgentAttempt, ChatResponse
from app.services.llm_service import BaseLLMService

logger = get_logger(__name__)

_MAX_PREVIEW_ROWS = 10
_MAX_PREVIEW_CHARS = 2000


def _build_results_preview(data: List[Dict[str, Any]]) -> str:
    """Create a concise text preview of the result rows for the LLM."""
    preview_rows = data[:_MAX_PREVIEW_ROWS]
    text = json.dumps(preview_rows, indent=2, default=str)
    if len(text) > _MAX_PREVIEW_CHARS:
        text = text[:_MAX_PREVIEW_CHARS] + "\n... (truncated)"
    if len(data) > _MAX_PREVIEW_ROWS:
        text += f"\n\n(Showing {_MAX_PREVIEW_ROWS} of {len(data)} rows)"
    return text


class ResponseFormatter:

    def __init__(self, llm_service: BaseLLMService) -> None:
        self._llm = llm_service

    async def format_success(
        self,
        user_query: str,
        sql: str,
        data: List[Dict[str, Any]],
        attempts: List[AgentAttempt],
        execution_time_ms: float,
        cached: bool = False,
    ) -> ChatResponse:
        """Build a successful ChatResponse, including an LLM-generated explanation."""
        explanation = await self._generate_explanation(user_query, sql, data)

        return ChatResponse(
            query=user_query,
            sql=sql,
            data=data,
            row_count=len(data),
            explanation=explanation,
            error=None,
            attempts=attempts,
            cached=cached,
            execution_time_ms=execution_time_ms,
        )

    async def format_empty_result(
        self,
        user_query: str,
        sql: str,
        attempts: List[AgentAttempt],
        execution_time_ms: float,
    ) -> ChatResponse:
        return ChatResponse(
            query=user_query,
            sql=sql,
            data=[],
            row_count=0,
            explanation=(
                "The query ran successfully but returned no results. "
                "This may mean the filter criteria matched no records."
            ),
            error=None,
            attempts=attempts,
            execution_time_ms=execution_time_ms,
        )

    @staticmethod
    def format_error(
        user_query: str,
        error_message: str,
        attempts: List[AgentAttempt],
        execution_time_ms: float,
        sql: Optional[str] = None,
    ) -> ChatResponse:
        return ChatResponse(
            query=user_query,
            sql=sql,
            data=[],
            row_count=0,
            explanation=None,
            error=error_message,
            attempts=attempts,
            execution_time_ms=execution_time_ms,
        )

    async def _generate_explanation(
        self,
        user_query: str,
        sql: str,
        data: List[Dict[str, Any]],
    ) -> str:
        if not data:
            return "The query returned no results."
        preview = _build_results_preview(data)
        try:
            return await self._llm.generate_explanation(user_query, sql, preview)
        except Exception as exc:
            logger.warning("Could not generate explanation", error=str(exc))
            return f"{len(data)} row(s) returned."

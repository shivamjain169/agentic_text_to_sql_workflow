"""
LLM service abstraction layer.

Decouples the rest of the codebase from any specific LLM provider.
Swap out OpenAILLMService for another implementation without touching
any other module.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import List, Optional

from openai import AsyncOpenAI, APIConnectionError, APIStatusError, RateLimitError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import Settings, get_settings
from app.core.exceptions import LLMError, LLMParseError
from app.core.logging import get_logger

logger = get_logger(__name__)

# Matches a SQL code block in Markdown or bare SQL
_SQL_BLOCK_RE = re.compile(
    r"```(?:sql)?\s*([\s\S]+?)```",
    re.IGNORECASE,
)
_SELECT_RE = re.compile(r"\bSELECT\b", re.IGNORECASE)


def _extract_sql(raw: str) -> str:
    """
    Pull clean SQL from an LLM response that may contain Markdown fences,
    explanatory prose, or both.
    """
    # LLM refused a write/DDL request per system prompt instructions
    stripped = raw.strip()
    if stripped.upper().startswith("REFUSED:"):
        raise LLMParseError(
            stripped[len("REFUSED:"):].strip() or "This system only supports read-only SELECT queries.",
            raw_response=raw,
        )

    # Try fenced code block first
    m = _SQL_BLOCK_RE.search(raw)
    if m:
        return m.group(1).strip()

    # Fall back: find the first SELECT and take everything from there
    m2 = _SELECT_RE.search(raw)
    if m2:
        return raw[m2.start():].strip()

    raise LLMParseError(
        "Could not extract a SELECT statement from the LLM response",
        raw_response=raw,
    )


# ── Abstract base ─────────────────────────────────────────────────────────────

class BaseLLMService(ABC):

    @abstractmethod
    async def generate_sql(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Return raw SQL string (may still need validation)."""

    @abstractmethod
    async def generate_explanation(
        self,
        user_query: str,
        sql: str,
        results_preview: str,
    ) -> str:
        """Return a plain-English summary of the query results."""


# ── OpenAI implementation ─────────────────────────────────────────────────────

class OpenAILLMService(BaseLLMService):

    def __init__(self, settings: Optional[Settings] = None) -> None:
        cfg = settings or get_settings()
        self._client = AsyncOpenAI(
            api_key=cfg.openai_api_key,
            base_url=cfg.openai_base_url or None,
            max_retries=0,  # tenacity owns all retry logic; SDK retries cause 3× storm
        )
        self._model = cfg.openai_model
        self._temperature = cfg.openai_temperature
        self._max_tokens = cfg.openai_max_tokens

    @retry(
        retry=retry_if_exception_type(RateLimitError),
        stop=stop_after_attempt(2),          # 1 initial + 1 retry = 2 total attempts
        wait=wait_exponential(multiplier=1, min=5, max=30),  # 5–30 s — suitable for per-minute rate limits
        reraise=True,
    )
    async def _chat(self, messages: List[dict], temperature: float | None = None) -> str:
        try:
            resp = await self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                temperature=temperature if temperature is not None else self._temperature,
                max_tokens=self._max_tokens,
            )
            return resp.choices[0].message.content or ""
        except RateLimitError as exc:
            logger.warning("LLM rate-limited", model=self._model, error=str(exc)[:200])
            raise  # tenacity will retry once after wait
        except (APIConnectionError, APIStatusError) as exc:
            raise LLMError(f"LLM API error: {exc}") from exc
        except Exception as exc:
            raise LLMError(f"Unexpected LLM error: {exc}") from exc

    async def generate_sql(self, system_prompt: str, user_prompt: str) -> str:
        logger.debug("Requesting SQL from LLM", model=self._model)
        raw = await self._chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
        logger.debug("Raw LLM response received", length=len(raw))
        return _extract_sql(raw)

    async def _chat_once(
        self,
        messages: List[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """Single-attempt chat call — no tenacity retry. Use for best-effort calls
        that already have a safe fallback, so retrying a 429 would just waste more
        tokens from the same per-minute bucket."""
        try:
            resp = await self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                temperature=temperature if temperature is not None else self._temperature,
                max_tokens=max_tokens if max_tokens is not None else self._max_tokens,
            )
            return resp.choices[0].message.content or ""
        except (APIConnectionError, APIStatusError, RateLimitError) as exc:
            raise LLMError(f"LLM API error: {exc}") from exc
        except Exception as exc:
            raise LLMError(f"Unexpected LLM error: {exc}") from exc

    async def generate_explanation(
        self,
        user_query: str,
        sql: str,
        results_preview: str,
    ) -> str:
        prompt = (
            f"The user asked: {user_query}\n\n"
            f"SQL executed:\n{sql}\n\n"
            f"Results (first rows):\n{results_preview}\n\n"
            "Write a concise, plain-English summary of what the data shows. "
            "Do not mention SQL or technical details. Be factual and specific."
        )
        try:
            # Use _chat_once (no retry) with a small token cap.
            # Explanation already has a safe fallback, and retrying a 429 burns
            # more tokens from the same TPM bucket. 300 tokens is plenty for a
            # plain-English summary.
            return await self._chat_once(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a helpful data analyst who explains database query "
                            "results in clear, business-friendly language."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=300,
            )
        except Exception as exc:
            logger.warning("Explanation generation failed", error=str(exc))
            return "Results retrieved successfully. See data for details."


# ── Factory ───────────────────────────────────────────────────────────────────

def create_llm_service(settings: Optional[Settings] = None) -> BaseLLMService:
    """Return the configured LLM service instance."""
    return OpenAILLMService(settings)

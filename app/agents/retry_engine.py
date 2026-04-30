"""
Retry / Correction Engine.

Tracks per-attempt state and decides whether to retry, and what error context
to feed back to the LLM for self-correction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List, Optional

from app.core.logging import get_logger

logger = get_logger(__name__)


class FailureReason(Enum):
    VALIDATION_ERROR = auto()   # SQLValidator rejected the SQL
    EXECUTION_ERROR = auto()    # DB returned an error
    PARSE_ERROR = auto()        # Could not extract SQL from LLM output
    TIMEOUT = auto()            # Query timed out


@dataclass
class Attempt:
    number: int
    sql: Optional[str] = None
    reason: Optional[FailureReason] = None
    error_message: Optional[str] = None
    success: bool = False


@dataclass
class RetryState:
    user_query: str
    max_retries: int = 2
    attempts: List[Attempt] = field(default_factory=list)

    @property
    def attempt_count(self) -> int:
        return len(self.attempts)

    @property
    def current_attempt_number(self) -> int:
        return self.attempt_count + 1

    @property
    def has_retries_left(self) -> bool:
        return self.attempt_count < self.max_retries + 1  # first try + N retries

    @property
    def is_first_attempt(self) -> bool:
        return self.attempt_count == 0

    def record_failure(
        self,
        reason: FailureReason,
        error_message: str,
        sql: Optional[str] = None,
    ) -> None:
        attempt = Attempt(
            number=self.current_attempt_number,
            sql=sql,
            reason=reason,
            error_message=error_message,
            success=False,
        )
        self.attempts.append(attempt)
        logger.info(
            "Attempt failed",
            attempt=attempt.number,
            reason=reason.name,
            error=error_message[:200],
        )

    def record_success(self, sql: str) -> None:
        attempt = Attempt(
            number=self.current_attempt_number,
            sql=sql,
            success=True,
        )
        self.attempts.append(attempt)
        logger.info("Attempt succeeded", attempt=attempt.number)

    def should_retry(self, reason: FailureReason) -> bool:
        """
        Decide whether to attempt another SQL generation.

        We always retry on validation/execution/parse errors.
        We do NOT retry on timeout (the DB might be under load — retrying
        immediately would make things worse).
        """
        if reason == FailureReason.TIMEOUT:
            return False
        return self.has_retries_left

    def build_error_summary(self) -> str:
        """
        Summarise all previous failures for the correction prompt.
        """
        if not self.attempts:
            return ""
        lines = []
        for a in self.attempts:
            if not a.success:
                lines.append(
                    f"Attempt {a.number}: {a.reason.name if a.reason else 'UNKNOWN'} "
                    f"— {a.error_message or 'no details'}"
                )
        return "\n".join(lines)

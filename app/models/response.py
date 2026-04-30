from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AgentAttempt(BaseModel):
    """One PLAN → VALIDATE → ACT → OBSERVE cycle recorded by the orchestrator."""

    attempt_number: int
    sql: Optional[str] = None
    validation_error: Optional[str] = None
    execution_error: Optional[str] = None
    success: bool = False


class ChatResponse(BaseModel):
    """Structured response returned to the caller."""

    query: str = Field(..., description="Original user question")
    sql: Optional[str] = Field(None, description="Final SQL that was executed")
    data: List[Dict[str, Any]] = Field(default_factory=list, description="Result rows")
    row_count: int = Field(0, description="Number of rows returned")
    explanation: Optional[str] = Field(
        None, description="Human-readable summary of the results"
    )
    error: Optional[str] = Field(None, description="Top-level error message, if any")
    attempts: List[AgentAttempt] = Field(
        default_factory=list, description="Per-attempt trace for debugging"
    )
    cached: bool = Field(False, description="True when the result was served from cache")
    execution_time_ms: Optional[float] = Field(
        None, description="Wall-clock time for the full agent pipeline (ms)"
    )


class HealthResponse(BaseModel):
    status: str
    version: str
    db_connected: bool
    llm_configured: bool


class SchemaResponse(BaseModel):
    """Snapshot of the current schema known to the agent."""

    tables: Dict[str, Any]
    table_count: int
    cached: bool

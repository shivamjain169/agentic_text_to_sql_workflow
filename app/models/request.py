from __future__ import annotations

import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Incoming natural-language query from the user."""

    query: str = Field(
        ...,
        min_length=3,
        max_length=2000,
        description="Natural-language question about the database",
        examples=["How many orders were placed last month?"],
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Optional session identifier for conversation continuity",
    )
    context: Optional[List[dict]] = Field(
        default=None,
        description="Prior conversation turns for multi-turn support",
    )

    @field_validator("query")
    @classmethod
    def sanitize_query(cls, v: str) -> str:
        # Strip surrounding whitespace
        v = v.strip()
        # Collapse internal whitespace runs to a single space
        v = re.sub(r"\s+", " ", v)
        return v


class SchemaRefreshRequest(BaseModel):
    """Request to invalidate the cached schema."""

    confirm: bool = Field(
        default=False,
        description="Must be true to actually invalidate the cache",
    )

"""Unit tests for ResponseFormatter — mocks out the LLM explanation call."""
from __future__ import annotations

import pytest

from unittest.mock import AsyncMock, MagicMock

from app.models.response import AgentAttempt
from app.services.response_formatter import ResponseFormatter


@pytest.fixture
def mock_llm():
    llm = MagicMock()
    llm.generate_explanation = AsyncMock(return_value="There are 42 customers.")
    return llm


@pytest.fixture
def formatter(mock_llm):
    return ResponseFormatter(llm_service=mock_llm)


class TestFormatSuccess:

    @pytest.mark.asyncio
    async def test_returns_chat_response(self, formatter):
        data = [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]
        attempts = [AgentAttempt(attempt_number=1, success=True, sql="SELECT id, name FROM customers LIMIT 100")]
        response = await formatter.format_success(
            user_query="List customers",
            sql="SELECT id, name FROM customers LIMIT 100",
            data=data,
            attempts=attempts,
            execution_time_ms=42.0,
        )
        assert response.row_count == 2
        assert response.sql == "SELECT id, name FROM customers LIMIT 100"
        assert response.error is None
        assert response.explanation == "There are 42 customers."

    @pytest.mark.asyncio
    async def test_cached_flag(self, formatter):
        response = await formatter.format_success(
            user_query="q",
            sql="SELECT 1 LIMIT 1",
            data=[{"c": 1}],
            attempts=[],
            execution_time_ms=1.0,
            cached=True,
        )
        assert response.cached is True


class TestFormatEmptyResult:

    @pytest.mark.asyncio
    async def test_empty_data(self, formatter):
        response = await formatter.format_empty_result(
            user_query="customers in Mars",
            sql="SELECT * FROM customers WHERE city = 'Mars' LIMIT 100",
            attempts=[],
            execution_time_ms=10.0,
        )
        assert response.data == []
        assert response.row_count == 0
        assert response.error is None
        assert "no results" in response.explanation.lower()


class TestFormatError:

    def test_error_response(self):
        response = ResponseFormatter.format_error(
            user_query="bad query",
            error_message="relation does not exist",
            attempts=[],
            execution_time_ms=5.0,
        )
        assert response.error == "relation does not exist"
        assert response.data == []
        assert response.sql is None

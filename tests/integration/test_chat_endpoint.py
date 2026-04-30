"""
Integration tests for the /api/v1/chat endpoint.

These tests mock the AgentOrchestrator so they run without a real DB or LLM.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch

from app.main import app
from app.models.response import AgentAttempt, ChatResponse


def _make_response(query: str, rows: list | None = None) -> ChatResponse:
    return ChatResponse(
        query=query,
        sql="SELECT id FROM customers LIMIT 100",
        data=rows or [{"id": 1}],
        row_count=len(rows or [{"id": 1}]),
        explanation="Found 1 customer.",
        error=None,
        attempts=[AgentAttempt(attempt_number=1, success=True)],
        execution_time_ms=25.0,
    )


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
class TestChatEndpoint:

    async def test_successful_query(self, client):
        mock_response = _make_response("How many customers?")

        with patch(
            "app.api.routes.chat._get_orchestrator"
        ) as mock_orch_factory:
            mock_orch = AsyncMock()
            mock_orch.run = AsyncMock(return_value=mock_response)
            mock_orch_factory.return_value = mock_orch

            resp = await client.post(
                "/api/v1/chat",
                json={"query": "How many customers?"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["sql"] == "SELECT id FROM customers LIMIT 100"
        assert body["row_count"] == 1
        assert body["error"] is None

    async def test_missing_query_returns_422(self, client):
        resp = await client.post("/api/v1/chat", json={})
        assert resp.status_code == 422

    async def test_query_too_short_returns_422(self, client):
        resp = await client.post("/api/v1/chat", json={"query": "hi"})
        assert resp.status_code == 422

    async def test_error_response_from_agent(self, client):
        error_response = ChatResponse(
            query="impossible query",
            sql=None,
            data=[],
            row_count=0,
            explanation=None,
            error="Could not generate valid SQL after 3 attempts.",
            attempts=[],
            execution_time_ms=100.0,
        )

        with patch("app.api.routes.chat._get_orchestrator") as mock_factory:
            mock_orch = AsyncMock()
            mock_orch.run = AsyncMock(return_value=error_response)
            mock_factory.return_value = mock_orch

            resp = await client.post(
                "/api/v1/chat",
                json={"query": "impossible query for testing"},
            )

        assert resp.status_code == 200  # agent errors are returned, not raised
        body = resp.json()
        assert body["error"] is not None

    async def test_health_endpoint(self, client):
        with patch("app.api.routes.health.check_db_connection", return_value=True):
            resp = await client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert "status" in body
        assert "version" in body


@pytest.mark.asyncio
class TestSchemaEndpoint:

    async def test_schema_returns_table_list(self, client):
        fake_schema = {
            "customers": {"columns": [{"name": "id", "type": "integer"}]},
            "orders": {"columns": [{"name": "id", "type": "integer"}]},
        }
        with patch("app.api.routes.chat._get_schema_manager") as mock_factory:
            mock_mgr = AsyncMock()
            mock_mgr.get_schema = AsyncMock(return_value=fake_schema)
            mock_factory.return_value = mock_mgr

            resp = await client.get("/api/v1/schema")

        assert resp.status_code == 200
        body = resp.json()
        assert body["table_count"] == 2

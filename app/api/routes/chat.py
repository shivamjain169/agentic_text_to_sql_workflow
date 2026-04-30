"""Chat and schema routes — the main public API surface."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from app.agents.orchestrator import AgentOrchestrator
from app.core.exceptions import (
    AmbiguousQueryError,
    DatabaseConnectionError,
    TextSQLBaseError,
)
from app.core.logging import get_logger
from app.models.request import ChatRequest, SchemaRefreshRequest
from app.models.response import ChatResponse, SchemaResponse
from app.services.schema_manager import SchemaManager

router = APIRouter(prefix="/api/v1", tags=["chat"])
logger = get_logger(__name__)

# Module-level singletons (shared across requests in the same process)
_orchestrator: AgentOrchestrator | None = None
_schema_manager: SchemaManager | None = None


def _get_orchestrator() -> AgentOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = AgentOrchestrator()
    return _orchestrator


def _get_schema_manager() -> SchemaManager:
    global _schema_manager
    if _schema_manager is None:
        _schema_manager = SchemaManager()
    return _schema_manager


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask a natural-language question about the database",
    description=(
        "Converts a natural-language query to SQL, executes it safely, "
        "and returns the results with a plain-English explanation."
    ),
)
async def chat(request: ChatRequest) -> ChatResponse:
    logger.info("Chat request received", query_preview=request.query[:80])

    try:
        orchestrator = _get_orchestrator()
        response = await orchestrator.run(
            user_query=request.query,
            session_id=request.session_id,
            conversation_history=request.context,
        )
        return response

    except AmbiguousQueryError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "ambiguous_query", "message": exc.message},
        )
    except DatabaseConnectionError as exc:
        logger.error("Database connection error", error=exc.message)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "database_unavailable", "message": exc.message},
        )
    except TextSQLBaseError as exc:
        # Domain errors that bubble up (shouldn't normally reach here)
        logger.error("Domain error", error=exc.message)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "agent_error", "message": exc.message},
        )
    except Exception as exc:
        logger.exception("Unexpected error in chat endpoint", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": "internal_error", "message": "An unexpected error occurred"},
        )


@router.get(
    "/schema",
    response_model=SchemaResponse,
    summary="Inspect the database schema known to the agent",
)
async def get_schema() -> SchemaResponse:
    manager = _get_schema_manager()
    schema = await manager.get_schema()
    return SchemaResponse(
        tables=schema,
        table_count=len(schema),
        cached=True,
    )


@router.post(
    "/schema/refresh",
    summary="Invalidate the schema cache and force a re-fetch",
)
async def refresh_schema(request: SchemaRefreshRequest) -> JSONResponse:
    if not request.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Set 'confirm: true' to invalidate the schema cache.",
        )
    manager = _get_schema_manager()
    await manager.invalidate_cache()
    return JSONResponse({"message": "Schema cache invalidated. Next request will re-fetch."})

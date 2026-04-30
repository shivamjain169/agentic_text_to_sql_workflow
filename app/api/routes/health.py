from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.connection import check_db_connection
from app.models.response import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="System health check")
async def health() -> HealthResponse:
    cfg = get_settings()
    db_ok = await check_db_connection()
    llm_ok = bool(cfg.openai_api_key and cfg.openai_api_key != "sk-your-api-key-here")

    return HealthResponse(
        status="ok" if (db_ok and llm_ok) else "degraded",
        version=cfg.app_version,
        db_connected=db_ok,
        llm_configured=llm_ok,
    )

"""
FastAPI application entry point.

Application lifecycle
──────────────────────
startup  → configure logging, warm the DB connection pool
shutdown → dispose the connection pool cleanly
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.middleware.logging import RequestLoggingMiddleware
from app.api.routes import chat, health
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.db.connection import check_db_connection, dispose_engine, get_engine

settings = get_settings()
setup_logging(debug=settings.debug)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    # ── startup ──
    logger.info(
        "Starting up",
        app=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
    )
    # Warm the connection pool
    get_engine()
    db_ok = await check_db_connection()
    if not db_ok:
        logger.warning(
            "Database not reachable on startup — queries will fail until DB is available"
        )
    else:
        logger.info("Database connection verified")

    yield

    # ── shutdown ──
    logger.info("Shutting down, disposing DB engine")
    await dispose_engine()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Production-grade agentic Text-to-SQL system. "
        "Converts natural-language questions into safe, read-only SQL queries "
        "and returns structured results with plain-English explanations."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── Middleware (order matters: last added = outermost) ─────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in production
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.add_middleware(RequestLoggingMiddleware)

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(health.router)
app.include_router(chat.router)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/", include_in_schema=False)
async def root():
    return FileResponse("app/static/index.html")

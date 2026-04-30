"""
Request/response logging middleware.

Adds a unique request-id to every incoming request, logs start/end with
timing, and binds the request-id to the structlog context for the duration
of the request so all log lines carry it automatically.
"""
from __future__ import annotations

import time
import uuid

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = str(uuid.uuid4())[:8]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        start = time.monotonic()
        logger.info(
            "Request started",
            method=request.method,
            path=request.url.path,
        )

        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error(
                "Unhandled exception",
                error=str(exc),
                elapsed_ms=round((time.monotonic() - start) * 1000, 2),
                exc_info=True,
            )
            raise

        elapsed_ms = round((time.monotonic() - start) * 1000, 2)
        logger.info(
            "Request completed",
            status_code=response.status_code,
            elapsed_ms=elapsed_ms,
        )

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{elapsed_ms}ms"
        return response

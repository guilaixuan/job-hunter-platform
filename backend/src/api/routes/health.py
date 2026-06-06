"""
Health check router.

Provides basic and detailed health endpoints for the API.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

import structlog
from fastapi import APIRouter, Request

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Health"])


def _utcnow_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _ok_response(data: dict[str, Any]) -> dict[str, Any]:
    """Wrap payload in the unified response envelope."""
    return {"code": 200, "data": data, "message": "success"}


@router.get("/")
async def basic_health(request: Request) -> dict[str, Any]:
    """
    Basic health check.

    Returns the service status, version, and current server timestamp.
    """
    payload = {
        "status": "ok",
        "version": "0.1.0",
        "timestamp": _utcnow_iso(),
    }
    logger.info("basic_health_check", extra=payload)
    return _ok_response(payload)


@router.get("/detailed")
async def detailed_health(request: Request) -> dict[str, Any]:
    """
    Detailed health check.

    Probes database and Redis connectivity and reports each dependency status.
    """
    start = time.perf_counter()

    # ----------------------------------------------------------------
    # Database probe
    # ----------------------------------------------------------------
    db_status: dict[str, Any] = {"service": "database", "status": "unhealthy"}
    db_timing_ms: float = 0.0

    try:
        t0 = time.perf_counter()
        # Access the db session / pool attached to the app state.
        # Expected setup in app factory:
        #   app.state.db = AsyncSession / engine
        # If your app does not expose db on request.app.state, adjust the
        # attribute path below.
        db_pool = getattr(request.app.state, "db", None)
        if db_pool is None:
            raise RuntimeError("No database pool configured on app.state")

        # Try a lightweight query to verify connectivity.
        t1 = time.perf_counter()
        # This works for both SQLAlchemy async engine and raw asyncpg pool.
        # For SQLAlchemy async engine:
        if hasattr(db_pool, "connect"):
            async with db_pool.connect() as conn:
                await conn.execute(
                    # Use a portable no-op query.
                    # sqlalchemy.text is imported only when needed.
                    __import__("sqlalchemy").text("SELECT 1"),
                )
        # For asyncpg pool:
        elif hasattr(db_pool, "acquire"):
            async with db_pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
        else:
            raise RuntimeError("Unrecognised db pool type: %s" % type(db_pool).__name__)

        t2 = time.perf_counter()
        db_timing_ms = round((t2 - t1) * 1000, 2)
        db_status.update({"status": "healthy", "latency_ms": db_timing_ms})
        logger.debug("database_health_probe_ok", latency_ms=db_timing_ms)
    except Exception:
        logger.exception("database_health_probe_failed")
        # Keep status "unhealthy" with the exception detail.
        db_timing_ms = round((time.perf_counter() - start) * 1000, 2)

    # ----------------------------------------------------------------
    # Redis probe
    # ----------------------------------------------------------------
    redis_status: dict[str, Any] = {"service": "redis", "status": "unhealthy"}
    redis_timing_ms: float = 0.0

    try:
        t0 = time.perf_counter()
        # Expected setup:
        #   app.state.redis = redis.asyncio.Redis(...) / aioredis
        redis = getattr(request.app.state, "redis", None)
        if redis is None:
            raise RuntimeError("No Redis client configured on app.state")

        await redis.ping()
        t2 = time.perf_counter()
        redis_timing_ms = round((t2 - t0) * 1000, 2)
        redis_status.update({"status": "healthy", "latency_ms": redis_timing_ms})
        logger.debug("redis_health_probe_ok", latency_ms=redis_timing_ms)
    except Exception:
        logger.exception("redis_health_probe_failed")

    # ----------------------------------------------------------------
    # Assemble response
    # ----------------------------------------------------------------
    all_healthy = (
        db_status.get("status") == "healthy"
        and redis_status.get("status") == "healthy"
    )

    total_ms = round((time.perf_counter() - start) * 1000, 2)

    payload = {
        "status": "healthy" if all_healthy else "degraded",
        "version": "0.1.0",
        "timestamp": _utcnow_iso(),
        "uptime": None,
        "checks": {
            "database": db_status,
            "redis": redis_status,
        },
        "total_latency_ms": total_ms,
    }

    logger.info(
        "detailed_health_check",
        overall_status=payload["status"],
        db=db_status.get("status"),
        redis=redis_status.get("status"),
        total_ms=total_ms,
    )

    return _ok_response(payload)

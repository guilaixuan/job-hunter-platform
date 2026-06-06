import structlog
from src.infrastructure.database.models import *  # noqa
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes.health import router as health_router
from src.api.routes.auth import router as auth_router
from src.api.routes.resumes import router as resume_router
from src.api.routes.jobs import router as job_router
from src.api.routes.analysis import router as analysis_router
from src.api.routes.messages import router as message_router
from src.api.routes.interviews import router as interview_router
from src.api.routes.applications import router as application_router
from src.api.routes.dashboard import router as dashboard_router
from src.api.routes.settings import router as settings_router
from src.api.middleware.error_handler import register_exception_handlers
from src.api.middleware.logging import register_logging_middleware
from src.api.websocket import websocket_endpoint
from src.infrastructure.cache.redis_client import redis_client
from src.infrastructure.ai.deepseek_client import deepseek_client
from src.config import settings

logger = structlog.get_logger()

app = FastAPI(
    title="Job Hunter API",
    version="0.1.0",
)

# GZip compression — reduce response size for large JSON payloads
from fastapi.middleware.gzip import GZipMiddleware

app.add_middleware(GZipMiddleware, minimum_size=1024)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception handlers (must be registered before routers)
register_exception_handlers(app)

# Request logging middleware
register_logging_middleware(app)

# Routers
app.include_router(health_router, prefix="/api/v1/health")
app.include_router(auth_router, prefix="/api/v1/auth")
app.include_router(resume_router, prefix="/api/v1")
app.include_router(job_router, prefix="/api/v1")
app.include_router(analysis_router, prefix="/api/v1")
app.include_router(message_router, prefix="/api/v1")
app.include_router(interview_router, prefix="/api/v1")
app.include_router(application_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(settings_router, prefix="/api/v1")

# WebSocket — 浏览器扩展双向通信，挂载在 /ws（无 /api/v1 前缀）
app.add_api_websocket_route("/ws", websocket_endpoint)


@app.on_event("startup")
async def startup() -> None:
    # from src.infrastructure.database.models import *  # noqa

    logger.info("Job Hunter API started")
    try:
        await redis_client.connect()
        logger.info("Redis connected")
    except Exception as e:
        logger.warning(f"Redis unavailable, continuing without cache: {e}")


@app.on_event("shutdown")
async def shutdown() -> None:
    logger.info("Job Hunter API shutting down")
    try:
        await redis_client.disconnect()
    except Exception as e:
        logger.warning(f"Redis disconnect error: {e}")
    try:
        await deepseek_client.close()
    except Exception as e:
        logger.warning(f"⚠️ DeepSeek client close error: {e}")

"""
HTTP 请求/响应日志中间件。

记录每个请求的：
- 方法、路径、查询参数
- 响应状态码
- 处理耗时（毫秒）
- 客户端 IP

基于 structlog 输出结构化日志，便于后续接入 ELK / Grafana Loki。
"""

from __future__ import annotations

import time
from typing import Any, Callable

import structlog
from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp, Message

logger = structlog.get_logger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """记录 HTTP 请求/响应的中间件。

    为每个请求输出一行结构化日志，包含：
    - method, path, query_params
    - status_code, duration_ms
    - client_ip
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Any]
    ) -> Response:
        """拦截请求，记录耗时和状态码。

        Args:
            request: 入站 HTTP 请求。
            call_next: 下一个中间件或路由处理器。

        Returns:
            HTTP 响应对象。
        """
        start_time = time.perf_counter()

        response: Response = await call_next(request)

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

        # 获取客户端 IP（优先使用 X-Forwarded-For 头部）
        client_ip = (
            request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            or request.client.host
            if request.client
            else "unknown"
        )

        # 跳过健康检查的详细日志（仅 debug 级别）
        is_health = request.url.path.startswith("/api/v1/health")

        log_method = logger.debug if is_health else logger.info
        log_method(
            "http_request",
            method=request.method,
            path=request.url.path,
            query_params=str(request.query_params) if request.query_params else None,
            status_code=response.status_code,
            duration_ms=duration_ms,
            client_ip=client_ip,
        )

        return response


def register_logging_middleware(app: FastAPI) -> None:
    """向 FastAPI 应用注册请求日志中间件。

    应在异常处理器注册之后调用，以确保日志中间件位于最外层。

    Args:
        app: FastAPI 应用实例。

    Example:
        from fastapi import FastAPI
        app = FastAPI()
        register_logging_middleware(app)
    """
    app.add_middleware(RequestLoggingMiddleware)
    logger.info("请求日志中间件已注册")

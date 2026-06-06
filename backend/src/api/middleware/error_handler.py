"""
全局异常处理中间件。

捕获所有未处理异常，统一转换为标准响应格式：
    {code: status_code, data: null, message: "..."}

包含以下处理器：
- AppException：自定义业务异常
- ValidationError：Pydantic 请求校验失败
- HTTPException：FastAPI 内置 HTTP 异常
- 通用兜底：未预期的服务器内部错误
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# 自定义业务异常
# ---------------------------------------------------------------------------


class AppException(Exception):
    """应用层业务异常基类。

    Attributes:
        status_code: HTTP 状态码。
        message: 错误描述。
        detail: 附加详情（可选）。
    """

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        detail: Any = None,
    ) -> None:
        self.status_code = status_code
        self.message = message
        self.detail = detail
        super().__init__(message)


class NotFoundError(AppException):
    """资源不存在异常（404）。"""

    def __init__(self, message: str = "资源不存在") -> None:
        super().__init__(message=message, status_code=status.HTTP_404_NOT_FOUND)


class UnauthorizedError(AppException):
    """未授权异常（401）。"""

    def __init__(self, message: str = "未授权访问") -> None:
        super().__init__(message=message, status_code=status.HTTP_401_UNAUTHORIZED)


class ForbiddenError(AppException):
    """无权限异常（403）。"""

    def __init__(self, message: str = "无权限执行此操作") -> None:
        super().__init__(message=message, status_code=status.HTTP_403_FORBIDDEN)


class ConflictError(AppException):
    """资源冲突异常（409）。"""

    def __init__(self, message: str = "资源冲突") -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


# ---------------------------------------------------------------------------
# 响应构建
# ---------------------------------------------------------------------------


def _error_response(status_code: int, message: str) -> JSONResponse:
    """构建统一错误 JSON 响应。

    Args:
        status_code: HTTP 状态码。
        message: 错误描述信息。

    Returns:
        JSONResponse，格式 {code, data: null, message}。
    """
    return JSONResponse(
        status_code=status_code,
        content={
            "code": status_code,
            "data": None,
            "message": message,
        },
    )


# ---------------------------------------------------------------------------
# 异常处理器注册
# ---------------------------------------------------------------------------


def register_exception_handlers(app: FastAPI) -> None:
    """向 FastAPI 应用注册全部异常处理器。

    应在应用启动时调用一次。

    Args:
        app: FastAPI 应用实例。

    Example:
        from fastapi import FastAPI
        app = FastAPI()
        register_exception_handlers(app)
    """

    @app.exception_handler(AppException)
    async def app_exception_handler(
        request: Request, exc: AppException
    ) -> JSONResponse:
        """处理自定义 AppException 及其子类。"""
        logger.warning(
            "app_exception",
            exc_type=type(exc).__name__,
            status_code=exc.status_code,
            message=exc.message,
            path=request.url.path,
        )
        return _error_response(exc.status_code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """处理 Pydantic 请求校验失败。

        提取第一条错误信息作为 message。
        """
        errors = exc.errors()
        first_error = errors[0] if errors else {"msg": "请求参数校验失败"}
        field = ".".join(str(loc) for loc in first_error.get("loc", []))
        detail = f"{field}: {first_error.get('msg', '校验失败')}"

        logger.warning(
            "validation_error",
            path=request.url.path,
            errors=errors,
        )
        return _error_response(status.HTTP_422_UNPROCESSABLE_ENTITY, detail)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        """处理 Starlette/FastAPI HTTPException。"""
        logger.warning(
            "http_exception",
            status_code=exc.status_code,
            detail=exc.detail,
            path=request.url.path,
        )
        return _error_response(
            exc.status_code,
            str(exc.detail) if exc.detail else "请求错误",
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """兜底处理所有未捕获异常，返回 500 Internal Server Error。"""
        logger.exception(
            "unhandled_exception",
            exc_type=type(exc).__name__,
            path=request.url.path,
        )
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "服务器内部错误，请稍后重试",
        )

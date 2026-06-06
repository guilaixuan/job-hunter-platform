"""
JWT 认证依赖模块。

提供密码哈希、JWT 令牌生成与校验、以及获取当前登录用户的 FastAPI 依赖注入。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from src.config import settings

# ---------------------------------------------------------------------------
# 密码哈希上下文（bcrypt）
# ---------------------------------------------------------------------------
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ---------------------------------------------------------------------------
# OAuth2 令牌提取器 — 从 Authorization: Bearer <token> 中提取 JWT
# ---------------------------------------------------------------------------
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """校验明文密码与 bcrypt 哈希值是否匹配。

    Args:
        plain_password: 用户输入的明文密码。
        hashed_password: 数据库中存储的 bcrypt 哈希串。

    Returns:
        bool: 匹配返回 True，否则返回 False。
    """
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """对明文密码执行 bcrypt 哈希。

    Args:
        password: 明文密码。

    Returns:
        str: bcrypt 哈希后的密文。
    """
    return pwd_context.hash(password)


def create_access_token(data: dict[str, Any]) -> str:
    """生成 JWT 访问令牌。

    使用配置中的 ``jwt_secret_key``、``jwt_algorithm`` 和
    ``jwt_expire_minutes`` 生成带过期时间的 JWT。

    Args:
        data: 要编码到 JWT 载荷中的自定义字段，通常包含 ``user_id``、``email``。

    Returns:
        str: 编码后的 JWT 字符串。
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.jwt_expire_minutes)
    to_encode.update({"exp": expire, "iat": now})
    return jwt.encode(
        to_encode,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


async def get_current_user(
    token: str = Depends(oauth2_scheme),
) -> dict[str, Any]:
    """FastAPI 依赖：从请求头解析 JWT 并返回当前用户信息。

    从 ``Authorization: Bearer <token>`` 中提取 JWT，解码后返回包含
    ``user_id``、``email`` 等字段的载荷字典。

    Args:
        token: 由 ``OAuth2PasswordBearer`` 自动从请求头提取的 JWT 字符串，
            无需调用方手动传入。

    Returns:
        dict[str, Any]: 解码后的 JWT 载荷字典，至少包含 ``user_id``、``email``。

    Raises:
        HTTPException: 状态码 401，当令牌缺失、无效或已过期时抛出。
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭据，请重新登录",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        user_id: str | None = payload.get("user_id")
        email: str | None = payload.get("email")

        if user_id is None or email is None:
            raise credentials_exception

        return payload
    except JWTError:
        raise credentials_exception from None


def decode_access_token(token: str) -> dict[str, Any] | None:
    """解码 JWT 访问令牌，返回载荷字典或 None。

    适用于 WebSocket 认证等非 HTTP 上下文场景。
    与 ``get_current_user`` 不同，此函数不会抛出 HTTPException。

    Args:
        token: JWT 令牌字符串。

    Returns:
        dict[str, Any] | None: 解码成功返回载荷字典（含 ``user_id``、``email`` 等），
        无效或过期返回 None。
    """
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return payload
    except JWTError:
        return None

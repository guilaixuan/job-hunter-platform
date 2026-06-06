"""
认证路由 – 注册、登录、当前用户。

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field

from src.api.deps.auth import (
    create_access_token,
    get_current_user,
    get_password_hash,
)
from src.config import settings

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Auth"])


# ---------------------------------------------------------------------------
# 统一响应
# ---------------------------------------------------------------------------
def _ok(data: Any, message: str = "操作成功") -> dict[str, Any]:
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# Pydantic 输入 / 输出模型
# ---------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    """注册请求体"""

    email: EmailStr
    password: str = Field(..., min_length=6, description="密码，至少6位")
    full_name: str = Field(..., min_length=1, max_length=100, description="姓名")


class LoginRequest(BaseModel):
    """登录请求体（JSON）"""

    email: EmailStr
    password: str = Field(..., min_length=1, description="密码")


class UserOut(BaseModel):
    """公开用户信息（不含密码）"""

    id: str
    email: str
    full_name: str


class TokenOut(BaseModel):
    """JWT 令牌响应"""

    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------------------------------------------------------------------------
# POST /register
# ---------------------------------------------------------------------------
@router.post("/register", summary="用户注册")
async def register(body: RegisterRequest) -> dict[str, Any]:
    """注册新用户。

    - **email**: 有效邮箱地址
    - **password**: 至少 6 位
    - **full_name**: 姓名

    Phase 1 说明：数据库尚未接入，直接返回模拟用户（id=1）。
    """
    # 模拟：检查邮箱是否已被注册（Phase 2 替换为数据库查询）
    _ = get_password_hash(body.password)

    logger.info("user_registered", email=body.email, full_name=body.full_name)

    # Phase 1: mock user 记录
    mock_user = {"id": str(uuid.uuid4()), "email": body.email, "full_name": body.full_name}

    # 生成 JWT，注册后即可直接调用受保护接口
    token = create_access_token(
        {"user_id": mock_user["id"], "email": mock_user["email"]}
    )

    result = TokenOut(
        access_token=token,
        token_type="bearer",
        user=UserOut(**mock_user),
    )

    return _ok(result.model_dump(), message="注册成功")


# ---------------------------------------------------------------------------
# POST /login
# ---------------------------------------------------------------------------
@router.post("/login", summary="用户登录")
async def login(body: LoginRequest) -> dict[str, Any]:
    """使用邮箱 + 密码登录。

    Phase 1 说明：接受任何格式合法的邮箱地址，密码不做校验。
    Phase 2 将接入数据库，验证密码哈希值。
    """
    # Phase 1: 跳过密码校验，直接返回模拟用户
    logger.info("user_login", email=body.email)

    mock_user: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "email": body.email,
        "full_name": "测试用户",
    }

    token = create_access_token(
        {"user_id": mock_user["id"], "email": mock_user["email"]}
    )

    result = TokenOut(
        access_token=token,
        token_type="bearer",
        user=UserOut(**mock_user),
    )

    return _ok(result.model_dump(), message="登录成功")


# ---------------------------------------------------------------------------
# GET /me
# ---------------------------------------------------------------------------
@router.get("/me", summary="获取当前用户信息")
async def me(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """返回当前登录用户的个人信息。

    需要在请求头中携带 ``Authorization: Bearer <token>``。
    """
    user = UserOut(
        id=current_user["user_id"],
        email=current_user["email"],
        full_name=current_user.get("full_name", ""),
    )
    return _ok(user.model_dump(), message="获取用户信息成功")

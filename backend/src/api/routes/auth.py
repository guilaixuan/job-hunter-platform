"""
认证路由 – 注册、登录、当前用户。

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import (
    create_access_token,
    get_current_user,
    get_password_hash,
    verify_password,
)
from src.infrastructure.database.models.user import User
from src.infrastructure.database.session import get_db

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
@router.post("/register", summary="用户注册", status_code=201)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """注册新用户。

    - **email**: 有效邮箱地址
    - **password**: 至少 6 位
    - **full_name**: 姓名
    """
    # 检查邮箱是否已被注册
    stmt = select(User).where(User.email == body.email)
    result = await db.execute(stmt)
    existing = result.scalars().first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="该邮箱已被注册")

    # 创建用户
    user = User(
        email=body.email,
        hashed_password=get_password_hash(body.password),
        full_name=body.full_name,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    logger.info("user_registered", user_id=str(user.id), email=user.email)

    # 生成 JWT
    token = create_access_token(
        {"user_id": str(user.id), "email": user.email}
    )

    result_out = TokenOut(
        access_token=token,
        token_type="bearer",
        user=UserOut(id=str(user.id), email=user.email, full_name=user.full_name),
    )

    return _ok(result_out.model_dump(), message="注册成功")


# ---------------------------------------------------------------------------
# POST /login
# ---------------------------------------------------------------------------
@router.post("/login", summary="用户登录")
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """使用邮箱 + 密码登录。"""
    # 查找用户
    stmt = select(User).where(User.email == body.email)
    result = await db.execute(stmt)
    user = result.scalars().first()

    if user is None:
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    # 验证密码
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    # 检查账号是否激活
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被禁用")

    logger.info("user_login", user_id=str(user.id), email=user.email)

    # 生成 JWT
    token = create_access_token(
        {"user_id": str(user.id), "email": user.email}
    )

    result_out = TokenOut(
        access_token=token,
        token_type="bearer",
        user=UserOut(id=str(user.id), email=user.email, full_name=user.full_name),
    )

    return _ok(result_out.model_dump(), message="登录成功")


# ---------------------------------------------------------------------------
# GET /me
# ---------------------------------------------------------------------------
@router.get("/me", summary="获取当前用户信息")
async def me(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """返回当前登录用户的个人信息。

    需要在请求头中携带 ``Authorization: Bearer <token>``。
    """
    user_id = UUID(current_user["user_id"])
    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalars().first()

    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")

    return _ok(
        UserOut(id=str(user.id), email=user.email, full_name=user.full_name).model_dump(),
        message="获取用户信息成功",
    )

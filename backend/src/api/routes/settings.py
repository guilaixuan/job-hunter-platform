"""
设置路由 – 偏好设置、平台账号绑定、自动投递配置、自动回复规则。

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}

需要认证：所有端点均需携带 ``Authorization: Bearer <token>`` 请求头。
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.settings_service import get_settings_service
from src.infrastructure.database.session import get_db

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/settings", tags=["Settings"])

# ---------------------------------------------------------------------------
# 受支持的平台列表
# ---------------------------------------------------------------------------
VALID_PLATFORMS: frozenset[str] = frozenset(
    {"boss", "zhilian", "51job", "lagou", "shixiseng"}
)


# ---------------------------------------------------------------------------
# 统一响应
# ---------------------------------------------------------------------------
def _ok(data: Any, message: str = "ok") -> dict[str, Any]:
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# Pydantic 请求模型
# ---------------------------------------------------------------------------
class PreferencesUpdate(BaseModel):
    """偏好设置更新请求体。"""

    preferences: dict = Field(..., description="偏好设置（JSON 对象）")


class AddAccountRequest(BaseModel):
    """绑定平台账号请求体。"""

    platform: str = Field(
        ..., min_length=1, max_length=50, description="平台名称"
    )
    encrypted_credentials: dict | None = Field(
        None, description="加密后的账号密码"
    )
    cookies: dict | None = Field(None, description="平台 Cookie")


class AutoApplyConfig(BaseModel):
    """自动投递配置请求体。"""

    config: dict = Field(..., description="自动投递配置")


class ReplyRulesUpdate(BaseModel):
    """自动回复规则请求体。"""

    rules: list = Field(..., description="回复规则列表")


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def _get_user_id(current_user: dict[str, Any]) -> UUID:
    """从 JWT 载荷中提取 user_id 并转为 UUID。

    Args:
        current_user: get_current_user 返回的 JWT 载荷。

    Returns:
        解析后的 UUID。
    """
    return UUID(current_user["user_id"])


def _account_to_dict(account: Any) -> dict[str, Any]:
    """将 PlatformAccount ORM 对象转为字典表示。

    出于安全考虑，不返回 encrypted_credentials 和 cookies 的完整内容，
    仅返回是否有凭据和 Cookie 的布尔标记。

    Args:
        account: PlatformAccount ORM 实例。

    Returns:
        安全的字典表示。
    """
    return {
        "id": str(account.id),
        "user_id": str(account.user_id),
        "platform": account.platform,
        "has_credentials": account.encrypted_credentials is not None,
        "has_cookies": account.cookies is not None,
        "is_active": account.is_active,
        "created_at": account.created_at.isoformat() if account.created_at else None,
        "updated_at": account.updated_at.isoformat() if account.updated_at else None,
    }


# ---------------------------------------------------------------------------
# GET  /settings/preferences — 获取偏好设置
# ---------------------------------------------------------------------------
@router.get("/preferences", summary="获取偏好设置")
async def get_preferences(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的偏好设置。

    - **不需要请求体**
    - 返回 users.preferences JSON 列的完整内容
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    prefs = await service.get_preferences(user_id)
    logger.info("获取偏好设置成功", user_id=str(user_id))
    return _ok(prefs)


# ---------------------------------------------------------------------------
# PUT  /settings/preferences — 更新偏好设置
# ---------------------------------------------------------------------------
@router.put("/preferences", summary="更新偏好设置")
async def update_preferences(
    body: PreferencesUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """全量更新当前用户的偏好设置。

    - **preferences**: JSON 对象，会完全替换现有偏好
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    prefs = await service.update_preferences(user_id, body.preferences)
    return _ok(prefs, message="偏好设置已更新")


# ---------------------------------------------------------------------------
# GET  /settings/accounts — 获取平台账号列表
# ---------------------------------------------------------------------------
@router.get("/accounts", summary="获取平台账号列表")
async def list_accounts(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户已绑定的所有平台账号。

    出于安全考虑，返回结果中不包含加密凭据和 Cookie 原文，
    仅通过 has_credentials / has_cookies 标记是否存在。
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    accounts = await service.list_accounts(user_id)
    logger.info("获取平台账号列表成功", user_id=str(user_id), count=len(accounts))
    return _ok([_account_to_dict(a) for a in accounts])


# ---------------------------------------------------------------------------
# POST /settings/accounts — 绑定平台账号
# ---------------------------------------------------------------------------
@router.post("/accounts", summary="绑定平台账号")
async def add_account(
    body: AddAccountRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """绑定一个新的第三方招聘平台账号。

    - **platform**: 平台名称，支持 boss / zhilian / 51job / lagou / shixiseng
    - **encrypted_credentials**: （可选）加密后的账号密码 JSON
    - **cookies**: （可选）平台 Cookie JSON
    """
    if body.platform not in VALID_PLATFORMS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的平台: {body.platform}。"
                   f"支持: {', '.join(sorted(VALID_PLATFORMS))}",
        )

    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    account = await service.add_account(
        user_id=user_id,
        platform=body.platform,
        credentials=body.encrypted_credentials,
        cookies=body.cookies,
    )

    logger.info(
        "平台账号绑定成功",
        account_id=str(account.id),
        user_id=str(user_id),
        platform=body.platform,
    )
    return _ok(_account_to_dict(account), message="平台账号已绑定")


# ---------------------------------------------------------------------------
# DELETE /settings/accounts/{account_id} — 解绑平台账号
# ---------------------------------------------------------------------------
@router.delete("/accounts/{account_id}", summary="解绑平台账号")
async def delete_account(
    account_id: UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """解绑指定的平台账号。

    - **account_id**: 平台账号 UUID
    - 会校验账号是否属于当前用户，防止越权删除
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    deleted = await service.delete_account(account_id, user_id)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="平台账号不存在或不属于当前用户",
        )

    logger.info(
        "平台账号解绑成功",
        account_id=str(account_id),
        user_id=str(user_id),
    )
    return _ok(None, message="平台账号已解绑")


# ---------------------------------------------------------------------------
# GET  /settings/auto-apply — 获取自动投递配置
# ---------------------------------------------------------------------------
@router.get("/auto-apply", summary="获取自动投递配置")
async def get_auto_apply_config(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的自动投递配置。

    从 preferences.auto_apply 中读取。
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    config = await service.get_auto_apply_config(user_id)
    logger.info("获取自动投递配置成功", user_id=str(user_id))
    return _ok(config)


# ---------------------------------------------------------------------------
# PUT  /settings/auto-apply — 更新自动投递配置
# ---------------------------------------------------------------------------
@router.put("/auto-apply", summary="更新自动投递配置")
async def update_auto_apply_config(
    body: AutoApplyConfig,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """更新自动投递配置。

    - **config**: JSON 对象，会写入 preferences.auto_apply
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    config = await service.update_auto_apply_config(user_id, body.config)
    return _ok(config, message="自动投递配置已更新")


# ---------------------------------------------------------------------------
# GET  /settings/reply-rules — 获取自动回复规则
# ---------------------------------------------------------------------------
@router.get("/reply-rules", summary="获取自动回复规则")
async def get_reply_rules(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的自动回复规则列表。

    从 preferences.reply_rules 中读取。
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    rules = await service.get_reply_rules(user_id)
    logger.info("获取自动回复规则成功", user_id=str(user_id))
    return _ok(rules)


# ---------------------------------------------------------------------------
# PUT  /settings/reply-rules — 更新自动回复规则
# ---------------------------------------------------------------------------
@router.put("/reply-rules", summary="更新自动回复规则")
async def update_reply_rules(
    body: ReplyRulesUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """全量更新自动回复规则列表。

    - **rules**: 规则对象列表，会写入 preferences.reply_rules
    """
    user_id = _get_user_id(current_user)
    service = get_settings_service(db)
    rules = await service.update_reply_rules(user_id, body.rules)
    return _ok(rules, message="自动回复规则已更新")

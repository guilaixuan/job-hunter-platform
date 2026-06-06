"""
仪表盘统计 API 路由。

提供 Dashboard 页面所需的聚合统计数据，包括岗位总量、
投递统计、面试待办、匹配趋势、平台分布及消息概览。

所有接口需携带有效的 JWT 令牌，统一返回格式：
    {code: 200, data: {...}, message: "ok"}
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.dashboard_service import (
    DashboardService,
    get_dashboard_service,
)
from src.infrastructure.database.session import get_db

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


# ---------------------------------------------------------------------------
# 统一响应辅助
# ---------------------------------------------------------------------------

def _ok(data: Any, message: str = "ok") -> dict[str, Any]:
    """构建统一响应格式。

    Args:
        data: 响应数据体。
        message: 提示信息，默认 "ok"。

    Returns:
        标准响应字典 {"code": 200, "data": ..., "message": ...}。
    """
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# GET /stats —— 获取仪表盘聚合统计数据
# ---------------------------------------------------------------------------

@router.get("/stats", summary="获取仪表盘聚合统计数据")
async def dashboard_stats(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """返回 Dashboard 所需的全部聚合统计数据。

    需要认证。包含以下维度：
    - 岗位总量与今日新增
    - 投递总数、成功数、进行中数
    - 待处理面试数
    - 过去 7 天每日平均匹配分数趋势
    - 各招聘平台岗位数量分布
    - 最近 7 天消息数与未读消息数

    Headers:
        Authorization: Bearer <token>

    Returns:
        {code: 200, data: {…聚合统计字段…}, message: "ok"}
    """
    svc: DashboardService = get_dashboard_service(db)

    stats: dict[str, Any] = await svc.get_dashboard_stats(
        user_id=current_user["user_id"],
    )

    logger.info(
        "仪表盘统计查询完成",
        user_id=current_user.get("user_id"),
    )
    return _ok(stats)

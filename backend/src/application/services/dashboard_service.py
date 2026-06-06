"""
仪表盘统计服务层。

聚合来自 jobs、applications、analysis_reports、messages、interviews
五张核心业务表的统计数据，为前端 Dashboard 页面提供一站式数据源。

所有查询均通过构造函数注入的 AsyncSession 执行，不持有连接池或
事务管理职责（由调用方 FastAPI 依赖注入控制会话生命周期）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.database.models.application import Application
from src.infrastructure.database.models.analysis_report import AnalysisReport
from src.infrastructure.database.models.interview import Interview
from src.infrastructure.database.models.job import Job
from src.infrastructure.database.models.message import Message

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 过去 N 天的趋势窗口
_TREND_WINDOW_DAYS: int = 7

# 投递"进行中"状态集合
_PENDING_APPLICATION_STATUSES: frozenset[str] = frozenset({
    "pending",
    "queued",
    "running",
})

# 面试"待处理"状态集合
_PENDING_INTERVIEW_STATUSES: frozenset[str] = frozenset({
    "pending",
    "confirmed",
    "arranged",
})


# ---------------------------------------------------------------------------
# DashboardService
# ---------------------------------------------------------------------------

class DashboardService:
    """仪表盘统计服务。

    聚合核心业务指标，包括岗位总量、投递统计、面试待办、
    匹配趋势、平台分布、消息概览等维度。

    所有数据库操作均通过构造函数注入的 AsyncSession 执行，
    不持有连接池或事务管理职责。

    Attributes:
        db: SQLAlchemy 异步会话，由调用方注入。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化仪表盘服务。

        Args:
            db: SQLAlchemy 异步会话，通常来自 FastAPI 依赖注入。
        """
        self.db = db
        logger.debug("DashboardService 初始化完成")

    # ------------------------------------------------------------------
    # 聚合入口
    # ------------------------------------------------------------------

    async def get_dashboard_stats(self) -> dict[str, Any]:
        """获取仪表盘全部聚合统计数据。

        并行概念上聚合以下指标（实际顺序执行以复用同一会话）：
        1. total_jobs           — 岗位总数
        2. today_jobs           — 今日新增岗位数
        3. total_applications   — 投递总数
        4. success_applications — 成功投递数
        5. pending_applications — 进行中投递数
        6. pending_interviews   — 待处理面试数
        7. match_trend          — 过去 7 天每日平均匹配分数
        8. platform_distribution — 各平台岗位数量分布
        9. recent_messages_count — 最近 7 天消息数
        10. unread_messages_count — 未读消息数

        Returns:
            聚合统计字典，所有字段均保证存在默认值。
        """
        logger.info("开始聚合仪表盘统计数据")

        stats: dict[str, Any] = {}

        # ---- 1. 岗位总数 ----
        stats["total_jobs"] = await self._count_jobs_total()

        # ---- 2. 今日新增岗位 ----
        stats["today_jobs"] = await self._count_jobs_today()

        # ---- 3. 投递总数 ----
        stats["total_applications"] = await self._count_applications_total()

        # ---- 4. 成功投递数 ----
        stats["success_applications"] = await self._count_applications_by_status(
            "success",
        )

        # ---- 5. 进行中投递数 ----
        stats["pending_applications"] = await self._count_applications_pending()

        # ---- 6. 待处理面试数 ----
        stats["pending_interviews"] = await self._count_interviews_pending()

        # ---- 7. 过去 7 天匹配趋势 ----
        stats["match_trend"] = await self._get_match_trend()

        # ---- 8. 平台分布 ----
        stats["platform_distribution"] = await self._get_platform_distribution()

        # ---- 9. 最近 7 天消息数 ----
        stats["recent_messages_count"] = await self._count_messages_recent()

        # ---- 10. 未读消息数 ----
        stats["unread_messages_count"] = await self._count_messages_unread()

        logger.info(
            "仪表盘统计聚合完成",
            total_jobs=stats["total_jobs"],
            today_jobs=stats["today_jobs"],
            total_applications=stats["total_applications"],
            pending_interviews=stats["pending_interviews"],
        )
        return stats

    # ------------------------------------------------------------------
    # 私有查询方法
    # ------------------------------------------------------------------

    async def _count_jobs_total(self) -> int:
        """查询岗位总数。

        Returns:
            jobs 表的总行数。
        """
        stmt = select(func.count()).select_from(Job)
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _count_jobs_today(self) -> int:
        """查询今日新增岗位数（UTC 零点至今）。

        Returns:
            今日 UTC 零点以来 created_at 的岗位条数。
        """
        now_utc: datetime = datetime.now(timezone.utc)
        today_start: datetime = now_utc.replace(
            hour=0, minute=0, second=0, microsecond=0,
        )
        stmt = (
            select(func.count())
            .select_from(Job)
            .where(Job.created_at >= today_start)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _count_applications_total(self) -> int:
        """查询投递记录总数。

        Returns:
            applications 表的总行数。
        """
        stmt = select(func.count()).select_from(Application)
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _count_applications_by_status(self, status: str) -> int:
        """按指定状态查询投递记录数。

        Args:
            status: 投递状态值（如 "success"）。

        Returns:
            符合状态的投递记录数。
        """
        stmt = (
            select(func.count())
            .select_from(Application)
            .where(Application.status == status)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _count_applications_pending(self) -> int:
        """查询进行中状态的投递记录数。

        进行中状态包括：pending / queued / running。

        Returns:
            进行中投递记录数。
        """
        stmt = (
            select(func.count())
            .select_from(Application)
            .where(Application.status.in_(_PENDING_APPLICATION_STATUSES))
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _count_interviews_pending(self) -> int:
        """查询待处理状态的面试记录数。

        待处理状态包括：pending / confirmed / arranged。

        Returns:
            待处理面试记录数。
        """
        stmt = (
            select(func.count())
            .select_from(Interview)
            .where(Interview.status.in_(_PENDING_INTERVIEW_STATUSES))
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _get_match_trend(self) -> list[dict[str, Any]]:
        """查询过去 7 天每日平均匹配分数。

        对 analysis_reports 表中过去 7 天的数据按日期分组，
        计算当日 match_score 的平均值。

        Returns:
            趋势列表，每项为：
            {"date": "YYYY-MM-DD", "avg_score": float | None}
            按日期升序排列；若某天无数据，avg_score 为 None。
        """
        now_utc: datetime = datetime.now(timezone.utc)
        since: datetime = now_utc - timedelta(days=_TREND_WINDOW_DAYS)

        stmt = (
            select(
                func.date(AnalysisReport.created_at).label("date"),
                func.avg(AnalysisReport.match_score).label("avg_score"),
            )
            .where(AnalysisReport.created_at >= since)
            .group_by(func.date(AnalysisReport.created_at))
            .order_by(func.date(AnalysisReport.created_at))
        )
        result = await self.db.execute(stmt)
        rows = result.fetchall()

        # 构建一个覆盖过去 7 天的完整序列，缺失日期填充 None
        trend: list[dict[str, Any]] = []
        for offset in range(_TREND_WINDOW_DAYS):
            day: datetime = since + timedelta(days=offset)
            day_str: str = day.strftime("%Y-%m-%d")
            trend.append({"date": day_str, "avg_score": None})

        # 用实际查询结果覆盖对应日期
        row_map: dict[str, float] = {}
        for row in rows:
            date_val: str = str(row.date) if row.date else ""
            score_val: float | None = (
                round(float(row.avg_score), 2) if row.avg_score is not None else None
            )
            if date_val and score_val is not None:
                row_map[date_val] = score_val

        for entry in trend:
            if entry["date"] in row_map:
                entry["avg_score"] = row_map[entry["date"]]

        logger.debug(
            "匹配趋势查询完成",
            window_days=_TREND_WINDOW_DAYS,
            data_points=len(rows),
        )
        return trend

    async def _get_platform_distribution(self) -> dict[str, int]:
        """查询各招聘平台的岗位数量分布。

        Returns:
            平台标识 -> 岗位计数的映射字典。
        """
        stmt = (
            select(Job.platform, func.count())
            .group_by(Job.platform)
            .order_by(func.count().desc())
        )
        result = await self.db.execute(stmt)
        return {row[0]: row[1] for row in result.fetchall()}

    async def _count_messages_recent(self) -> int:
        """查询最近 7 天的消息总数。

        Returns:
            过去 7 天内 timestamp 的消息条数。
        """
        now_utc: datetime = datetime.now(timezone.utc)
        since: datetime = now_utc - timedelta(days=_TREND_WINDOW_DAYS)

        stmt = (
            select(func.count())
            .select_from(Message)
            .where(Message.timestamp >= since)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _count_messages_unread(self) -> int:
        """查询未读消息数。

        Returns:
            is_read 为 False 的消息总数。
        """
        stmt = (
            select(func.count())
            .select_from(Message)
            .where(Message.is_read == False)  # noqa: E712
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()


# ---------------------------------------------------------------------------
# 工厂函数
# ---------------------------------------------------------------------------


def get_dashboard_service(db: AsyncSession) -> DashboardService:
    """工厂函数：创建 DashboardService 实例。

    通常用于 FastAPI 依赖注入，与 ``get_db`` 配合使用。

    Args:
        db: SQLAlchemy 异步会话。

    Returns:
        DashboardService 实例。

    Example:
        from fastapi import Depends
        from src.infrastructure.database.session import get_db

        @router.get("/dashboard/stats")
        async def stats(db: AsyncSession = Depends(get_db)):
            service = get_dashboard_service(db)
            return await service.get_dashboard_stats()
    """
    return DashboardService(db)

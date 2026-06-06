"""
投递服务模块 —— 自动投递（auto-apply）策略引擎。

提供：
- ApplyStrategy: 可配置的投递策略（时段、阈值、频率、模式）
- ApplicationService: 投递记录 CRUD、批量创建、统计、排队调度
- get_application_service: 工厂函数
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from typing import Any, Optional
from uuid import UUID, uuid4

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 应用状态常量
# ---------------------------------------------------------------------------

STATUS_PENDING = "pending"
STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_BLOCKED = "blocked"
STATUS_CANCELLED = "cancelled"

MODE_AUTO = "auto"
MODE_SEMI_AUTO = "semi_auto"
MODE_MANUAL = "manual"


# ---------------------------------------------------------------------------
# 领域模型（轻量 dataclass，与 ORM 模型解耦）
# ---------------------------------------------------------------------------

@dataclass
class Application:
    """投递记录领域模型。

    与 ORM 模型 applications 表列一一对应，仅包含表中实际存在的列。
    """

    id: UUID
    user_id: UUID
    job_id: UUID
    resume_id: Optional[UUID] = None
    status: str = STATUS_PENDING
    mode: str = MODE_SEMI_AUTO
    platform_response: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3
    applied_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Application:
        """从数据库行字典构造 Application 实例。

        仅映射 applications 表中实际存在的列，不会引用不存在的列。
        """
        return cls(
            id=UUID(row["id"]) if isinstance(row["id"], str) else row["id"],
            user_id=UUID(row["user_id"]) if isinstance(row["user_id"], str) else row["user_id"],
            job_id=UUID(row["job_id"]) if isinstance(row["job_id"], str) else row["job_id"],
            resume_id=UUID(row["resume_id"]) if isinstance(row.get("resume_id"), str) else row.get("resume_id"),
            status=row.get("status") or STATUS_PENDING,
            mode=row.get("mode") or MODE_SEMI_AUTO,
            platform_response=row.get("platform_response"),
            error_message=row.get("error_message"),
            retry_count=int(row.get("retry_count") or 0),
            max_retries=int(row.get("max_retries") or 3),
            applied_at=row.get("applied_at"),
            created_at=row.get("created_at", datetime.utcnow()),
            updated_at=row.get("updated_at", datetime.utcnow()),
        )


# ---------------------------------------------------------------------------
# 投递策略
# ---------------------------------------------------------------------------

class ApplyStrategy:
    """自动投递策略配置。

    控制投递窗口、匹配阈值、平台间延迟等参数，
    避免被招聘平台判定为机器人。

    Attributes:
        daily_limit: 每日最大投递数，默认 20。
        match_threshold: 最低匹配分数（0-100），低于此分不投。
        time_window_start: 投递窗口起始小时（含），默认 8 点。
        time_window_end: 投递窗口结束小时（不含），默认 22 点。
        platform_delay_min: 平台间最小延迟秒数。
        platform_delay_max: 平台间最大延迟秒数。
        enabled_platforms: 启用的平台列表。
        mode: 投递模式 auto / semi_auto / manual。
    """

    def __init__(self, config: dict) -> None:
        self.daily_limit: int = int(config.get("daily_limit", 20))
        self.match_threshold: float = float(config.get("match_threshold", 70))
        self.time_window_start: int = int(config.get("time_window_start", 8))
        self.time_window_end: int = int(config.get("time_window_end", 22))
        self.platform_delay_min: float = float(config.get("platform_delay_min", 30))
        self.platform_delay_max: float = float(config.get("platform_delay_max", 120))
        self.enabled_platforms: list[str] = list(config.get("enabled_platforms", []))
        self.mode: str = str(config.get("mode", "semi_auto"))

        # 防御性校验
        if self.platform_delay_min > self.platform_delay_max:
            self.platform_delay_min, self.platform_delay_max = (
                self.platform_delay_max,
                self.platform_delay_min,
            )
        if self.time_window_start >= self.time_window_end:
            raise ValueError(
                f"time_window_start ({self.time_window_start}) 必须小于 "
                f"time_window_end ({self.time_window_end})"
            )

    # ---- 判断方法 ----------------------------------------------------------

    def is_within_time_window(self) -> bool:
        """判断当前时间是否在允许投递的时间窗口内。

        Returns:
            True 表示当前小时在 [start, end) 区间内。
        """
        current_hour = datetime.now().hour
        return self.time_window_start <= current_hour < self.time_window_end

    def should_apply(self, match_score: float) -> bool:
        """根据匹配分数判断是否应该投递。

        Args:
            match_score: 岗位匹配分数（0-100）。

        Returns:
            True 表示分数达到阈值，可以投递。
        """
        return match_score >= self.match_threshold

    def get_random_delay(self) -> float:
        """在配置的延迟区间内生成随机等待秒数。

        用于平台间投递间隔，模拟人类行为，降低被检测风险。

        Returns:
            [platform_delay_min, platform_delay_max] 之间的随机浮点数。
        """
        return random.uniform(self.platform_delay_min, self.platform_delay_max)

    # ---- 序列化 ------------------------------------------------------------

    def to_dict(self) -> dict:
        """将策略序列化为字典，便于存储到用户偏好中。"""
        return {
            "daily_limit": self.daily_limit,
            "match_threshold": self.match_threshold,
            "time_window_start": self.time_window_start,
            "time_window_end": self.time_window_end,
            "platform_delay_min": self.platform_delay_min,
            "platform_delay_max": self.platform_delay_max,
            "enabled_platforms": self.enabled_platforms,
            "mode": self.mode,
        }

    def __repr__(self) -> str:
        return (
            f"ApplyStrategy(mode={self.mode!r}, daily_limit={self.daily_limit}, "
            f"threshold={self.match_threshold}, "
            f"window={self.time_window_start}-{self.time_window_end}, "
            f"delay={self.platform_delay_min}-{self.platform_delay_max}s)"
        )


# ---------------------------------------------------------------------------
# 默认策略
# ---------------------------------------------------------------------------

DEFAULT_STRATEGY_CONFIG: dict = {
    "daily_limit": 20,
    "match_threshold": 70,
    "time_window_start": 8,
    "time_window_end": 22,
    "platform_delay_min": 30,
    "platform_delay_max": 120,
    "enabled_platforms": [],
    "mode": "semi_auto",
}

# 表名常量
TABLE_APPLICATION = "applications"


# ---------------------------------------------------------------------------
# ApplicationService
# ---------------------------------------------------------------------------

class ApplicationService:
    """投递服务 —— 管理投递记录的创建、查询、状态更新与统计分析。

    用法::

        service = ApplicationService(db_session)
        app = await service.create_application(user_id, job_id, resume_id)
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self._log = logger.bind(service="ApplicationService")

    # ==================================================================
    # 创建
    # ==================================================================

    async def create_application(
        self,
        user_id: UUID,
        job_id: UUID,
        resume_id: UUID,
        mode: str = MODE_SEMI_AUTO,
    ) -> Application:
        """创建单条投递记录。

        Args:
            user_id: 用户 ID。
            job_id: 岗位 ID。
            resume_id: 简历 ID。
            mode: 投递模式（auto / semi_auto / manual）。

        Returns:
            新创建的 Application 对象。
        """
        now = datetime.utcnow()
        app_id = uuid4()

        stmt = text(
            "INSERT INTO applications "
            "(id, user_id, job_id, resume_id, mode, status, created_at, updated_at) "
            "VALUES (:id, :user_id, :job_id, :resume_id, :mode, :status, :created_at, :updated_at)"
        )
        await self.db.execute(
            stmt,
            {
                "id": str(app_id),
                "user_id": str(user_id),
                "job_id": str(job_id),
                "resume_id": str(resume_id),
                "mode": mode,
                "status": STATUS_PENDING,
                "created_at": now,
                "updated_at": now,
            },
        )
        await self.db.commit()

        app = Application(
            id=app_id,
            user_id=user_id,
            job_id=job_id,
            resume_id=resume_id,
            mode=mode,
            status=STATUS_PENDING,
            created_at=now,
            updated_at=now,
        )

        self._log.info(
            "application_created",
            app_id=str(app.id),
            user_id=str(user_id),
            job_id=str(job_id),
            mode=mode,
        )
        return app

    async def batch_create(
        self,
        user_id: UUID,
        job_ids: list[UUID],
        resume_id: UUID,
        mode: str = MODE_SEMI_AUTO,
    ) -> dict:
        """批量创建投递记录，并通过策略引擎校验。

        校验规则：
        1.  每日上限 —— 当天已创建数 + 本次数量 ≤ daily_limit
        2.  时间窗口 —— 当前时间必须在允许窗口内

        Args:
            user_id: 用户 ID。
            job_ids: 目标岗位 ID 列表。
            resume_id: 简历 ID。
            mode: 投递模式。

        Returns:
            {
                "created": int,     # 成功创建的条数
                "skipped": int,     # 被跳过的条数
                "reasons": [...]    # 每条跳过原因 {"job_id": str, "reason": str}
            }
        """
        strategy = await self._load_strategy(user_id)

        created_count = 0
        skipped_count = 0
        reasons: list[dict[str, Any]] = []

        # --- 1. 时间窗口校验 ---
        if not strategy.is_within_time_window():
            self._log.info(
                "batch_create_outside_window",
                user_id=str(user_id),
                window=f"{strategy.time_window_start}-{strategy.time_window_end}",
            )
            return {
                "created": 0,
                "skipped": len(job_ids),
                "reasons": [
                    {"job_id": str(jid), "reason": "不在投递时间窗口内"}
                    for jid in job_ids
                ],
            }

        # --- 2. 每日上限校验 ---
        today_count = await self._count_today(user_id)
        remaining = strategy.daily_limit - today_count
        if remaining <= 0:
            self._log.info(
                "batch_create_daily_limit_reached",
                user_id=str(user_id),
                today_count=today_count,
                daily_limit=strategy.daily_limit,
            )
            return {
                "created": 0,
                "skipped": len(job_ids),
                "reasons": [
                    {"job_id": str(jid), "reason": f"已达每日上限 {strategy.daily_limit}"}
                    for jid in job_ids
                ],
            }

        # --- 3. 逐条创建 ---
        allowed_slots = min(remaining, len(job_ids))
        now = datetime.utcnow()

        for i, job_id in enumerate(job_ids):
            if i >= allowed_slots:
                reasons.append({
                    "job_id": str(job_id),
                    "reason": "超出每日剩余配额",
                })
                skipped_count += 1
                continue

            app_id = uuid4()
            stmt = text(
                "INSERT INTO applications "
                "(id, user_id, job_id, resume_id, mode, status, created_at, updated_at) "
                "VALUES (:id, :user_id, :job_id, :resume_id, :mode, :status, :created_at, :updated_at)"
            )
            await self.db.execute(
                stmt,
                {
                    "id": str(app_id),
                    "user_id": str(user_id),
                    "job_id": str(job_id),
                    "resume_id": str(resume_id),
                    "mode": mode,
                    "status": STATUS_PENDING,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            created_count += 1

        if created_count > 0:
            await self.db.commit()

        self._log.info(
            "batch_create_completed",
            user_id=str(user_id),
            created=created_count,
            skipped=skipped_count,
            daily_limit=strategy.daily_limit,
            today_count_before=today_count,
        )
        return {"created": created_count, "skipped": skipped_count, "reasons": reasons}

    # ==================================================================
    # 查询
    # ==================================================================

    async def get_user_applications(
        self,
        user_id: UUID,
        status: Optional[str] = None,
        job_id: Optional[UUID] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        keyword: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Application], int]:
        """分页查询用户投递记录，支持多条件筛选。

        Args:
            user_id: 用户 ID。
            status: 可选状态筛选。
            job_id: 可选按岗位 ID 筛选（用于检查是否已投递）。
            date_from: 可选起始日期（YYYY-MM-DD）。
            date_to: 可选结束日期（YYYY-MM-DD）。
            keyword: 可选按岗位名称/公司名模糊搜索（需 JOIN jobs 表）。
            page: 页码，从 1 开始。
            page_size: 每页条数。

        Returns:
            (投递记录列表, 总条数) 元组。
        """
        offset = (page - 1) * page_size

        # 动态构建 WHERE 条件
        conditions: list[str] = ["a.user_id = :user_id"]
        params: dict[str, Any] = {"user_id": str(user_id)}

        need_join: bool = keyword is not None

        if status:
            conditions.append("a.status = :status")
            params["status"] = status
        if job_id:
            conditions.append("a.job_id = :job_id")
            params["job_id"] = str(job_id)
        if date_from:
            conditions.append("DATE(a.created_at) >= :date_from")
            params["date_from"] = date_from
        if date_to:
            conditions.append("DATE(a.created_at) <= :date_to")
            params["date_to"] = date_to
        if keyword:
            need_join = True
            conditions.append(
                "(j.title ILIKE :keyword OR j.company ILIKE :keyword)"
            )
            params["keyword"] = f"%{keyword}%"

        where_clause: str = " AND ".join(conditions)

        if need_join:
            from_clause: str = "FROM applications a LEFT JOIN jobs j ON a.job_id = j.id"
        else:
            from_clause = "FROM applications a"

        # 计数查询
        count_sql = text(f"SELECT COUNT(*) AS cnt {from_clause} WHERE {where_clause}")
        total_result = await self.db.execute(count_sql, params)
        total = total_result.scalar_one()

        # 数据查询
        if need_join:
            data_sql = text(
                f"SELECT a.*, j.title AS job_title, j.company AS job_company, "
                f"j.platform AS job_platform "
                f"{from_clause} "
                f"WHERE {where_clause} "
                f"ORDER BY a.created_at DESC "
                f"LIMIT :limit OFFSET :offset"
            )
        else:
            data_sql = text(
                f"SELECT a.* {from_clause} "
                f"WHERE {where_clause} "
                f"ORDER BY a.created_at DESC "
                f"LIMIT :limit OFFSET :offset"
            )

        data_params = {**params, "limit": page_size, "offset": offset}
        result = await self.db.execute(data_sql, data_params)
        rows = [Application.from_row(dict(row._mapping)) for row in result.fetchall()]

        return rows, total

    async def get_next_applications(
        self,
        user_id: UUID,
        limit: int = 5,
    ) -> list[Application]:
        """获取下一条待处理的投递记录，供后台任务执行器使用。

        排序规则：created_at ASC（先进先出）。

        Args:
            user_id: 用户 ID。
            limit: 返回条数上限。

        Returns:
            待处理投递记录列表。
        """
        stmt = text(
            "SELECT * FROM applications "
            "WHERE user_id = :user_id AND status = :status "
            "ORDER BY created_at ASC "
            "LIMIT :limit"
        )
        result = await self.db.execute(
            stmt,
            {
                "user_id": str(user_id),
                "status": STATUS_PENDING,
                "limit": limit,
            },
        )
        return [Application.from_row(dict(row._mapping)) for row in result.fetchall()]

    # ==================================================================
    # 状态更新
    # ==================================================================

    async def update_status(
        self,
        app_id: UUID,
        user_id: UUID,
        status: str,
        error_message: Optional[str] = None,
    ) -> Optional[Application]:
        """更新投递状态，并验证记录所有权。

        Args:
            app_id: 投递记录 ID。
            user_id: 操作用户 ID（用于所有权校验）。
            status: 新状态。
            error_message: 失败时的错误信息。

        Returns:
            更新后的 Application，若记录不存在或不属于该用户则返回 None。
        """
        now = datetime.utcnow()

        # 构建动态 SET 子句
        set_parts = ["status = :status", "updated_at = :updated_at"]
        params: dict[str, Any] = {
            "id": str(app_id),
            "user_id": str(user_id),
            "status": status,
            "updated_at": now,
        }
        if status == STATUS_SUCCESS:
            set_parts.append("applied_at = :applied_at")
            params["applied_at"] = now
        if error_message is not None:
            set_parts.append("error_message = :error_message")
            params["error_message"] = error_message

        update_sql = text(
            f"UPDATE applications SET {', '.join(set_parts)} "
            "WHERE id = :id AND user_id = :user_id"
        )
        result = await self.db.execute(update_sql, params)

        if result.rowcount == 0:
            self._log.warning(
                "update_status_not_found",
                app_id=str(app_id),
                user_id=str(user_id),
            )
            await self.db.rollback()
            return None

        await self.db.commit()

        # 重新查询以返回完整对象
        select_sql = text("SELECT * FROM applications WHERE id = :id")
        row = (await self.db.execute(select_sql, {"id": str(app_id)})).fetchone()
        app = Application.from_row(dict(row._mapping)) if row else None

        self._log.info(
            "application_status_updated",
            app_id=str(app_id),
            new_status=status,
        )
        return app

    # ==================================================================
    # 统计
    # ==================================================================

    async def get_stats(self, user_id: UUID) -> dict:
        """获取用户投递统计数据。

        Returns:
            {
                "total": int,
                "by_status": {"pending": n, "submitted": n, ...},
                "by_platform": {"boss": n, "zhilian": n, ...},
                "today_count": int,
                "this_week_count": int,
                "success_rate": float,           # 0-1
                "avg_response_time": float | None,  # 平均响应秒数
                "daily_trend": [{"date": "YYYY-MM-DD", "count": n}, ...],
            }
        """
        today = date.today()
        week_start = today - timedelta(days=today.weekday())

        # 总数
        total_result = await self.db.execute(
            text("SELECT COUNT(*) AS cnt FROM applications WHERE user_id = :uid"),
            {"uid": str(user_id)},
        )
        total = total_result.scalar_one()

        # 按状态统计
        status_result = await self.db.execute(
            text(
                "SELECT status, COUNT(*) AS cnt FROM applications "
                "WHERE user_id = :uid GROUP BY status"
            ),
            {"uid": str(user_id)},
        )
        by_status: dict[str, int] = {}
        for row in status_result.fetchall():
            by_status[row._mapping["status"]] = row._mapping["cnt"]

        # 按平台统计（通过 JOIN jobs 表获取 platform）
        platform_result = await self.db.execute(
            text(
                "SELECT j.platform, COUNT(*) AS cnt "
                "FROM applications a "
                "LEFT JOIN jobs j ON a.job_id = j.id "
                "WHERE a.user_id = :uid "
                "GROUP BY j.platform"
            ),
            {"uid": str(user_id)},
        )
        by_platform: dict[str, int] = {}
        for row in platform_result.fetchall():
            by_platform[row._mapping["platform"]] = row._mapping["cnt"]

        # 今日数量
        today_count = await self._count_today(user_id)

        # 本周数量
        week_result = await self.db.execute(
            text(
                "SELECT COUNT(*) AS cnt FROM applications "
                "WHERE user_id = :uid AND DATE(created_at) >= :week_start"
            ),
            {"uid": str(user_id), "week_start": week_start.isoformat()},
        )
        this_week_count = week_result.scalar_one()

        # 成功率（已决策的：success + failed）
        succeeded = by_status.get(STATUS_SUCCESS, 0)
        failed = by_status.get(STATUS_FAILED, 0)
        total_decided = succeeded + failed
        if total_decided > 0:
            success_rate = succeeded / total_decided
        else:
            success_rate = 0.0

        # 平均响应时间（applied_at - created_at，仅已成功的记录）
        avg_resp_result = await self.db.execute(
            text(
                "SELECT AVG(EXTRACT(EPOCH FROM applied_at) - "
                "EXTRACT(EPOCH FROM created_at)) AS avg_sec "
                "FROM applications "
                "WHERE user_id = :uid AND applied_at IS NOT NULL"
            ),
            {"uid": str(user_id)},
        )
        avg_response_time = avg_resp_result.scalar_one()

        # 每日趋势（最近 30 天）
        thirty_days_ago = today - timedelta(days=30)
        trend_result = await self.db.execute(
            text(
                "SELECT DATE(created_at) AS d, COUNT(*) AS cnt "
                "FROM applications "
                "WHERE user_id = :uid AND DATE(created_at) >= :since "
                "GROUP BY DATE(created_at) "
                "ORDER BY d ASC"
            ),
            {"uid": str(user_id), "since": thirty_days_ago.isoformat()},
        )
        daily_trend = [
            {"date": str(row._mapping["d"]), "count": row._mapping["cnt"]}
            for row in trend_result.fetchall()
        ]

        self._log.info(
            "stats_queried",
            user_id=str(user_id),
            total=total,
            today_count=today_count,
        )
        return {
            "total": total,
            "by_status": by_status,
            "by_platform": by_platform,
            "today_count": today_count,
            "this_week_count": this_week_count,
            "success_rate": success_rate,
            "avg_response_time": avg_response_time,
            "daily_trend": daily_trend,
        }

    # ==================================================================
    # 每日限制
    # ==================================================================

    async def can_apply_today(self, user_id: UUID) -> bool:
        """检查用户今日是否还可以继续投递。

        Returns:
            True 表示未超过每日上限。
        """
        strategy = await self._load_strategy(user_id)
        today_count = await self._count_today(user_id)
        return today_count < strategy.daily_limit

    # ==================================================================
    # 策略配置存取
    # ==================================================================

    async def get_strategy_config(self, user_id: UUID) -> dict:
        """获取用户的投递策略配置。

        从 users 表的 preferences JSON 字段中读取 apply_strategy 键。
        若用户未自定义，返回默认策略。

        Args:
            user_id: 用户 ID。

        Returns:
            策略配置字典。
        """
        strategy = await self._load_strategy(user_id)
        return strategy.to_dict()

    async def update_strategy_config(self, user_id: UUID, config: dict) -> dict:
        """更新用户投递策略，写入 users 表的 preferences JSON 字段。

        使用 jsonb_set 合并更新，只修改 preferences 中的 apply_strategy 键，
        不影响 preferences 中的其他键。

        Args:
            user_id: 用户 ID。
            config: 新的策略配置（支持部分更新，未提供的字段保持原值）。

        Returns:
            更新后的完整策略配置字典。
        """
        existing = await self._load_strategy(user_id)
        merged = {**existing.to_dict(), **config}
        strategy = ApplyStrategy(merged)
        value_json = json.dumps(strategy.to_dict())

        stmt = text(
            "UPDATE users "
            "SET preferences = jsonb_set("
            "  COALESCE(preferences, '{}'::jsonb), "
            "  '{apply_strategy}', "
            "  :value::jsonb"
            ") "
            "WHERE id = :user_id"
        )
        await self.db.execute(
            stmt,
            {
                "user_id": str(user_id),
                "value": value_json,
            },
        )
        await self.db.commit()

        self._log.info(
            "strategy_updated",
            user_id=str(user_id),
            config=strategy.to_dict(),
        )
        return strategy.to_dict()

    # ==================================================================
    # 内部辅助
    # ==================================================================

    async def _load_strategy(self, user_id: UUID) -> ApplyStrategy:
        """从 users 表的 preferences JSON 字段加载策略，若不存在则返回默认策略。"""
        stmt = text(
            "SELECT preferences FROM users WHERE id = :user_id"
        )
        result = await self.db.execute(
            stmt, {"user_id": str(user_id)}
        )
        row = result.fetchone()
        if row is not None:
            prefs = row._mapping["preferences"]
            if prefs and isinstance(prefs, dict) and "apply_strategy" in prefs:
                raw = prefs["apply_strategy"]
                if raw:
                    config = json.loads(raw) if isinstance(raw, str) else raw
                    return ApplyStrategy(config)
        return ApplyStrategy(DEFAULT_STRATEGY_CONFIG)

    async def _count_today(self, user_id: UUID) -> int:
        """统计用户今日已创建的投递数量。"""
        stmt = text(
            "SELECT COUNT(*) AS cnt FROM applications "
            "WHERE user_id = :uid AND created_at::date = CURRENT_DATE"
        )
        result = await self.db.execute(stmt, {"uid": str(user_id)})
        return result.scalar_one()


# ---------------------------------------------------------------------------
# 工厂函数
# ---------------------------------------------------------------------------

def get_application_service(db: AsyncSession) -> ApplicationService:
    """ApplicationService 工厂函数。

    Args:
        db: SQLAlchemy 异步会话。

    Returns:
        初始化好的 ApplicationService 实例。

    Example:
        service = get_application_service(db)
        stats = await service.get_stats(user_id)
    """
    return ApplicationService(db)

"""
面试业务服务层。

提供面试记录的完整 CRUD 操作、从消息中 AI 提取面试信息、
日历视图展示、统计数据聚合等核心业务能力。

所有查询均强制按 user_id 过滤，确保用户只能操作自己的面试记录。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.infrastructure.ai.deepseek_client import deepseek_client
from src.infrastructure.ai.prompts import INTERVIEW_EXTRACT_PROMPT
from src.infrastructure.database.models.interview import Interview
from src.infrastructure.database.models.message import Message

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 面试状态常量
INTERVIEW_STATUS_PENDING = "pending"
INTERVIEW_STATUS_CONFIRMED = "confirmed"
INTERVIEW_STATUS_ARRANGED = "arranged"
INTERVIEW_STATUS_COMPLETED = "completed"
INTERVIEW_STATUS_CANCELLED = "cancelled"
INTERVIEW_STATUS_RESCHEDULED = "rescheduled"

# 有效状态白名单
_VALID_STATUSES: frozenset[str] = frozenset({
    INTERVIEW_STATUS_PENDING,
    INTERVIEW_STATUS_CONFIRMED,
    INTERVIEW_STATUS_ARRANGED,
    INTERVIEW_STATUS_COMPLETED,
    INTERVIEW_STATUS_CANCELLED,
    INTERVIEW_STATUS_RESCHEDULED,
})

# 数据来源
SOURCE_MANUAL = "manual"
SOURCE_AUTO_EXTRACTED = "auto_extracted"


# ---------------------------------------------------------------------------
# InterviewService
# ---------------------------------------------------------------------------


class InterviewService:
    """面试业务服务。

    封装面试记录的增删改查、AI 面试信息提取、日历视图和数据统计等
    业务逻辑。所有数据库操作均通过构造函数注入的 AsyncSession 执行，
    不持有连接池或事务管理职责（由调用方控制）。

    Attributes:
        db: SQLAlchemy 异步会话，由调用方注入。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化面试服务。

        Args:
            db: SQLAlchemy 异步会话，通常来自 FastAPI 依赖注入。
        """
        self.db = db
        logger.debug("InterviewService 初始化完成")

    # ------------------------------------------------------------------
    # 创建
    # ------------------------------------------------------------------

    async def create_interview(
        self,
        user_id: UUID,
        data: dict[str, Any],
    ) -> Interview:
        """创建面试记录。

        支持手动录入和自动提取两种数据来源。data 字典可包含
        Interview 模型的所有可写字段（job_title、company、interview_time、
        format、link_or_address、contact_person、contact_phone、notes、
        status、source、source_message_id、application_id）。

        Args:
            user_id: 用户唯一标识。
            data: 面试记录字段字典，需至少包含 job_title 和 company。

        Returns:
            创建成功的 Interview ORM 对象（已 refresh）。

        Raises:
            ValueError: 缺少必填字段时抛出。
        """
        if not data.get("job_title"):
            raise ValueError("缺少必填字段: job_title")
        if not data.get("company"):
            raise ValueError("缺少必填字段: company")

        now: datetime = datetime.now(timezone.utc)
        interview = Interview(
            user_id=user_id,
            application_id=data.get("application_id"),
            job_title=data["job_title"],
            company=data["company"],
            interview_time=data.get("interview_time"),
            format=data.get("format", "offline"),
            link_or_address=data.get("link_or_address"),
            contact_person=data.get("contact_person"),
            contact_phone=data.get("contact_phone"),
            notes=data.get("notes"),
            status=data.get("status", INTERVIEW_STATUS_PENDING),
            source=data.get("source", SOURCE_MANUAL),
            source_message_id=data.get("source_message_id"),
            created_at=now,
            updated_at=now,
        )
        self.db.add(interview)
        await self.db.commit()
        await self.db.refresh(interview)

        logger.info(
            "面试记录创建成功",
            interview_id=str(interview.id),
            user_id=str(user_id),
            job_title=interview.job_title,
            company=interview.company,
            source=interview.source,
        )
        return interview

    # ------------------------------------------------------------------
    # AI 面试信息提取
    # ------------------------------------------------------------------

    async def extract_from_message(
        self,
        user_id: UUID,
        message_id: UUID,
    ) -> Optional[dict[str, Any]]:
        """从消息中提取面试信息。

        流程：
        1. 根据 message_id 查询消息内容
        2. 调用 DeepSeek AI 使用 INTERVIEW_EXTRACT_PROMPT 分析消息
        3. 解析 AI 返回的 JSON 响应
        4. 若 has_interview=True，自动创建 Interview 记录
        5. 更新消息的 extracted_interview 字段
        6. 返回提取结果字典

        Args:
            user_id: 用户唯一标识（用于权限校验）。
            message_id: 消息唯一标识。

        Returns:
            提取结果字典（与 AI 返回的 JSON 格式一致），
            若消息不存在或不属于当前用户则返回 None。

        Raises:
            RuntimeError: AI 调用失败时抛出。
        """
        # 1. 查询消息
        stmt = select(Message).where(
            Message.id == message_id,
            Message.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        message: Optional[Message] = result.scalars().first()

        if message is None:
            logger.warning(
                "extract_from_message: 消息不存在或不属于当前用户",
                message_id=str(message_id),
                user_id=str(user_id),
            )
            return None

        if not message.content:
            logger.debug(
                "extract_from_message: 消息内容为空，跳过提取",
                message_id=str(message_id),
            )
            return None

        # 2. 调用 AI 提取面试信息
        prompt: str = INTERVIEW_EXTRACT_PROMPT.format(
            message_text=message.content,
        )

        try:
            response: dict[str, Any] = await deepseek_client.chat(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,  # 低温度以获得更确定性的提取结果
            )
        except Exception as exc:
            logger.error(
                "AI 面试提取调用失败",
                message_id=str(message_id),
                error=str(exc),
            )
            raise RuntimeError(f"AI 面试提取失败: {exc}") from exc

        # 3. 解析 AI 响应
        try:
            content: str = response["choices"][0]["message"]["content"]
            # 移除可能的 markdown 代码块包裹
            content = content.strip()
            if content.startswith("```"):
                # 去掉 ```json 或 ``` 标记
                lines: list[str] = content.split("\n")
                content = "\n".join(lines[1:-1]) if len(lines) > 2 else content
            extracted: dict[str, Any] = json.loads(content)
        except (json.JSONDecodeError, KeyError, IndexError) as exc:
            logger.error(
                "AI 面试提取 JSON 解析失败",
                message_id=str(message_id),
                error=str(exc),
                raw_content=content[:500] if "content" in dir() else "N/A",
            )
            return None

        has_interview: bool = extracted.get("has_interview", False)

        # 4. 若检测到面试邀请，自动创建 Interview 记录
        if has_interview:
            # 解析面试时间
            interview_time: Optional[datetime] = None
            time_str: Optional[str] = extracted.get("interview_time")
            if time_str:
                try:
                    interview_time = datetime.strptime(
                        time_str, "%Y-%m-%d %H:%M"
                    ).replace(tzinfo=timezone.utc)
                except ValueError:
                    try:
                        # 尝试仅日期格式
                        interview_time = datetime.strptime(
                            time_str, "%Y-%m-%d"
                        ).replace(tzinfo=timezone.utc)
                    except ValueError:
                        logger.warning(
                            "无法解析面试时间",
                            time_str=time_str,
                            message_id=str(message_id),
                        )

            interview_data: dict[str, Any] = {
                "job_title": extracted.get("position", "未知岗位"),
                "company": extracted.get("company", "未知公司"),
                "interview_time": interview_time,
                "format": extracted.get("format", "offline"),
                "link_or_address": extracted.get("link_or_address"),
                "contact_person": extracted.get("contact_person"),
                "notes": extracted.get("notes"),
                "source": SOURCE_AUTO_EXTRACTED,
                "source_message_id": message_id,
            }

            try:
                interview: Interview = await self.create_interview(
                    user_id=user_id,
                    data=interview_data,
                )
                logger.info(
                    "从消息自动创建面试记录",
                    message_id=str(message_id),
                    interview_id=str(interview.id),
                )
            except Exception as exc:
                logger.error(
                    "自动创建面试记录失败",
                    message_id=str(message_id),
                    error=str(exc),
                )

        # 5. 更新消息的 extracted_interview 字段
        stmt_update = (
            update(Message)
            .where(Message.id == message_id)
            .values(extracted_interview=extracted)
        )
        await self.db.execute(stmt_update)
        await self.db.commit()

        logger.info(
            "面试信息提取完成",
            message_id=str(message_id),
            has_interview=has_interview,
        )
        return extracted

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------

    async def get_user_interviews(
        self,
        user_id: UUID,
        status: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
    ) -> list[Interview]:
        """获取指定用户的面试记录，支持按状态和时间范围筛选。

        Args:
            user_id: 用户唯一标识。
            status: 面试状态筛选（pending/confirmed/arranged/completed/cancelled/rescheduled）。
            from_date: 面试时间起始（含）。
            to_date: 面试时间截止（含）。

        Returns:
            面试记录列表，按 interview_time 升序排列。
        """
        conditions: list = [Interview.user_id == user_id]

        if status is not None:
            if status not in _VALID_STATUSES:
                raise ValueError(
                    f"无效的面试状态: {status!r}，允许的值: {sorted(_VALID_STATUSES)}"
                )
            conditions.append(Interview.status == status)

        if from_date is not None:
            conditions.append(Interview.interview_time >= from_date)

        if to_date is not None:
            conditions.append(Interview.interview_time <= to_date)

        stmt = (
            select(Interview)
            .where(*conditions)
            .order_by(Interview.interview_time.asc())
        )
        result = await self.db.execute(stmt)
        interviews: list[Interview] = list(result.scalars().all())

        logger.debug(
            "用户面试列表查询完成",
            user_id=str(user_id),
            status=status,
            count=len(interviews),
        )
        return interviews

    async def get_upcoming(
        self,
        user_id: UUID,
        days: int = 7,
    ) -> list[Interview]:
        """获取未来 N 天内的即将到来面试。

        筛选条件：状态为 pending/confirmed/arranged，且
        interview_time 在 now ~ now + N 天之间。

        Args:
            user_id: 用户唯一标识。
            days: 向前展望的天数，默认 7 天。

        Returns:
            即将到来的面试列表，按 interview_time 升序排列。
        """
        now: datetime = datetime.now(timezone.utc)
        future: datetime = now + timedelta(days=days)

        stmt = (
            select(Interview)
            .where(
                Interview.user_id == user_id,
                Interview.interview_time.isnot(None),
                Interview.interview_time >= now,
                Interview.interview_time <= future,
                Interview.status.in_([
                    INTERVIEW_STATUS_PENDING,
                    INTERVIEW_STATUS_CONFIRMED,
                    INTERVIEW_STATUS_ARRANGED,
                ]),
            )
            .order_by(Interview.interview_time.asc())
        )
        result = await self.db.execute(stmt)
        interviews: list[Interview] = list(result.scalars().all())

        logger.info(
            "即将到来面试查询完成",
            user_id=str(user_id),
            days=days,
            count=len(interviews),
        )
        return interviews

    # ------------------------------------------------------------------
    # 获取单条 & 更新
    # ------------------------------------------------------------------

    async def get_interview(
        self,
        interview_id: UUID,
        user_id: UUID,
    ) -> Optional[Interview]:
        """获取单条面试记录（含所有权校验）。

        Args:
            interview_id: 面试记录唯一标识。
            user_id: 用户唯一标识（用于权限校验）。

        Returns:
            匹配的 Interview ORM 对象，不存在或不属于当前用户时返回 None。
        """
        stmt = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        interview: Optional[Interview] = result.scalars().first()

        logger.debug(
            "get_interview",
            interview_id=str(interview_id),
            user_id=str(user_id),
            found=interview is not None,
        )
        return interview

    async def update_interview(
        self,
        interview_id: UUID,
        user_id: UUID,
        updates: dict[str, Any],
    ) -> Interview:
        """更新面试记录（含所有权校验）。

        仅对 updates 中提供的字段进行部分更新。

        Args:
            interview_id: 面试记录唯一标识。
            user_id: 用户唯一标识（用于权限校验）。
            updates: 要更新的字段字典。

        Returns:
            更新后的 Interview ORM 对象。

        Raises:
            ValueError: 面试记录不存在或不属于当前用户时抛出。
        """
        if not updates:
            raise ValueError("没有提供任何更新字段")

        # 校验所有权
        stmt_check = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id,
        )
        result = await self.db.execute(stmt_check)
        existing = result.scalars().first()

        if existing is None:
            raise ValueError("面试记录不存在或不属于当前用户")

        # 添加更新时间戳
        updates["updated_at"] = datetime.now(timezone.utc)

        stmt = (
            update(Interview)
            .where(Interview.id == interview_id, Interview.user_id == user_id)
            .values(**updates)
        )
        await self.db.execute(stmt)
        await self.db.commit()

        # 重新获取更新后的记录
        refresh_result = await self.db.execute(stmt_check)
        updated = refresh_result.scalars().first()
        if updated is None:
            raise RuntimeError("更新后无法获取面试记录")

        logger.info(
            "面试记录更新成功",
            interview_id=str(interview_id),
            user_id=str(user_id),
            fields=list(updates.keys()),
        )
        return updated

    # ------------------------------------------------------------------
    # 更新状态
    # ------------------------------------------------------------------

    async def update_status(
        self,
        interview_id: UUID,
        user_id: UUID,
        status: str,
        notes: Optional[str] = None,
    ) -> Interview:
        """更新面试状态。

        更新前校验面试记录属于当前用户（ownership check）。

        Args:
            interview_id: 面试记录唯一标识。
            user_id: 用户唯一标识（用于权限校验）。
            status: 新状态值。
            notes: 可选的备注更新内容。

        Returns:
            更新后的 Interview ORM 对象。

        Raises:
            ValueError: 状态值无效、面试记录不存在或不属于当前用户时抛出。
        """
        if status not in _VALID_STATUSES:
            raise ValueError(
                f"无效的面试状态: {status!r}，允许的值: {sorted(_VALID_STATUSES)}"
            )

        # 校验所有权
        stmt_check = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id,
        )
        result = await self.db.execute(stmt_check)
        interview: Optional[Interview] = result.scalars().first()

        if interview is None:
            raise ValueError("面试记录不存在或不属于当前用户")

        # 更新状态
        update_values: dict[str, Any] = {
            "status": status,
            "updated_at": datetime.now(timezone.utc),
        }
        if notes is not None:
            update_values["notes"] = notes

        stmt = (
            update(Interview)
            .where(Interview.id == interview_id, Interview.user_id == user_id)
            .values(**update_values)
        )
        await self.db.execute(stmt)
        await self.db.commit()

        # 重新获取更新后的记录
        refresh_result = await self.db.execute(stmt_check)
        interview = refresh_result.scalars().first()
        if interview is None:
            raise RuntimeError("更新后无法获取面试记录")

        logger.info(
            "面试状态更新成功",
            interview_id=str(interview_id),
            user_id=str(user_id),
            old_status=interview.status if interview else "unknown",
            new_status=status,
        )
        return interview

    # ------------------------------------------------------------------
    # 删除
    # ------------------------------------------------------------------

    async def delete_interview(
        self,
        interview_id: UUID,
        user_id: UUID,
    ) -> bool:
        """删除面试记录。

        删除前校验面试记录属于当前用户（ownership check）。

        Args:
            interview_id: 面试记录唯一标识。
            user_id: 用户唯一标识（用于权限校验）。

        Returns:
            True 表示删除成功，False 表示未找到匹配记录。

        Raises:
            ValueError: 面试记录不存在或不属于当前用户时抛出。
        """
        # 校验所有权
        stmt_check = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id,
        )
        result = await self.db.execute(stmt_check)
        interview: Optional[Interview] = result.scalars().first()

        if interview is None:
            raise ValueError("面试记录不存在或不属于当前用户")

        stmt = delete(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id,
        )
        del_result = await self.db.execute(stmt)
        await self.db.commit()

        deleted_count: int = del_result.rowcount if del_result.rowcount else 0

        logger.info(
            "面试记录删除完成",
            interview_id=str(interview_id),
            user_id=str(user_id),
            rows_deleted=deleted_count,
        )
        return deleted_count > 0

    # ------------------------------------------------------------------
    # 日历视图
    # ------------------------------------------------------------------

    async def get_calendar_view(
        self,
        user_id: UUID,
        year: int,
        month: int,
    ) -> dict[str, Any]:
        """获取指定月份的日历视图数据。

        查询该月所有有面试的日期，每天返回该日期的面试列表。

        Args:
            user_id: 用户唯一标识。
            year: 年份（如 2026）。
            month: 月份（1-12）。

        Returns:
            字典格式：
            {
                "year": 2026,
                "month": 6,
                "days": [
                    {
                        "date": "2026-06-15",
                        "interviews": [...]
                    },
                    ...
                ]
            }

        Raises:
            ValueError: 月份参数无效时抛出。
        """
        if month < 1 or month > 12:
            raise ValueError(f"无效的月份: {month}，必须在 1-12 之间")

        # 计算该月的起止日期
        from_date: datetime = datetime(year, month, 1, tzinfo=timezone.utc)
        if month == 12:
            to_date = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        else:
            to_date = datetime(year, month + 1, 1, tzinfo=timezone.utc)

        stmt = (
            select(Interview)
            .where(
                Interview.user_id == user_id,
                Interview.interview_time.isnot(None),
                Interview.interview_time >= from_date,
                Interview.interview_time < to_date,
            )
            .order_by(Interview.interview_time.asc())
        )
        result = await self.db.execute(stmt)
        interviews: list[Interview] = list(result.scalars().all())

        # 按日期分组
        days_map: dict[str, list[dict[str, Any]]] = {}
        for iv in interviews:
            if iv.interview_time is None:
                continue
            date_key: str = iv.interview_time.strftime("%Y-%m-%d")
            if date_key not in days_map:
                days_map[date_key] = []
            days_map[date_key].append({
                "id": str(iv.id),
                "job_title": iv.job_title,
                "company": iv.company,
                "interview_time": iv.interview_time.isoformat(),
                "format": iv.format,
                "status": iv.status,
                "link_or_address": iv.link_or_address,
                "contact_person": iv.contact_person,
            })

        # 构建响应
        days_list: list[dict[str, Any]] = [
            {"date": date_str, "interviews": ivs}
            for date_str, ivs in sorted(days_map.items())
        ]

        logger.info(
            "日历视图查询完成",
            user_id=str(user_id),
            year=year,
            month=month,
            days_with_interviews=len(days_list),
            total_interviews=len(interviews),
        )
        return {
            "year": year,
            "month": month,
            "days": days_list,
        }

    # ------------------------------------------------------------------
    # 统计
    # ------------------------------------------------------------------

    async def get_stats(self, user_id: UUID) -> dict[str, Any]:
        """获取用户面试统计数据。

        统计维度：
        - total: 面试总数
        - by_status: 各状态面试数量分布
        - upcoming_count: 即将到来（未来 7 天）的面试数
        - completed_count: 已完成的面试数
        - success_rate: 成功率（completed 中假设 passed 的比例，需外部传入；
                       此处仅返回基础计数，精确成功率由应用层计算）

        Returns:
            统计字典，字段说明：
            - total (int): 面试总数
            - by_status (dict): 状态 -> 数量映射
            - upcoming_count (int): 即将到来的面试数（未来 7 天）
            - completed_count (int): 已完成的面试数

        Example:
            {
                "total": 15,
                "by_status": {
                    "pending": 3,
                    "confirmed": 2,
                    "arranged": 4,
                    "completed": 5,
                    "cancelled": 1
                },
                "upcoming_count": 4,
                "completed_count": 5
            }
        """
        # 总数
        total_stmt = (
            select(func.count())
            .select_from(Interview)
            .where(Interview.user_id == user_id)
        )
        total_result = await self.db.execute(total_stmt)
        total: int = total_result.scalar_one()

        # 按状态分布
        status_stmt = (
            select(Interview.status, func.count())
            .where(Interview.user_id == user_id)
            .group_by(Interview.status)
        )
        status_result = await self.db.execute(status_stmt)
        by_status: dict[str, int] = {
            row[0]: row[1] for row in status_result.fetchall()
        }

        # 即将到来（未来 7 天）
        now: datetime = datetime.now(timezone.utc)
        future: datetime = now + timedelta(days=7)
        upcoming_stmt = (
            select(func.count())
            .select_from(Interview)
            .where(
                Interview.user_id == user_id,
                Interview.interview_time.isnot(None),
                Interview.interview_time >= now,
                Interview.interview_time <= future,
                Interview.status.in_([
                    INTERVIEW_STATUS_PENDING,
                    INTERVIEW_STATUS_CONFIRMED,
                    INTERVIEW_STATUS_ARRANGED,
                ]),
            )
        )
        upcoming_result = await self.db.execute(upcoming_stmt)
        upcoming_count: int = upcoming_result.scalar_one()

        # 已完成
        completed_stmt = (
            select(func.count())
            .select_from(Interview)
            .where(
                Interview.user_id == user_id,
                Interview.status == INTERVIEW_STATUS_COMPLETED,
            )
        )
        completed_result = await self.db.execute(completed_stmt)
        completed_count: int = completed_result.scalar_one()

        stats: dict[str, Any] = {
            "total": total,
            "by_status": by_status,
            "upcoming_count": upcoming_count,
            "completed_count": completed_count,
        }

        logger.info(
            "面试统计查询完成",
            user_id=str(user_id),
            **{k: v for k, v in stats.items() if k != "by_status"},
            statuses=list(by_status.keys()),
        )
        return stats


# ---------------------------------------------------------------------------
# 工厂函数
# ---------------------------------------------------------------------------


def get_interview_service(db: AsyncSession) -> InterviewService:
    """工厂函数：创建 InterviewService 实例。

    通常用于 FastAPI 依赖注入，与 ``get_db`` 配合使用。

    Args:
        db: SQLAlchemy 异步会话。

    Returns:
        InterviewService 实例。

    Example:
        from fastapi import Depends
        from src.infrastructure.database.session import get_db

        @router.get("/interviews")
        async def list_interviews(
            user_id: UUID,
            db: AsyncSession = Depends(get_db),
        ):
            service = get_interview_service(db)
            return await service.get_user_interviews(user_id)
    """
    return InterviewService(db)

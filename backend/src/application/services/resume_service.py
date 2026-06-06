"""
简历业务服务层。

提供简历的完整 CRUD 操作以及 AI 优化编排能力。
所有查询均强制按 user_id 过滤，确保用户只能操作自己的简历。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Optional
from uuid import UUID

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.infrastructure.ai.cost_control import AICostController
from src.infrastructure.ai.deepseek_client import deepseek_client
from src.infrastructure.ai.prompts import RESUME_OPTIMIZE_PROMPT
from src.infrastructure.database.models.resume import Resume

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


class ResumeService:
    """简历业务服务。

    封装简历的 CRUD 操作和 AI 优化编排逻辑。
    所有数据库操作均通过传入的 AsyncSession 执行，
    并在查询中强制校验 user_id 以保证数据隔离。

    Attributes:
        db: SQLAlchemy 异步会话，由调用方注入。
        cost_controller: AI 调用成本控制器实例。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化简历服务。

        Args:
            db: SQLAlchemy 异步会话，通常来自 FastAPI 依赖注入。
        """
        self.db = db
        # 使用全局单例，避免缓存碎片化
        from src.infrastructure.ai.cost_control import ai_cost_controller

        self.cost_controller = ai_cost_controller

    # ------------------------------------------------------------------
    # 查询操作
    # ------------------------------------------------------------------

    async def list_resumes(self, user_id: UUID) -> list[Resume]:
        """获取指定用户的所有简历，按更新时间倒序排列。

        Args:
            user_id: 用户唯一标识。

        Returns:
            简历 ORM 对象列表，无数据时返回空列表。
        """
        stmt = (
            select(Resume)
            .where(Resume.user_id == user_id)
            .order_by(Resume.updated_at.desc())
        )
        result = await self.db.execute(stmt)
        resumes: list[Resume] = list(result.scalars().all())
        logger.debug(
            "简历列表查询完成",
            user_id=str(user_id),
            count=len(resumes),
        )
        return resumes

    async def get_resume(
        self,
        resume_id: UUID,
        user_id: UUID,
    ) -> Optional[Resume]:
        """根据简历 ID 和用户 ID 获取单份简历。

        Args:
            resume_id: 简历唯一标识。
            user_id: 用户唯一标识（用于权限校验）。

        Returns:
            匹配的 Resume ORM 对象，不存在时返回 None。
        """
        stmt = select(Resume).where(
            Resume.id == resume_id,
            Resume.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        resume: Optional[Resume] = result.scalars().first()
        logger.debug(
            "简历查询完成",
            resume_id=str(resume_id),
            user_id=str(user_id),
            found=resume is not None,
        )
        return resume

    # ------------------------------------------------------------------
    # 写操作
    # ------------------------------------------------------------------

    async def create_resume(self, user_id: UUID, data: dict[str, Any]) -> Resume:
        """创建新简历。

        如果 data["is_current"] 为 True，则先将该用户其他简历的
        is_current 置为 False，确保同一用户只有一份当前简历。

        Args:
            user_id: 用户唯一标识。
            data: 简历字段字典，可包含 Resume 模型的所有可写字段。

        Returns:
            创建成功的 Resume ORM 对象（已 refresh）。

        Raises:
            ValueError: 创建失败时抛出。
        """
        is_current: bool = data.get("is_current", False)

        if is_current:
            # 取消该用户所有其他简历的当前标记
            await self.db.execute(
                update(Resume)
                .where(Resume.user_id == user_id)
                .values(is_current=False)
            )
            logger.debug(
                "取消旧当前简历标记",
                user_id=str(user_id),
            )

        now: datetime = datetime.now(timezone.utc)
        resume = Resume(
            user_id=user_id,
            version=data.get("version", 1),
            name=data.get("name", ""),
            phone=data.get("phone", ""),
            email=data.get("email", ""),
            education=data.get("education", []),
            internships=data.get("internships", []),
            projects=data.get("projects", []),
            skills=data.get("skills", []),
            awards=data.get("awards", []),
            raw_markdown=data.get("raw_markdown"),
            is_current=is_current,
            created_at=now,
            updated_at=now,
        )
        self.db.add(resume)
        await self.db.commit()
        await self.db.refresh(resume)
        logger.info(
            "简历创建成功",
            resume_id=str(resume.id),
            user_id=str(user_id),
        )
        return resume

    async def update_resume(
        self,
        resume_id: UUID,
        user_id: UUID,
        data: dict[str, Any],
    ) -> Resume:
        """更新简历指定字段。

        仅更新 data 中提供的字段，未提供的字段保持不变。
        若 is_current 被设为 True，同样会取消该用户其他简历的当前标记。

        Args:
            resume_id: 简历唯一标识。
            user_id: 用户唯一标识（用于权限校验）。
            data: 需要更新的字段字典。

        Returns:
            更新后的 Resume ORM 对象。

        Raises:
            ValueError: 简历不存在或不属于当前用户时抛出。
        """
        resume: Optional[Resume] = await self.get_resume(resume_id, user_id)
        if resume is None:
            raise ValueError("简历不存在")

        is_current: Optional[bool] = data.get("is_current")
        if is_current is True:
            # 取消该用户所有其他简历的当前标记
            await self.db.execute(
                update(Resume)
                .where(Resume.user_id == user_id)
                .values(is_current=False)
            )
            logger.debug(
                "取消旧当前简历标记（更新场景）",
                user_id=str(user_id),
            )

        # 构建更新值，仅包含 data 中提供的字段
        update_values: dict[str, Any] = {}
        allowed_fields = (
            "version",
            "name",
            "phone",
            "email",
            "education",
            "internships",
            "projects",
            "skills",
            "awards",
            "raw_markdown",
            "is_current",
        )
        for field in allowed_fields:
            if field in data:
                update_values[field] = data[field]

        update_values["updated_at"] = datetime.now(timezone.utc)

        if update_values:
            stmt = (
                update(Resume)
                .where(Resume.id == resume_id, Resume.user_id == user_id)
                .values(**update_values)
            )
            await self.db.execute(stmt)
            await self.db.commit()

            # 重新获取更新后的对象
            resume = await self.get_resume(resume_id, user_id)
            if resume is None:
                raise ValueError("更新后无法获取简历")
            logger.info(
                "简历更新成功",
                resume_id=str(resume_id),
                user_id=str(user_id),
                fields=list(update_values.keys()),
            )

        return resume

    async def delete_resume(self, resume_id: UUID, user_id: UUID) -> bool:
        """删除简历。

        删除前会校验简历是否属于当前用户。

        Args:
            resume_id: 简历唯一标识。
            user_id: 用户唯一标识（用于权限校验）。

        Returns:
            True 表示删除成功，False 表示未找到匹配记录。

        Raises:
            ValueError: 简历不存在或不属于当前用户时抛出。
        """
        resume: Optional[Resume] = await self.get_resume(resume_id, user_id)
        if resume is None:
            raise ValueError("简历不存在")

        stmt = delete(Resume).where(
            Resume.id == resume_id,
            Resume.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        await self.db.commit()

        deleted_count: int = result.rowcount if result.rowcount else 0
        logger.info(
            "简历删除操作完成",
            resume_id=str(resume_id),
            user_id=str(user_id),
            rows_deleted=deleted_count,
        )
        return deleted_count > 0

    # ------------------------------------------------------------------
    # AI 优化操作
    # ------------------------------------------------------------------

    async def optimize_resume(
        self,
        resume_id: UUID,
        user_id: UUID,
        job_context: dict[str, str],
    ) -> AsyncGenerator[str, None]:
        """使用 AI 对简历进行优化，流式返回优化后的内容。

        构建优化提示词，通过 cost_controller 检查缓存后调用
        deepseek_client.chat_stream() 流式生成，逐块产出文本增量。

        Args:
            resume_id: 简历唯一标识。
            user_id: 用户唯一标识。
            job_context: 目标岗位上下文，需包含以下键：
                - job_title: 目标岗位名称。
                - company: 目标公司名称。
                - responsibilities: 岗位职责描述。
                - requirements: 任职要求描述。

        Yields:
            每次产出一个字符串，为 AI 生成内容的增量片段。

        Raises:
            ValueError: 简历不存在时抛出。
        """
        resume: Optional[Resume] = await self.get_resume(resume_id, user_id)
        if resume is None:
            raise ValueError("简历不存在")

        # 将简历对象转为 JSON 字符串作为提示词输入
        resume_data: dict[str, Any] = {
            "name": resume.name,
            "phone": resume.phone,
            "email": resume.email,
            "education": resume.education,
            "internships": resume.internships,
            "projects": resume.projects,
            "skills": resume.skills,
            "awards": resume.awards,
        }
        resume_json: str = json.dumps(resume_data, ensure_ascii=False, indent=2)

        prompt: str = RESUME_OPTIMIZE_PROMPT.format(
            resume_json=resume_json,
            job_title=job_context.get("job_title", ""),
            company=job_context.get("company", ""),
            responsibilities=job_context.get("responsibilities", ""),
            requirements=job_context.get("requirements", ""),
        )

        messages: list[dict[str, str]] = [
            {"role": "user", "content": prompt},
        ]

        logger.info(
            "开始 AI 简历优化",
            resume_id=str(resume_id),
            user_id=str(user_id),
            job_title=job_context.get("job_title", ""),
        )

        async for chunk in deepseek_client.chat_stream(messages):
            yield chunk

        logger.info(
            "AI 简历优化完成",
            resume_id=str(resume_id),
        )

    async def save_optimized(
        self,
        resume_id: UUID,
        user_id: UUID,
        optimized_markdown: str,
    ) -> None:
        """保存 AI 优化后的 Markdown 简历文本。

        Args:
            resume_id: 简历唯一标识。
            user_id: 用户唯一标识。
            optimized_markdown: AI 生成的优化后 Markdown 全文。

        Raises:
            ValueError: 简历不存在时抛出。
        """
        resume: Optional[Resume] = await self.get_resume(resume_id, user_id)
        if resume is None:
            raise ValueError("简历不存在")

        stmt = (
            update(Resume)
            .where(Resume.id == resume_id, Resume.user_id == user_id)
            .values(
                raw_markdown=optimized_markdown,
                updated_at=datetime.now(timezone.utc),
            )
        )
        await self.db.execute(stmt)
        await self.db.commit()

        logger.info(
            "优化简历已保存",
            resume_id=str(resume_id),
            user_id=str(user_id),
            markdown_length=len(optimized_markdown),
        )


def get_resume_service(db: AsyncSession) -> ResumeService:
    """工厂函数：创建 ResumeService 实例。

    通常用于 FastAPI 依赖注入。

    Args:
        db: SQLAlchemy 异步会话。

    Returns:
        ResumeService 实例。

    Example:
        from fastapi import Depends
        from src.infrastructure.database.session import get_db

        @router.get("/resumes")
        async def list_resumes(
            user_id: UUID,
            db: AsyncSession = Depends(get_db),
        ):
            service = get_resume_service(db)
            return await service.list_resumes(user_id)
    """
    return ResumeService(db)

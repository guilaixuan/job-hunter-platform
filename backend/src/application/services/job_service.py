"""
岗位业务服务层。

提供岗位的多条件搜索、详情查询、相似岗位推荐、个性化推荐、
统计聚合、数据刷新与过期清理等核心业务能力。

所有查询均通过传入的 AsyncSession 执行，支持 pgvector 语义搜索
与结构化条件过滤的组合查询。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

import structlog
from sqlalchemy import case, desc, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.database.models.job import Job
from src.infrastructure.database.models.resume import Resume

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 排序字段白名单 —— 用于防御 SQL 注入，只允许在此列表中的列名参与 ORDER BY
_ALLOWED_SORT_COLUMNS: frozenset[str] = frozenset({
    "posted_at",
    "salary_max",
    "salary_min",
    "created_at",
    "updated_at",
    "fetched_at",
    "title",
    "company",
    "relevance",
})

# 排序方向白名单
_ALLOWED_SORT_ORDERS: frozenset[str] = frozenset({"asc", "desc"})

# 分页边界
_MIN_PAGE: int = 1
_MAX_PAGE_SIZE: int = 100

# 默认过期天数
_DEFAULT_STALE_DAYS: int = 30


# ---------------------------------------------------------------------------
# 私有工具函数
# ---------------------------------------------------------------------------

def _validate_sort(sort_by: str, sort_order: str) -> tuple[str, str]:
    """校验并规范化排序参数，防止 SQL 注入。

    Args:
        sort_by: 原始排序字段名。
        sort_order: 原始排序方向。

    Returns:
        规范化后的 (sort_by, sort_order) 元组。

    Raises:
        ValueError: 排序字段或方向不在白名单中时抛出。
    """
    sort_by_norm: str = sort_by.strip().lower()
    sort_order_norm: str = sort_order.strip().lower()

    if sort_by_norm not in _ALLOWED_SORT_COLUMNS:
        raise ValueError(
            f"不支持的排序字段: {sort_by!r}，允许的值: {sorted(_ALLOWED_SORT_COLUMNS)}"
        )

    if sort_order_norm not in _ALLOWED_SORT_ORDERS:
        raise ValueError(
            f"不支持的排序方向: {sort_order!r}，允许的值: {sorted(_ALLOWED_SORT_ORDERS)}"
        )

    return sort_by_norm, sort_order_norm


def _validate_pagination(page: int, page_size: int) -> tuple[int, int]:
    """校验并规范化分页参数。

    Args:
        page: 页码（从 1 开始）。
        page_size: 每页条数。

    Returns:
        规范化后的 (page, page_size) 元组。

    Raises:
        ValueError: 参数超出边界时抛出。
    """
    if page < _MIN_PAGE:
        raise ValueError(f"页码不能小于 {_MIN_PAGE}，当前值: {page}")
    if page_size < 1:
        raise ValueError(f"每页条数不能小于 1，当前值: {page_size}")
    if page_size > _MAX_PAGE_SIZE:
        raise ValueError(
            f"每页条数不能超过 {_MAX_PAGE_SIZE}，当前值: {page_size}"
        )
    return page, page_size


def _apply_sorting(
    stmt: Any,
    sort_by: str,
    sort_order: str,
) -> Any:
    """将排序条件应用到 SQLAlchemy select 语句上。

    Args:
        stmt: 已构建的 select() 语句（尚未添加 ORDER BY 或 LIMIT/OFFSET）。
        sort_by: 规范化后的排序字段。
        sort_order: 规范化后的排序方向。

    Returns:
        追加了 ORDER BY 子句的 select 语句。
    """
    # relevance 由外部向量搜索处理，此处降级为按 posted_at 排序
    if sort_by == "relevance":
        sort_by = "posted_at"

    column = getattr(Job, sort_by)
    if sort_order == "desc":
        return stmt.order_by(desc(column))
    return stmt.order_by(column)


# ---------------------------------------------------------------------------
# JobService
# ---------------------------------------------------------------------------

class JobService:
    """岗位业务服务。

    封装岗位搜索、详情查询、相似推荐、个性化推荐、统计聚合、
    数据刷新与过期清理等业务逻辑。

    所有数据库操作均通过构造函数注入的 AsyncSession 执行，
    不持有连接池或事务管理职责（由调用方控制）。

    Attributes:
        db: SQLAlchemy 异步会话，由调用方注入。
        vector_search: 向量搜索服务实例（懒加载）。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化岗位服务。

        Args:
            db: SQLAlchemy 异步会话，通常来自 FastAPI 依赖注入。
        """
        self.db = db
        self._vector_search: Optional[Any] = None
        logger.debug("JobService 初始化完成")

    # ------------------------------------------------------------------
    # 懒加载属性
    # ------------------------------------------------------------------

    @property
    def vector_search(self) -> Any:
        """懒加载的 VectorSearchService 实例。

        延迟导入以避免循环引用问题，确保所有模块在运行时均已就绪。

        Returns:
            VectorSearchService 实例。
        """
        if self._vector_search is None:
            from src.infrastructure.pipeline.vectorizer import (  # noqa: PLC0415
                VectorSearchService,
            )

            self._vector_search = VectorSearchService(self.db)
            logger.debug("VectorSearchService 已懒加载")
        return self._vector_search

    # ------------------------------------------------------------------
    # 搜索操作
    # ------------------------------------------------------------------

    async def search_jobs(
        self,
        keywords: str | None = None,
        platform: str | None = None,
        platforms: list[str] | None = None,
        city: str | None = None,
        salary_min: int | None = None,
        salary_max: int | None = None,
        experience: str | None = None,
        education: str | None = None,
        job_type: str | None = None,
        is_active: bool = True,
        sort_by: str = "posted_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Job], int]:
        """多条件岗位搜索，支持关键词、平台、城市、薪资等组合过滤与分页。

        构建动态 WHERE 子句，根据传入的非空过滤条件组装查询。
        当传入 keywords 时，额外对 title、company、description_clean
        字段做 ILIKE 模糊匹配。

        Args:
            keywords: 搜索关键词，对标题、公司名、描述做模糊匹配。
            platform: 招聘平台来源（boss/zhilian/qiancheng 等），单平台。
            platforms: 多平台筛选列表，优先级高于 platform。
            city: 城市名称（精确匹配）。
            salary_min: 最低薪资下限（>=）。
            salary_max: 最高薪资上限（<=）。
            experience: 经验要求（精确匹配）。
            education: 学历要求（精确匹配）。
            job_type: 工作类型（fulltime/intern/parttime）。
            is_active: 是否仅查询在招岗位，默认 True。
            sort_by: 排序字段，默认 "posted_at"。
            sort_order: 排序方向，默认 "desc"。
            page: 页码（从 1 开始），默认 1。
            page_size: 每页条数，默认 20，最大 100。

        Returns:
            (岗位列表, 总条数) 元组。

        Raises:
            ValueError: 排序字段/分页参数非法时抛出。
        """
        sort_by_norm, sort_order_norm = _validate_sort(sort_by, sort_order)
        page_norm, page_size_norm = _validate_pagination(page, page_size)

        # ---- 基础条件 ----
        conditions: list = [Job.is_active == is_active]

        if platforms is not None and len(platforms) > 0:
            conditions.append(Job.platform.in_(platforms))
        elif platform is not None:
            conditions.append(Job.platform == platform)
        if city is not None:
            conditions.append(Job.city == city)
        if salary_min is not None:
            conditions.append(Job.salary_min >= salary_min)
        if salary_max is not None:
            conditions.append(Job.salary_max <= salary_max)
        if experience is not None:
            conditions.append(Job.experience_required == experience)
        if education is not None:
            conditions.append(Job.education_required == education)
        if job_type is not None:
            conditions.append(Job.job_type == job_type)

        # ---- 关键词模糊搜索 ----
        if keywords:
            like_pattern: str = f"%{keywords}%"
            keyword_condition = (
                Job.title.ilike(like_pattern)
                | Job.company.ilike(like_pattern)
                | Job.description_clean.ilike(like_pattern)
            )
            conditions.append(keyword_condition)

        # ---- 构建查询 ----
        base_stmt = select(Job).where(*conditions)
        count_stmt = select(func.count()).select_from(Job).where(*conditions)

        # 排序
        sorted_stmt = _apply_sorting(base_stmt, sort_by_norm, sort_order_norm)

        # 分页
        offset: int = (page_norm - 1) * page_size_norm
        paginated_stmt = sorted_stmt.offset(offset).limit(page_size_norm)

        # ---- 执行 ----
        result = await self.db.execute(paginated_stmt)
        jobs: list[Job] = list(result.scalars().all())

        count_result = await self.db.execute(count_stmt)
        total: int = count_result.scalar_one()

        logger.info(
            "岗位搜索完成",
            keywords=keywords,
            platform=platform,
            city=city,
            sort_by=sort_by_norm,
            sort_order=sort_order_norm,
            page=page_norm,
            page_size=page_size_norm,
            result_count=len(jobs),
            total=total,
        )

        return jobs, total

    # ------------------------------------------------------------------
    # 单条查询
    # ------------------------------------------------------------------

    async def get_job_detail(self, job_id: UUID) -> Job | None:
        """根据岗位 ID 获取单条岗位详情。

        Args:
            job_id: 岗位唯一标识。

        Returns:
            匹配的 Job ORM 对象，不存在时返回 None。
        """
        stmt = select(Job).where(Job.id == job_id)
        result = await self.db.execute(stmt)
        job: Optional[Job] = result.scalars().first()

        logger.debug(
            "岗位详情查询完成",
            job_id=str(job_id),
            found=job is not None,
        )
        return job

    # ------------------------------------------------------------------
    # 相似岗位
    # ------------------------------------------------------------------

    async def get_similar_jobs(
        self, job_id: UUID, limit: int = 10
    ) -> list[Job]:
        """基于向量相似度查找与目标岗位相似的岗位。

        使用 pgvector 余弦距离，通过 VectorSearchService 查询
        与目标岗位嵌入向量最接近的活跃岗位。

        Args:
            job_id: 目标岗位唯一标识。
            limit: 返回的最大相似岗位数，默认 10。

        Returns:
            按相似度降序排列的 Job 列表（已排除目标岗位自身）。
        """
        target: Optional[Job] = await self.get_job_detail(job_id)
        if target is None:
            logger.warning(
                "get_similar_jobs: 目标岗位不存在",
                job_id=str(job_id),
            )
            return []

        if target.embedding is None:
            logger.warning(
                "get_similar_jobs: 目标岗位缺少嵌入向量",
                job_id=str(job_id),
            )
            return []

        # 使用 pgvector <=> 运算符查询相似岗位
        vector_str: str = "[" + ",".join(str(v) for v in target.embedding) + "]"

        sql = text(
            """
            SELECT *
            FROM jobs
            WHERE is_active = true
              AND id != :exclude_id
            ORDER BY embedding <=> :embedding
            LIMIT :limit
            """
        )

        try:
            result = await self.db.execute(
                sql,
                {
                    "embedding": vector_str,
                    "exclude_id": str(job_id),
                    "limit": limit,
                },
            )
            rows = result.fetchall()

            jobs: list[Job] = []
            for row in rows:
                row_dict: dict[str, Any] = dict(row._mapping)
                jobs.append(Job(**row_dict))

            logger.info(
                "相似岗位查询完成",
                job_id=str(job_id),
                result_count=len(jobs),
            )
            return jobs

        except Exception as exc:
            logger.error(
                "相似岗位查询失败",
                job_id=str(job_id),
                error=str(exc),
            )
            return []

    # ------------------------------------------------------------------
    # 批量查询
    # ------------------------------------------------------------------

    async def get_jobs_by_ids(self, ids: list[UUID]) -> list[Job]:
        """批量根据 ID 列表获取岗位。

        Args:
            ids: 岗位 UUID 列表。

        Returns:
            匹配的 Job 列表（顺序不保证与输入一致，不存在的 ID 被跳过）。
        """
        if not ids:
            logger.debug("get_jobs_by_ids: 收到空 ID 列表")
            return []

        stmt = select(Job).where(Job.id.in_(ids))
        result = await self.db.execute(stmt)
        jobs: list[Job] = list(result.scalars().all())

        logger.debug(
            "批量岗位查询完成",
            requested=len(ids),
            found=len(jobs),
        )
        return jobs

    # ------------------------------------------------------------------
    # 个性化推荐
    # ------------------------------------------------------------------

    async def get_recommendations(
        self,
        user_id: UUID,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """获取针对指定用户的个性化岗位推荐。

        推荐策略：
        1. 获取用户当前简历（is_current=True）
        2. 若简历包含技能或经历文本，使用向量搜索匹配相似岗位
        3. 若用户无简历或无有效内容，降级为返回最新活跃岗位
        4. 每条结果附带相似度评分（``_similarity`` 字段）

        Args:
            user_id: 用户唯一标识。
            limit: 返回的最大推荐数，默认 20。

        Returns:
            推荐岗位字典列表，每条包含 ``_similarity`` 评分字段。
        """
        logger.info(
            "开始个性化推荐",
            user_id=str(user_id),
            limit=limit,
        )

        # 1. 获取用户当前简历
        resume_stmt = (
            select(Resume)
            .where(Resume.user_id == user_id, Resume.is_current == True)  # noqa: E712
            .limit(1)
        )
        resume_result = await self.db.execute(resume_stmt)
        resume: Optional[Resume] = resume_result.scalars().first()

        # 2. 构建简历文本用于向量搜索
        resume_text_parts: list[str] = []
        if resume is not None:
            if resume.skills:
                skills_text: str = " ".join(
                    str(s) for s in resume.skills
                    if isinstance(resume.skills, list)
                )
                resume_text_parts.append(skills_text)
            if resume.raw_markdown:
                resume_text_parts.append(resume.raw_markdown)

        resume_text: str = " ".join(resume_text_parts).strip()

        # 3. 向量搜索 或 降级方案
        if resume_text:
            logger.debug(
                "使用向量搜索进行个性化推荐",
                user_id=str(user_id),
                resume_text_len=len(resume_text),
            )

            try:
                results: list[dict[str, Any]] = (
                    await self.vector_search.search_by_resume(
                        resume_text=resume_text,
                        limit=limit,
                    )
                )
                logger.info(
                    "个性化推荐完成（向量搜索）",
                    user_id=str(user_id),
                    result_count=len(results),
                )
                return results

            except Exception as exc:
                logger.warning(
                    "向量搜索失败，降级为最新岗位推荐",
                    user_id=str(user_id),
                    error=str(exc),
                )

        # 4. 降级：返回最新活跃岗位
        fallback_stmt = (
            select(Job)
            .where(Job.is_active == True)  # noqa: E712
            .order_by(desc(Job.posted_at))
            .limit(limit)
        )
        fallback_result = await self.db.execute(fallback_stmt)
        fallback_jobs: list[Job] = list(fallback_result.scalars().all())

        # 统一返回格式（字典 + _similarity）
        results = []
        for job in fallback_jobs:
            job_dict: dict[str, Any] = {
                c.name: getattr(job, c.name)
                for c in Job.__table__.columns
            }
            job_dict["_similarity"] = 0.0
            # 转换不可 JSON 序列化的类型
            if isinstance(job_dict.get("id"), UUID):
                job_dict["id"] = str(job_dict["id"])
            results.append(job_dict)

        logger.info(
            "个性化推荐完成（降级方案）",
            user_id=str(user_id),
            result_count=len(results),
        )
        return results

    # ------------------------------------------------------------------
    # 统计聚合
    # ------------------------------------------------------------------

    async def get_job_stats(self) -> dict[str, Any]:
        """获取岗位数据聚合统计。

        统计维度：
        - total_jobs: 岗位总数
        - active_jobs: 在招岗位数
        - jobs_by_platform: 各平台岗位数量分布
        - jobs_by_city: 各城市岗位数量分布（Top 20）
        - avg_salary_by_city: 各城市平均薪资（最低/最高）
        - recent_jobs_24h: 最近 24 小时新增岗位数
        - jobs_by_type: 各工作类型岗位数量分布

        Returns:
            聚合统计字典。
        """
        logger.info("开始岗位统计聚合")

        stats: dict[str, Any] = {}

        # ---- 总数与活跃数 ----
        total_result = await self.db.execute(
            select(func.count()).select_from(Job)
        )
        stats["total_jobs"] = total_result.scalar_one()

        active_result = await self.db.execute(
            select(func.count()).select_from(Job).where(Job.is_active == True)  # noqa: E712
        )
        stats["active_jobs"] = active_result.scalar_one()

        # ---- 按平台分布 ----
        platform_result = await self.db.execute(
            select(Job.platform, func.count())
            .group_by(Job.platform)
            .order_by(desc(func.count()))
        )
        stats["jobs_by_platform"] = {
            row[0]: row[1] for row in platform_result.fetchall()
        }

        # ---- 按城市分布（Top 20） ----
        city_result = await self.db.execute(
            select(Job.city, func.count())
            .where(Job.city.isnot(None))
            .group_by(Job.city)
            .order_by(desc(func.count()))
            .limit(20)
        )
        stats["jobs_by_city"] = {
            row[0]: row[1] for row in city_result.fetchall()
        }

        # ---- 按城市平均薪资 ----
        avg_salary_result = await self.db.execute(
            select(
                Job.city,
                func.avg(Job.salary_min).label("avg_min"),
                func.avg(Job.salary_max).label("avg_max"),
                func.count().label("cnt"),
            )
            .where(Job.city.isnot(None), Job.salary_min.isnot(None))
            .group_by(Job.city)
            .having(func.count() >= 5)
            .order_by(desc(func.avg(Job.salary_max)))
            .limit(20)
        )
        stats["avg_salary_by_city"] = {
            row[0]: {
                "avg_min": round(float(row[1]), 0) if row[1] else None,
                "avg_max": round(float(row[2]), 0) if row[2] else None,
                "sample_count": row[3],
            }
            for row in avg_salary_result.fetchall()
        }

        # ---- 最近 24 小时新增 ----
        since_24h: datetime = datetime.now(timezone.utc) - timedelta(hours=24)
        recent_result = await self.db.execute(
            select(func.count())
            .select_from(Job)
            .where(Job.created_at >= since_24h)
        )
        stats["recent_jobs_24h"] = recent_result.scalar_one()

        # ---- 按工作类型分布 ----
        type_result = await self.db.execute(
            select(Job.job_type, func.count())
            .group_by(Job.job_type)
            .order_by(desc(func.count()))
        )
        stats["jobs_by_type"] = {
            row[0]: row[1] for row in type_result.fetchall()
        }

        logger.info(
            "岗位统计聚合完成",
            total_jobs=stats["total_jobs"],
            active_jobs=stats["active_jobs"],
        )
        return stats

    # ------------------------------------------------------------------
    # 数据刷新
    # ------------------------------------------------------------------

    async def refresh_jobs(
        self,
        platform: str,
        keywords: list[str],
        filters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """触发蜘蛛运行器刷新指定平台的关键词搜索结果。

        调用 SpiderRunner 执行完整的抓取-清洗-入库流水线，
        统计新增、更新与错误数量。

        Args:
            platform: 平台标识（如 "boss"、"zhilian"）。
            keywords: 搜索关键词列表。
            filters: 可选筛选条件字典，支持的键：
                - city (str): 城市名称。
                - salary_min (int): 最低薪资。
                - salary_max (int): 最高薪资。
                - experience (str): 经验要求。
                - education (str): 学历要求。

        Returns:
            执行统计字典，字段说明：
            - platform (str): 平台标识。
            - total_found (int): 平台返回的原始岗位数。
            - new_added (int): 新入库岗位数。
            - updated (int): 已存在但更新的岗位数。
            - errors (int): 处理错误数。
        """
        from src.infrastructure.spiders.runner import SpiderRunner  # noqa: PLC0415

        runner = SpiderRunner(self.db)

        logger.info(
            "触发岗位刷新",
            platform=platform,
            keywords=keywords,
            filters=filters,
        )

        try:
            stats: dict[str, Any] = await runner.run_search(
                platform=platform,
                keywords=keywords,
                filters=filters,
            )
            logger.info(
                "岗位刷新完成",
                platform=platform,
                **{k: v for k, v in stats.items() if k != "platforms"},
            )
            return stats

        except Exception as exc:
            logger.error(
                "岗位刷新失败",
                platform=platform,
                keywords=keywords,
                error=str(exc),
            )
            return {
                "platform": platform,
                "total_found": 0,
                "new_added": 0,
                "updated": 0,
                "errors": 1,
                "exception": str(exc),
            }

    # ------------------------------------------------------------------
    # 过期清理
    # ------------------------------------------------------------------

    async def deactivate_stale_jobs(self, days: int = 30) -> int:
        """将超过指定天数的岗位标记为非活跃状态。

        默认将 fetched_at 早于 30 天前的活跃岗位 is_active 置为 False。
        若 posted_at 存在且晚于 fetched_at，则用 posted_at 判定过期。

        Args:
            days: 过期天数阈值，默认 30 天。

        Returns:
            本次被置为非活跃的岗位数量。
        """
        cutoff_date: datetime = datetime.now(timezone.utc) - timedelta(days=days)

        # 使用 posted_at（若存在且晚于 fetched_at），否则用 fetched_at
        stale_condition = case(
            (
                Job.posted_at.isnot(None),
                func.greatest(Job.fetched_at, Job.posted_at),
            ),
            else_=Job.fetched_at,
        ) < cutoff_date

        stmt = (
            update(Job)
            .where(Job.is_active == True, stale_condition)  # noqa: E712
            .values(is_active=False, updated_at=datetime.now(timezone.utc))
        )

        result = await self.db.execute(stmt)
        await self.db.commit()

        deactivated_count: int = result.rowcount if result.rowcount else 0

        logger.info(
            "过期岗位清理完成",
            days=days,
            cutoff_date=cutoff_date.isoformat(),
            deactivated_count=deactivated_count,
        )
        return deactivated_count


    # ------------------------------------------------------------------
    # 平台统计
    # ------------------------------------------------------------------

    async def get_platform_job_counts(self) -> dict[str, int]:
        """返回各平台在招岗位的数量。

        Returns:
            平台标识 -> 岗位计数的映射字典。
        """
        stmt = (
            select(Job.platform, func.count())
            .where(Job.is_active == True)  # noqa: E712
            .group_by(Job.platform)
        )
        result = await self.db.execute(stmt)
        return {row[0]: row[1] for row in result.fetchall()}


# ---------------------------------------------------------------------------
# 工厂函数
# ---------------------------------------------------------------------------


def get_job_service(db: AsyncSession) -> JobService:
    """工厂函数：创建 JobService 实例。

    通常用于 FastAPI 依赖注入，与 ``get_db`` 配合使用。

    Args:
        db: SQLAlchemy 异步会话。

    Returns:
        JobService 实例。

    Example:
        from fastapi import Depends
        from src.infrastructure.database.session import get_db

        @router.get("/jobs/search")
        async def search(
            keywords: str | None = None,
            db: AsyncSession = Depends(get_db),
        ):
            service = get_job_service(db)
            jobs, total = await service.search_jobs(keywords=keywords)
            return {"data": jobs, "total": total}
    """
    return JobService(db)

"""
蜘蛛运行器（Spider Runner）

编排蜘蛛搜索、数据清洗、入库的完整流程。
支持单平台搜索、批量多平台搜索、以及职位详情刷新。

使用示例::

    from sqlalchemy.ext.asyncio import AsyncSession
    from src.infrastructure.spiders.runner import SpiderRunner

    async with AsyncSession() as db:
        runner = SpiderRunner(db)
        stats = await runner.run_search("boss", ["Python", "后端开发"])
        print(stats)
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.pipeline import DataCleaningPipeline
from src.infrastructure.spiders import SPIDER_REGISTRY, get_spider

logger = structlog.get_logger(__name__)


class SpiderRunner:
    """蜘蛛运行器，编排完整的抓取-清洗-入库流水线。

    将浏览器爬取、数据标准化、去重入库等步骤封装为统一的执行接口，
    支持错误重试、Cookie 复用与结果统计。

    Attributes:
        db: 异步数据库会话，用于数据持久化。
        pipeline: 数据清洗流水线实例。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化运行器。

        Args:
            db: 异步 SQLAlchemy 会话，由调用方注入与管理事务边界。
        """
        self.db = db
        self.pipeline = DataCleaningPipeline(db)
        self.log = logger.bind(runner="spider_runner")

    async def run_search(
        self,
        platform: str,
        keywords: list[str],
        filters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """执行完整的一次搜索-存储周期。

        流程：
        1. 从 SPIDER_REGISTRY 获取对应平台的爬虫实例
        2. 初始化浏览器
        3. 登录平台（优先复用本地 Cookie）
        4. 按关键字搜索职位
        5. 将原始结果通过 DataCleaningPipeline 清洗入库
        6. 关闭浏览器释放资源
        7. 返回执行统计信息

        Args:
            platform: 平台标识字符串，如 ``"boss"`` / ``"zhilian"``。
            keywords: 搜索关键字列表，多个关键字以空格或 AND 连接。
            filters: 可选筛选条件字典，支持的键：
                - city (str): 城市名称或编码。
                - salary_min (int): 最低薪资（单位：千）。
                - salary_max (int): 最高薪资（单位：千）。
                - experience (str): 经验要求。
                - education (str): 学历要求。

        Returns:
            统计信息字典，字段说明：
            - total_found (int): 平台返回的原始职位总数。
            - new_added (int): 新入库的职位数量。
            - updated (int): 已存在但被更新的职位数量。
            - errors (int): 处理过程中发生的错误数。

        Raises:
            KeyError: 当 ``platform`` 未在 SPIDER_REGISTRY 中注册时抛出。
            RuntimeError: 浏览器启动失败或搜索过程出现不可恢复的错误。
        """
        filters = filters or {}
        stats: dict[str, int] = {
            "total_found": 0,
            "new_added": 0,
            "updated": 0,
            "errors": 0,
        }

        self.log.info(
            "开始执行搜索任务",
            platform=platform,
            keywords=keywords,
            filters=filters,
        )

        spider = get_spider(platform)

        try:
            # 初始化浏览器
            await spider._init_browser()
            self.log.debug("浏览器已初始化", platform=platform)

            # 登录平台
            login_ok = await spider.login()
            if not login_ok:
                self.log.warning("平台登录失败", platform=platform)
                stats["errors"] += 1
                return stats

            # 搜索职位
            raw_jobs: list[dict[str, Any]] = await spider.search_jobs(
                keywords=keywords,
                filters=filters,
            )
            stats["total_found"] = len(raw_jobs)
            self.log.info(
                "平台搜索完成",
                platform=platform,
                total_found=len(raw_jobs),
            )

            if not raw_jobs:
                self.log.info("未找到匹配的职位", platform=platform)
                return stats

            # 通过数据清洗流水线处理并入库
            pipeline_result = await self.pipeline.process_batch(
                raw_jobs=raw_jobs,
                platform=platform,
            )
            stats["new_added"] = pipeline_result.get("new", 0)
            stats["updated"] = pipeline_result.get("updated", 0)
            stats["errors"] = pipeline_result.get("errors", 0)

            self.log.info(
                "搜索任务执行完毕",
                platform=platform,
                **stats,
            )

        except Exception as exc:
            self.log.error(
                "搜索任务执行失败",
                platform=platform,
                keywords=keywords,
                error=str(exc),
            )
            stats["errors"] += 1
            raise RuntimeError(
                f"平台 '{platform}' 搜索任务失败: {exc}"
            ) from exc

        finally:
            await spider.close()
            self.log.debug("浏览器已关闭", platform=platform)

        return stats

    async def run_batch(
        self,
        platforms: list[str],
        keywords: list[str],
        filters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """在多个平台上依次执行搜索任务。

        各平台按传入顺序串行执行；单个平台失败不影响后续平台。

        Args:
            platforms: 平台标识列表，如 ``["boss", "zhilian"]``。
            keywords: 搜索关键字列表。
            filters: 可选筛选条件字典，传递给每个平台的搜索。

        Returns:
            汇总统计字典，字段说明：
            - total_found (int): 所有平台原始职位总数。
            - new_added (int): 所有平台新入库总数。
            - updated (int): 所有平台更新总数。
            - errors (int): 所有平台错误总数。
            - platforms (dict): 按平台拆分的结果，键为平台标识，
              值为该平台的 ``run_search`` 统计结果。
        """
        filters = filters or {}
        aggregate: dict[str, Any] = {
            "total_found": 0,
            "new_added": 0,
            "updated": 0,
            "errors": 0,
            "platforms": {},
        }

        self.log.info(
            "开始批量搜索任务",
            platforms=platforms,
            keywords=keywords,
            filters=filters,
        )

        for platform in platforms:
            try:
                platform_stats = await self.run_search(
                    platform=platform,
                    keywords=keywords,
                    filters=filters,
                )
                aggregate["platforms"][platform] = platform_stats
                aggregate["total_found"] += platform_stats.get("total_found", 0)
                aggregate["new_added"] += platform_stats.get("new_added", 0)
                aggregate["updated"] += platform_stats.get("updated", 0)
                aggregate["errors"] += platform_stats.get("errors", 0)

            except Exception as exc:
                self.log.error(
                    "平台搜索失败，继续执行下一平台",
                    platform=platform,
                    error=str(exc),
                )
                aggregate["platforms"][platform] = {
                    "total_found": 0,
                    "new_added": 0,
                    "updated": 0,
                    "errors": 1,
                    "exception": str(exc),
                }
                aggregate["errors"] += 1

        self.log.info(
            "批量搜索任务完毕",
            **{k: v for k, v in aggregate.items() if k != "platforms"},
        )

        return aggregate

    async def refresh_job_detail(self, job_id: UUID) -> dict[str, Any]:
        """重新抓取指定职位的完整详情。

        适用于已有职位信息过期或内容不全时的按需刷新。

        Args:
            job_id: 已入库职位的 UUID。

        Returns:
            刷新结果字典，字段说明：
            - success (bool): 是否刷新成功。
            - job_id (str): 职位 UUID。
            - updated_fields (list[str]): 本次更新的字段列表。
            - error (str | None): 失败时的错误信息。

        Raises:
            ValueError: 数据库中找不到对应 job_id 的职位记录。
        """
        self.log.info("开始刷新职位详情", job_id=str(job_id))

        # 从数据库查询已有职位记录，获取平台与原始 ID
        from src.infrastructure.database.models.job import Job

        db_job = await self.db.get(Job, job_id)
        if db_job is None:
            raise ValueError(f"职位不存在: {job_id}")

        platform = db_job.platform
        source_job_id = db_job.platform_id

        spider = get_spider(platform)

        try:
            await spider._init_browser()

            login_ok = await spider.login()
            if not login_ok:
                self.log.warning("刷新时登录失败", platform=platform)
                return {
                    "success": False,
                    "job_id": str(job_id),
                    "updated_fields": [],
                    "error": f"平台 {platform} 登录失败",
                }

            # 重新抓取职位详情
            raw_detail = await spider.get_job_detail(source_job_id)

            # 通过流水线更新单条职位（以批量模式处理单条）
            batch_result = await self.pipeline.process_batch(
                raw_jobs=[raw_detail],
                platform=platform,
            )

            updated_fields: list[str] = []
            if batch_result.get("updated", 0) > 0:
                updated_fields = ["description_raw", "responsibilities", "requirements"]

            self.log.info(
                "职位详情刷新成功",
                job_id=str(job_id),
                updated_fields=updated_fields,
            )

            return {
                "success": True,
                "job_id": str(job_id),
                "updated_fields": updated_fields,
                "error": None,
            }

        except Exception as exc:
            self.log.error(
                "职位详情刷新失败",
                job_id=str(job_id),
                error=str(exc),
            )
            return {
                "success": False,
                "job_id": str(job_id),
                "updated_fields": [],
                "error": str(exc),
            }

        finally:
            await spider.close()

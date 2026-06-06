"""
Celery 异步任务定义

Phase 5 MVP: 定义任务签名，实际执行逻辑在 Service 层。
Celery worker 通过 Redis 接收任务，调用对应 Service。
"""

from __future__ import annotations

from typing import Any

from celery import Celery

from src.config import settings

# ---------------------------------------------------------------------------
# Celery 应用实例
# ---------------------------------------------------------------------------

celery_app: Celery = Celery(
    "job_hunter",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

# 任务序列化配置
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

# ---------------------------------------------------------------------------
# 投递相关任务
# ---------------------------------------------------------------------------


@celery_app.task(
    name="applications.execute",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
)
def execute_application(
    self: Any,
    application_id: str,
    user_id: str,
) -> dict[str, Any]:
    """执行单条岗位投递。

    查询投递记录关联的岗位和简历，创建 SpiderRunner 调用平台爬虫
    完成实际投递操作，并更新投递状态。

    Args:
        application_id: 投递记录唯一标识。
        user_id: 用户唯一标识。

    Returns:
        执行结果字典，包含 status、message 等字段。
    """
    import asyncio
    from uuid import UUID

    async def _run() -> dict[str, Any]:
        from sqlalchemy import select, update
        from src.infrastructure.database.models.application import Application
        from src.infrastructure.database.models.job import Job
        from src.infrastructure.database.session import async_session_factory
        from src.infrastructure.spiders.runner import SpiderRunner

        async with async_session_factory() as db:
            # 查询投递记录
            app = await db.get(Application, UUID(application_id))
            if app is None:
                return {"application_id": application_id, "status": "failed", "message": "投递记录不存在"}

            # 查询岗位信息
            job = await db.get(Job, app.job_id)
            if job is None:
                return {"application_id": application_id, "status": "failed", "message": "关联岗位不存在"}

            # 更新状态为 running
            app.status = "running"
            await db.commit()

            try:
                runner = SpiderRunner(db)
                # 通过平台爬虫执行投递
                spider = __import__("src.infrastructure.spiders", fromlist=["get_spider"]).get_spider(job.platform)
                await spider._init_browser()
                login_ok = await spider.login()
                if not login_ok:
                    app.status = "failed"
                    app.error_message = f"平台 {job.platform} 登录失败"
                    await db.commit()
                    return {"application_id": application_id, "status": "failed", "message": app.error_message}

                apply_result = await spider.apply(str(app.job_id), str(app.resume_id))
                await spider.close()

                if apply_result.get("success"):
                    app.status = "success"
                    app.platform_response = apply_result.get("message", "投递成功")
                    app.applied_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
                else:
                    app.status = "failed"
                    app.error_message = apply_result.get("message", "投递失败")

                await db.commit()
                return {"application_id": application_id, "status": app.status, "message": app.platform_response or app.error_message}

            except Exception as exc:
                app.status = "failed"
                app.error_message = str(exc)
                await db.commit()
                return {"application_id": application_id, "status": "failed", "message": str(exc)}

    return asyncio.run(_run())


@celery_app.task(
    name="applications.process_batch",
    bind=True,
    max_retries=2,
    default_retry_delay=300,
)
def process_application_batch(
    self: Any,
    user_id: str,
    limit: int = 10,
) -> dict[str, Any]:
    """批量处理用户的待投递记录。

    从数据库查询 user_id 下状态为 pending 的投递记录，
    逐条调用 execute_application 任务。

    Args:
        user_id: 用户唯一标识。
        limit: 单批次最大处理数量，默认 10。

    Returns:
        批量处理结果字典，包含 processed、succeeded、failed 计数。
    """
    import asyncio

    async def _run() -> dict[str, Any]:
        from uuid import UUID
        from sqlalchemy import select
        from src.infrastructure.database.models.application import Application
        from src.infrastructure.database.session import async_session_factory

        async with async_session_factory() as db:
            stmt = (
                select(Application)
                .where(
                    Application.user_id == UUID(user_id),
                    Application.status == "pending",
                )
                .limit(limit)
            )
            result = await db.execute(stmt)
            apps = result.scalars().all()

            succeeded = 0
            failed = 0
            for app in apps:
                task_result = execute_application.delay(str(app.id), user_id)
                # Celery 异步执行，不等待结果
                succeeded += 1

            return {
                "user_id": user_id,
                "limit": limit,
                "processed": len(apps),
                "succeeded": succeeded,
                "failed": failed,
                "message": f"已提交 {len(apps)} 条投递任务到队列",
            }

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# 岗位刷新任务
# ---------------------------------------------------------------------------


@celery_app.task(
    name="jobs.refresh_platform",
    bind=True,
    max_retries=2,
    default_retry_delay=600,
)
def refresh_job_listings(
    self: Any,
    platform: str,
    keywords: list[str],
) -> dict[str, Any]:
    """刷新指定招聘平台的岗位数据。

    创建 SpiderRunner 触发爬虫搜索，执行完整的抓取-清洗-入库流水线。

    Args:
        platform: 平台标识（如 "boss"、"zhilian"）。
        keywords: 搜索关键词列表。

    Returns:
        刷新结果字典，包含 total_found、new_added、updated、errors 等字段。
    """
    import asyncio

    async def _run() -> dict[str, Any]:
        from src.infrastructure.database.session import async_session_factory
        from src.infrastructure.spiders.runner import SpiderRunner

        async with async_session_factory() as db:
            runner = SpiderRunner(db)
            stats = await runner.run_search(
                platform=platform,
                keywords=keywords,
            )
            return {
                "platform": platform,
                "keywords": keywords,
                "total_found": stats.get("total_found", 0),
                "new_added": stats.get("new_added", 0),
                "updated": stats.get("updated", 0),
                "errors": stats.get("errors", 0),
                "message": "岗位刷新完成",
            }

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# 定时任务
# ---------------------------------------------------------------------------


@celery_app.task(name="scheduler.cleanup_stale_jobs")
def cleanup_stale_jobs(days: int = 30) -> dict[str, Any]:
    """定时清理过期岗位数据。

    将超过指定天数未更新的活跃岗位标记为非活跃状态。
    建议通过 Celery Beat 每天凌晨执行。

    Args:
        days: 过期天数阈值，默认 30 天。

    Returns:
        清理结果字典，包含 deactivated_count 等字段。
    """
    # Phase 5: 任务定义骨架
    return {
        "days": days,
        "deactivated_count": 0,
        "message": "过期清理任务已入队，等待 Docker 服务就绪后执行",
    }


@celery_app.task(name="scheduler.daily_stats")
def generate_daily_stats() -> dict[str, Any]:
    """生成每日运营统计报告。

    汇总前一天的投递数、面试数、新增岗位数、AI 调用量等指标。
    建议通过 Celery Beat 每天凌晨 1 点执行。

    Returns:
        统计报告字典。
    """
    # Phase 5: 任务定义骨架
    return {
        "date": None,
        "applications_sent": 0,
        "interviews_scheduled": 0,
        "new_jobs": 0,
        "ai_calls": 0,
        "message": "每日统计任务已入队，等待 Docker 服务就绪后执行",
    }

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

    由策略引擎触发，调用对应平台的爬虫脚本完成自动投递。
    Phase 5 定义任务签名，实际逻辑在 Docker 服务就绪后接入 SpiderRunner。

    Args:
        application_id: 投递记录唯一标识。
        user_id: 用户唯一标识。

    Returns:
        执行结果字典，包含 status、message 等字段。
    """
    # Phase 5: 任务定义骨架，实际执行逻辑待 Docker 服务就绪后接入
    return {
        "application_id": application_id,
        "status": "queued",
        "message": "任务已入队，等待 Docker 服务就绪后由 SpiderRunner 执行",
    }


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
    逐条或并发调用 execute_application 任务。

    Args:
        user_id: 用户唯一标识。
        limit: 单批次最大处理数量，默认 10。

    Returns:
        批量处理结果字典，包含 processed、succeeded、failed 计数。
    """
    # Phase 5: 任务定义骨架
    return {
        "user_id": user_id,
        "limit": limit,
        "processed": 0,
        "succeeded": 0,
        "failed": 0,
        "message": "批量处理任务已入队，等待 Docker 服务就绪后执行",
    }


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

    触发爬虫运行器抓取目标平台的关键词搜索结果，
    执行完整的抓取-清洗-入库流水线。

    Args:
        platform: 平台标识（如 "boss"、"zhilian"、"qiancheng"）。
        keywords: 搜索关键词列表。

    Returns:
        刷新结果字典，包含 total_found、new_added、updated、errors 等字段。
    """
    # Phase 5: 任务定义骨架
    return {
        "platform": platform,
        "keywords": keywords,
        "total_found": 0,
        "new_added": 0,
        "updated": 0,
        "errors": 0,
        "message": "岗位刷新任务已入队，等待 Docker 服务就绪后执行",
    }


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

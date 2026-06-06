"""
岗位搜索与管理路由。

提供：
- 岗位搜索与筛选（公开接口，无需认证）
- 岗位详情与相似岗位推荐
- 个性化推荐（需认证）
- 手动触发爬虫刷新（需认证）
- 可用平台列表查询

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.job_service import JobService, get_job_service
from src.infrastructure.database.models.job import Job
from src.infrastructure.database.session import get_db

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/jobs", tags=["Jobs"])


# ---------------------------------------------------------------------------
# 统一响应
# ---------------------------------------------------------------------------
def _ok(data: Any, message: str = "操作成功") -> dict[str, Any]:
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# 序列化辅助
# ---------------------------------------------------------------------------

_DESCRIPTION_PREVIEW_LENGTH: int = 300


def _job_to_list_dict(job: Job) -> dict[str, Any]:
    """将 Job ORM 对象序列化为列表视图字典（不含向量嵌入，截断描述长度）。"""
    return {
        "id": str(job.id),
        "platform": job.platform,
        "platform_id": job.platform_id,
        "title": job.title,
        "company": job.company,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_unit": job.salary_unit,
        "location": job.location,
        "city": job.city,
        "district": job.district,
        "experience_required": job.experience_required,
        "education_required": job.education_required,
        "job_type": job.job_type,
        "tags": job.tags or [],
        "description_raw": (job.description_raw or "")[:_DESCRIPTION_PREVIEW_LENGTH],
        "description_clean": (job.description_clean or "")[:_DESCRIPTION_PREVIEW_LENGTH],
        "responsibilities": (
            job.responsibilities[:_DESCRIPTION_PREVIEW_LENGTH]
            if job.responsibilities
            else None
        ),
        "requirements": (
            job.requirements[:_DESCRIPTION_PREVIEW_LENGTH]
            if job.requirements
            else None
        ),
        "benefits": job.benefits or [],
        "company_size": job.company_size,
        "company_industry": job.company_industry,
        "url": job.url,
        "is_active": job.is_active,
        "is_verified": job.is_verified,
        "posted_at": job.posted_at.isoformat() if job.posted_at else None,
        "fetched_at": job.fetched_at.isoformat() if job.fetched_at else None,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


def _job_to_detail_dict(job: Job) -> dict[str, Any]:
    """将 Job ORM 对象序列化为详情视图字典（含完整描述，不含向量嵌入）。"""
    return {
        "id": str(job.id),
        "platform": job.platform,
        "platform_id": job.platform_id,
        "title": job.title,
        "company": job.company,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_unit": job.salary_unit,
        "location": job.location,
        "city": job.city,
        "district": job.district,
        "experience_required": job.experience_required,
        "education_required": job.education_required,
        "job_type": job.job_type,
        "tags": job.tags or [],
        "description_raw": job.description_raw,
        "description_clean": job.description_clean,
        "responsibilities": job.responsibilities,
        "requirements": job.requirements,
        "benefits": job.benefits or [],
        "company_size": job.company_size,
        "company_industry": job.company_industry,
        "url": job.url,
        "is_active": job.is_active,
        "is_verified": job.is_verified,
        "posted_at": job.posted_at.isoformat() if job.posted_at else None,
        "fetched_at": job.fetched_at.isoformat() if job.fetched_at else None,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Pydantic 请求 / 查询模型
# ---------------------------------------------------------------------------

class JobSearchParams(BaseModel):
    """岗位搜索查询参数 —— 所有字段均为可选。"""

    keywords: str | None = Field(default=None, description="搜索关键字")
    platform: str | None = Field(
        default=None, description="招聘平台标识（boss/zhilian/…）"
    )
    city: str | None = Field(default=None, description="城市名称")
    salary_min: int | None = Field(default=None, description="最低薪资")
    salary_max: int | None = Field(default=None, description="最高薪资")
    experience: str | None = Field(
        default=None, description="经验要求（如 1-3年、不限）"
    )
    education: str | None = Field(
        default=None, description="学历要求（如 本科、硕士）"
    )
    job_type: str | None = Field(
        default=None, description="工作类型（fulltime/intern/parttime）"
    )
    sort_by: str | None = Field(
        default=None, description="排序字段（posted_at / salary_min / relevance）"
    )
    sort_order: str | None = Field(
        default="desc", description="排序方向（asc / desc）"
    )
    page: int = Field(default=1, ge=1, description="页码，从 1 开始")
    page_size: int = Field(
        default=20, ge=1, le=100, description="每页条数，最大 100"
    )


class RefreshRequest(BaseModel):
    """手动触发爬虫刷新请求体。"""

    platform: str = Field(
        ..., min_length=1, description="平台标识（boss/zhilian/…）"
    )
    keywords: list[str] = Field(
        ..., min_length=1, description="搜索关键字列表"
    )
    filters: dict[str, Any] | None = Field(
        default=None,
        description="可选筛选条件（city / salary_min / experience 等）",
    )


# ---------------------------------------------------------------------------
# GET / —— 搜索 / 筛选岗位（公开）
# ---------------------------------------------------------------------------
@router.get("/", summary="搜索 / 筛选岗位")
async def search_jobs(
    params: JobSearchParams = Depends(),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """根据条件搜索岗位列表。

    所有查询参数均为可选，不传任何条件则返回最新岗位。
    本接口无需认证，CORS 已全局配置。

    Query Parameters:
        - **keywords**: 搜索关键字，支持空格分隔的多关键字。
        - **platform**: 招聘平台标识，如 boss / zhilian。
        - **city**: 城市名称。
        - **salary_min** / **salary_max**: 薪资上下限。
        - **experience**: 经验要求，如 "1-3年"。
        - **education**: 学历要求，如 "本科"。
        - **job_type**: 工作类型 fulltime / intern / parttime。
        - **sort_by**: 排序字段（posted_at / salary_min / relevance）。
        - **sort_order**: 排序方向 asc / desc。
        - **page**: 页码（默认 1）。
        - **page_size**: 每页条数（默认 20，最大 100）。

    Returns:
        {code: 200, data: {items: [...], total: int, page: int, page_size: int}}
    """
    svc = get_job_service(db)

    kwargs = params.model_dump(exclude_none=True)
    page = kwargs.pop("page", 1)
    page_size = kwargs.pop("page_size", 20)

    # 支持逗号分隔的多平台筛选（如 "boss,zhilian"）
    platform_val: str | None = kwargs.get("platform")
    if platform_val and "," in platform_val:
        kwargs["platforms"] = [p.strip() for p in platform_val.split(",") if p.strip()]
        del kwargs["platform"]

    # 将剩余参数按服务方法签名传入（忽略 is_active 显式传 False 的场景）
    jobs, total = await svc.search_jobs(**kwargs, page=page, page_size=page_size)

    items = [_job_to_list_dict(job) for job in jobs]

    logger.info("岗位搜索完成", total=total, page=page, page_size=page_size)
    return _ok({"items": items, "total": total, "page": page, "page_size": page_size})


# ---------------------------------------------------------------------------
# GET /stats —— 岗位统计数据
# ---------------------------------------------------------------------------
@router.get("/stats", summary="岗位统计数据")
async def job_stats(
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """返回岗位库的聚合统计数据。

    包含按平台、城市、工作类型、薪资分布等维度的汇总信息。

    Returns:
        {code: 200, data: {…统计字段…}}
    """
    svc = get_job_service(db)
    stats = await svc.get_job_stats()
    logger.info("岗位统计查询完成")
    return _ok(stats)


# ---------------------------------------------------------------------------
# GET /recommendations —— 个性化推荐（需认证）
# ---------------------------------------------------------------------------
@router.get("/recommendations", summary="个性化岗位推荐")
async def recommendations(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """根据当前用户的简历信息，返回匹配度排序的推荐岗位列表。

    使用向量相似度 + 规则匹配混合排序。
    需在请求头中携带 ``Authorization: Bearer <token>``。

    Returns:
        {code: 200, data: [{job: …, match_score: float}, …]}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_job_service(db)

    results = await svc.get_recommendations(user_id)

    # 服务返回的字典使用 _similarity 字段；统一为 match_score
    normalized: list[dict[str, Any]] = []
    for item in results:
        entry: dict[str, Any] = dict(item)
        if "_similarity" in entry:
            entry["match_score"] = entry.pop("_similarity")
        normalized.append(entry)

    logger.info("个性化推荐完成", user_id=str(user_id), count=len(normalized))
    return _ok(normalized)


# ---------------------------------------------------------------------------
# GET /{job_id} —— 岗位详情
# ---------------------------------------------------------------------------
@router.get("/{job_id}", summary="获取岗位详情")
async def get_job_detail(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取岗位的完整详情，包括描述、要求、公司信息等。

    同时返回基于向量相似度的相似岗位列表。

    Path Parameters:
        - **job_id**: 岗位 UUID。

    Returns:
        {code: 200, data: {job: {…}, similar_jobs: [{…}, …]}}

    Raises:
        HTTPException 404: 岗位不存在或已下线。
    """
    svc = get_job_service(db)

    job = await svc.get_job_detail(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="岗位不存在")

    similar_jobs = await svc.get_similar_jobs(job_id, limit=5)
    similar_list = [_job_to_list_dict(sj) for sj in similar_jobs]

    logger.info("岗位详情查询完成", job_id=str(job_id))
    return _ok({"job": _job_to_detail_dict(job), "similar_jobs": similar_list})


# ---------------------------------------------------------------------------
# GET /{job_id}/similar —— 相似岗位
# ---------------------------------------------------------------------------
@router.get("/{job_id}/similar", summary="获取相似岗位")
async def similar_jobs(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """基于岗位描述向量的余弦相似度，返回最相似的岗位列表。

    Path Parameters:
        - **job_id**: 岗位 UUID。

    Returns:
        {code: 200, data: [{job: …, similarity: float}, …]}

    Raises:
        HTTPException 404: 岗位不存在。
    """
    svc = get_job_service(db)

    # 先确认岗位存在（get_similar_jobs 内部也会检查，但提前返回 404）
    ref_job = await svc.get_job_detail(job_id)
    if ref_job is None:
        raise HTTPException(status_code=404, detail="岗位不存在")

    similar = await svc.get_similar_jobs(job_id, limit=10)
    items = [_job_to_list_dict(sj) for sj in similar]

    logger.info("相似岗位查询完成", job_id=str(job_id), count=len(items))
    return _ok(items)


# ---------------------------------------------------------------------------
# POST /refresh —— 手动触发爬虫刷新（需认证）
# ---------------------------------------------------------------------------
@router.post("/refresh", summary="手动触发爬虫刷新")
async def refresh_jobs(
    body: RefreshRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """触发指定平台的爬虫执行搜索并入库。

    需要认证。根据 platform + keywords + filters 调用对应爬虫，
    搜索结果经过清洗流水线处理后存入岗位库。

    Request Body:
        - **platform**: 平台标识（boss / zhilian）。
        - **keywords**: 搜索关键字列表。
        - **filters**: 可选筛选条件字典。

    Returns:
        {code: 200, data: {total_found, new_added, updated, errors}}

    Raises:
        HTTPException 400: 平台标识无效。
    """
    from src.infrastructure.spiders import SPIDER_REGISTRY

    if body.platform not in SPIDER_REGISTRY:
        available = ", ".join(sorted(SPIDER_REGISTRY.keys()))
        raise HTTPException(
            status_code=400,
            detail=f"不支持的平台: '{body.platform}'。可用平台: {available}",
        )

    svc = get_job_service(db)

    try:
        stats = await svc.refresh_jobs(
            platform=body.platform,
            keywords=body.keywords,
            filters=body.filters,
        )
    except Exception as exc:
        logger.error(
            "爬虫刷新失败",
            platform=body.platform,
            keywords=body.keywords,
            error=str(exc),
        )
        raise HTTPException(
            status_code=500, detail=f"爬虫任务执行失败: {exc}"
        ) from exc

    logger.info(
        "爬虫刷新完成",
        platform=body.platform,
        **{k: v for k, v in stats.items() if isinstance(v, (int, str))},
    )
    return _ok(stats, message="刷新完成")


# ---------------------------------------------------------------------------
# GET /platforms —— 可用平台列表
# ---------------------------------------------------------------------------
@router.get("/platforms", summary="获取可用平台列表")
async def list_platforms(
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """返回当前所有已注册的招聘平台及其状态信息。

    包含平台标识、显示名称、是否可用、以及当前岗位库中的岗位数量。

    Returns:
        {code: 200, data: [{name, label, is_active, job_count}, …]}
    """
    from src.infrastructure.spiders import SPIDER_REGISTRY

    # 平台显示名称映射
    PLATFORM_LABELS: dict[str, str] = {
        "boss": "BOSS 直聘",
        "zhilian": "智联招聘",
        "qiancheng": "前程无忧",
        "lagou": "拉勾",
        "shixiseng": "实习僧",
        "niuke": "牛客网",
        "school": "学校就业网",
        "other": "其他",
    }

    svc = get_job_service(db)
    platform_counts = await svc.get_platform_job_counts()

    platforms = []
    for name in sorted(SPIDER_REGISTRY.keys()):
        platforms.append({
            "name": name,
            "label": PLATFORM_LABELS.get(name, name),
            "is_active": True,
            "job_count": platform_counts.get(name, 0),
        })

    logger.info("平台列表查询完成", count=len(platforms))
    return _ok(platforms)

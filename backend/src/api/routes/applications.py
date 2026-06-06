"""
投递管理路由。

提供：
- 单条/批量创建投递记录
- 投递记录列表查询与分页
- 投递统计数据（按状态、平台、每日趋势）
- 投递策略配置的读写
- 投递状态更新
- 单条投递详情（含岗位与简历信息）

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.application_service import (
    ApplicationService,
    get_application_service,
)
from src.infrastructure.database.models.application import Application
from src.infrastructure.database.models.job import Job
from src.infrastructure.database.models.resume import Resume
from src.infrastructure.database.session import get_db

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/applications", tags=["Applications"])


# ---------------------------------------------------------------------------
# 统一响应
# ---------------------------------------------------------------------------
def _ok(data: Any, message: str = "操作成功") -> dict[str, Any]:
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# 序列化辅助
# ---------------------------------------------------------------------------

_APPLICATION_LIST_FIELDS = (
    "id", "user_id", "job_id", "resume_id",
    "status", "mode", "platform_response", "error_message",
    "retry_count", "max_retries",
    "applied_at", "created_at", "updated_at",
)


def _app_to_dict(app: dict[str, Any]) -> dict[str, Any]:
    """将投递记录行字典序列化为 API 响应格式。"""
    result: dict[str, Any] = {}
    for key in _APPLICATION_LIST_FIELDS:
        val = app.get(key)
        if isinstance(val, UUID):
            val = str(val)
        result[key] = val
    return result


def _app_orm_to_dict(app: Application) -> dict[str, Any]:
    """将 Application ORM 对象序列化为 API 响应格式。"""
    return {
        "id": str(app.id),
        "user_id": str(app.user_id),
        "job_id": str(app.job_id),
        "resume_id": str(app.resume_id) if app.resume_id else None,
        "status": app.status,
        "mode": app.mode,
        "platform_response": app.platform_response,
        "error_message": app.error_message,
        "retry_count": app.retry_count,
        "max_retries": app.max_retries,
        "applied_at": app.applied_at.isoformat() if app.applied_at else None,
        "created_at": app.created_at.isoformat() if app.created_at else None,
        "updated_at": app.updated_at.isoformat() if app.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Pydantic 请求模型
# ---------------------------------------------------------------------------

class CreateApplicationRequest(BaseModel):
    """创建单条投递记录请求体。"""
    job_id: UUID = Field(..., description="目标岗位 ID")
    resume_id: UUID | None = Field(default=None, description="使用的简历 ID，不传则自动使用当前简历")
    mode: str = Field(default="semi_auto", description="投递模式：auto / semi_auto / manual")


class BatchCreateRequest(BaseModel):
    """批量创建投递记录请求体。"""
    job_ids: list[UUID] = Field(..., min_length=1, description="目标岗位 ID 列表")
    resume_id: UUID = Field(..., description="使用的简历 ID")
    mode: str = Field(default="semi_auto", description="投递模式：auto / semi_auto / manual")


class UpdateStrategyRequest(BaseModel):
    """更新投递策略配置请求体 —— 所有字段可选。"""
    daily_limit: int | None = Field(default=None, ge=1, le=200, description="每日最大投递数")
    match_threshold: float | None = Field(default=None, ge=0, le=100, description="最低匹配分数（0-100）")
    time_window_start: int | None = Field(default=None, ge=0, le=23, description="投递窗口起始小时")
    time_window_end: int | None = Field(default=None, ge=0, le=23, description="投递窗口结束小时")
    mode: str | None = Field(default=None, description="投递模式：auto / semi_auto / manual")
    enabled_platforms: list[str] | None = Field(default=None, description="启用的平台列表")


class UpdateStatusRequest(BaseModel):
    """更新投递状态请求体。"""
    status: str = Field(..., description="新状态：pending / queued / running / success / failed / blocked / cancelled")
    error_message: str | None = Field(default=None, description="失败时的错误信息")


# ---------------------------------------------------------------------------
# POST / —— 创建单条投递记录
# ---------------------------------------------------------------------------
@router.post("/", summary="创建投递记录", status_code=201)
async def create_application(
    body: CreateApplicationRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """创建一条投递记录。

    Request Body:
        - **job_id** (必填): 目标岗位 ID。
        - **resume_id** (可选): 使用的简历 ID，不传则自动使用当前简历。
        - **mode** (可选): 投递模式（auto / semi_auto / manual），默认 semi_auto。

    Returns:
        {code: 200, data: {…}, message: "投递记录创建成功"}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_application_service(db)

    # 若未指定 resume_id，自动查找当前简历
    resume_id: UUID | None = body.resume_id
    if resume_id is None:
        resume_stmt = select(Resume).where(
            Resume.user_id == user_id,
            Resume.is_current == True,  # noqa: E712
        ).limit(1)
        resume_result = await db.execute(resume_stmt)
        current_resume = resume_result.scalars().first()
        if current_resume is None:
            raise HTTPException(
                status_code=400,
                detail="没有找到当前简历，请先上传简历或指定 resume_id",
            )
        resume_id = current_resume.id

    app = await svc.create_application(
        user_id=user_id,
        job_id=body.job_id,
        resume_id=resume_id,
        mode=body.mode,
    )

    logger.info(
        "投递记录创建成功",
        user_id=str(user_id),
        app_id=str(app.id),
        mode=body.mode,
    )
    return _ok({
        "id": str(app.id),
        "user_id": str(app.user_id),
        "job_id": str(app.job_id),
        "resume_id": str(app.resume_id),
        "status": app.status,
        "mode": app.mode,
        "created_at": app.created_at.isoformat() if app.created_at else None,
    }, message="投递记录创建成功")


# ---------------------------------------------------------------------------
# POST /batch —— 批量创建投递记录
# ---------------------------------------------------------------------------
@router.post("/batch", summary="批量创建投递记录")
async def batch_create_applications(
    body: BatchCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """批量创建投递记录，受策略引擎校验（时间窗口、每日上限）。

    Request Body:
        - **job_ids** (必填): 目标岗位 ID 列表。
        - **resume_id** (必填): 使用的简历 ID。
        - **mode** (可选): 投递模式，默认 semi_auto。

    Returns:
        {code: 200, data: {created, skipped, reasons: [{job_id, reason}, …]}}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_application_service(db)

    result = await svc.batch_create(
        user_id=user_id,
        job_ids=body.job_ids,
        resume_id=body.resume_id,
        mode=body.mode,
    )

    logger.info(
        "批量投递创建完成",
        user_id=str(user_id),
        created=result["created"],
        skipped=result["skipped"],
        total=len(body.job_ids),
    )
    return _ok(result, message="批量投递完成")


# ---------------------------------------------------------------------------
# GET / —— 查询投递列表
# ---------------------------------------------------------------------------
@router.get("/", summary="查询投递列表")
async def list_applications(
    status: str | None = Query(default=None, description="按状态筛选"),
    job_id: UUID | None = Query(default=None, description="按岗位 ID 筛选"),
    date_from: str | None = Query(default=None, description="起始日期（YYYY-MM-DD）"),
    date_to: str | None = Query(default=None, description="结束日期（YYYY-MM-DD）"),
    keyword: str | None = Query(default=None, description="按岗位名称/公司名搜索"),
    page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页条数，最大 100"),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """分页查询当前用户的投递记录，支持按状态、岗位、日期、关键字筛选。

    Query Parameters:
        - **status**: 投递状态筛选（pending / queued / running / success / failed / blocked / cancelled）。
        - **job_id**: 按岗位 ID 筛选（用于检查是否已投递某岗位）。
        - **date_from**: 投递日期起始（YYYY-MM-DD 格式）。
        - **date_to**: 投递日期截止（YYYY-MM-DD 格式）。
        - **keyword**: 按岗位名称或公司名模糊搜索。
        - **page**: 页码（默认 1）。
        - **page_size**: 每页条数（默认 20，最大 100）。

    Returns:
        {code: 200, data: {items: [{…}, …], total: int, page: int, page_size: int}}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_application_service(db)

    apps, total = await svc.get_user_applications(
        user_id=user_id,
        status=status,
        job_id=job_id,
        date_from=date_from,
        date_to=date_to,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )

    items = [_app_to_dict(
        {"id": str(a.id), "user_id": str(a.user_id), "job_id": str(a.job_id),
         "resume_id": str(a.resume_id) if a.resume_id else None,
         "status": a.status, "mode": a.mode,
         "platform_response": a.platform_response,
         "error_message": a.error_message,
         "retry_count": a.retry_count, "max_retries": a.max_retries,
         "applied_at": a.applied_at.isoformat() if a.applied_at else None,
         "created_at": a.created_at.isoformat() if a.created_at else None,
         "updated_at": a.updated_at.isoformat() if a.updated_at else None}
    ) for a in apps]

    # 批量查询关联的岗位和简历信息进行数据富化
    job_ids: set[str] = {str(a.job_id) for a in apps if a.job_id}
    resume_ids: set[str] = {str(a.resume_id) for a in apps if a.resume_id}

    job_map: dict[str, dict[str, Any]] = {}
    if job_ids:
        job_stmt = select(Job).where(Job.id.in_([UUID(jid) for jid in job_ids]))
        job_result = await db.execute(job_stmt)
        for j in job_result.scalars().all():
            job_map[str(j.id)] = {
                "job_title": j.title,
                "company": j.company,
                "platform": j.platform,
            }

    resume_map: dict[str, str] = {}
    if resume_ids:
        resume_stmt = select(Resume).where(Resume.id.in_([UUID(rid) for rid in resume_ids]))
        resume_result = await db.execute(resume_stmt)
        for r in resume_result.scalars().all():
            resume_map[str(r.id)] = r.name

    # 富化每个投递记录项
    for item in items:
        jid: str | None = item.get("job_id")
        rid: str | None = item.get("resume_id")
        if jid and jid in job_map:
            item["job_title"] = job_map[jid]["job_title"]
            item["company"] = job_map[jid]["company"]
            item["platform"] = job_map[jid]["platform"]
        if rid and rid in resume_map:
            item["resume_name"] = resume_map[rid]

    logger.info("投递列表查询完成", user_id=str(user_id), total=total, page=page)
    return _ok({"items": items, "total": total, "page": page, "page_size": page_size})


# ---------------------------------------------------------------------------
# GET /stats —— 投递统计
# ---------------------------------------------------------------------------
@router.get("/stats", summary="投递统计数据")
async def application_stats(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的投递统计数据。

    包含总数、按状态/平台分布、今日/本周数量、成功率、平均响应时间、
    近 30 天每日趋势。

    Returns:
        {code: 200, data: {total, by_status, by_platform, today_count,
         this_week_count, success_rate, avg_response_time, daily_trend}}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_application_service(db)

    stats = await svc.get_stats(user_id=user_id)
    logger.info("投递统计查询完成", user_id=str(user_id))
    return _ok(stats)


# ---------------------------------------------------------------------------
# GET /strategy —— 获取投递策略配置
# ---------------------------------------------------------------------------
@router.get("/strategy", summary="获取投递策略配置")
async def get_strategy(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的投递策略配置。

    若用户未自定义，返回系统默认策略。

    Returns:
        {code: 200, data: {daily_limit, match_threshold, time_window_start,
         time_window_end, platform_delay_min, platform_delay_max,
         enabled_platforms, mode}}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_application_service(db)

    config = await svc.get_strategy_config(user_id=user_id)
    logger.info("投递策略查询完成", user_id=str(user_id))
    return _ok(config)


# ---------------------------------------------------------------------------
# PUT /strategy —— 更新投递策略配置
# ---------------------------------------------------------------------------
@router.put("/strategy", summary="更新投递策略配置")
async def update_strategy(
    body: UpdateStrategyRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """更新当前用户的投递策略配置，支持部分更新。

    未提供的字段保持原值不变。

    Request Body:
        所有字段均为可选，传入的字段将覆盖原值。

    Returns:
        {code: 200, data: {…完整策略}, message: "策略配置更新成功"}

    Raises:
        HTTPException 400: 参数校验失败（如时间窗口起始大于结束）。
    """
    user_id = UUID(current_user["user_id"])
    svc = get_application_service(db)

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="没有提供任何更新字段")

    try:
        updated = await svc.update_strategy_config(user_id=user_id, config=updates)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info(
        "投递策略更新成功",
        user_id=str(user_id),
        fields=list(updates.keys()),
    )
    return _ok(updated, message="策略配置更新成功")


# ---------------------------------------------------------------------------
# PATCH /{app_id}/status —— 更新投递状态
# ---------------------------------------------------------------------------
@router.patch("/{app_id}/status", summary="更新投递状态")
async def update_application_status(
    app_id: UUID,
    body: UpdateStatusRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """更新投递记录的状态。

    对所有权进行校验，确保只能操作自己的投递记录。

    Path Parameters:
        - **app_id**: 投递记录 UUID。

    Request Body:
        - **status** (必填): 新状态值。
        - **error_message** (可选): 失败时的错误描述。

    Returns:
        {code: 200, data: {…}, message: "投递状态更新成功"}

    Raises:
        HTTPException 404: 投递记录不存在或不属于当前用户。
    """
    user_id = UUID(current_user["user_id"])
    svc = get_application_service(db)

    updated = await svc.update_status(
        app_id=app_id,
        user_id=user_id,
        status=body.status,
        error_message=body.error_message,
    )

    if updated is None:
        raise HTTPException(status_code=404, detail="投递记录不存在或不属于当前用户")

    logger.info(
        "投递状态更新成功",
        app_id=str(app_id),
        user_id=str(user_id),
        new_status=body.status,
    )
    return _ok({
        "id": str(updated.id),
        "user_id": str(updated.user_id),
        "job_id": str(updated.job_id),
        "resume_id": str(updated.resume_id),
        "status": updated.status,
        "mode": updated.mode,
        "error_message": updated.error_message,
        "applied_at": updated.applied_at.isoformat() if updated.applied_at else None,
        "updated_at": updated.updated_at.isoformat() if updated.updated_at else None,
    }, message="投递状态更新成功")


# ---------------------------------------------------------------------------
# GET /{app_id} —— 获取单条投递详情（含岗位与简历信息）
# ---------------------------------------------------------------------------
@router.get("/{app_id}", summary="获取投递详情")
async def get_application(
    app_id: UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取单条投递记录的详细信息，同时返回关联的岗位与简历信息。

    Path Parameters:
        - **app_id**: 投递记录 UUID。

    Returns:
        {code: 200, data: {application: {…}, job: {…}, resume: {…}}}

    Raises:
        HTTPException 404: 投递记录不存在或不属于当前用户。
    """
    user_id = UUID(current_user["user_id"])

    stmt = select(Application).where(
        Application.id == app_id,
        Application.user_id == user_id,
    )
    result = await db.execute(stmt)
    application = result.scalars().first()

    if application is None:
        raise HTTPException(status_code=404, detail="投递记录不存在或不属于当前用户")

    # 查询关联的岗位信息
    job_data: dict[str, Any] | None = None
    if application.job_id:
        job_stmt = select(Job).where(Job.id == application.job_id)
        job_result = await db.execute(job_stmt)
        job = job_result.scalars().first()
        if job:
            job_data = {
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
                "experience_required": job.experience_required,
                "education_required": job.education_required,
                "job_type": job.job_type,
                "tags": job.tags or [],
                "url": job.url,
                "is_active": job.is_active,
            }

    # 查询关联的简历信息
    resume_data: dict[str, Any] | None = None
    if application.resume_id:
        resume_stmt = select(Resume).where(Resume.id == application.resume_id)
        resume_result = await db.execute(resume_stmt)
        resume = resume_result.scalars().first()
        if resume:
            resume_data = {
                "id": str(resume.id),
                "name": resume.name,
                "phone": resume.phone,
                "email": resume.email,
                "education": resume.education,
                "internships": resume.internships,
                "projects": resume.projects,
                "skills": resume.skills,
                "awards": resume.awards,
                "is_current": resume.is_current,
            }

    logger.info("投递详情查询完成", app_id=str(app_id), user_id=str(user_id))
    return _ok({
        "application": _app_orm_to_dict(application),
        "job": job_data,
        "resume": resume_data,
    })

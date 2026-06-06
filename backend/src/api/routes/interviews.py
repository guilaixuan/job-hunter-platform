"""
面试管理路由。

提供：
- 面试记录 CRUD（手动录入 + 自动提取）
- 即将到来的面试查询
- 日历视图（按月展示面试安排）
- 面试统计数据
- 从消息中 AI 提取面试信息

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.interview_service import (
    InterviewService,
    get_interview_service,
)
from src.infrastructure.database.models.interview import Interview
from src.infrastructure.database.session import get_db

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/interviews", tags=["Interviews"])


# ---------------------------------------------------------------------------
# 统一响应
# ---------------------------------------------------------------------------
def _ok(data: Any, message: str = "操作成功") -> dict[str, Any]:
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# 序列化辅助
# ---------------------------------------------------------------------------
def _interview_to_dict(interview: Interview) -> dict[str, Any]:
    """将 Interview ORM 对象序列化为字典。"""
    return {
        "id": str(interview.id),
        "user_id": str(interview.user_id),
        "application_id": str(interview.application_id) if interview.application_id else None,
        "job_title": interview.job_title,
        "company": interview.company,
        "interview_time": interview.interview_time.isoformat() if interview.interview_time else None,
        "format": interview.format,
        "link_or_address": interview.link_or_address,
        "contact_person": interview.contact_person,
        "contact_phone": interview.contact_phone,
        "notes": interview.notes,
        "status": interview.status,
        "source": interview.source,
        "source_message_id": str(interview.source_message_id) if interview.source_message_id else None,
        "created_at": interview.created_at.isoformat() if interview.created_at else None,
        "updated_at": interview.updated_at.isoformat() if interview.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Pydantic 请求 / 查询模型
# ---------------------------------------------------------------------------

class CreateInterviewRequest(BaseModel):
    """手动创建面试记录请求体。"""
    job_title: str = Field(..., min_length=1, max_length=300, description="面试岗位名称")
    company: str = Field(..., min_length=1, max_length=300, description="面试公司名称")
    interview_time: datetime | None = Field(default=None, description="面试时间")
    format: str = Field(default="offline", description="面试形式：online / offline / phone")
    link_or_address: str | None = Field(default=None, description="线上面试链接或线下面试地址")
    contact_person: str | None = Field(default=None, description="联系人姓名")
    contact_phone: str | None = Field(default=None, description="联系人电话")
    notes: str | None = Field(default=None, description="备注信息")
    application_id: UUID | None = Field(default=None, description="关联投递记录 ID")


class UpdateInterviewRequest(BaseModel):
    """更新面试记录请求体 —— 所有字段可选。"""
    job_title: str | None = Field(default=None, description="面试岗位名称")
    company: str | None = Field(default=None, description="面试公司名称")
    interview_time: datetime | None = Field(default=None, description="面试时间")
    format: str | None = Field(default=None, description="面试形式")
    link_or_address: str | None = Field(default=None, description="线上面试链接或线下面试地址")
    contact_person: str | None = Field(default=None, description="联系人姓名")
    contact_phone: str | None = Field(default=None, description="联系人电话")
    notes: str | None = Field(default=None, description="备注信息")
    status: str | None = Field(default=None, description="面试状态")


# ---------------------------------------------------------------------------
# GET / —— 查询面试列表
# ---------------------------------------------------------------------------
@router.get("/", summary="查询面试列表")
async def list_interviews(
    status: str | None = Query(default=None, description="按状态筛选"),
    from_date: datetime | None = Query(default=None, description="面试时间起始（含）"),
    to_date: datetime | None = Query(default=None, description="面试时间截止（含）"),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的面试记录列表，支持按状态和时间范围筛选。

    Query Parameters:
        - **status**: 面试状态（pending / confirmed / arranged / completed / cancelled / rescheduled）
        - **from_date**: 面试时间起始（ISO 8601 格式）
        - **to_date**: 面试时间截止（ISO 8601 格式）

    Returns:
        {code: 200, data: [{…}, …], message: "操作成功"}
    """
    user_id: UUID = current_user["user_id"]
    svc = get_interview_service(db)

    try:
        interviews = await svc.get_user_interviews(
            user_id=user_id,
            status=status,
            from_date=from_date,
            to_date=to_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    items = [_interview_to_dict(iv) for iv in interviews]
    logger.info("面试列表查询完成", user_id=str(user_id), count=len(items))
    return _ok(items)


# ---------------------------------------------------------------------------
# GET /upcoming —— 即将到来的面试
# ---------------------------------------------------------------------------
@router.get("/upcoming", summary="即将到来的面试")
async def upcoming_interviews(
    days: int = Query(default=7, ge=1, le=90, description="向前展望天数，默认 7"),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取未来 N 天内即将到来的面试安排。

    仅包含状态为 pending / confirmed / arranged 且有明确面试时间的记录。

    Query Parameters:
        - **days**: 向前展望的天数，默认 7 天，最大 90 天。

    Returns:
        {code: 200, data: [{…}, …], message: "操作成功"}
    """
    user_id: UUID = current_user["user_id"]
    svc = get_interview_service(db)

    interviews = await svc.get_upcoming(user_id=user_id, days=days)
    items = [_interview_to_dict(iv) for iv in interviews]
    logger.info("即将到来面试查询完成", user_id=str(user_id), days=days, count=len(items))
    return _ok(items)


# ---------------------------------------------------------------------------
# GET /calendar —— 日历视图
# ---------------------------------------------------------------------------
@router.get("/calendar", summary="日历视图")
async def calendar_view(
    year: int = Query(..., ge=2000, le=2100, description="年份"),
    month: int = Query(..., ge=1, le=12, description="月份"),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取指定月份的面试日历视图。

    返回该月每天有面试安排的日期及对应的面试列表。

    Query Parameters:
        - **year**: 年份（如 2026）。
        - **month**: 月份（1-12）。

    Returns:
        {code: 200, data: {year, month, days: [{date, interviews: […]}, …]}}
    """
    user_id: UUID = current_user["user_id"]
    svc = get_interview_service(db)

    try:
        calendar = await svc.get_calendar_view(user_id=user_id, year=year, month=month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info("日历视图查询完成", user_id=str(user_id), year=year, month=month)
    return _ok(calendar)


# ---------------------------------------------------------------------------
# GET /stats —— 面试统计
# ---------------------------------------------------------------------------
@router.get("/stats", summary="面试统计数据")
async def interview_stats(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的面试统计数据。

    包含总数、各状态分布、即将到来数量、已完成数量等。

    Returns:
        {code: 200, data: {total, by_status, upcoming_count, completed_count}}
    """
    user_id: UUID = current_user["user_id"]
    svc = get_interview_service(db)

    stats = await svc.get_stats(user_id=user_id)
    logger.info("面试统计查询完成", user_id=str(user_id))
    return _ok(stats)


# ---------------------------------------------------------------------------
# POST / —— 手动创建面试记录
# ---------------------------------------------------------------------------
@router.post("/", summary="创建面试记录", status_code=201)
async def create_interview(
    body: CreateInterviewRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """手动创建一条面试记录。

    Request Body:
        - **job_title** (必填): 面试岗位名称。
        - **company** (必填): 面试公司名称。
        - **interview_time** (可选): 面试时间。
        - **format** (可选): 面试形式（online / offline / phone），默认 offline。
        - **link_or_address** (可选): 线上面试链接或线下面试地址。
        - **contact_person** (可选): 联系人姓名。
        - **contact_phone** (可选): 联系人电话。
        - **notes** (可选): 备注信息。
        - **application_id** (可选): 关联投递记录 ID。

    Returns:
        {code: 200, data: {…}, message: "操作成功"}
    """
    user_id: UUID = current_user["user_id"]
    svc = get_interview_service(db)

    data = body.model_dump(exclude_none=True)
    data["source"] = "manual"

    try:
        interview = await svc.create_interview(user_id=user_id, data=data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info(
        "手动创建面试记录成功",
        user_id=str(user_id),
        interview_id=str(interview.id),
    )
    return _ok(_interview_to_dict(interview), message="面试记录创建成功")


# ---------------------------------------------------------------------------
# GET /{interview_id} —— 获取单条面试记录
# ---------------------------------------------------------------------------
@router.get("/{interview_id}", summary="获取面试详情")
async def get_interview(
    interview_id: UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取单条面试记录的详细信息。

    Path Parameters:
        - **interview_id**: 面试记录 UUID。

    Returns:
        {code: 200, data: {…}}

    Raises:
        HTTPException 404: 面试记录不存在或不属于当前用户。
    """
    user_id: UUID = current_user["user_id"]

    stmt = select(Interview).where(
        Interview.id == interview_id,
        Interview.user_id == user_id,
    )
    result = await db.execute(stmt)
    interview = result.scalars().first()

    if interview is None:
        raise HTTPException(status_code=404, detail="面试记录不存在")

    logger.info("面试详情查询完成", interview_id=str(interview_id))
    return _ok(_interview_to_dict(interview))


# ---------------------------------------------------------------------------
# PATCH /{interview_id} —— 更新面试记录
# ---------------------------------------------------------------------------
@router.patch("/{interview_id}", summary="更新面试记录")
async def update_interview(
    interview_id: UUID,
    body: UpdateInterviewRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """部分更新面试记录，仅传入的字段会被更新。

    Path Parameters:
        - **interview_id**: 面试记录 UUID。

    Request Body:
        所有字段均为可选，传入的字段将覆盖原值。

    Returns:
        {code: 200, data: {…}, message: "操作成功"}

    Raises:
        HTTPException 400: 没有提供任何更新字段。
        HTTPException 404: 面试记录不存在或不属于当前用户。
    """
    user_id: UUID = current_user["user_id"]

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="没有提供任何更新字段")

    # 校验所有权
    stmt_check = select(Interview).where(
        Interview.id == interview_id,
        Interview.user_id == user_id,
    )
    result = await db.execute(stmt_check)
    existing = result.scalars().first()

    if existing is None:
        raise HTTPException(status_code=404, detail="面试记录不存在或不属于当前用户")

    # 添加更新时间戳
    updates["updated_at"] = datetime.now(timezone.utc)

    stmt = (
        update(Interview)
        .where(Interview.id == interview_id, Interview.user_id == user_id)
        .values(**updates)
    )
    await db.execute(stmt)
    await db.commit()

    # 重新获取更新后的记录
    refresh_result = await db.execute(stmt_check)
    updated = refresh_result.scalars().first()

    logger.info(
        "面试记录更新成功",
        interview_id=str(interview_id),
        user_id=str(user_id),
        fields=list(updates.keys()),
    )
    return _ok(_interview_to_dict(updated), message="面试记录更新成功")


# ---------------------------------------------------------------------------
# DELETE /{interview_id} —— 删除面试记录
# ---------------------------------------------------------------------------
@router.delete("/{interview_id}", summary="删除面试记录")
async def delete_interview(
    interview_id: UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """删除面试记录。

    Path Parameters:
        - **interview_id**: 面试记录 UUID。

    Returns:
        {code: 200, data: null, message: "面试记录已删除"}

    Raises:
        HTTPException 404: 面试记录不存在或不属于当前用户。
    """
    user_id: UUID = current_user["user_id"]
    svc = get_interview_service(db)

    try:
        await svc.delete_interview(interview_id=interview_id, user_id=user_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    logger.info("面试记录删除成功", interview_id=str(interview_id), user_id=str(user_id))
    return _ok(None, message="面试记录已删除")


# ---------------------------------------------------------------------------
# POST /extract/{message_id} —— 从消息中提取面试信息
# ---------------------------------------------------------------------------
@router.post("/extract/{message_id}", summary="从消息提取面试信息")
async def extract_interview_from_message(
    message_id: UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """从指定消息中 AI 提取面试邀请信息，自动创建面试记录。

    流程：
    1. 查询消息内容
    2. 调用 AI 分析是否为面试邀请
    3. 若检测到面试邀请，自动创建 Interview 记录
    4. 返回提取结果

    Path Parameters:
        - **message_id**: 来源消息 UUID。

    Returns:
        {code: 200, data: {has_interview, position, company, …}}

    Raises:
        HTTPException 404: 消息不存在或不属于当前用户。
        HTTPException 500: AI 提取失败。
    """
    user_id: UUID = current_user["user_id"]
    svc = get_interview_service(db)

    extracted = await svc.extract_from_message(
        user_id=user_id,
        message_id=message_id,
    )

    if extracted is None:
        raise HTTPException(status_code=404, detail="消息不存在或不属于当前用户")

    logger.info(
        "面试信息提取完成",
        user_id=str(user_id),
        message_id=str(message_id),
        has_interview=extracted.get("has_interview", False),
    )
    return _ok(extracted, message="面试信息提取完成")

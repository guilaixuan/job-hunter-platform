"""
AI 匹配分析路由。

提供：
- 岗位与简历的匹配度分析（单次 + SSE 流式）
- 分析报告的 CRUD
- 用户分析趋势统计
- 简历优化快捷入口（委托 resume_service）

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, AsyncGenerator
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.analysis_service import AnalysisService, get_analysis_service
from src.application.services.resume_service import ResumeService, get_resume_service
from src.infrastructure.database.session import get_db

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/analysis", tags=["Analysis"])


# ---------------------------------------------------------------------------
# 统一响应
# ---------------------------------------------------------------------------
def _ok(data: Any, message: str = "操作成功") -> dict[str, Any]:
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class AnalyzeRequest(BaseModel):
    """匹配分析请求体"""

    job_id: UUID = Field(..., description="目标岗位 ID")
    resume_id: UUID | None = Field(
        default=None, description="简历 ID，不传则使用当前用户的默认简历"
    )


class ReportOut(BaseModel):
    """分析报告输出"""

    match_score: float = Field(..., description="匹配得分，0-100")
    competitive_advantages: list[str] = Field(
        default_factory=list, description="竞争力优势列表"
    )
    disadvantages: list[str] = Field(
        default_factory=list, description="劣势分析列表"
    )
    improvement_suggestions: list[dict[str, str]] = Field(
        default_factory=list,
        description="改进建议，每项含 aspect/current_status/suggested_action/priority",
    )
    learning_path: list[dict[str, str]] = Field(
        default_factory=list,
        description="学习路径，每项含 topic/resources/estimated_time/reason",
    )
    is_cached: bool = Field(default=False, description="是否来自缓存")
    report_id: UUID = Field(..., description="报告唯一标识")
    created_at: datetime = Field(..., description="报告生成时间")


class TrendsOut(BaseModel):
    """分析趋势输出"""

    avg_score_over_time: list[dict[str, Any]] = Field(
        default_factory=list, description="平均分数随时间变化趋势"
    )
    improving_skills: list[str] = Field(
        default_factory=list, description="正在提升的技能"
    )
    weak_areas: list[str] = Field(
        default_factory=list, description="薄弱领域"
    )
    total_analyses: int = Field(default=0, description="总分析次数")
    latest_score: float | None = Field(default=None, description="最新匹配得分")


class ResumeOptimizeRequest(BaseModel):
    """简历优化快捷请求"""

    job_id: UUID = Field(..., description="目标岗位 ID")
    resume_id: UUID = Field(..., description="简历 ID")


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------


def _serialize_report(report: Any) -> dict[str, Any]:
    """将 AnalysisReport 领域实体、ORM 对象或 dict 序列化为统一字典。

    支持 Pydantic 模型（.model_dump()）、ORM 对象（getattr）、
    以及服务层返回的普通 dict（直接标准化字段名）。
    """
    # ---- Pydantic 模型 ----
    if hasattr(report, "model_dump") and callable(report.model_dump):
        return report.model_dump(mode="json")

    # ---- 已经是 dict → 标准化字段名 ----
    if isinstance(report, dict):
        return {
            "report_id": str(report.get("report_id", report.get("id", ""))),
            "match_score": float(report.get("match_score", 0)),
            "competitive_advantages": list(report.get("competitive_advantages", [])),
            "disadvantages": list(report.get("disadvantages", [])),
            "improvement_suggestions": list(
                report.get("improvement_suggestions", [])
            ),
            "learning_path": list(report.get("learning_path", [])),
            "is_cached": bool(report.get("is_cached", False)),
            "created_at": (
                report["created_at"].isoformat()
                if isinstance(report.get("created_at"), datetime)
                else str(report.get("created_at", ""))
            ),
        }

    # ---- ORM 对象回退 ----
    return {
        "report_id": str(getattr(report, "id", "")),
        "match_score": float(getattr(report, "match_score", 0)),
        "competitive_advantages": list(getattr(report, "competitive_advantages", [])),
        "disadvantages": list(getattr(report, "disadvantages", [])),
        "improvement_suggestions": list(
            getattr(report, "improvement_suggestions", [])
        ),
        "learning_path": list(getattr(report, "learning_path", [])),
        "is_cached": bool(getattr(report, "is_cached", False)),
        "created_at": (
            getattr(report, "created_at").isoformat()
            if getattr(report, "created_at", None)
            else None
        ),
    }


# ---------------------------------------------------------------------------
# POST /match —— 运行匹配分析（非流式）
# ---------------------------------------------------------------------------

@router.post("/match", summary="运行匹配分析")
async def run_match_analysis(
    body: AnalyzeRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """对指定岗位和简历执行 AI 匹配度分析。

    如果该（job_id, resume_id, user_id）组合在 72 小时内
    已生成过分析报告，则直接返回缓存的报告，不再重复调用 AI。

    若 body.resume_id 为 None，服务层将自动使用用户当前简历。

    Request Body:
        - **job_id**: 目标岗位 UUID。
        - **resume_id** (可选): 简历 UUID，不传则使用默认简历。

    Returns:
        {code: 200, data: ReportOut}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_analysis_service(db)

    try:
        report = await svc.analyze_match(
            job_id=body.job_id,
            resume_id=body.resume_id,
            user_id=user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error(
            "匹配分析失败",
            job_id=str(body.job_id),
            resume_id=str(body.resume_id) if body.resume_id else None,
            user_id=str(user_id),
            error=str(exc),
        )
        raise HTTPException(status_code=500, detail="匹配分析失败，请稍后重试") from exc

    result = _serialize_report(report)
    logger.info(
        "匹配分析完成",
        job_id=str(body.job_id),
        report_id=str(result.get("report_id", "")),
        is_cached=result.get("is_cached", False),
    )
    return _ok(result)


# ---------------------------------------------------------------------------
# POST /match/stream —— 运行匹配分析（SSE 流式）
# ---------------------------------------------------------------------------

@router.post("/match/stream", summary="流式匹配分析")
async def run_match_analysis_stream(
    body: AnalyzeRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """以 SSE（Server-Sent Events）流式返回匹配分析过程。

    事件阶段：
        - ``stage: "fetching"``  → 正在获取岗位与简历信息
        - ``stage: "analyzing"`` → 正在调用 AI 进行匹配分析
        - ``stage: "content"``   → AI 实时输出的内容片段
        - ``stage: "result"``    → 分析完成，返回完整报告数据
        - ``[DONE]``             → 流结束标志

    Request Body:
        - **job_id**: 目标岗位 UUID。
        - **resume_id** (可选): 简历 UUID。

    Returns:
        StreamingResponse (text/event-stream)
    """
    user_id = UUID(current_user["user_id"])

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            # 阶段1：获取信息
            yield f"data: {json.dumps({'stage': 'fetching', 'message': '正在获取岗位信息...'}, ensure_ascii=False)}\n\n"

            svc = get_analysis_service(db)

            # 阶段2：分析中
            yield f"data: {json.dumps({'stage': 'analyzing', 'message': '正在分析匹配度...'}, ensure_ascii=False)}\n\n"

            # 阶段3：流式 AI 内容
            async for chunk in svc.analyze_match_stream(
                job_id=body.job_id,
                resume_id=body.resume_id,
                user_id=user_id,
            ):
                if chunk == "[DONE]":
                    # 流结束 → 查询最新保存的完整报告
                    break
                if chunk.startswith("错误："):
                    error_msg = chunk[3:]
                    yield f"data: {json.dumps({'stage': 'error', 'message': error_msg}, ensure_ascii=False)}\n\n"
                    return
                # AI 内容增量
                yield f"data: {json.dumps({'stage': 'content', 'content': chunk}, ensure_ascii=False)}\n\n"

            # 阶段4：发送完整分析结果
            reports = await svc.get_reports_for_job(
                user_id=user_id,
                job_id=body.job_id,
            )
            if reports:
                latest_report = reports[0]  # created_at DESC
                yield f"data: {json.dumps({'stage': 'result', 'data': latest_report}, ensure_ascii=False, default=str)}\n\n"

            yield "data: [DONE]\n\n"

        except ValueError as exc:
            yield f"data: {json.dumps({'stage': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"
        except Exception as exc:
            logger.error(
                "流式匹配分析失败",
                job_id=str(body.job_id),
                user_id=str(user_id),
                error=str(exc),
            )
            yield f"data: {json.dumps({'stage': 'error', 'message': '分析过程出错，请稍后重试'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# GET /reports —— 获取用户分析报告列表
# ---------------------------------------------------------------------------

@router.get("/reports", summary="获取分析报告列表")
async def list_reports(
    job_id: UUID | None = Query(default=None, description="按岗位筛选"),
    page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页条数"),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的所有匹配分析报告，支持按岗位筛选与分页。

    Query Parameters:
        - **job_id** (可选): 岗位 UUID，用于筛选特定岗位的报告。
        - **page**: 页码，默认 1。
        - **page_size**: 每页条数，默认 20，最大 100。

    Returns:
        {code: 200, data: {items: [...], total: int, page: int, page_size: int}}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_analysis_service(db)

    reports, total = await svc.list_reports(
        user_id=user_id,
        job_id=job_id,
        page=page,
        page_size=page_size,
    )

    items = [_serialize_report(r) for r in reports]

    logger.info(
        "分析报告列表查询完成",
        user_id=str(user_id),
        total=total,
        page=page,
    )
    return _ok({
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


# ---------------------------------------------------------------------------
# GET /reports/{report_id} —— 获取单份报告
# ---------------------------------------------------------------------------

@router.get("/reports/{report_id}", summary="获取单份分析报告")
async def get_report(
    report_id: UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取指定 ID 的分析报告详情。

    需通过所有权校验：仅报告所属用户可查看。

    Path Parameters:
        - **report_id**: 报告 UUID。

    Returns:
        {code: 200, data: ReportOut}

    Raises:
        HTTPException 404: 报告不存在或不属于当前用户。
    """
    user_id = UUID(current_user["user_id"])
    svc = get_analysis_service(db)

    report = await svc.get_report(report_id=report_id, user_id=user_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")

    logger.info("分析报告详情查询完成", report_id=str(report_id))
    return _ok(_serialize_report(report))


# ---------------------------------------------------------------------------
# DELETE /reports/{report_id} —— 删除报告
# ---------------------------------------------------------------------------

@router.delete("/reports/{report_id}", summary="删除分析报告")
async def delete_report(
    report_id: UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """删除指定 ID 的分析报告。

    需通过所有权校验：仅报告所属用户可删除。

    Path Parameters:
        - **report_id**: 报告 UUID。

    Returns:
        {code: 200, data: None, message: "报告已删除"}

    Raises:
        HTTPException 404: 报告不存在或不属于当前用户。
    """
    user_id = UUID(current_user["user_id"])
    svc = get_analysis_service(db)

    try:
        await svc.delete_report(report_id=report_id, user_id=user_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    logger.info("分析报告已删除", report_id=str(report_id))
    return _ok(None, message="报告已删除")


# ---------------------------------------------------------------------------
# GET /trends —— 获取分析趋势
# ---------------------------------------------------------------------------

@router.get("/trends", summary="获取分析趋势")
async def get_trends(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取当前用户的匹配分析趋势数据。

    包含平均分变化趋势、已提升技能、薄弱领域、总分析次数、
    以及最新匹配得分。

    Returns:
        {code: 200, data: TrendsOut}
    """
    user_id = UUID(current_user["user_id"])
    svc = get_analysis_service(db)

    trends_data = await svc.get_trends(user_id=user_id)

    logger.info("分析趋势查询完成", user_id=str(user_id))
    return _ok(trends_data)


# ---------------------------------------------------------------------------
# POST /resume-optimize —— 快捷简历优化
# ---------------------------------------------------------------------------

@router.post("/resume-optimize", summary="快捷简历优化")
async def resume_optimize(
    body: ResumeOptimizeRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """基于指定岗位，快速对简历进行 AI 优化（SSE 流式返回）。

    本接口是分析模块与简历优化之间的桥梁：
    先从分析中获取岗位上下文，再委托 ResumeService 执行流式优化。

    Request Body:
        - **job_id**: 目标岗位 UUID。
        - **resume_id**: 要优化的简历 UUID。

    Returns:
        StreamingResponse (text/event-stream)，逐块返回优化后的 Markdown 文本。
        事件格式：``data: {"content": "..."}``，结束时发送 ``data: [DONE]``。

    Raises:
        HTTPException 404: 简历不存在或不属于当前用户。
        HTTPException 404: 岗位不存在。
    """
    from src.application.services.job_service import JobService, get_job_service

    user_id = UUID(current_user["user_id"])

    # 校验简历存在且属于当前用户
    resume_svc = get_resume_service(db)
    resume = await resume_svc.get_resume(body.resume_id, user_id)
    if resume is None:
        raise HTTPException(status_code=404, detail="简历不存在")

    # 获取岗位信息以构建优化上下文
    job_svc = get_job_service(db)
    job = await job_svc.get_job_detail(body.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="岗位不存在")

    job_context: dict[str, str] = {
        "job_title": getattr(job, "title", ""),
        "company": getattr(job, "company", ""),
        "responsibilities": getattr(job, "responsibilities", "") or "",
        "requirements": getattr(job, "requirements", "") or "",
    }

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            async for chunk in resume_svc.optimize_resume(
                body.resume_id, user_id, job_context
            ):
                yield f"data: {json.dumps({'content': chunk}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as exc:
            logger.error(
                "快捷简历优化失败",
                job_id=str(body.job_id),
                resume_id=str(body.resume_id),
                user_id=str(user_id),
                error=str(exc),
            )
            yield f"data: {json.dumps({'error': str(exc)}, ensure_ascii=False)}\n\n"

    logger.info(
        "快捷简历优化开始",
        job_id=str(body.job_id),
        resume_id=str(body.resume_id),
        user_id=str(user_id),
    )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

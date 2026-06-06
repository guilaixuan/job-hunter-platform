"""Resume management router — CRUD + AI optimization with SSE streaming."""

from __future__ import annotations

import json
import uuid
from typing import Any, AsyncGenerator, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.resume_service import ResumeService, get_resume_service
from src.infrastructure.database.session import get_db

router = APIRouter(prefix="/resumes", tags=["resumes"])


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------

class EducationItem(BaseModel):
    school: str
    degree: str
    major: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    gpa: Optional[float] = None


class InternshipItem(BaseModel):
    company: str
    position: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    description: Optional[str] = None


class ProjectItem(BaseModel):
    name: str
    role: Optional[str] = None
    description: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)


class CreateResumeRequest(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    education: list[EducationItem] = Field(default_factory=list)
    internships: list[InternshipItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    awards: list[str] = Field(default_factory=list)
    is_current: bool = False


class UpdateResumeRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    education: Optional[list[EducationItem]] = None
    internships: Optional[list[InternshipItem]] = None
    projects: Optional[list[ProjectItem]] = None
    skills: Optional[list[str]] = None
    awards: Optional[list[str]] = None
    is_current: Optional[bool] = None


class OptimizeRequest(BaseModel):
    job_context: Optional[dict[str, Any]] = None


class SaveOptimizedRequest(BaseModel):
    markdown: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok(data: Any, message: str = "success") -> dict[str, Any]:
    return {"code": 200, "message": message, "data": data}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/")
async def list_resumes(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all resumes belonging to the current user."""
    user_id: uuid.UUID = current_user["user_id"]
    svc = get_resume_service(db)
    resumes = await svc.list_resumes(user_id)
    return _ok(resumes)


@router.get("/{resume_id}")
async def get_resume(
    resume_id: uuid.UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a single resume.  Returns 404 if not found or not owned."""
    user_id: uuid.UUID = current_user["user_id"]
    svc = get_resume_service(db)
    resume = await svc.get_resume(resume_id, user_id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume not found")
    return _ok(resume)


@router.post("/")
async def create_resume(
    body: CreateResumeRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new resume for the current user."""
    user_id: uuid.UUID = current_user["user_id"]
    svc = get_resume_service(db)
    resume = await svc.create_resume(user_id, body.model_dump())
    return _ok(resume, message="Resume created")


@router.put("/{resume_id}")
async def update_resume(
    resume_id: uuid.UUID,
    body: UpdateResumeRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Partial update — only provided (non-None) fields are applied."""
    user_id: uuid.UUID = current_user["user_id"]
    svc = get_resume_service(db)

    # Collect only non-None fields from the request body
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    try:
        resume = await svc.update_resume(resume_id, user_id, updates)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _ok(resume, message="Resume updated")


@router.delete("/{resume_id}")
async def delete_resume(
    resume_id: uuid.UUID,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a resume.  Returns success message."""
    user_id: uuid.UUID = current_user["user_id"]
    svc = get_resume_service(db)
    try:
        await svc.delete_resume(resume_id, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _ok(None, message="Resume deleted")


@router.post("/{resume_id}/optimize")
async def optimize_resume(
    resume_id: uuid.UUID,
    body: OptimizeRequest = OptimizeRequest(),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stream AI-optimized resume content via Server-Sent Events."""
    user_id: uuid.UUID = current_user["user_id"]
    svc = get_resume_service(db)

    # Verify resume exists and belongs to user
    existing = await svc.get_resume(resume_id, user_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Resume not found")

    job_context: dict[str, str] = body.job_context or {}
    if "job_title" not in job_context:
        job_context["job_title"] = ""
    if "company" not in job_context:
        job_context["company"] = ""
    if "responsibilities" not in job_context:
        job_context["responsibilities"] = ""
    if "requirements" not in job_context:
        job_context["requirements"] = ""

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            async for chunk in svc.optimize_resume(
                resume_id, user_id, job_context
            ):
                yield f"data: {json.dumps({'content': chunk})}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{resume_id}/save-optimized")
async def save_optimized(
    resume_id: uuid.UUID,
    body: SaveOptimizedRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Persist an AI-optimized markdown version of the resume."""
    user_id: uuid.UUID = current_user["user_id"]
    svc = get_resume_service(db)
    try:
        await svc.save_optimized(resume_id, user_id, body.markdown)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _ok(None, message="Optimized resume saved")

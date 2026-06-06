"""
Job-resume match analysis service with multi-layer caching and streaming support.

Provides:
- Full match analysis with DB and AI-level caching (72h TTL)
- Streaming analysis with real-time SSE progress updates
- Report CRUD (get, list by job, delete)
- Trend analysis across historical reports

Layered caching strategy:
    1. DB-level: Check analysis_reports for existing result within 72h
    2. AI-level: AICostController (memory LRU + Redis) for AI response cache

All database operations use raw SQL via SQLAlchemy text() since no dedicated
ORM model exists for analysis_reports yet.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncGenerator
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.deepseek_client import DeepSeekAPIError, deepseek_client
from src.infrastructure.ai.prompts import JOB_MATCH_PROMPT
from src.infrastructure.database.models.job import Job
from src.infrastructure.database.models.resume import Resume

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

CACHE_TTL_SECONDS: int = 259200  # 72 小时 = 3 天
DEFAULT_MATCH_SCORE: float = 0.0
DEFAULT_MODEL: str = "deepseek-chat"
DEFAULT_TEMPERATURE: float = 0.3  # 分析任务用较低温度以获得更一致的结果
DEFAULT_MAX_TOKENS: int = 4096

# 分析报告表名
_ANALYSIS_TABLE: str = "analysis_reports"


# ---------------------------------------------------------------------------
# AnalysisService
# ---------------------------------------------------------------------------


class AnalysisService:
    """Job-resume match analysis service.

    Encapsulates the full pipeline: DB cache check, job/resume fetching,
    prompt construction, DeepSeek API call (with cost-controlled caching),
    response parsing, result persistence, and trend analysis.

    All database operations use the injected AsyncSession — the service
    does not own transactions or connection lifecycle.

    Attributes:
        db: SQLAlchemy async session, injected by caller.
        client: DeepSeek API client (module-level singleton).
        cost_control: AI cost controller with LRU + Redis caching.
    """

    def __init__(self, db: AsyncSession) -> None:
        """Initialize the analysis service.

        Args:
            db: SQLAlchemy async session, typically from FastAPI dependency.
        """
        self.db = db
        self.client = deepseek_client
        # 使用全局单例，避免缓存碎片化
        from src.infrastructure.ai.cost_control import ai_cost_controller

        self.cost_control = ai_cost_controller
        logger.debug("analysis_service.initialized")

    # ------------------------------------------------------------------
    # 公共方法：完整匹配分析
    # ------------------------------------------------------------------

    async def analyze_match(
        self,
        user_id: UUID,
        job_id: UUID,
        resume_id: UUID | None = None,
    ) -> dict[str, Any]:
        """Full match analysis between a job and a resume.

        Steps:
        1. Check if analysis already exists in DB (cache hit)
           - If exists and is_cached=True and less than 72h old, return cached
        2. Fetch job detail from jobs table
        3. Fetch resume (use resume_id if provided, else find user's current resume)
           - If no resume found, raise ValueError("请先创建简历")
        4. Build prompt using JOB_MATCH_PROMPT from prompts.py
        5. Call DeepSeek chat() with the prompt (via cost controller)
        6. Parse JSON response (handle malformed JSON gracefully)
        7. Save to analysis_reports table
        8. Return structured result dict

        Args:
            user_id:  User unique identifier.
            job_id:   Target job unique identifier.
            resume_id: Resume identifier. If None, the user's current resume
                       (is_current=True) is used.

        Returns:
            {
                "match_score": 85,
                "competitive_advantages": ["..."],
                "disadvantages": ["..."],
                "improvement_suggestions": [{aspect, current_status, suggested_action, priority}],
                "learning_path": [{topic, resources, estimated_time, reason}],
                "is_cached": false,
                "report_id": "uuid"
            }

        Raises:
            ValueError: When job not found, resume not found, or other data issues.
            DeepSeekAPIError: When the AI API returns an error.
        """
        # ---- 1. Fetch job ----
        job: Job | None = await self._fetch_job(job_id)
        if job is None:
            raise ValueError("岗位不存在")

        # ---- 2. Fetch / resolve resume ----
        resume: Resume | None = await self._resolve_resume(user_id, resume_id)
        if resume is None:
            raise ValueError("请先创建简历")

        resolved_resume_id: UUID = resume.id

        # ---- 3. Check DB cache ----
        cached: dict[str, Any] | None = await self._check_db_cache(
            user_id, job_id, resolved_resume_id
        )
        if cached is not None:
            logger.info(
                "analysis_service.db_cache_hit",
                user_id=str(user_id),
                job_id=str(job_id),
                resume_id=str(resolved_resume_id),
                report_id=cached.get("report_id"),
            )
            return cached

        # ---- 4. Build prompt ----
        resume_dict: dict[str, Any] = self._resume_to_dict(resume)
        prompt: str = self._build_analysis_prompt(job, resume_dict)

        messages: list[dict[str, str]] = [{"role": "user", "content": prompt}]

        # ---- 5. Call DeepSeek via cost controller ----
        raw_ai_response: str = ""
        try:
            async def _compute_fn(
                msgs: list[dict[str, str]], model: str
            ) -> dict[str, Any]:
                nonlocal raw_ai_response
                resp: dict[str, Any] = await self.client.chat(
                    msgs,
                    model=model,
                    temperature=DEFAULT_TEMPERATURE,
                    max_tokens=DEFAULT_MAX_TOKENS,
                )
                # Capture raw content for storage
                choices: list[dict[str, Any]] = resp.get("choices", [])
                if choices:
                    raw_ai_response = choices[0].get("message", {}).get("content", "")
                return resp

            api_result: dict[str, Any] = await self.cost_control.get_or_compute(
                messages=messages,
                model=DEFAULT_MODEL,
                compute_fn=_compute_fn,
            )

            # Extract content from API response
            if not raw_ai_response:
                choices = api_result.get("choices", [])
                if choices:
                    raw_ai_response = choices[0].get("message", {}).get("content", "")

        except DeepSeekAPIError:
            logger.error(
                "analysis_service.deepseek_api_error",
                user_id=str(user_id),
                job_id=str(job_id),
            )
            raise
        except Exception as exc:
            logger.error(
                "analysis_service.ai_call_failed",
                user_id=str(user_id),
                job_id=str(job_id),
                error=str(exc),
            )
            raise DeepSeekAPIError(
                status_code=0,
                message=f"AI 分析服务暂时不可用，请稍后重试: {exc}",
            ) from exc

        # ---- 6. Parse AI response ----
        parsed: dict[str, Any] = self._parse_ai_response(raw_ai_response)

        # ---- 7. Save to DB ----
        report_id: UUID = await self._save_report(
            user_id=user_id,
            job_id=job_id,
            resume_id=resolved_resume_id,
            match_score=parsed.get("match_score", DEFAULT_MATCH_SCORE),
            competitive_advantages=parsed.get("competitive_advantages", []),
            disadvantages=parsed.get("disadvantages", []),
            improvement_suggestions=parsed.get("improvement_suggestions", []),
            learning_path=parsed.get("learning_path", []),
            raw_ai_response=raw_ai_response,
            is_cached=True,
        )

        return {
            "match_score": parsed.get("match_score", DEFAULT_MATCH_SCORE),
            "competitive_advantages": parsed.get("competitive_advantages", []),
            "disadvantages": parsed.get("disadvantages", []),
            "improvement_suggestions": parsed.get("improvement_suggestions", []),
            "learning_path": parsed.get("learning_path", []),
            "is_cached": False,
            "report_id": str(report_id),
        }

    # ------------------------------------------------------------------
    # 公共方法：流式匹配分析
    # ------------------------------------------------------------------

    async def analyze_match_stream(
        self,
        user_id: UUID,
        job_id: UUID,
        resume_id: UUID | None = None,
    ) -> AsyncGenerator[str, None]:
        """Streaming version of analyze_match.

        Yields progress messages as SSE text chunks:
        - "正在获取岗位信息..."
        - "正在分析简历匹配度..."
        - "正在生成优化建议..."
        - Then the actual AI response chunks (SSE-formatted JSON lines)
        - Finally: [DONE] marker

        This gives the user real-time feedback during analysis.
        The caller is responsible for wrapping yielded strings in
        ``data: ...`` SSE framing.

        Args:
            user_id:  User unique identifier.
            job_id:   Target job unique identifier.
            resume_id: Resume identifier. If None, user's current resume is used.

        Yields:
            String chunks: progress messages, AI content deltas, and [DONE].

        Raises:
            ValueError: When job not found or resume not found.
            DeepSeekAPIError: When the AI API returns an error.
        """
        # ---- 1. Fetch job ----
        yield "正在获取岗位信息..."
        job: Job | None = await self._fetch_job(job_id)
        if job is None:
            yield "错误：岗位不存在"
            yield "[DONE]"
            return

        # ---- 2. Fetch / resolve resume ----
        yield "正在获取简历数据..."
        resume: Resume | None = await self._resolve_resume(user_id, resume_id)
        if resume is None:
            yield "错误：请先创建简历"
            yield "[DONE]"
            return

        resolved_resume_id: UUID = resume.id

        # ---- 3. Check DB cache (fast path) ----
        cached: dict[str, Any] | None = await self._check_db_cache(
            user_id, job_id, resolved_resume_id
        )
        if cached is not None:
            logger.info(
                "analysis_service.stream_db_cache_hit",
                user_id=str(user_id),
                job_id=str(job_id),
            )
            yield json.dumps(cached, ensure_ascii=False)
            yield "[DONE]"
            return

        # ---- 4. Build prompt ----
        resume_dict: dict[str, Any] = self._resume_to_dict(resume)
        prompt: str = self._build_analysis_prompt(job, resume_dict)

        messages: list[dict[str, str]] = [{"role": "user", "content": prompt}]

        # ---- 5. Stream AI response ----
        yield "正在分析简历匹配度..."
        yield "正在生成优化建议..."

        collected_chunks: list[str] = []
        try:
            async for chunk in self.client.chat_stream(
                messages,
                model=DEFAULT_MODEL,
                temperature=DEFAULT_TEMPERATURE,
                max_tokens=DEFAULT_MAX_TOKENS,
            ):
                collected_chunks.append(chunk)
                yield chunk
        except DeepSeekAPIError:
            logger.error(
                "analysis_service.stream_api_error",
                user_id=str(user_id),
                job_id=str(job_id),
            )
            yield "错误：AI 分析服务暂时不可用，请稍后重试"
            yield "[DONE]"
            return
        except Exception as exc:
            logger.error(
                "analysis_service.stream_failed",
                user_id=str(user_id),
                job_id=str(job_id),
                error=str(exc),
            )
            yield f"错误：分析过程中出现异常: {exc}"
            yield "[DONE]"
            return

        # ---- 6. Parse and save ----
        raw_ai_response: str = "".join(collected_chunks)
        parsed: dict[str, Any] = self._parse_ai_response(raw_ai_response)

        try:
            report_id: UUID = await self._save_report(
                user_id=user_id,
                job_id=job_id,
                resume_id=resolved_resume_id,
                match_score=parsed.get("match_score", DEFAULT_MATCH_SCORE),
                competitive_advantages=parsed.get("competitive_advantages", []),
                disadvantages=parsed.get("disadvantages", []),
                improvement_suggestions=parsed.get("improvement_suggestions", []),
                learning_path=parsed.get("learning_path", []),
                raw_ai_response=raw_ai_response,
                is_cached=True,
            )
            logger.info(
                "analysis_service.stream_analysis_saved",
                user_id=str(user_id),
                job_id=str(job_id),
                report_id=str(report_id),
                match_score=parsed.get("match_score"),
            )
        except Exception as exc:
            logger.error(
                "analysis_service.stream_save_failed",
                user_id=str(user_id),
                job_id=str(job_id),
                error=str(exc),
            )
            # Even if save fails, the user still got the analysis in stream

        yield "[DONE]"

    # ------------------------------------------------------------------
    # 公共方法：获取单条报告
    # ------------------------------------------------------------------

    async def get_report(self, report_id: UUID, user_id: UUID) -> dict[str, Any] | None:
        """Get a saved analysis report by ID. Verify ownership.

        Args:
            report_id: Report unique identifier.
            user_id:   Owning user identifier (for ownership verification).

        Returns:
            Report dict with all fields, or None if not found / not owned.
        """
        sql = text(
            f"""
            SELECT id, user_id, job_id, resume_id, match_score,
                   competitive_advantages, disadvantages,
                   improvement_suggestions, learning_path,
                   is_cached, created_at
            FROM {_ANALYSIS_TABLE}
            WHERE id = :report_id AND user_id = :user_id
            """
        )
        result = await self.db.execute(
            sql,
            {"report_id": str(report_id), "user_id": str(user_id)},
        )
        row = result.fetchone()
        if row is None:
            logger.info(
                "analysis_service.report_not_found",
                report_id=str(report_id),
                user_id=str(user_id),
            )
            return None

        row_dict: dict[str, Any] = dict(row._mapping)
        return self._row_to_report_dict(row_dict)

    # ------------------------------------------------------------------
    # 公共方法：获取岗位下所有报告
    # ------------------------------------------------------------------

    async def get_reports_for_job(
        self, user_id: UUID, job_id: UUID
    ) -> list[dict[str, Any]]:
        """Get all analysis reports for a specific job by a user.

        Ordered by creation time descending (newest first).

        Args:
            user_id: Owning user identifier.
            job_id:  Target job identifier.

        Returns:
            List of report dicts, empty list if none found.
        """
        sql = text(
            f"""
            SELECT id, user_id, job_id, resume_id, match_score,
                   competitive_advantages, disadvantages,
                   improvement_suggestions, learning_path,
                   is_cached, created_at
            FROM {_ANALYSIS_TABLE}
            WHERE user_id = :user_id AND job_id = :job_id
            ORDER BY created_at DESC
            """
        )
        result = await self.db.execute(
            sql,
            {"user_id": str(user_id), "job_id": str(job_id)},
        )
        rows = result.fetchall()

        reports: list[dict[str, Any]] = [
            self._row_to_report_dict(dict(row._mapping)) for row in rows
        ]

        logger.info(
            "analysis_service.reports_for_job",
            user_id=str(user_id),
            job_id=str(job_id),
            count=len(reports),
        )
        return reports

    # ------------------------------------------------------------------
    # 公共方法：分页获取用户报告列表
    # ------------------------------------------------------------------

    async def list_reports(
        self,
        user_id: UUID,
        job_id: UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated list of analysis reports for a user, optionally filtered by job.

        Args:
            user_id:   Owning user identifier.
            job_id:    Optional job filter.
            page:      Page number (1-indexed).
            page_size: Items per page (max 100).

        Returns:
            Tuple of (report dicts list, total count).
        """
        where_clauses = ["user_id = :user_id"]
        params: dict[str, Any] = {"user_id": str(user_id)}

        if job_id is not None:
            where_clauses.append("job_id = :job_id")
            params["job_id"] = str(job_id)

        where_sql = " AND ".join(where_clauses)

        # Total count
        count_sql = text(
            f"SELECT COUNT(*) FROM {_ANALYSIS_TABLE} WHERE {where_sql}"
        )
        count_result = await self.db.execute(count_sql, params)
        total: int = count_result.scalar_one()

        # Paginated query
        offset: int = (page - 1) * page_size
        data_sql = text(
            f"""
            SELECT id, user_id, job_id, resume_id, match_score,
                   competitive_advantages, disadvantages,
                   improvement_suggestions, learning_path,
                   is_cached, created_at
            FROM {_ANALYSIS_TABLE}
            WHERE {where_sql}
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
            """
        )
        params["limit"] = page_size
        params["offset"] = offset
        result = await self.db.execute(data_sql, params)
        rows = result.fetchall()

        reports = [
            self._row_to_report_dict(dict(row._mapping)) for row in rows
        ]

        logger.info(
            "analysis_service.list_reports",
            user_id=str(user_id),
            job_id=str(job_id) if job_id else None,
            total=total,
            page=page,
        )
        return reports, total

    # ------------------------------------------------------------------
    # 公共方法：趋势分析
    # ------------------------------------------------------------------

    async def get_trends(self, user_id: UUID) -> dict[str, Any]:
        """Get analysis trends over time.

        Aggregates historical reports to surface:
        - avg_score_over_time: Daily average match scores
        - improving_skills: Competitive advantages appearing more in recent reports
        - weak_areas: Common disadvantage themes across reports
        - total_analyses: Total report count
        - latest_score: Most recent match_score

        Args:
            user_id: Owning user identifier.

        Returns:
            Trend analysis dict.
        """
        logger.info("analysis_service.get_trends", user_id=str(user_id))

        # ---- Total count ----
        count_sql = text(
            f"SELECT COUNT(*) FROM {_ANALYSIS_TABLE} WHERE user_id = :user_id"
        )
        count_result = await self.db.execute(
            count_sql, {"user_id": str(user_id)}
        )
        total_analyses: int = count_result.scalar_one()

        if total_analyses == 0:
            return {
                "avg_score_over_time": [],
                "improving_skills": [],
                "weak_areas": [],
                "total_analyses": 0,
                "latest_score": None,
            }

        # ---- Average score over time (daily) ----
        avg_sql = text(
            f"""
            SELECT DATE(created_at) AS report_date,
                   ROUND(AVG(match_score)::numeric, 1) AS avg_score,
                   COUNT(*) AS report_count
            FROM {_ANALYSIS_TABLE}
            WHERE user_id = :user_id
            GROUP BY DATE(created_at)
            ORDER BY report_date ASC
            """
        )
        avg_result = await self.db.execute(
            avg_sql, {"user_id": str(user_id)}
        )
        avg_score_over_time: list[dict[str, Any]] = [
            {
                "date": str(row[0]),
                "avg_score": float(row[1]) if row[1] is not None else 0.0,
                "report_count": row[2],
            }
            for row in avg_result.fetchall()
        ]

        # ---- Latest score ----
        latest_sql = text(
            f"""
            SELECT match_score
            FROM {_ANALYSIS_TABLE}
            WHERE user_id = :user_id
            ORDER BY created_at DESC
            LIMIT 1
            """
        )
        latest_result = await self.db.execute(
            latest_sql, {"user_id": str(user_id)}
        )
        latest_row = latest_result.fetchone()
        latest_score: float | None = (
            float(latest_row[0]) if latest_row and latest_row[0] is not None else None
        )

        # ---- Weak areas: aggregate common disadvantages ----
        weak_sql = text(
            f"""
            SELECT disadvantages
            FROM {_ANALYSIS_TABLE}
            WHERE user_id = :user_id
              AND disadvantages IS NOT NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        )
        weak_result = await self.db.execute(
            weak_sql, {"user_id": str(user_id)}
        )
        weak_areas: list[str] = self._aggregate_text_list(
            weak_result.fetchall(), column_index=0
        )

        # ---- Improving skills: competitive advantages appearing recently ----
        improving_sql = text(
            f"""
            SELECT competitive_advantages
            FROM {_ANALYSIS_TABLE}
            WHERE user_id = :user_id
              AND competitive_advantages IS NOT NULL
            ORDER BY created_at DESC
            LIMIT 20
            """
        )
        improving_result = await self.db.execute(
            improving_sql, {"user_id": str(user_id)}
        )
        improving_skills: list[str] = self._aggregate_text_list(
            improving_result.fetchall(), column_index=0
        )

        logger.info(
            "analysis_service.trends_complete",
            user_id=str(user_id),
            total_analyses=total_analyses,
            latest_score=latest_score,
        )

        return {
            "avg_score_over_time": avg_score_over_time,
            "improving_skills": improving_skills,
            "weak_areas": weak_areas,
            "total_analyses": total_analyses,
            "latest_score": latest_score,
        }

    # ------------------------------------------------------------------
    # 公共方法：删除报告
    # ------------------------------------------------------------------

    async def delete_report(self, report_id: UUID, user_id: UUID) -> bool:
        """Delete a report. Verifies ownership before deletion.

        Args:
            report_id: Report unique identifier.
            user_id:   Owning user identifier.

        Returns:
            True if a row was deleted, False otherwise.
        """
        sql = text(
            f"""
            DELETE FROM {_ANALYSIS_TABLE}
            WHERE id = :report_id AND user_id = :user_id
            """
        )
        result = await self.db.execute(
            sql,
            {"report_id": str(report_id), "user_id": str(user_id)},
        )
        await self.db.commit()

        deleted: bool = result.rowcount is not None and result.rowcount > 0

        logger.info(
            "analysis_service.report_deleted",
            report_id=str(report_id),
            user_id=str(user_id),
            deleted=deleted,
        )
        return deleted

    # ------------------------------------------------------------------
    # 私有方法：数据库缓存检查
    # ------------------------------------------------------------------

    async def _check_db_cache(
        self,
        user_id: UUID,
        job_id: UUID,
        resume_id: UUID,
    ) -> dict[str, Any] | None:
        """Check if a cached analysis exists in the database.

        A cached report must:
        - Match user_id, job_id, resume_id
        - Have is_cached = True
        - Be created within the CACHE_TTL (72 hours)

        Args:
            user_id:  User identifier.
            job_id:   Job identifier.
            resume_id: Resume identifier.

        Returns:
            Parsed report dict if cache hit, None otherwise.
        """
        cache_cutoff: datetime = datetime.now(timezone.utc) - timedelta(
            seconds=CACHE_TTL_SECONDS
        )

        sql = text(
            f"""
            SELECT id, user_id, job_id, resume_id, match_score,
                   competitive_advantages, disadvantages,
                   improvement_suggestions, learning_path,
                   is_cached, cache_hit_at, created_at
            FROM {_ANALYSIS_TABLE}
            WHERE user_id = :user_id
              AND job_id = :job_id
              AND resume_id = :resume_id
              AND is_cached = TRUE
              AND created_at > :cache_cutoff
            ORDER BY created_at DESC
            LIMIT 1
            """
        )
        result = await self.db.execute(
            sql,
            {
                "user_id": str(user_id),
                "job_id": str(job_id),
                "resume_id": str(resume_id),
                "cache_cutoff": cache_cutoff,
            },
        )
        row = result.fetchone()
        if row is None:
            return None

        row_dict: dict[str, Any] = dict(row._mapping)
        report: dict[str, Any] = self._row_to_report_dict(row_dict)
        report["is_cached"] = True
        report["report_id"] = report.get("id", "")

        # Update cache_hit_at timestamp
        update_sql = text(
            f"""
            UPDATE {_ANALYSIS_TABLE}
            SET cache_hit_at = :now
            WHERE id = :report_id
            """
        )
        await self.db.execute(
            update_sql,
            {
                "now": datetime.now(timezone.utc),
                "report_id": report["report_id"],
            },
        )
        await self.db.commit()

        return report

    # ------------------------------------------------------------------
    # 私有方法：数据获取
    # ------------------------------------------------------------------

    async def _fetch_job(self, job_id: UUID) -> Job | None:
        """Fetch a single job by ID.

        Args:
            job_id: Job unique identifier.

        Returns:
            Job ORM instance or None.
        """
        from sqlalchemy import select as _select

        stmt = _select(Job).where(Job.id == job_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def _resolve_resume(
        self, user_id: UUID, resume_id: UUID | None
    ) -> Resume | None:
        """Resolve which resume to use for analysis.

        If resume_id is provided, fetch that specific resume (verify ownership).
        Otherwise, fetch the user's current resume (is_current=True).

        Args:
            user_id:   Owning user identifier.
            resume_id: Specific resume ID, or None for current.

        Returns:
            Resume ORM instance or None.
        """
        from sqlalchemy import select as _select

        if resume_id is not None:
            stmt = _select(Resume).where(
                Resume.id == resume_id, Resume.user_id == user_id
            )
        else:
            stmt = (
                _select(Resume)
                .where(Resume.user_id == user_id, Resume.is_current == True)  # noqa: E712
                .limit(1)
            )

        result = await self.db.execute(stmt)
        return result.scalars().first()

    # ------------------------------------------------------------------
    # 私有方法：报告持久化
    # ------------------------------------------------------------------

    async def _save_report(
        self,
        user_id: UUID,
        job_id: UUID,
        resume_id: UUID,
        match_score: float,
        competitive_advantages: list[str],
        disadvantages: list[str],
        improvement_suggestions: list[dict[str, Any]],
        learning_path: list[dict[str, Any]],
        raw_ai_response: str,
        is_cached: bool,
    ) -> UUID:
        """Save an analysis report to the database.

        Args:
            user_id:                 Owning user identifier.
            job_id:                  Target job identifier.
            resume_id:               Resume used for analysis.
            match_score:             Overall match score (0-100).
            competitive_advantages:  List of advantage strings.
            disadvantages:           List of disadvantage strings.
            improvement_suggestions: List of improvement suggestion dicts.
            learning_path:           List of learning path item dicts.
            raw_ai_response:         Raw AI response text for debugging.
            is_cached:               Whether this is a cached result.

        Returns:
            The UUID of the newly created report.
        """
        import uuid as _uuid

        report_id: UUID = _uuid.uuid4()
        now: datetime = datetime.now(timezone.utc)
        cache_hit_at: datetime | None = now if is_cached else None

        sql = text(
            f"""
            INSERT INTO {_ANALYSIS_TABLE}
                (id, user_id, job_id, resume_id, match_score,
                 competitive_advantages, disadvantages,
                 improvement_suggestions, learning_path,
                 raw_ai_response, is_cached, cache_hit_at, created_at)
            VALUES
                (:id, :user_id, :job_id, :resume_id, :match_score,
                 :competitive_advantages::jsonb, :disadvantages::jsonb,
                 :improvement_suggestions::jsonb, :learning_path::jsonb,
                 :raw_ai_response, :is_cached, :cache_hit_at, :created_at)
            ON CONFLICT (user_id, job_id, resume_id)
            DO UPDATE SET
                match_score = EXCLUDED.match_score,
                competitive_advantages = EXCLUDED.competitive_advantages,
                disadvantages = EXCLUDED.disadvantages,
                improvement_suggestions = EXCLUDED.improvement_suggestions,
                learning_path = EXCLUDED.learning_path,
                raw_ai_response = EXCLUDED.raw_ai_response,
                is_cached = EXCLUDED.is_cached,
                cache_hit_at = EXCLUDED.cache_hit_at,
                created_at = EXCLUDED.created_at
            """
        )
        await self.db.execute(
            sql,
            {
                "id": str(report_id),
                "user_id": str(user_id),
                "job_id": str(job_id),
                "resume_id": str(resume_id),
                "match_score": match_score,
                "competitive_advantages": json.dumps(
                    competitive_advantages, ensure_ascii=False
                ),
                "disadvantages": json.dumps(disadvantages, ensure_ascii=False),
                "improvement_suggestions": json.dumps(
                    improvement_suggestions, ensure_ascii=False
                ),
                "learning_path": json.dumps(learning_path, ensure_ascii=False),
                "raw_ai_response": raw_ai_response,
                "is_cached": is_cached,
                "cache_hit_at": cache_hit_at,
                "created_at": now,
            },
        )
        await self.db.commit()

        logger.debug(
            "analysis_service.report_saved",
            report_id=str(report_id),
            user_id=str(user_id),
            job_id=str(job_id),
            match_score=match_score,
        )
        return report_id

    # ------------------------------------------------------------------
    # 私有方法：提示词构建
    # ------------------------------------------------------------------

    def _build_analysis_prompt(self, job: Job, resume: dict[str, Any]) -> str:
        """Build the analysis prompt using JOB_MATCH_PROMPT template.

        Fills in the template placeholders:
        - {job_title}: The job title from the Job model.
        - {responsibilities}: AI-extracted responsibilities, or cleaned description.
        - {requirements}: AI-extracted requirements, or cleaned description.
        - {resume}: Formatted resume text from the dict representation.

        Args:
            job:    Job ORM instance.
            resume: Resume data as a dict (from _resume_to_dict).

        Returns:
            Fully rendered prompt string ready for the AI.
        """
        job_title: str = job.title or "未知岗位"

        # Prefer AI-extracted fields, fall back to cleaned description, then raw
        responsibilities: str = (
            job.responsibilities
            or job.description_clean
            or job.description_raw
            or "无详细职责描述"
        )
        requirements: str = (
            job.requirements
            or job.description_clean
            or job.description_raw
            or "无详细任职要求"
        )

        # Format resume as a readable string
        resume_text: str = json.dumps(resume, ensure_ascii=False, indent=2)

        prompt: str = JOB_MATCH_PROMPT.format(
            job_title=job_title,
            responsibilities=responsibilities,
            requirements=requirements,
            resume=resume_text,
        )

        logger.debug(
            "analysis_service.prompt_built",
            job_title=job_title,
            prompt_length=len(prompt),
        )
        return prompt

    # ------------------------------------------------------------------
    # 私有方法：AI 响应解析
    # ------------------------------------------------------------------

    def _parse_ai_response(self, raw_response: str) -> dict[str, Any]:
        """Parse the AI JSON response with graceful error recovery.

        Handles common issues:
        - JSON wrapped in markdown code blocks (```json ... ```)
        - Trailing commas before closing braces/brackets
        - Single quotes instead of double quotes (best-effort)
        - Missing fields (filled with sensible defaults)

        Args:
            raw_response: Raw text response from the AI.

        Returns:
            Clean dict with all expected fields:
            {
                "match_score": int,
                "competitive_advantages": list[str],
                "disadvantages": list[str],
                "improvement_suggestions": list[dict],
                "learning_path": list[dict],
            }
        """
        if not raw_response or not raw_response.strip():
            logger.warning("analysis_service.empty_ai_response")
            return self._default_analysis_result()

        cleaned: str = raw_response.strip()

        # ---- Step 1: Extract JSON from markdown code blocks ----
        # Match ```json ... ``` or ``` ... ```
        code_block_pattern: str = r"```(?:json)?\s*\n?(.*?)\n?```"
        match: re.Match[str] | None = re.search(
            code_block_pattern, cleaned, re.DOTALL
        )
        if match:
            cleaned = match.group(1).strip()
            logger.debug("analysis_service.extracted_from_code_block")

        # ---- Step 2: Trim to outermost JSON object/array ----
        # Find the first { or [ and the last } or ]
        first_brace: int = cleaned.find("{")
        first_bracket: int = cleaned.find("[")
        if first_brace == -1 and first_bracket == -1:
            logger.warning(
                "analysis_service.no_json_structure",
                raw_preview=cleaned[:200],
            )
            return self._default_analysis_result()

        start_idx: int
        end_char: str
        if first_brace != -1 and (
            first_bracket == -1 or first_brace < first_bracket
        ):
            start_idx = first_brace
            end_char = "}"
        else:
            start_idx = first_bracket
            end_char = "]"

        last_idx: int = cleaned.rfind(end_char)
        if last_idx != -1:
            cleaned = cleaned[start_idx : last_idx + 1]

        # ---- Step 3: Remove trailing commas ----
        cleaned = re.sub(r",\s*}", "}", cleaned)
        cleaned = re.sub(r",\s*]", "]", cleaned)

        # ---- Step 4: Parse JSON ----
        parsed: dict[str, Any] | None = None

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            logger.warning(
                "analysis_service.json_parse_failed",
                error=str(exc),
                cleaned_preview=cleaned[:300],
            )

            # ---- Step 5: Attempt single-quote fix (best-effort) ----
            try:
                # Replace single quotes used as JSON string delimiters.
                # Strategy: convert 'key': 'value' patterns to "key": "value"
                # This is a heuristic; nested quotes may still break.
                fixed: str = self._fix_single_quotes(cleaned)
                parsed = json.loads(fixed)
                logger.info("analysis_service.fixed_single_quotes")
            except (json.JSONDecodeError, Exception) as exc2:
                logger.error(
                    "analysis_service.json_parse_all_failed",
                    error=str(exc2),
                )
                return self._default_analysis_result()

        # ---- Step 6: Validate and fill defaults ----
        if parsed is None:
            return self._default_analysis_result()

        return self._normalize_analysis_fields(parsed)

    @staticmethod
    def _fix_single_quotes(text: str) -> str:
        """Heuristically replace single quotes with double quotes for JSON keys/values.

        Handles patterns like {'key': 'value'} → {"key": "value"}.
        Does NOT handle escaped quotes within string values.

        Args:
            text: JSON-like text with single quotes.

        Returns:
            Text with single quotes replaced by double quotes where appropriate.
        """
        # Replace single-quoted keys: 'key': → "key":
        fixed: str = re.sub(
            r"(?<=[\{\[,]\s*)'([^']*)'(?=\s*:)",
            r'"\1"',
            text,
        )
        # Replace single-quoted values: : 'value' → : "value"
        fixed = re.sub(
            r"(?<=:\s*)'([^']*)'(?=\s*[,\}\]])",
            r'"\1"',
            fixed,
        )
        return fixed

    @staticmethod
    def _normalize_analysis_fields(raw: dict[str, Any]) -> dict[str, Any]:
        """Ensure all required fields exist with correct types.

        Args:
            raw: Parsed JSON dict from AI response.

        Returns:
            Normalized dict with all expected fields present.
        """
        # match_score: coerce to float, clamp to 0-100
        match_score: float = DEFAULT_MATCH_SCORE
        raw_score: Any = raw.get("match_score")
        if raw_score is not None:
            try:
                match_score = max(0.0, min(100.0, float(raw_score)))
            except (TypeError, ValueError):
                logger.warning(
                    "analysis_service.invalid_match_score",
                    raw_score=raw_score,
                )

        competitive_advantages: list[str] = AnalysisService._ensure_str_list(
            raw.get("competitive_advantages")
        )
        disadvantages: list[str] = AnalysisService._ensure_str_list(
            raw.get("disadvantages")
        )
        improvement_suggestions: list[dict[str, Any]] = (
            AnalysisService._ensure_dict_list(
                raw.get("improvement_suggestions"),
                required_keys={"aspect", "current_status", "suggested_action", "priority"},
            )
        )
        learning_path: list[dict[str, Any]] = AnalysisService._ensure_dict_list(
            raw.get("learning_path"),
            required_keys={"topic", "resources", "estimated_time", "reason"},
        )

        return {
            "match_score": match_score,
            "competitive_advantages": competitive_advantages,
            "disadvantages": disadvantages,
            "improvement_suggestions": improvement_suggestions,
            "learning_path": learning_path,
        }

    @staticmethod
    def _ensure_str_list(value: Any) -> list[str]:
        """Coerce a value to a list of strings.

        Args:
            value: Potentially a list, single string, or None.

        Returns:
            List of non-empty strings.
        """
        if value is None:
            return []
        if isinstance(value, list):
            return [
                str(item) for item in value if item is not None and str(item).strip()
            ]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    @staticmethod
    def _ensure_dict_list(
        value: Any,
        required_keys: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Coerce a value to a list of dicts with required keys.

        Args:
            value:         Potentially a list of dicts, single dict, or None.
            required_keys: Set of keys each dict should contain.

        Returns:
            List of dicts, each guaranteed to have the required keys.
        """
        if value is None:
            return []
        if isinstance(value, dict):
            value = [value]
        if not isinstance(value, list):
            return []

        result: list[dict[str, Any]] = []
        required = required_keys or set()

        for item in value:
            if not isinstance(item, dict):
                continue
            entry: dict[str, Any] = dict(item)
            # Fill missing required keys with empty string
            for key in required:
                if key not in entry:
                    entry[key] = ""
            result.append(entry)

        return result

    @staticmethod
    def _default_analysis_result() -> dict[str, Any]:
        """Return a default (empty) analysis result dict used as fallback.

        Returns:
            Dict with all expected fields set to empty/default values.
        """
        return {
            "match_score": DEFAULT_MATCH_SCORE,
            "competitive_advantages": [],
            "disadvantages": [],
            "improvement_suggestions": [],
            "learning_path": [],
        }

    # ------------------------------------------------------------------
    # 私有方法：数据转换工具
    # ------------------------------------------------------------------

    @staticmethod
    def _resume_to_dict(resume: Resume) -> dict[str, Any]:
        """Convert a Resume ORM instance to a plain dict for prompt rendering.

        Args:
            resume: Resume ORM instance.

        Returns:
            Dict with key resume fields suitable for AI prompt injection.
        """
        return {
            "name": resume.name,
            "email": resume.email,
            "phone": resume.phone,
            "version": resume.version,
            "education": resume.education or [],
            "internships": resume.internships or [],
            "projects": resume.projects or [],
            "skills": resume.skills or [],
            "awards": resume.awards or [],
            # raw_markdown excluded from prompts — 可节省 20-40% token 消耗
        }

    def _row_to_report_dict(self, row: dict[str, Any]) -> dict[str, Any]:
        """Convert a raw DB row dict to a clean report response dict.

        Handles JSON deserialization of array/dict columns and type conversion.

        Args:
            row: Raw row mapping from a database query.

        Returns:
            Clean dict with deserialized JSON fields and stringified UUIDs.
        """
        def _safe_json_loads(value: Any) -> Any:
            """Deserialize a JSON string or list, returning the parsed value."""
            if value is None:
                return []
            if isinstance(value, (list, dict)):
                return value
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    return []
            return []

        return {
            "id": str(row.get("id", "")),
            "user_id": str(row.get("user_id", "")),
            "job_id": str(row.get("job_id", "")),
            "resume_id": str(row.get("resume_id", "")),
            "match_score": float(row.get("match_score", DEFAULT_MATCH_SCORE)),
            "competitive_advantages": _safe_json_loads(
                row.get("competitive_advantages")
            ),
            "disadvantages": _safe_json_loads(row.get("disadvantages")),
            "improvement_suggestions": _safe_json_loads(
                row.get("improvement_suggestions")
            ),
            "learning_path": _safe_json_loads(row.get("learning_path")),
            "is_cached": bool(row.get("is_cached", False)),
            "created_at": (
                row["created_at"].isoformat()
                if isinstance(row.get("created_at"), datetime)
                else str(row.get("created_at", ""))
            ),
        }

    @staticmethod
    def _aggregate_text_list(
        rows: list[Any], column_index: int = 0
    ) -> list[str]:
        """Aggregate text items from a list of DB rows into a deduplicated, frequency-sorted list.

        Each row's specified column is expected to be a JSON array of strings
        or a Python list. Items are counted by frequency and returned sorted
        by occurrence count (descending).

        Args:
            rows:          List of database row tuples.
            column_index:  Zero-based index of the JSON column in each row.

        Returns:
            Deduplicated list of the top 10 most frequent items.
        """
        from collections import Counter

        counter: Counter = Counter()
        for row in rows:
            raw: Any = row[column_index] if len(row) > column_index else None
            if raw is None:
                continue
            items: list[str] = []
            if isinstance(raw, list):
                items = [str(i) for i in raw if i is not None]
            elif isinstance(raw, str):
                try:
                    parsed: Any = json.loads(raw)
                    if isinstance(parsed, list):
                        items = [str(i) for i in parsed if i is not None]
                except (json.JSONDecodeError, TypeError):
                    pass

            for item in items:
                stripped: str = item.strip()
                if stripped:
                    counter[stripped] += 1

        # Return top 10 most frequent
        return [item for item, _ in counter.most_common(10)]


# ---------------------------------------------------------------------------
# 工厂函数
# ---------------------------------------------------------------------------


def get_analysis_service(db: AsyncSession) -> AnalysisService:
    """Factory: create an AnalysisService instance.

    Typically used with FastAPI dependency injection alongside ``get_db``.

    Args:
        db: SQLAlchemy async session.

    Returns:
        A new AnalysisService instance bound to the given session.

    Example:
        from fastapi import Depends
        from src.infrastructure.database.session import get_db

        @router.post("/analysis/match")
        async def match(
            body: AnalysisRequest,
            db: AsyncSession = Depends(get_db),
        ):
            service = get_analysis_service(db)
            result = await service.analyze_match(
                user_id=body.user_id,
                job_id=body.job_id,
            )
            return {"data": result}
    """
    return AnalysisService(db)

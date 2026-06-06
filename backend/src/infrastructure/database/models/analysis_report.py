"""
分析报告（AnalysisReport）SQLAlchemy 2.0 异步 ORM 模型。

映射到 PostgreSQL "analysis_reports" 表，存储 AI 对用户简历与目标岗位的
匹配度分析结果，包括匹配分数、竞争优势、劣势、改进建议、学习路径等。
支持缓存机制，避免对同一用户+岗位+简历组合重复调用 DeepSeek API。

字段说明：
    - id:                      分析报告唯一标识（UUID 主键）
    - user_id:                 所属用户 UUID 外键（级联删除）
    - job_id:                  目标岗位 UUID 外键（级联删除）
    - resume_id:               关联简历 UUID 外键（删除时置空）
    - match_score:             匹配度分数（0-100，可为空）
    - competitive_advantages:  竞争优势列表（JSON）
    - disadvantages:           劣势列表（JSON）
    - improvement_suggestions: 改进建议列表（JSON，含 aspect/current_status/suggested_action/priority）
    - learning_path:           学习路径列表（JSON，含 topic/resources/estimated_time/reason）
    - raw_ai_response:         DeepSeek 原始响应文本（调试用）
    - is_cached:               是否从缓存命中
    - cache_hit_at:            缓存命中时间（UTC）
    - created_at:              记录创建时间（UTC）

索引：
    - idx_ar_user_id:    普通索引，按用户查询
    - idx_ar_job_id:     普通索引，按岗位查询
    - idx_ar_user_job:   唯一复合索引，(user_id, job_id, resume_id) 防止重复分析
    - idx_ar_created_at: 普通索引，按创建时间排序

关联关系：
    - user:   多对一 → User（lazy="selectin"）
    - job:    多对一 → Job（lazy="selectin"）
    - resume: 多对一 → Resume（lazy="selectin"）

注意：需要在 User、Job、Resume 模型中添加对应的 back_populates 属性，
      即 analysis_reports: Mapped[list["AnalysisReport"]] = relationship(...)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from src.infrastructure.database.base import Base


class AnalysisReport(Base):
    """
    分析报告表 ORM 模型。

    存储 AI（DeepSeek）对用户简历与目标岗位的匹配度分析结果。
    通过 (user_id, job_id, resume_id) 唯一复合索引实现去重，
    同一用户对同一岗位使用同一简历只保留一份分析报告。
    支持缓存标记（is_cached + cache_hit_at），便于监控缓存效率。
    """

    __tablename__ = "analysis_reports"

    # ---- 主键 ----
    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="分析报告唯一标识（UUID v4）",
    )

    # ---- 外键关联 ----
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属用户 UUID 外键（级联删除）",
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="目标岗位 UUID 外键（级联删除）",
    )

    resume_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联简历 UUID 外键（删除时置空）",
    )

    # ---- 匹配度分数 ----
    match_score: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
        comment="匹配度分数（0-100）",
    )

    # ---- AI 分析结果（JSON） ----
    competitive_advantages: Mapped[Optional[list[str]]] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="竞争优势列表（JSON），如 [\"精通 Python\", \"3年后端经验\"]",
    )

    disadvantages: Mapped[Optional[list[str]]] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="劣势列表（JSON），如 [\"缺乏分布式系统经验\", \"英语沟通能力不足\"]",
    )

    improvement_suggestions: Mapped[Optional[list[dict]]] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment=(
            "改进建议列表（JSON），每条包含："
            "aspect（方面）、current_status（现状）、"
            "suggested_action（建议行动）、priority（优先级）"
        ),
    )

    learning_path: Mapped[Optional[list[dict]]] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment=(
            "学习路径列表（JSON），每条包含："
            "topic（主题）、resources（学习资源列表）、"
            "estimated_time（预计耗时）、reason（推荐理由）"
        ),
    )

    # ---- 原始 AI 响应（调试用） ----
    raw_ai_response: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="DeepSeek 原始响应文本（调试及问题排查用）",
    )

    # ---- 缓存标记 ----
    is_cached: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="是否从缓存命中（True=缓存命中，False=实时生成）",
    )

    cache_hit_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="缓存命中时间（UTC）",
    )

    # ---- 时间戳 ----
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="记录创建时间（UTC）",
    )

    # ---- 表级约束与索引 ----
    __table_args__ = (
        # 唯一复合索引：同一用户对同一岗位使用同一简历只保留一份分析报告
        Index(
            "idx_ar_user_job",
            "user_id",
            "job_id",
            "resume_id",
            unique=True,
        ),
        # 按创建时间排序
        Index("idx_ar_created_at", "created_at"),
    )

    # ---- 关联关系 ----
    # 注意：以下 back_populates 属性需要在对应的 User / Job / Resume 模型中
    # 添加 analysis_reports relationship 定义方可生效。
    # 示例（添加到 User 模型）：
    #   analysis_reports: Mapped[list["AnalysisReport"]] = relationship(
    #       "AnalysisReport", back_populates="user", lazy="selectin",
    #   )
    user: Mapped["User"] = relationship(
        "User",
        back_populates="analysis_reports",
        lazy="selectin",
        doc="所属用户（多对一）",
    )

    job: Mapped["Job"] = relationship(
        "Job",
        back_populates="analysis_reports",
        lazy="selectin",
        doc="目标岗位（多对一）",
    )

    resume: Mapped["Resume"] = relationship(
        "Resume",
        back_populates="analysis_reports",
        lazy="selectin",
        doc="关联简历（多对一）",
    )

    def __repr__(self) -> str:
        """开发者友好的字符串表示。"""
        return (
            f"<AnalysisReport(id={self.id!r}, user_id={self.user_id!r}, "
            f"job_id={self.job_id!r}, resume_id={self.resume_id!r}, "
            f"match_score={self.match_score!r}, is_cached={self.is_cached!r})>"
        )

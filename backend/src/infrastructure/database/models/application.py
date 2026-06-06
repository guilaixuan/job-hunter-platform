"""
投递记录（Application）SQLAlchemy 2.0 异步 ORM 模型。

映射到 PostgreSQL "applications" 表，存储用户向岗位投递简历的完整记录，
包括投递状态、执行模式、平台原始响应、错误信息及重试机制。

每条投递记录绑定一个用户（user_id 外键）、一个岗位（job_id 外键），
可关联一份简历（resume_id 外键，SET NULL），支持自动/半自动/手动三种执行模式。

Attributes:
    id: 投递记录唯一标识符（UUID v4 主键）。
    user_id: 投递用户的 UUID 外键（级联删除）。
    job_id: 目标岗位的 UUID 外键（级联删除）。
    resume_id: 使用的简历 UUID 外键（删除时置空）。
    status: 投递状态（pending/queued/running/success/failed/blocked/cancelled）。
    mode: 投递执行模式（auto/semi_auto/manual）。
    platform_response: 招聘平台原始响应内容（JSON/HTML 文本）。
    error_message: 投递失败时的错误信息。
    retry_count: 当前已重试次数。
    max_retries: 最大允许重试次数，默认 3。
    applied_at: 实际投递成功时间（平台确认时间）。
    created_at: 记录创建时间（UTC）。
    updated_at: 记录最近更新时间（UTC，自动更新）。

Relationships:
    user: 投递用户（多对一）。
    job: 目标岗位（多对一）。
    resume: 使用的简历（多对一，可空）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infrastructure.database.base import Base


class Application(Base):
    """
    投递记录表 ORM 模型。

    存储用户向岗位投递简历的完整生命周期记录，从创建投递任务、
    进入队列、开始执行、到成功/失败/阻塞/取消的完整状态流转。

    支持自动（auto）、半自动（semi_auto）、手动（manual）三种执行模式：
        - auto:      完全由系统自动完成投递，无需人工干预。
        - semi_auto: 系统自动填写表单，用户确认后提交。
        - manual:    系统仅记录投递意图，由用户手动完成。

    内置重试机制：投递失败时 retry_count 递增，达到 max_retries 后
    状态转为 failed，需要人工介入排查。
    """

    __tablename__ = "applications"

    # ---- 主键 ----
    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        comment="投递记录唯一标识符（UUID v4）",
    )

    # ---- 外键关联 ----
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="投递用户的 UUID 外键（级联删除）",
    )
    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        comment="目标岗位的 UUID 外键（级联删除）",
    )
    resume_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
        comment="使用的简历 UUID 外键（删除时置空）",
    )

    # ---- 状态 ----
    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        comment="投递状态：pending（待处理）、queued（已入队）、running（执行中）、success（成功）、failed（失败）、blocked（被阻塞）、cancelled（已取消）",
    )

    # ---- 执行模式 ----
    mode: Mapped[str] = mapped_column(
        String(20),
        default="semi_auto",
        comment="投递执行模式：auto（全自动）、semi_auto（半自动）、manual（手动）",
    )

    # ---- 平台响应与错误 ----
    platform_response: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="招聘平台原始响应内容（JSON/HTML 文本）",
    )
    error_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="投递失败时的错误信息",
    )

    # ---- 重试机制 ----
    retry_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        comment="当前已重试次数",
    )
    max_retries: Mapped[int] = mapped_column(
        Integer,
        default=3,
        comment="最大允许重试次数",
    )

    # ---- 时间戳 ----
    applied_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="实际投递成功时间（平台确认时间）",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="记录创建时间（UTC）",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="记录最近更新时间（UTC，自动更新）",
    )

    # ---- 表级索引 ----
    __table_args__ = (
        Index("idx_app_user_id", "user_id"),
        Index("idx_app_job_id", "job_id"),
        Index("idx_app_status", "status"),
        Index("idx_app_created_at", "created_at"),
    )

    # ---- 关联关系 ----
    user: Mapped["User"] = relationship(
        "User",
        back_populates="applications",
        lazy="selectin",
        doc="投递用户（多对一）",
    )
    job: Mapped["Job"] = relationship(
        "Job",
        back_populates="applications",
        lazy="selectin",
        doc="目标岗位（多对一）",
    )
    resume: Mapped[Optional["Resume"]] = relationship(
        "Resume",
        back_populates="applications",
        lazy="selectin",
        doc="使用的简历（多对一，可空）",
    )

    interviews: Mapped[list["Interview"]] = relationship(
        "Interview",
        back_populates="application",
        lazy="selectin",
        doc="关联的面试记录列表",
    )

    def __repr__(self) -> str:
        """开发者友好的字符串表示。"""
        return (
            f"<Application(id={self.id!r}, user_id={self.user_id!r}, "
            f"job_id={self.job_id!r}, status={self.status!r}, "
            f"mode={self.mode!r}, retry_count={self.retry_count})>"
        )

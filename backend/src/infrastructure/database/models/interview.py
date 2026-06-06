"""
面试（Interview）数据库模型。

定义 interviews 表的 ORM 映射，存储从消息中自动提取或手动录入的
面试邀请信息，包括面试岗位、公司、时间、形式、地点、联系人及状态跟踪。

字段说明：
    - id:               面试记录唯一标识（UUID 主键）
    - user_id:          所属用户 UUID 外键（级联删除）
    - application_id:   关联投递记录 UUID 外键（删除时置空）
    - job_title:        面试岗位名称
    - company:          面试公司名称
    - interview_time:   面试时间（带时区，可为空）
    - format:           面试形式（online/offline/phone）
    - link_or_address:  线上面试链接或线下面试地址
    - contact_person:   联系人姓名
    - contact_phone:    联系人电话
    - notes:            备注信息
    - status:           面试状态（pending/confirmed/arranged/completed/cancelled/rescheduled）
    - source:           数据来源（manual=手动录入 / auto_extracted=自动提取）
    - source_message_id:来源消息 UUID 外键（自动提取时关联）
    - created_at:       创建时间（UTC）
    - updated_at:       更新时间（UTC，自动更新）

索引：
    - idx_int_user_id:         按用户查询
    - idx_int_status:          按状态筛选
    - idx_int_interview_time:  按面试时间排序

关联关系：
    - user:        多对一 → User（lazy="selectin"）
    - application: 多对一 → Application（lazy="selectin"，可为空）
    - source_message: 多对一 → Message（lazy="selectin"，可为空）

注意：
    - 需要在 User 模型中添加 back_populates="interviews" 的 relationship
    - 需要在 Application 模型中添加 back_populates="interviews" 的 relationship
    - Application（applications 表）尚未创建，届时需要确保表存在
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infrastructure.database.base import Base


class Interview(Base):
    """
    面试表 ORM 模型。

    存储面试邀请信息，支持手动录入和从消息中自动提取两种数据来源。
    提供完整的面试状态生命周期跟踪（待确认→已确认→已安排→已完成/
    已取消/已改期），并通过外键与投递记录、来源消息建立关联。

    面试状态流转：
        pending → confirmed → arranged → completed
        pending → cancelled
        pending → rescheduled → arranged → ...
        confirmed → cancelled / rescheduled
    """

    __tablename__ = "interviews"

    # ---- 主键 ----
    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="面试记录唯一标识（UUID v4）",
    )

    # ---- 外键关联 ----
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属用户 UUID 外键（级联删除）",
    )

    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("applications.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联投递记录 UUID 外键（删除时置空）",
    )

    # ---- 基本信息 ----
    job_title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        comment="面试岗位名称",
    )
    company: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        comment="面试公司名称",
    )

    # ---- 面试安排 ----
    interview_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="面试时间（带时区）",
    )
    format: Mapped[str] = mapped_column(
        String(20),
        default="offline",
        comment="面试形式：online（线上）/ offline（线下）/ phone（电话）",
    )
    link_or_address: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="线上面试链接或线下面试地址",
    )
    contact_person: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="联系人姓名",
    )
    contact_phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="联系人电话",
    )
    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="备注信息",
    )

    # ---- 状态 ----
    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        comment=(
            "面试状态：pending（待确认）/ confirmed（已确认）/ "
            "arranged（已安排）/ completed（已完成）/ "
            "cancelled（已取消）/ rescheduled（已改期）"
        ),
    )

    # ---- 数据来源 ----
    source: Mapped[str] = mapped_column(
        String(20),
        default="manual",
        comment="数据来源：manual（手动录入）/ auto_extracted（自动提取）",
    )
    source_message_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        comment="来源消息 UUID 外键（自动提取时关联）",
    )

    # ---- 时间戳 ----
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间（UTC）",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="更新时间（UTC，自动更新）",
    )

    # ---- 表级索引 ----
    __table_args__ = (
        Index("idx_int_user_id", "user_id"),
        Index("idx_int_status", "status"),
        Index("idx_int_interview_time", "interview_time"),
    )

    # ---- 关联关系 ----
    user: Mapped["User"] = relationship(
        "User",
        back_populates="interviews",
        lazy="selectin",
        doc="所属用户（多对一）",
    )

    application: Mapped[Optional["Application"]] = relationship(
        "Application",
        back_populates="interviews",
        lazy="selectin",
        doc="关联投递记录（多对一）",
    )

    source_message: Mapped[Optional["Message"]] = relationship(
        "Message",
        foreign_keys=[source_message_id],
        lazy="selectin",
        doc="来源消息（多对一）",
    )

    def __repr__(self) -> str:
        return (
            f"<Interview(id={self.id!r}, user_id={self.user_id!r}, "
            f"job_title={self.job_title!r}, company={self.company!r}, "
            f"status={self.status!r})>"
        )

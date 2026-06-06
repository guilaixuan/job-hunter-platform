"""
用户（User）数据库模型。

定义 users 表的 ORM 映射，存储系统用户的核心信息，
包括认证凭据、个人资料、偏好设置及权限标识。

字段说明：
    - id:             用户唯一标识（UUID 主键）
    - email:          电子邮箱（唯一，用于登录）
    - hashed_password: 加密后的密码（bcrypt / argon2）
    - full_name:      用户全名
    - phone:          手机号码（可选）
    - avatar_url:     头像 URL（可选）
    - preferences:    用户偏好设置（JSON，可选）
    - is_active:      账户激活状态（软删除标记）
    - is_superuser:   超级管理员标识
    - created_at:     创建时间（UTC）
    - updated_at:     更新时间（UTC，自动更新）
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from src.infrastructure.database.base import Base


class User(Base):
    """
    用户表 ORM 模型。

    存储所有注册用户的身份、认证信息及个人偏好。
    通过 is_active 实现软删除，通过 is_superuser 区分管理员权限。
    """

    __tablename__ = "users"

    # ---- 主键 ----
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="用户唯一标识",
    )

    # ---- 认证 ----
    email: Mapped[str] = mapped_column(
        String(320),
        unique=True,
        nullable=False,
        comment="电子邮箱",
    )
    hashed_password: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="加密后的密码",
    )

    # ---- 个人资料 ----
    full_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="用户全名",
    )
    phone: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment="手机号码",
    )
    avatar_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="头像 URL",
    )

    # ---- 偏好与状态 ----
    preferences: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        default=dict,
        comment="用户偏好设置（JSON）",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        comment="是否激活",
    )
    is_superuser: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="是否超级管理员",
    )

    # ---- 时间戳 ----
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="更新时间",
    )

    # ---- 表级约束与索引 ----
    __table_args__ = (
        Index("idx_users_email", "email"),
        Index("idx_users_is_active", "is_active"),
    )

    # ---- 关联关系 ----
    resumes: Mapped[list["Resume"]] = relationship(
        "Resume",
        back_populates="user",
        lazy="selectin",
        doc="用户的简历列表",
    )

    analysis_reports: Mapped[list["AnalysisReport"]] = relationship(
        "AnalysisReport",
        back_populates="user",
        lazy="selectin",
        doc="用户的分析报告列表",
    )

    applications: Mapped[list["Application"]] = relationship(
        "Application",
        back_populates="user",
        lazy="selectin",
        doc="用户的投递记录列表",
    )

    messages: Mapped[list["Message"]] = relationship(
        "Message",
        back_populates="user",
        lazy="selectin",
        doc="用户的消息列表",
    )

    interviews: Mapped[list["Interview"]] = relationship(
        "Interview",
        back_populates="user",
        lazy="selectin",
        doc="用户的面试记录列表",
    )

    platform_accounts: Mapped[list["PlatformAccount"]] = relationship(
        "PlatformAccount",
        back_populates="user",
        lazy="selectin",
        doc="用户的平台账号绑定列表",
    )

    def __repr__(self) -> str:
        return (
            f"<User(id={self.id!r}, email={self.email!r}, "
            f"full_name={self.full_name!r}, is_active={self.is_active!r})>"
        )

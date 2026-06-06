"""
平台账号（PlatformAccount）数据库模型。

定义 platform_accounts 表的 ORM 映射，存储用户在第三方招聘平台
绑定的账号信息，包括加密后的凭证、平台 cookies 及激活状态。

字段说明：
    - id:                   平台账号唯一标识（UUID 主键）
    - user_id:              用户 UUID 外键（级联删除）
    - platform:             平台名称（boss/zhilian/51job/lagou/shixiseng）
    - encrypted_credentials: 加密后的账号密码（JSON，可选）
    - cookies:              平台 Cookie（JSON，可选）
    - is_active:            是否激活
    - created_at:           创建时间（UTC）
    - updated_at:           更新时间（UTC，自动更新）
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infrastructure.database.base import Base


class PlatformAccount(Base):
    """
    平台账号表 ORM 模型。

    存储用户在第三方招聘平台（Boss直聘、智联、51job、
    拉勾、实习僧）上绑定的账号凭据和会话信息。
    凭据字段采用 JSON 格式存储加密后的数据，保护用户隐私。
    """

    __tablename__ = "platform_accounts"

    # ---- 主键 ----
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="平台账号唯一标识",
    )

    # ---- 外键关联 ----
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="用户 UUID 外键（级联删除）",
    )

    # ---- 平台信息 ----
    platform: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="平台名称：boss/zhilian/51job/lagou/shixiseng",
    )
    encrypted_credentials: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        comment="加密后的账号密码（JSON）",
    )
    cookies: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        comment="平台 Cookie（JSON）",
    )

    # ---- 状态 ----
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        comment="是否激活",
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

    # ---- 表级索引与约束 ----
    __table_args__ = (
        Index(
            "idx_platform_account_user_platform",
            "user_id",
            "platform",
            unique=True,
        ),
    )

    # ---- 关联关系 ----
    user: Mapped["User"] = relationship(
        "User",
        back_populates="platform_accounts",
        lazy="selectin",
        doc="所属用户",
    )

    def __repr__(self) -> str:
        return (
            f"<PlatformAccount(id={self.id!r}, user_id={self.user_id!r}, "
            f"platform={self.platform!r}, is_active={self.is_active!r})>"
        )

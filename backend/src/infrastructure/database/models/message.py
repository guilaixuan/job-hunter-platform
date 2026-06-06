"""
消息（Message）数据库模型。

定义 messages 表的 ORM 映射，存储招聘平台上的聊天消息记录，
支持消息方向识别、自动回复标记、AI 生成标记以及面试信息提取。

字段说明：
    - id:                 消息唯一标识（UUID 主键）
    - user_id:            所属用户 UUID 外键（级联删除）
    - platform:           消息来源平台（boss/zhilian 等）
    - peer_id:            对方在平台上的唯一 ID
    - peer_name:          对方名称（可选）
    - direction:          消息方向（incoming=接收 / outgoing=发送）
    - content:            消息正文
    - content_type:       消息内容类型，默认 text
    - is_auto_reply:      是否为自动回复
    - ai_generated:       是否为 AI 生成
    - rule_matched:       触发自动回复的规则名称（可选）
    - extracted_interview:从消息中提取的面试信息（JSON，可选）
    - is_read:            是否已读
    - timestamp:          消息时间戳（带时区）

索引：
    - idx_msg_user_platform: 复合索引，按用户+平台查询
    - idx_msg_peer:          按对方 ID 查询
    - idx_msg_timestamp:     按时间戳排序
    - idx_msg_direction:     按消息方向筛选

关联关系：
    - user: 多对一 → User（lazy="selectin"）

注意：需要在 User 模型中添加对应的 back_populates 属性：
    messages: Mapped[list["Message"]] = relationship(...)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from src.infrastructure.database.base import Base


class Message(Base):
    """
    消息表 ORM 模型。

    存储各招聘平台上的聊天消息记录，支持识别消息方向（接收/发送）、
    标记是否为自动回复或 AI 生成内容，以及从消息文本中提取面试相关信息。

    通过 platform + peer_id 可定位与特定对象的对话上下文，
    通过 extracted_interview JSON 字段存储结构化面试提取结果。
    """

    __tablename__ = "messages"

    # ---- 主键 ----
    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="消息唯一标识（UUID v4）",
    )

    # ---- 外键关联 ----
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属用户 UUID 外键（级联删除）",
    )

    # ---- 平台信息 ----
    platform: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="消息来源平台（boss/zhilian 等）",
    )
    peer_id: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="对方在平台上的唯一 ID",
    )
    peer_name: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        comment="对方名称",
    )

    # ---- 消息属性 ----
    direction: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        comment="消息方向：incoming（接收）/ outgoing（发送）",
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="消息正文",
    )
    content_type: Mapped[str] = mapped_column(
        String(20),
        default="text",
        comment="消息内容类型，默认 text",
    )

    # ---- 自动化标记 ----
    is_auto_reply: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="是否为自动回复",
    )
    ai_generated: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="是否为 AI 生成",
    )
    rule_matched: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="触发自动回复的规则名称",
    )

    # ---- 面试提取 ----
    extracted_interview: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        comment="从消息中提取的面试信息（JSON）",
    )

    # ---- 状态 ----
    is_read: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="是否已读",
    )

    # ---- 时间戳 ----
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="消息时间戳（带时区）",
    )

    # ---- 表级索引 ----
    __table_args__ = (
        Index("idx_msg_user_platform", "user_id", "platform"),
        Index("idx_msg_peer", "peer_id"),
        Index("idx_msg_timestamp", "timestamp"),
        Index("idx_msg_direction", "direction"),
    )

    # ---- 关联关系 ----
    user: Mapped["User"] = relationship(
        "User",
        back_populates="messages",
        lazy="selectin",
        doc="所属用户（多对一）",
    )

    def __repr__(self) -> str:
        return (
            f"<Message(id={self.id!r}, user_id={self.user_id!r}, "
            f"platform={self.platform!r}, direction={self.direction!r}, "
            f"is_read={self.is_read!r})>"
        )

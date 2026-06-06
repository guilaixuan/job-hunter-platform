"""
聊天消息（Message）领域实体。

表示一条通过任意平台收发的聊天消息，记录消息来源、方向、内容，
以及是否由 AI 自动生成、匹配了哪条规则、是否提取了面试信息等元数据。
"""

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class Message(BaseModel):
    """聊天消息领域实体。

    代表跨平台聊天场景中单条消息的完整信息，支持：
    - 记录消息来源平台与对端身份
    - 标注消息方向（收到/发出）
    - 标记是否由 AI 自动生成或自动回复
    - 记录触发匹配的规则
    - 提取并存储面试相关信息
    - 标记消息是否已读
    """

    model_config = ConfigDict(from_attributes=True)

    # ---- 标识 ----
    id: UUID = Field(
        default_factory=uuid4,
        description="消息唯一标识，UUID 格式",
    )
    user_id: UUID = Field(
        ...,
        description="所属用户的唯一标识",
    )

    # ---- 平台与对端信息 ----
    platform: str = Field(
        ...,
        description="消息来源平台（如 wechat / dingtalk / lark / whatsapp 等）",
    )
    peer_id: str = Field(
        ...,
        description="对端（聊天对象）的唯一标识，由平台提供",
    )
    peer_name: Optional[str] = Field(
        default=None,
        description="对端（聊天对象）的展示名称，如对方昵称或群名",
    )

    # ---- 消息方向 ----
    direction: Literal["incoming", "outgoing"] = Field(
        ...,
        description="消息方向：incoming 表示收到的消息，outgoing 表示发出的消息",
    )

    # ---- 内容 ----
    content: str = Field(
        ...,
        description="消息正文内容",
    )
    content_type: str = Field(
        default="text",
        description="消息内容类型：text（文本）、image（图片）、file（文件）等",
    )

    # ---- AI / 规则标记 ----
    is_auto_reply: bool = Field(
        default=False,
        description="是否为自动回复消息",
    )
    ai_generated: bool = Field(
        default=False,
        description="消息内容是否由 AI 生成",
    )
    rule_matched: Optional[str] = Field(
        default=None,
        description="触发匹配的规则名称（若该消息由某条规则匹配触发则记录）",
    )
    extracted_interview: Optional[dict] = Field(
        default=None,
        description="从消息中提取的面试相关信息（如公司、职位、时间等），JSON 格式",
    )

    # ---- 阅读状态 ----
    is_read: bool = Field(
        default=False,
        description="消息是否已被用户阅读",
    )

    # ---- 时间 ----
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="消息时间戳（UTC），用于排序和展示",
    )

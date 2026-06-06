"""
聊天消息路由 —— 会话列表、聊天历史、入站/出站消息、自动回复规则管理。

前端/扩展通过本路由：
- 拉取会话列表与未读计数
- 获取与指定联系人的聊天历史
- 上报入站消息（触发自动回复）
- 手动发送回复
- 管理自动回复规则

所有接口统一返回：
    {code: 200, data: {...}, message: "..."}
"""

from __future__ import annotations

from typing import Any, Optional
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps.auth import get_current_user
from src.application.services.auto_reply_service import (
    AutoReplyService,
    get_auto_reply_service,
)
from src.infrastructure.database.session import get_db

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/messages", tags=["Messages"])


# ---------------------------------------------------------------------------
# 统一响应
# ---------------------------------------------------------------------------
def _ok(data: Any, message: str = "操作成功") -> dict[str, Any]:
    return {"code": 200, "data": data, "message": message}


# ---------------------------------------------------------------------------
# Pydantic 输入模型
# ---------------------------------------------------------------------------

class IncomingMessageRequest(BaseModel):
    """扩展上报入站消息的请求体。"""

    platform: str = Field(..., min_length=1, description="消息来源平台（boss/zhilian/…）")
    peer_id: str = Field(..., min_length=1, description="对方在平台上的唯一 ID")
    peer_name: Optional[str] = Field(default=None, description="对方名称（可选）")
    content: str = Field(..., min_length=1, description="消息文本内容")
    timestamp: Optional[str] = Field(
        default=None, description="消息时间戳（ISO 8601 格式），不传则使用服务端时间"
    )


class SendMessageRequest(BaseModel):
    """用户手动发送回复的请求体。"""

    platform: str = Field(..., min_length=1, description="消息来源平台")
    peer_id: str = Field(..., min_length=1, description="对方在平台上的唯一 ID")
    content: str = Field(..., min_length=1, description="回复文本内容")


class AutoReplyRulesUpdate(BaseModel):
    """更新自动回复规则的请求体。"""

    rules: list[dict[str, Any]] = Field(
        ..., min_length=1, description="规则列表，每项为 {pattern, reply, needs_resume}"
    )


class MarkReadRequest(BaseModel):
    """标记消息已读的请求体。"""

    message_ids: list[UUID] = Field(..., min_length=1, description="待标记的消息 UUID 列表")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _to_uuid(value: Any) -> UUID:
    """将 JWT 载荷中的 user_id 统一转换为 UUID。

    兼容 int 和 str 两种形式。
    """
    if isinstance(value, UUID):
        return value
    if isinstance(value, int):
        return UUID(int=value)
    return UUID(str(value))


def _rule_to_dict(rule: tuple[str, str, bool]) -> dict[str, Any]:
    """将内部规则元组序列化为 dict。"""
    pattern, reply, needs_resume = rule
    return {"pattern": pattern, "reply": reply, "needs_resume": needs_resume}


# ---------------------------------------------------------------------------
# GET / — 获取会话列表
# ---------------------------------------------------------------------------
@router.get("/", summary="获取会话列表")
async def list_conversations(
    platform: Optional[str] = Query(default=None, description="按平台筛选"),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """返回当前用户的所有会话，含最新一条消息与未读计数。

    可选通过 ``platform`` 查询参数按平台筛选。
    """
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    conversations: list[dict[str, Any]] = await service.get_conversation_list(
        user_id=user_id,
        platform=platform,
    )

    logger.info(
        "messages.list_conversations",
        user_id=str(user_id),
        platform=platform,
        count=len(conversations),
    )

    return _ok(conversations, message="获取会话列表成功")


# ---------------------------------------------------------------------------
# GET /{platform}/{peer_id} — 获取聊天历史
# ---------------------------------------------------------------------------
@router.get("/{platform}/{peer_id}", summary="获取聊天历史")
async def get_chat_history(
    platform: str,
    peer_id: str,
    limit: int = Query(default=50, ge=1, le=500, description="返回条数上限"),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """获取与指定联系人的聊天历史，按时间升序返回。"""
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    messages: list[dict[str, Any]] = await service.get_chat_history(
        user_id=user_id,
        platform=platform,
        peer_id=peer_id,
        limit=limit,
    )

    logger.info(
        "messages.get_chat_history",
        user_id=str(user_id),
        platform=platform,
        peer_id=peer_id,
        count=len(messages),
    )

    return _ok(messages, message="获取聊天历史成功")


# ---------------------------------------------------------------------------
# POST /incoming — 扩展上报入站消息，触发自动回复
# ---------------------------------------------------------------------------
@router.post("/incoming", summary="上报入站消息并获取自动回复")
async def incoming_message(
    body: IncomingMessageRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """扩展监听到新消息时调用本接口。

    服务端执行规则引擎匹配，未命中时降级为 AI 生成回复。
    若无需自动回复，返回 ``reply_text`` 为 ``null``。
    """
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    result: dict[str, Any] = await service.process_incoming_message(
        user_id=user_id,
        platform=body.platform,
        peer_id=body.peer_id,
        message_text=body.content,
        peer_name=body.peer_name,
    )

    logger.info(
        "messages.incoming_message",
        user_id=str(user_id),
        platform=body.platform,
        peer_id=body.peer_id,
        matched_rule=result.get("matched_rule"),
        ai_generated=result.get("ai_generated"),
    )

    return _ok(
        {
            "reply_text": result.get("reply_text"),
            "matched_rule": result.get("matched_rule"),
            "ai_generated": result.get("ai_generated", False),
            "interview_extracted": result.get("interview_extracted"),
            "message_id": result.get("message_id"),
        },
        message="消息处理完成",
    )


# ---------------------------------------------------------------------------
# POST /send — 用户手动发送回复
# ---------------------------------------------------------------------------
@router.post("/send", summary="手动发送回复")
async def send_message(
    body: SendMessageRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """用户自行编写内容发送给指定联系人。

    手动回复不经过规则引擎和 AI，直接保存为 outgoing 消息。
    """
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    result: dict[str, Any] = await service.send_manual_reply(
        user_id=user_id,
        platform=body.platform,
        peer_id=body.peer_id,
        content=body.content,
    )

    logger.info(
        "messages.send_message",
        user_id=str(user_id),
        platform=body.platform,
        peer_id=body.peer_id,
        message_id=result.get("message_id"),
    )

    return _ok(result, message="消息发送成功")


# ---------------------------------------------------------------------------
# GET /unread-count — 获取未读消息计数
# ---------------------------------------------------------------------------
@router.get("/unread-count", summary="获取未读消息计数")
async def get_unread_count(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """返回当前用户的总未读消息数及各平台分组未读数。"""
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    result: dict[str, Any] = await service.get_unread_count(user_id=user_id)

    logger.info(
        "messages.get_unread_count",
        user_id=str(user_id),
        total=result.get("total"),
    )

    return _ok(result, message="获取未读计数成功")


# ---------------------------------------------------------------------------
# POST /mark-read — 标记消息已读
# ---------------------------------------------------------------------------
@router.post("/mark-read", summary="标记消息已读")
async def mark_messages_read(
    body: MarkReadRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """批量将指定的入站消息标记为已读。

    仅标记属于当前用户的消息，防止越权操作。
    """
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    await service.mark_as_read(
        user_id=user_id,
        message_ids=body.message_ids,
    )

    logger.info(
        "messages.mark_read",
        user_id=str(user_id),
        count=len(body.message_ids),
    )

    return _ok(None, message=f"已标记 {len(body.message_ids)} 条消息为已读")


# ---------------------------------------------------------------------------
# PUT /auto-reply-rules — 更新自动回复规则
# ---------------------------------------------------------------------------
@router.put("/auto-reply-rules", summary="更新自动回复规则")
async def update_auto_reply_rules(
    body: AutoReplyRulesUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """更新当前用户的自动回复规则列表。

    新规则追加到现有规则引擎中，重启后自定义规则会丢失（后续将持久化到数据库）。
    """
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    await service.update_auto_reply_rules(
        user_id=user_id,
        rules=body.rules,
    )

    logger.info(
        "messages.update_auto_reply_rules",
        user_id=str(user_id),
        count=len(body.rules),
    )

    return _ok(
        {"rules_added": len(body.rules)},
        message="自动回复规则更新成功",
    )


# ---------------------------------------------------------------------------
# GET /auto-reply-rules — 获取当前规则
# ---------------------------------------------------------------------------
@router.get("/auto-reply-rules", summary="获取当前自动回复规则")
async def get_auto_reply_rules(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """返回当前会话中生效的自动回复规则列表。

    包含默认规则与用户自定义规则。
    """
    user_id: UUID = _to_uuid(current_user["user_id"])
    service: AutoReplyService = get_auto_reply_service(db)

    rules: list[dict[str, Any]] = [
        _rule_to_dict(rule) for rule in service.rule_engine.rules
    ]

    logger.info(
        "messages.get_auto_reply_rules",
        user_id=str(user_id),
        count=len(rules),
    )

    return _ok(rules, message="获取自动回复规则成功")

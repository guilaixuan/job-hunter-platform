"""
WebSocket 端点 — 浏览器扩展双向通信。

统一消息协议 (JSON) — 与 extension/entrypoints/background.ts 保持一致。

所有字段均为顶层字段，不使用 "payload" 嵌套。

消息类型 (Client -> Server):
- "auth":           {type, token}
- "heartbeat":      {type}
- "incoming_message": {type, platform, peer_id, peer_name, content, timestamp}
- "apply_result":   {type, application_id, status, platform_response}

消息类型 (Server -> Client):
- "auth_ok":        {type, user_id}
- "reply":          {type, platform, peer_id, reply_text, ai_generated}
- "apply_command":  {type, application_id, platform, job_url, resume_id}
- "error":          {type, message}
"""

import asyncio
import json
from uuid import UUID

import structlog
from fastapi import WebSocket, WebSocketDisconnect, WebSocketException
from threading import Lock
from typing import Optional

from src.api.deps.auth import decode_access_token

logger = structlog.get_logger()


# ---------------------------------------------------------------------------
# 连接管理器（线程安全）
# ---------------------------------------------------------------------------
class ConnectionManager:
    """管理所有已认证的 WebSocket 连接。

    以 user_id 为键存储活跃连接，使用 threading.Lock 保证
    多协程下的读写安全。每个用户同一时刻只保留一条连接，
    新的连接会踢掉旧的。
    """

    def __init__(self) -> None:
        self._active: dict[str, WebSocket] = {}
        self._lock: Lock = Lock()

    # ------------------------------------------------------------------
    # 注册 / 注销
    # ------------------------------------------------------------------
    async def connect(self, ws: WebSocket, user_id: str) -> None:
        """注册（或替换）一个 WebSocket 连接。

        若同一 user_id 已有旧连接则先关闭旧连接再写入。
        """
        with self._lock:
            old = self._active.get(user_id)
            if old is not None:
                logger.info("踢掉旧连接", user_id=user_id)
                try:
                    await old.close(code=1000, reason="新设备登录")
                except Exception:
                    pass
            self._active[user_id] = ws
        logger.info("WebSocket 已注册", user_id=user_id)

    def disconnect(self, user_id: str) -> None:
        """移除用户连接。"""
        with self._lock:
            removed = self._active.pop(user_id, None)
        if removed is not None:
            logger.info("WebSocket 已注销", user_id=user_id)

    # ------------------------------------------------------------------
    # 发送
    # ------------------------------------------------------------------
    async def send_to_user(self, user_id: str, data: dict) -> bool:
        """向指定用户推送 JSON 消息。返回是否发送成功。"""
        with self._lock:
            ws = self._active.get(user_id)
        if ws is None:
            logger.warning("目标用户不在线", user_id=user_id)
            return False

        try:
            await ws.send_text(json.dumps(data, ensure_ascii=False))
            return True
        except Exception:
            logger.exception("推送失败，移除连接", user_id=user_id)
            self.disconnect(user_id)
            return False

    async def broadcast(self, data: dict) -> None:
        """向所有在线用户广播消息。

        失败的用户连接会被自动清理。
        """
        with self._lock:
            # 拷贝快照避免在迭代时持有锁过久
            snapshot = list(self._active.items())

        for user_id, ws in snapshot:
            try:
                await ws.send_text(json.dumps(data, ensure_ascii=False))
            except Exception:
                logger.exception("广播失败，移除连接", user_id=user_id)
                self.disconnect(user_id)


# ---------------------------------------------------------------------------
# 全局连接管理器实例
# ---------------------------------------------------------------------------
manager = ConnectionManager()


# ---------------------------------------------------------------------------
# 心跳与超时常量
# ---------------------------------------------------------------------------
HEARTBEAT_INTERVAL = 30   # 服务端心跳间隔（秒）
CLIENT_TIMEOUT = 60       # 客户端心跳超时（秒）
MAX_MESSAGE_SIZE = 64 * 1024  # 单条消息最大 64 KB


# ---------------------------------------------------------------------------
# WebSocket 端点
# ---------------------------------------------------------------------------
async def websocket_endpoint(ws: WebSocket) -> None:
    """浏览器扩展 WebSocket 入口。

    生命周期：
    1. 等待客户端发送首条 auth 消息（含 JWT token）
    2. 验证 token，认证成功后进入消息循环
    3. 消息循环：接收 → 路由 → 响应，并带超时检测
    4. 断开时自动清理注册信息
    """
    await ws.accept()
    user_id: Optional[str] = None

    try:
        # ---- 阶段 1：等待认证消息 ---------------------------------
        try:
            raw = await asyncio.wait_for(ws.receive_text(), timeout=15.0)
        except asyncio.TimeoutError:
            await ws.send_text(json.dumps({
                "type": "error",
                "message": "认证超时，请在15秒内完成认证",
            }, ensure_ascii=False))
            await ws.close(code=4000, reason="认证超时")
            return

        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            await ws.send_text(json.dumps({
                "type": "error",
                "message": "无效的JSON格式",
            }, ensure_ascii=False))
            await ws.close(code=4000, reason="无效JSON")
            return

        if msg.get("type") != "auth":
            await ws.send_text(json.dumps({
                "type": "error",
                "message": "首条消息必须为认证消息(type=auth)",
            }, ensure_ascii=False))
            await ws.close(code=4000, reason="未认证")
            return

        token = msg.get("token", "")
        if not token:
            await ws.send_text(json.dumps({
                "type": "error",
                "message": "缺少认证token",
            }, ensure_ascii=False))
            await ws.close(code=4000, reason="缺少token")
            return

        # 验证 JWT
        payload = decode_access_token(token)
        if payload is None:
            await ws.send_text(json.dumps({
                "type": "error",
                "message": "token无效或已过期",
            }, ensure_ascii=False))
            await ws.close(code=4000, reason="token无效")
            return

        user_id = payload.get("sub") or payload.get("user_id")
        if not user_id:
            await ws.send_text(json.dumps({
                "type": "error",
                "message": "token中缺少用户标识",
            }, ensure_ascii=False))
            await ws.close(code=4000, reason="缺少用户标识")
            return

        # ---- 阶段 2：注册连接 -------------------------------------
        await manager.connect(ws, str(user_id))

        # 发送认证成功
        await ws.send_text(json.dumps({
            "type": "auth_ok",
            "user_id": str(user_id),
        }, ensure_ascii=False))
        logger.info("WebSocket 认证成功", user_id=user_id)

        # ---- 阶段 3：消息循环 -------------------------------------
        last_heartbeat = asyncio.get_event_loop().time()

        while True:
            # 带超时的消息接收
            try:
                raw = await asyncio.wait_for(
                    ws.receive_text(),
                    timeout=HEARTBEAT_INTERVAL + 10,
                )
            except asyncio.TimeoutError:
                # 检查客户端心跳是否超时
                elapsed = asyncio.get_event_loop().time() - last_heartbeat
                if elapsed > CLIENT_TIMEOUT:
                    logger.warning("客户端心跳超时", user_id=user_id, elapsed=elapsed)
                    await ws.send_text(json.dumps({
                        "type": "error",
                        "message": "心跳超时，连接关闭",
                    }, ensure_ascii=False))
                    await ws.close(code=4001, reason="心跳超时")
                    return

                # 发送服务端心跳
                try:
                    await ws.send_text(json.dumps({
                        "type": "heartbeat",
                    }, ensure_ascii=False))
                except Exception:
                    break
                continue

            # 解析消息
            if len(raw) > MAX_MESSAGE_SIZE:
                await ws.send_text(json.dumps({
                    "type": "error",
                    "message": "消息过大",
                }, ensure_ascii=False))
                continue

            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({
                    "type": "error",
                    "message": "无效的JSON格式",
                }, ensure_ascii=False))
                continue

            msg_type = msg.get("type", "")
            request_id = msg.get("request_id")
            payload = msg.get("payload", {})

            # ---- 消息路由 ----------------------------------------
            if msg_type == "heartbeat":
                last_heartbeat = asyncio.get_event_loop().time()

            elif msg_type == "incoming_message":
                # 浏览器扩展上报的新消息 → 触发自动回复逻辑
                await _handle_incoming_message(str(user_id), msg, request_id)

            elif msg_type == "apply_result":
                # 投递结果回调
                await _handle_apply_result(str(user_id), msg, request_id)

            else:
                await ws.send_text(json.dumps({
                    "type": "error",
                    "message": f"未知消息类型: {msg_type}",
                }, ensure_ascii=False))

    except WebSocketDisconnect:
        logger.info("客户端主动断开", user_id=user_id)
    except Exception:
        logger.exception("WebSocket 异常", user_id=user_id)
    finally:
        if user_id is not None:
            manager.disconnect(str(user_id))


# ---------------------------------------------------------------------------
# 消息处理器
# ---------------------------------------------------------------------------
async def _handle_incoming_message(
    user_id: str,
    msg: dict,
    request_id: Optional[str],
) -> None:
    """处理来自浏览器扩展的新消息通知。

    将消息写入数据库，并尝试匹配自动回复规则。

    协议字段（顶层）：
    - platform: 平台标识 (boss/zhaopin/51job/lagou/shixiseng)
    - peer_id: 聊天对象 ID
    - peer_name: 聊天对象名称
    - content: 消息文本
    - timestamp: ISO 时间戳
    """
    platform = msg.get("platform", "")
    peer_id = msg.get("peer_id", "")
    peer_name = msg.get("peer_name", "")
    content = msg.get("content", "")

    logger.info(
        "收到新消息",
        user_id=user_id,
        platform=platform,
        peer_id=peer_id,
        peer_name=peer_name,
        content_len=len(content),
    )

    # 延迟导入避免循环依赖
    try:
        from src.application.services.auto_reply_service import (
            get_auto_reply_service,
        )
        from src.infrastructure.database.session import async_session_factory

        async with async_session_factory() as db:
            service = get_auto_reply_service(db)
            result = await service.process_incoming_message(
                user_id=UUID(user_id),
                platform=platform,
                peer_id=peer_id,
                message_text=content,
            )

        reply_text = result.get("reply_text")
        if reply_text:
            # 指令浏览器扩展发送自动回复
            await manager.send_to_user(user_id, {
                "type": "reply",
                "platform": platform,
                "peer_id": peer_id,
                "reply_text": reply_text,
                "ai_generated": True,
            })
    except ImportError:
        logger.warning("auto_reply_service 不可用")


async def _handle_apply_result(
    user_id: str,
    msg: dict,
    request_id: Optional[str],
) -> None:
    """处理浏览器扩展上报的投递结果。

    协议字段（顶层）：
    - application_id: 投递记录 UUID
    - status: "success" | "failed"
    - platform_response: 平台返回的原始响应文本
    """
    application_id = msg.get("application_id", "")
    status = msg.get("status", "")
    platform_response = msg.get("platform_response", "")

    logger.info(
        "收到投递结果",
        user_id=user_id,
        application_id=application_id,
        status=status,
    )

    try:
        from src.application.services.application_service import (
            get_application_service,
        )
        from src.infrastructure.database.session import async_session_factory

        async with async_session_factory() as db:
            service = get_application_service(db)
            await service.update_status(
                app_id=UUID(application_id),
                user_id=UUID(user_id),
                status=status,
                error_message=platform_response,
            )
    except ImportError:
        logger.warning("application_service 不可用")
    except Exception:
        logger.exception("更新投递结果失败", application_id=application_id)

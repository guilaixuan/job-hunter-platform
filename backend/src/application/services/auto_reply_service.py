"""
AI 自动回复服务 —— 规则引擎 + AI 降级策略

本模块提供招聘平台在线聊天的自动回复能力，采用「规则优先、AI 兜底」
的二级回复策略：

1. **规则引擎（ReplyRuleEngine）**：基于正则表达式匹配常见简单问题，
   命中后直接返回预制回复模板，零延迟、零成本。
2. **AI 降级（AutoReplyService.process_incoming_message）**：
   规则未命中时，调用 DeepSeek API 结合简历摘要和历史聊天记录生成
   上下文相关的自然回复，并自动提取面试邀请等结构化信息。

核心流程：
    收到消息 → 存 DB → 规则匹配? ─── 是 → 返回预制回复
                              → 否 → 获取简历摘要 + 最近10条历史
                                   → 构建 CHAT_REPLY_PROMPT
                                   → 调用 DeepSeek chat()
                                   → 解析 JSON 回复
                                   → 提取面试信息 → 自动创建 Interview
                                   → 返回回复

用法::

    from src.application.services.auto_reply_service import (
        AutoReplyService,
        ReplyRuleEngine,
        get_auto_reply_service,
    )

    service = get_auto_reply_service(db_session)
    result = await service.process_incoming_message(
        user_id=uuid4(),
        platform="boss",
        peer_id="boss_user_123",
        message_text="你好，可以发一下简历吗？",
        peer_name="张HR",
    )
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import structlog
from sqlalchemy import desc, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.cost_control import AICostController, ai_cost_controller
from src.infrastructure.ai.deepseek_client import DeepSeekClient, deepseek_client
from src.infrastructure.ai.prompts import CHAT_REPLY_PROMPT, INTERVIEW_EXTRACT_PROMPT
from src.infrastructure.database.models.interview import Interview
from src.infrastructure.database.models.message import Message
from src.infrastructure.database.models.resume import Resume

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


# =============================================================================
# ReplyRuleEngine —— 基于正则的规则匹配引擎
# =============================================================================

class ReplyRuleEngine:
    """基于正则表达式的自动回复规则引擎。

    维护一个有序的规则列表，每条规则由正则模式、回复模板和是否需要
    简历标记组成。匹配时按添加顺序依次尝试，命中第一条后立即返回，
    不再继续匹配后续规则（短路匹配）。

    常见使用场景：
        - 寒暄问候（你好 / 您好 / hi）
        - 面试时间询问
        - 薪资期望询问
        - 简历索取请求

    Attributes:
        rules: 规则列表，每项为 (pattern: str, reply_template: str, requires_resume: bool) 元组。
    """

    def __init__(self) -> None:
        """初始化规则引擎，加载默认规则集。

        默认规则覆盖以下场景：
            - 问候语（你好 / 您好 / hello / hi）
            - 在线状态询问（在吗 / 在不在）
            - 到岗时间询问
            - 薪资期望询问
            - 简历索取请求
            - 面试邀请
            - 实习/项目经验询问
            - 结束语（谢谢 / 感谢 / 好的）
        """
        self.rules: list[tuple[str, str, bool]] = [
            # (pattern, reply_template, requires_resume)
            (r"你好|您好|hello|hi", "您好！感谢您的关注，我是应届毕业生，很高兴收到您的消息。", False),
            (r"在吗|在不在", "在的，请问有什么可以帮您的？", False),
            (r"什么时候.*到岗|入职时间|到岗时间", "我可以在毕业后尽快到岗，具体时间可以进一步沟通。", False),
            (r"期望薪资|薪资要求|期望.*工资", "我对薪资持开放态度，更看重岗位的发展空间和学习机会，期待进一步沟通。", False),
            (r"发.*简历|看看.*简历|提供.*简历", "好的，我马上发给您我的最新简历！", True),
            (r"面试|面聊|沟通一下", "好的，请问您方便什么时间？我可以配合您的时间安排。", False),
            (r"实习|做过.*项目|有没有.*经验", "有的，我在大学期间参与过相关项目和实习，可以详细介绍一下。", False),
            (r"谢谢|感谢|好的", "不客气！期待进一步沟通。", False),
        ]

    def match(self, message: str) -> dict[str, Any] | None:
        """尝试将消息与规则进行匹配。

        按规则列表顺序依次使用正则表达式进行不区分大小写的匹配，
        命中第一条规则后立即返回，不继续匹配后续规则。

        Args:
            message: 待匹配的消息文本。

        Returns:
            匹配成功时返回包含 reply_text、rule_name、needs_resume 三个字段
            的字典；未匹配到任何规则时返回 None。

            dict 字段说明：
                - reply_text:   匹配到的预制回复文本。
                - rule_name:    命中的规则名称（取自正则模式字符串）。
                - needs_resume: 是否需要发送简历。
        """
        if not message:
            return None

        message_clean: str = message.strip()

        for pattern_str, reply, needs_resume in self.rules:
            try:
                if re.search(pattern_str, message_clean, re.IGNORECASE):
                    logger.debug(
                        "reply_rule_engine.matched",
                        pattern=pattern_str,
                        message_preview=message_clean[:80],
                    )
                    return {
                        "reply_text": reply,
                        "rule_name": pattern_str,
                        "needs_resume": needs_resume,
                    }
            except re.error as exc:
                logger.warning(
                    "reply_rule_engine.invalid_pattern",
                    pattern=pattern_str,
                    error=str(exc),
                )
                continue

        return None

    def add_rule(self, pattern: str, reply: str, needs_resume: bool = False) -> None:
        """向规则列表末尾添加一条自定义规则。

        新规则追加到列表末尾，匹配优先级最低。
        如需更高优先级，可使用 insert 直接操作 self.rules 列表。

        Args:
            pattern:       正则表达式模式字符串。
            reply:         匹配后返回的回复模板文本。
            needs_resume:  是否需要发送简历，默认 False。

        Raises:
            re.error: 如果 pattern 不是合法的正则表达式。
        """
        # 预编译验证正则合法性
        re.compile(pattern)
        self.rules.append((pattern, reply, needs_resume))
        logger.info(
            "reply_rule_engine.rule_added",
            pattern=pattern,
            needs_resume=needs_resume,
            total_rules=len(self.rules),
        )

    def remove_rule(self, index: int) -> None:
        """根据索引移除一条规则。

        Args:
            index: 规则在列表中的位置（0-based）。

        Raises:
            IndexError: 如果索引超出范围。
        """
        if index < 0 or index >= len(self.rules):
            raise IndexError(
                f"规则索引 {index} 超出范围（共 {len(self.rules)} 条规则）"
            )
        removed: tuple[str, str, bool] = self.rules.pop(index)
        logger.info(
            "reply_rule_engine.rule_removed",
            index=index,
            pattern=removed[0],
            total_rules=len(self.rules),
        )


# =============================================================================
# AutoReplyService —— 自动回复核心服务
# =============================================================================

class AutoReplyService:
    """AI 自动回复服务。

    封装入站消息处理、规则匹配、AI 回复生成、面试信息提取、
    对话历史查询、未读计数等完整的在线聊天自动回复业务逻辑。

    Attributes:
        db:           SQLAlchemy 异步会话，由调用方注入。
        rule_engine:  规则匹配引擎实例。
        deepseek:     DeepSeek API 客户端。
        cost_control: AI 调用成本控制器。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化自动回复服务。

        Args:
            db: SQLAlchemy 异步会话，通常来自 FastAPI 依赖注入。
        """
        self.db: AsyncSession = db
        self.rule_engine: ReplyRuleEngine = ReplyRuleEngine()
        self.deepseek: DeepSeekClient = deepseek_client
        self.cost_control: AICostController = ai_cost_controller

    # ------------------------------------------------------------------
    # 核心入口：处理入站消息
    # ------------------------------------------------------------------

    async def process_incoming_message(
        self,
        user_id: uuid.UUID,
        platform: str,
        peer_id: str,
        message_text: str,
        peer_name: Optional[str] = None,
    ) -> dict[str, Any]:
        """处理入站消息，生成自动回复。

        完整处理流程：
            1. 将入站消息保存到 messages 表。
            2. 尝试规则引擎匹配：
               - 命中规则 → 生成预制回复，保存出站消息，返回结果。
            3. 规则未命中 → AI 降级：
               a. 获取用户当前简历摘要
               b. 获取最近 10 条聊天历史
               c. 构建 CHAT_REPLY_PROMPT 调用 DeepSeek
               d. 解析 JSON 响应：{reply_text, extracted_info}
               e. 保存 AI 生成的出站消息
            4. 如果提取到面试信息，自动创建 Interview 记录。
            5. 返回完整结果字典。

        Args:
            user_id:      用户 UUID。
            platform:     消息来源平台（boss / zhilian 等）。
            peer_id:      对方在平台上的唯一 ID。
            message_text: 对方发送的消息文本。
            peer_name:    对方名称（可选）。

        Returns:
            dict 包含以下字段：
                - reply_text:          实际回复文本。
                - matched_rule:        命中的规则名称，无匹配时为 None。
                - ai_generated:        是否为 AI 生成的回复。
                - interview_extracted: 提取的面试信息 dict，无面试信息时为 None。
                - message_id:          出站消息的 UUID 字符串。

        Raises:
            DeepSeekAPIError: AI 调用失败时抛出。
        """
        now: datetime = datetime.now(timezone.utc)

        # ---- 1. 保存入站消息 ----
        incoming_msg: Message = Message(
            id=uuid.uuid4(),
            user_id=user_id,
            platform=platform,
            peer_id=peer_id,
            peer_name=peer_name,
            direction="incoming",
            content=message_text,
            content_type="text",
            is_auto_reply=False,
            ai_generated=False,
            is_read=False,
            timestamp=now,
        )
        self.db.add(incoming_msg)
        await self.db.flush()
        logger.debug(
            "auto_reply.incoming_message_saved",
            message_id=str(incoming_msg.id),
            user_id=str(user_id),
            platform=platform,
        )

        # ---- 2. 尝试规则引擎匹配 ----
        rule_match: Optional[dict[str, Any]] = self.rule_engine.match(message_text)

        if rule_match is not None:
            # 规则命中：直接使用预制回复
            reply_text: str = rule_match["reply_text"]
            outgoing_msg: Message = Message(
                id=uuid.uuid4(),
                user_id=user_id,
                platform=platform,
                peer_id=peer_id,
                peer_name=None,
                direction="outgoing",
                content=reply_text,
                content_type="text",
                is_auto_reply=True,
                ai_generated=False,
                rule_matched=rule_match["rule_name"],
                is_read=True,
                timestamp=datetime.now(timezone.utc),
            )
            self.db.add(outgoing_msg)
            await self.db.commit()

            logger.info(
                "auto_reply.rule_match_reply",
                message_id=str(outgoing_msg.id),
                rule=rule_match["rule_name"],
                user_id=str(user_id),
                platform=platform,
            )

            return {
                "reply_text": reply_text,
                "matched_rule": rule_match["rule_name"],
                "ai_generated": False,
                "interview_extracted": None,
                "message_id": str(outgoing_msg.id),
            }

        # ---- 3. 规则未命中，AI 降级 ----
        # ---- 3a. 获取用户当前简历摘要 ----
        resume_summary: str = await self._get_resume_summary(user_id)

        # ---- 3b. 获取最近聊天历史 ----
        history: list[dict[str, Any]] = await self.get_chat_history(
            user_id, platform, peer_id, limit=10
        )
        chat_history_text: str = self._format_chat_history(history)

        # ---- 3c. 构建 Prompt 调用 DeepSeek ----
        prompt_filled: str = CHAT_REPLY_PROMPT.format(
            chat_history=chat_history_text or "（无历史聊天记录）",
            new_message=message_text,
            resume_summary=resume_summary or "（暂无简历信息）",
            job_info="（暂无目标岗位信息）",
        )

        ai_messages: list[dict[str, str]] = [
            {"role": "user", "content": prompt_filled},
        ]

        # 使用 cost_control 包裹 AI 调用
        async def _call_ai(
            msgs: list[dict[str, str]], model: str
        ) -> dict[str, Any]:
            return await self.deepseek.chat(msgs, model=model, temperature=0.7)

        ai_response: dict[str, Any] = await self.cost_control.get_or_compute(
            messages=ai_messages,
            model="deepseek-chat",
            compute_fn=_call_ai,
        )

        # ---- 3d. 解析 AI 响应 ----
        ai_content: str = ""
        choices: list[dict[str, Any]] = ai_response.get("choices", [])
        if choices:
            ai_content = choices[0].get("message", {}).get("content", "")

        parsed: dict[str, Any] = self._parse_ai_reply(ai_content)
        ai_reply_text: str = parsed.get("reply_text", "收到您的消息，我会尽快回复您！")
        extracted_info: Optional[dict[str, Any]] = parsed.get("extracted_info")

        # ---- 保存 AI 生成的出站消息 ----
        outgoing_msg = Message(
            id=uuid.uuid4(),
            user_id=user_id,
            platform=platform,
            peer_id=peer_id,
            peer_name=None,
            direction="outgoing",
            content=ai_reply_text,
            content_type="text",
            is_auto_reply=True,
            ai_generated=True,
            rule_matched=None,
            extracted_interview=extracted_info,
            is_read=True,
            timestamp=datetime.now(timezone.utc),
        )
        self.db.add(outgoing_msg)

        # ---- 4. 自动创建 Interview 记录 ----
        interview_result: Optional[dict[str, Any]] = None
        if extracted_info and extracted_info.get("interview_time"):
            interview_result = await self._create_interview_from_extracted(
                user_id=user_id,
                source_message_id=outgoing_msg.id,
                extracted=extracted_info,
            )

        await self.db.commit()

        logger.info(
            "auto_reply.ai_reply_sent",
            message_id=str(outgoing_msg.id),
            user_id=str(user_id),
            platform=platform,
            has_interview=interview_result is not None,
        )

        return {
            "reply_text": ai_reply_text,
            "matched_rule": None,
            "ai_generated": True,
            "interview_extracted": interview_result,
            "message_id": str(outgoing_msg.id),
        }

    # ------------------------------------------------------------------
    # 聊天历史
    # ------------------------------------------------------------------

    async def get_chat_history(
        self,
        user_id: uuid.UUID,
        platform: str,
        peer_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """获取与指定联系人的聊天历史。

        按时间升序返回最近的 N 条消息，便于构建对话上下文。

        Args:
            user_id:  用户 UUID。
            platform: 消息平台。
            peer_id:  对方在平台上的唯一 ID。
            limit:    返回条数上限，默认 50。

        Returns:
            dict 列表，每项包含 id、direction、content、timestamp、is_auto_reply、
            ai_generated、rule_matched 等字段。
        """
        stmt = (
            select(Message)
            .where(
                Message.user_id == user_id,
                Message.platform == platform,
                Message.peer_id == peer_id,
            )
            .order_by(desc(Message.timestamp))
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        rows: list[Message] = list(result.scalars().all())

        # 反转回时间升序（最早在前）
        rows.reverse()

        return [
            {
                "id": str(row.id),
                "direction": row.direction,
                "content": row.content,
                "timestamp": row.timestamp.isoformat() if row.timestamp else None,
                "is_auto_reply": row.is_auto_reply,
                "ai_generated": row.ai_generated,
                "rule_matched": row.rule_matched,
            }
            for row in rows
        ]

    # ------------------------------------------------------------------
    # 会话列表
    # ------------------------------------------------------------------

    async def get_conversation_list(
        self,
        user_id: uuid.UUID,
        platform: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """获取用户的会话列表。

        按 platform + peer_id 分组，返回每个会话的最新一条消息
        以及未读消息数量。

        Args:
            user_id:  用户 UUID。
            platform: 可选，按平台筛选（boss / zhilian 等）。

        Returns:
            dict 列表，每项包含 platform、peer_id、peer_name、latest_message、
            unread_count、latest_timestamp 等字段。
        """
        # 子查询：每个会话的最新消息 ID
        latest_sub = (
            select(
                Message.platform,
                Message.peer_id,
                func.max(Message.timestamp).label("max_ts"),
            )
            .where(Message.user_id == user_id)
        )
        if platform:
            latest_sub = latest_sub.where(Message.platform == platform)
        latest_sub = latest_sub.group_by(Message.platform, Message.peer_id).subquery()

        # 主查询：关联获取最新消息详情
        stmt = (
            select(Message)
            .join(
                latest_sub,
                (Message.platform == latest_sub.c.platform)
                & (Message.peer_id == latest_sub.c.peer_id)
                & (Message.timestamp == latest_sub.c.max_ts),
            )
            .where(Message.user_id == user_id)
            .order_by(desc(Message.timestamp))
        )
        result = await self.db.execute(stmt)
        latest_messages: list[Message] = list(result.scalars().all())

        conversations: list[dict[str, Any]] = []
        for msg in latest_messages:
            # 统计该会话的未读 incoming 消息数
            unread_stmt = select(func.count(Message.id)).where(
                Message.user_id == user_id,
                Message.platform == msg.platform,
                Message.peer_id == msg.peer_id,
                Message.direction == "incoming",
                Message.is_read == False,  # noqa: E712
            )
            unread_result = await self.db.execute(unread_stmt)
            unread_count: int = unread_result.scalar() or 0

            conversations.append({
                "platform": msg.platform,
                "peer_id": msg.peer_id,
                "peer_name": msg.peer_name,
                "latest_content": msg.content,
                "latest_direction": msg.direction,
                "latest_timestamp": msg.timestamp.isoformat() if msg.timestamp else None,
                "unread_count": unread_count,
                "latest_is_auto_reply": msg.is_auto_reply,
            })

        return conversations

    # ------------------------------------------------------------------
    # 标记已读
    # ------------------------------------------------------------------

    async def mark_as_read(
        self,
        user_id: uuid.UUID,
        message_ids: list[uuid.UUID],
    ) -> None:
        """将指定的消息标记为已读。

        仅标记属于当前用户的 incoming 消息，防止越权操作。

        Args:
            user_id:     用户 UUID。
            message_ids: 待标记的消息 UUID 列表。
        """
        if not message_ids:
            return

        stmt = (
            update(Message)
            .where(
                Message.id.in_(message_ids),
                Message.user_id == user_id,
                Message.direction == "incoming",
            )
            .values(is_read=True)
        )
        await self.db.execute(stmt)
        await self.db.commit()

        logger.info(
            "auto_reply.mark_as_read",
            user_id=str(user_id),
            count=len(message_ids),
        )

    # ------------------------------------------------------------------
    # 未读计数
    # ------------------------------------------------------------------

    async def get_unread_count(self, user_id: uuid.UUID) -> dict[str, Any]:
        """获取用户各平台及总计的未读消息数。

        Args:
            user_id: 用户 UUID。

        Returns:
            dict 包含：
                - total:    总未读消息数。
                - by_platform:  按平台分组的未读数，如 {"boss": 3, "zhilian": 1}。
        """
        stmt = (
            select(Message.platform, func.count(Message.id).label("cnt"))
            .where(
                Message.user_id == user_id,
                Message.direction == "incoming",
                Message.is_read == False,  # noqa: E712
            )
            .group_by(Message.platform)
        )
        result = await self.db.execute(stmt)
        rows = result.all()

        by_platform: dict[str, int] = {}
        total: int = 0
        for row in rows:
            platform_name: str = row.platform
            cnt: int = row.cnt
            by_platform[platform_name] = cnt
            total += cnt

        return {
            "total": total,
            "by_platform": by_platform,
        }

    # ------------------------------------------------------------------
    # 手动发送回复
    # ------------------------------------------------------------------

    async def send_manual_reply(
        self,
        user_id: uuid.UUID,
        platform: str,
        peer_id: str,
        content: str,
    ) -> dict[str, Any]:
        """发送一条手动（用户自行输入）的回复消息。

        手动回复不经过规则引擎或 AI，直接保存为 outgoing 消息。

        Args:
            user_id:  用户 UUID。
            platform: 消息平台。
            peer_id:  对方平台 ID。
            content:  回复文本内容。

        Returns:
            dict 包含 message_id、content、timestamp 等字段。
        """
        msg: Message = Message(
            id=uuid.uuid4(),
            user_id=user_id,
            platform=platform,
            peer_id=peer_id,
            peer_name=None,
            direction="outgoing",
            content=content,
            content_type="text",
            is_auto_reply=False,
            ai_generated=False,
            rule_matched=None,
            is_read=True,
            timestamp=datetime.now(timezone.utc),
        )
        self.db.add(msg)
        await self.db.commit()

        logger.info(
            "auto_reply.manual_reply_sent",
            message_id=str(msg.id),
            user_id=str(user_id),
            platform=platform,
        )

        return {
            "message_id": str(msg.id),
            "content": content,
            "timestamp": msg.timestamp.isoformat() if msg.timestamp else None,
            "direction": "outgoing",
            "is_auto_reply": False,
        }

    # ------------------------------------------------------------------
    # 自定义规则更新
    # ------------------------------------------------------------------

    async def update_auto_reply_rules(
        self,
        user_id: uuid.UUID,
        rules: list[dict[str, Any]],
    ) -> None:
        """更新用户的自定义自动回复规则。

        将用户级别的自定义规则追加到当前规则引擎中。
        注意：当前实现为会话级（内存中），重启后自定义规则会丢失。
        如需持久化，应扩展为存储到数据库或 Redis。

        Args:
            user_id: 用户 UUID。
            rules:   规则列表，每项为 {"pattern": "...", "reply": "...", "needs_resume": false}。
        """
        for rule in rules:
            pattern: str = rule.get("pattern", "")
            reply: str = rule.get("reply", "")
            needs_resume: bool = rule.get("needs_resume", False)
            if pattern and reply:
                self.rule_engine.add_rule(pattern, reply, needs_resume)

        logger.info(
            "auto_reply.custom_rules_updated",
            user_id=str(user_id),
            count=len(rules),
            total_rules=len(self.rule_engine.rules),
        )

    # ------------------------------------------------------------------
    # 私有辅助方法
    # ------------------------------------------------------------------

    async def _get_resume_summary(self, user_id: uuid.UUID) -> str:
        """获取用户当前简历的摘要文本。

        查询用户标记为 is_current 的简历，提取关键字段拼接为摘要字符串，
        供 AI 回复生成时注入上下文。

        Args:
            user_id: 用户 UUID。

        Returns:
            简历摘要文本；无当前简历时返回空字符串。
        """
        stmt = (
            select(Resume)
            .where(
                Resume.user_id == user_id,
                Resume.is_current == True,  # noqa: E712
            )
            .limit(1)
        )
        result = await self.db.execute(stmt)
        resume: Optional[Resume] = result.scalar_one_or_none()

        if resume is None:
            return ""

        parts: list[str] = []
        if resume.name:
            parts.append(f"姓名：{resume.name}")
        if resume.education:
            edu_list: list[dict[str, Any]] = (
                resume.education if isinstance(resume.education, list) else []
            )
            for edu in edu_list[:2]:  # 最多取 2 条教育经历
                school: str = edu.get("school", "")
                major: str = edu.get("major", "")
                degree: str = edu.get("degree", "")
                if school:
                    parts.append(f"教育：{school} {major} {degree}".strip())
        if resume.skills:
            skills_data: list[Any] = (
                resume.skills if isinstance(resume.skills, list) else []
            )
            skill_names: list[str] = []
            for s in skills_data[:10]:  # 最多取 10 个技能
                if isinstance(s, dict):
                    skill_names.append(s.get("name", ""))
                elif isinstance(s, str):
                    skill_names.append(s)
            if skill_names:
                parts.append(f"技能：{'、'.join(skill_names)}")
        if resume.internships:
            intern_list: list[dict[str, Any]] = (
                resume.internships if isinstance(resume.internships, list) else []
            )
            for intern in intern_list[:2]:
                company: str = intern.get("company", "")
                position: str = intern.get("position", "")
                if company:
                    parts.append(f"实习：{company} {position}".strip())

        return "；".join(parts) if parts else ""

    @staticmethod
    def _format_chat_history(history: list[dict[str, Any]]) -> str:
        """将聊天历史列表格式化为 Prompt 可用的文本。

        Args:
            history: get_chat_history 返回的消息 dict 列表。

        Returns:
            格式化的聊天历史文本，每条消息一行，标注方向和内容。
        """
        lines: list[str] = []
        for msg in history:
            direction_label: str = "对方" if msg.get("direction") == "incoming" else "我"
            content: str = msg.get("content", "")
            auto_mark: str = " [自动回复]" if msg.get("is_auto_reply") else ""
            lines.append(f"{direction_label}: {content}{auto_mark}")
        return "\n".join(lines)

    @staticmethod
    def _parse_ai_reply(raw_content: str) -> dict[str, Any]:
        """解析 AI 返回的 JSON 响应。

        尝试从 AI 原始回复中提取 JSON 对象。支持三种格式：
            1. 纯 JSON（以 { 开头）
            2. Markdown 代码块包裹（```json ... ```）
            3. 任意含 JSON 对象的文本（通过首尾花括号定位）

        Args:
            raw_content: AI 原始返回的文本内容。

        Returns:
            解析后的 dict，至少包含 reply_text 字段。
            解析失败时返回默认回复。
        """
        if not raw_content:
            return {"reply_text": "收到您的消息，我会尽快回复您！", "extracted_info": None}

        content_stripped: str = raw_content.strip()

        # 尝试 1：直接解析（纯 JSON）
        if content_stripped.startswith("{"):
            try:
                return json.loads(content_stripped)
            except json.JSONDecodeError:
                pass

        # 尝试 2：从 Markdown 代码块中提取
        code_block_match: Optional[re.Match[str]] = re.search(
            r"```(?:json)?\s*\n?(.*?)\n?```", content_stripped, re.DOTALL
        )
        if code_block_match:
            try:
                return json.loads(code_block_match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # 尝试 3：从文本中定位首尾花括号提取 JSON
        first_brace: int = content_stripped.find("{")
        last_brace: int = content_stripped.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            try:
                candidate: str = content_stripped[first_brace : last_brace + 1]
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass

        # 全部失败：返回默认回复
        logger.warning(
            "auto_reply.ai_parse_failed",
            raw_preview=raw_content[:200],
        )
        return {"reply_text": "收到您的消息，我会尽快回复您！", "extracted_info": None}

    async def _create_interview_from_extracted(
        self,
        user_id: uuid.UUID,
        source_message_id: uuid.UUID,
        extracted: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """根据提取的面试信息自动创建 Interview 记录。

        只有当 extracted_info 中包含 interview_time 时才创建记录。

        Args:
            user_id:            用户 UUID。
            source_message_id:  来源消息的 UUID（用于关联）。
            extracted:          从 AI 响应中提取的面试信息 dict。

        Returns:
            创建的 Interview 记录 dict，创建失败返回 None。
        """
        interview_time_str: Optional[str] = extracted.get("interview_time")
        if not interview_time_str:
            return None

        # 解析面试时间
        interview_dt: Optional[datetime] = None
        for fmt in (
            "%Y-%m-%d %H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M",
            "%Y-%m-%d",
        ):
            try:
                naive_dt: datetime = datetime.strptime(interview_time_str, fmt)
                interview_dt = naive_dt.replace(tzinfo=timezone.utc)
                break
            except ValueError:
                continue

        if interview_dt is None:
            logger.warning(
                "auto_reply.interview_time_parse_failed",
                raw=interview_time_str,
            )
            return None

        interview_format: str = extracted.get("format", "online")
        if interview_format not in ("online", "offline", "phone"):
            interview_format = "online"

        interview: Interview = Interview(
            id=uuid.uuid4(),
            user_id=user_id,
            job_title=extracted.get("position", "未知岗位"),
            company=extracted.get("company", "未知公司"),
            interview_time=interview_dt,
            format=interview_format,
            link_or_address=extracted.get("link_or_address"),
            contact_person=extracted.get("contact_person"),
            notes=extracted.get("notes"),
            status="pending",
            source="auto_extracted",
            source_message_id=source_message_id,
        )
        self.db.add(interview)

        logger.info(
            "auto_reply.interview_created",
            interview_id=str(interview.id),
            user_id=str(user_id),
            company=interview.company,
            job_title=interview.job_title,
        )

        return {
            "interview_id": str(interview.id),
            "company": interview.company,
            "job_title": interview.job_title,
            "interview_time": interview_dt.isoformat(),
            "format": interview_format,
            "status": "pending",
        }


# =============================================================================
# 工厂函数
# =============================================================================

def get_auto_reply_service(db: AsyncSession) -> AutoReplyService:
    """创建 AutoReplyService 实例的工厂函数。

    供 FastAPI 依赖注入或其他调用方使用，确保每次请求使用独立的
    AutoReplyService 实例（绑定到传入的 AsyncSession）。

    Args:
        db: SQLAlchemy 异步会话实例。

    Returns:
        初始化完成的 AutoReplyService 实例。

    Example:
        >>> from fastapi import Depends
        >>> from sqlalchemy.ext.asyncio import AsyncSession
        >>>
        >>> async def get_db() -> AsyncGenerator[AsyncSession, None]:
        ...     ...
        >>>
        >>> @router.post("/auto-reply")
        >>> async def handle_message(
        ...     db: AsyncSession = Depends(get_db),
        ... ):
        ...     service = get_auto_reply_service(db)
        ...     return await service.process_incoming_message(...)
    """
    return AutoReplyService(db)

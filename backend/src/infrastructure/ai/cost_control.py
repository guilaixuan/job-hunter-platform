"""
AI 成本控制层 —— 三级缓存与降级策略

提供：
- AICostController：LRU 内存缓存 + Redis 缓存 + 兜底计算的三级缓存
- 简单问题匹配器：对中文寒暄/常见求职问题直接返回预制回复，跳过 AI 调用
- 统计收集：记录缓存命中率、AI 调用次数、规则匹配次数

核心流程：
    请求 → is_simple_question? ─── 是 → 返回预制回复（rules_matched++）
         → 否 → 内存 LRU 命中? ─── 是 → 返回（memory_hits++）
              → 否 → Redis 命中? ─── 是 → 回写内存 → 返回（redis_hits++）
                   → 否 → 调用 compute_fn → 写 Redis + 内存 → 返回（ai_calls++）

Redis 不可用时自动降级为仅内存缓存，不影响正常服务。
"""

import hashlib
import json
import re
from collections import OrderedDict
from typing import Any, Callable

import structlog

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 简单问题匹配器 —— 正则模式表
# ---------------------------------------------------------------------------
SIMPLE_QUESTION_PATTERNS: dict[str, str] = {
    # 格式：正则模式 → 预制回复
    r"^你好[!！。.]?$": "你好！我是 AI 助手，有什么可以帮您？",
    r"^您好[!！。.]?$": "您好！请问有什么可以帮您？",
    r"^在吗[?？]?$": "在的，请问有什么需要？",
    r"^在不在[?？]?$": "在的，请说。",
    r"^什么时候到岗": "您好，到岗时间可以协商，一般在收到 offer 后 2-4 周内到岗。",
    r"^发个简历": "好的，请稍等，我来为您生成简历。",
    r"^发一下简历": "好的，正在为您准备简历。",
    r"^期望薪资": "期望薪资可以根据岗位要求和面试情况具体协商。",
    r"^薪资.*多少": "期望薪资可以根据岗位要求和面试情况具体协商。",
    r"^(谢谢|感谢|多谢|3Q)[!！。.]?$": "不客气，随时为您服务！",
    r"^(再见|拜拜|bye|88)[!！。.]?$": "再见，祝您求职顺利！",
    r"^你是谁[?？]?$": "我是 AI 求职助手，可以帮您搜索岗位、优化简历、模拟面试等。",
    r"^你能做什么[?？]?$": "我可以帮您搜索岗位、匹配职位、优化简历、提供面试建议等。",
    r"^怎么用[?？]?$": "您可以直接向我提问，比如"帮我找 Python 开发岗位"、"优化我的简历"等。",
}


# ---------------------------------------------------------------------------
# LRU 内存缓存
# ---------------------------------------------------------------------------
class _LRUMemoryCache:
    """基于 OrderedDict 的 LRU 缓存。

    线程不安全，适用于单线程异步环境（asyncio 事件循环）。
    超出容量时淘汰最久未使用的条目（popitem last=False）。
    """

    def __init__(self, max_size: int = 1000) -> None:
        """初始化 LRU 缓存。

        Args:
            max_size: 最大缓存条目数，默认 1000
        """
        self._max_size = max_size
        self._store: OrderedDict[str, str] = OrderedDict()

    def get(self, key: str) -> str | None:
        """获取缓存值。

        命中时将键移到末尾标记为"最近使用"。

        Args:
            key: 缓存键

        Returns:
            缓存值，未命中返回 None
        """
        if key in self._store:
            self._store.move_to_end(key)
            return self._store[key]
        return None

    def set(self, key: str, value: str) -> None:
        """写入缓存。

        键已存在时更新值并移到末尾；键不存在时新增。
        超出容量则淘汰最久未使用的条目。

        Args:
            key:   缓存键
            value: 缓存值（JSON 字符串）
        """
        if key in self._store:
            self._store.move_to_end(key)
        else:
            while len(self._store) >= self._max_size:
                self._store.popitem(last=False)  # 淘汰 LRU（最久未使用在开头）
        self._store[key] = value

    def clear(self) -> None:
        """清空所有缓存条目。"""
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)


# ---------------------------------------------------------------------------
# AICostController
# ---------------------------------------------------------------------------
class AICostController:
    """AI 调用成本控制器。

    三级缓存策略，逐层回退：
        1. 简单问题规则匹配 → 正则命中，直接返回预制文本，不消耗 AI 额度
        2. 内存 LRU 缓存   → 进程内毫秒级命中
        3. Redis 缓存       → 跨进程 / 跨重启命中，TTL 72 小时
        4. 调用 compute_fn   → 实际发起 AI 请求，结果回写 Redis + 内存

    Redis 不可用时自动降级跳过 Redis 层，仅使用内存缓存，
    不会阻塞或抛异常影响正常业务。
    """

    REDIS_TTL_SECONDS: int = 259200  # 72 小时 = 3 天

    def __init__(self, memory_cache_size: int = 1000) -> None:
        """初始化成本控制器。

        启动时尝试连接 Redis；连接失败则降级为仅内存缓存模式。

        Args:
            memory_cache_size: 内存 LRU 缓存最大条目数，默认 1000
        """
        self._memory = _LRUMemoryCache(max_size=memory_cache_size)

        # ---- 尝试获取 Redis 客户端 ----
        self._redis = None
        try:
            from src.infrastructure.cache.redis_client import redis_client as _redis  # noqa: PLC0415

            self._redis = _redis
            logger.info("ai_cost_controller.redis_client_referenced")
        except Exception:
            logger.warning(
                "ai_cost_controller.redis_unavailable",
                msg="Redis 不可用，将跳过 Redis 缓存层，仅使用内存缓存",
            )

        # ---- 统计计数器 ----
        self._stats: dict[str, int] = {
            "memory_hits": 0,
            "redis_hits": 0,
            "ai_calls": 0,
            "rules_matched": 0,
        }

    # ------------------------------------------------------------------
    # 缓存键生成
    # ------------------------------------------------------------------
    @staticmethod
    def _cache_key(messages: list[dict[str, str]], model: str) -> str:
        """生成缓存键（SHA256）。

        对 messages 按 role + content 排序消除顺序差异，
        与 model 名称拼接后计算 SHA256 摘要，确保相同语义产生相同键。

        Args:
            messages: 对话消息列表，每条为 {"role": str, "content": str}
            model:    AI 模型名称，如 "deepseek-chat"

        Returns:
            64 位十六进制 SHA256 摘要字符串

        Example:
            >>> AICostController._cache_key(
            ...     [{"role": "user", "content": "你好"}], "deepseek-chat"
            ... )
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        """
        # 按 (role, content) 排序保证相同语义输入生成一致键
        sorted_msgs = sorted(
            messages,
            key=lambda m: (m.get("role", ""), m.get("content", "")),
        )
        payload = json.dumps(
            {"messages": sorted_msgs, "model": model},
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------
    # 简单问题匹配
    # ------------------------------------------------------------------
    @staticmethod
    def is_simple_question(text: str) -> str | None:
        """判断是否为简单问题，若是则返回预制回复。

        使用模块常量 SIMPLE_QUESTION_PATTERNS 中的正则模式进行匹配。
        匹配成功的常见场景：中文寒暄、打招呼、求职高频咨询等。

        Args:
            text: 用户输入文本

        Returns:
            匹配到预制回复时返回回复字符串，否则返回 None

        Example:
            >>> AICostController.is_simple_question("你好")
            "你好！我是 AI 助手，有什么可以帮您？"
            >>> AICostController.is_simple_question("帮我写一段 Python 代码")
            None
        """
        text = text.strip()
        for pattern_str, reply in SIMPLE_QUESTION_PATTERNS.items():
            if re.match(pattern_str, text):
                return reply
        return None

    # ------------------------------------------------------------------
    # 核心入口：获取或计算
    # ------------------------------------------------------------------
    async def get_or_compute(
        self,
        messages: list[dict[str, str]],
        model: str,
        compute_fn: Callable[..., Any],
    ) -> dict[str, Any]:
        """三级缓存获取或计算（异步）。

        查询顺序：
            1. 提取最后一条用户消息 → 规则匹配
            2. 内存 LRU 缓存
            3. Redis 缓存（命中时回写内存）
            4. 调用 compute_fn 计算 → 结果写入内存 + Redis

        Args:
            messages:   对话消息列表，每条为 {"role": str, "content": str}
            model:      AI 模型名称，如 "deepseek-chat"
            compute_fn: 兜底计算函数，签名为 async def fn(messages, model) -> dict
                        当缓存全部未命中时调用。其异常直接向上传播。

        Returns:
            AI 响应结果 dict，至少包含 role 和 content 字段

        Raises:
            compute_fn 抛出的异常直接向上传播，本方法不捕获业务异常。
        """
        # ---- 0. 提取最后一条用户消息用于规则匹配 ----
        user_text = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_text = msg.get("content", "")
                break

        # ---- 1. 简单问题规则匹配 ----
        if user_text:
            canned = self.is_simple_question(user_text)
            if canned is not None:
                self._stats["rules_matched"] += 1
                logger.info(
                    "ai_cost_controller.rule_matched",
                    user_text=user_text[:80],
                )
                return {"role": "assistant", "content": canned}

        # ---- 生成缓存键 ----
        cache_key = self._cache_key(messages, model)

        # ---- 2. 内存 LRU 缓存 ----
        cached = self._memory.get(cache_key)
        if cached is not None:
            self._stats["memory_hits"] += 1
            logger.debug(
                "ai_cost_controller.memory_hit",
                cache_key=cache_key[:16],
            )
            return json.loads(cached)

        # ---- 3. Redis 缓存 ----
        if self._redis is not None:
            try:
                redis_val = await self._redis.get(cache_key)
                if redis_val is not None:
                    self._stats["redis_hits"] += 1
                    logger.info(
                        "ai_cost_controller.redis_hit",
                        cache_key=cache_key[:16],
                    )
                    # 回写到内存缓存，加速后续命中
                    self._memory.set(cache_key, redis_val)
                    return json.loads(redis_val)
            except Exception as exc:
                logger.warning(
                    "ai_cost_controller.redis_read_error",
                    cache_key=cache_key[:16],
                    error=str(exc),
                )

        # ---- 4. 调用 AI 计算 ----
        self._stats["ai_calls"] += 1
        logger.info(
            "ai_cost_controller.ai_call",
            cache_key=cache_key[:16],
            model=model,
        )
        result = await compute_fn(messages, model)

        # ---- 序列化结果 ----
        try:
            serialized = json.dumps(result, ensure_ascii=False)
        except (TypeError, ValueError):
            # 结果不可 JSON 序列化时，转为字符串并包装
            serialized = json.dumps(
                {"content": str(result)},
                ensure_ascii=False,
            )

        # ---- 写内存缓存 ----
        self._memory.set(cache_key, serialized)

        # ---- 写 Redis 缓存 ----
        if self._redis is not None:
            try:
                await self._redis.set(cache_key, serialized, ex=self.REDIS_TTL_SECONDS)
            except Exception as exc:
                logger.warning(
                    "ai_cost_controller.redis_write_error",
                    cache_key=cache_key[:16],
                    error=str(exc),
                )

        return result

    # ------------------------------------------------------------------
    # 管理方法
    # ------------------------------------------------------------------
    def clear_memory_cache(self) -> None:
        """清空内存 LRU 缓存。

        通常在模型更新、规则变更或需要强制刷新缓存时调用。
        """
        self._memory.clear()
        logger.info("ai_cost_controller.memory_cache_cleared")

    def get_cache_stats(self) -> dict[str, int]:
        """获取缓存统计快照。

        Returns:
            dict 包含以下字段：
            - memory_hits:       内存缓存命中次数
            - redis_hits:        Redis 缓存命中次数
            - ai_calls:          AI 实际调用次数
            - rules_matched:     简单规则匹配次数
            - memory_cache_size: 当前内存缓存条目数

        Example:
            >>> ctrl = AICostController()
            >>> ctrl.get_cache_stats()
            {'memory_hits': 0, 'redis_hits': 0, 'ai_calls': 0,
             'rules_matched': 0, 'memory_cache_size': 0}
        """
        return {
            **self._stats,
            "memory_cache_size": len(self._memory),
        }


# ---------------------------------------------------------------------------
# 模块级单例
# ---------------------------------------------------------------------------
# 应用全局共享的成本控制器实例，各模块直接导入使用
ai_cost_controller = AICostController()

"""
Redis 异步客户端封装模块。

提供全局单例 RedisClient，封装 redis.asyncio 连接管理、
键值存取、删除与健康检查操作，默认键过期时间为 3 天（259200 秒）。

用法：
    from src.infrastructure.cache.redis_client import redis_client

    await redis_client.connect()
    await redis_client.set("key", "value")
    value = await redis_client.get("key")
    await redis_client.disconnect()
"""

from __future__ import annotations

from typing import Any

import structlog
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError, ResponseError

from src.config import settings

logger = structlog.get_logger(__name__)


class RedisClient:
    """
    Redis 异步客户端封装。

    采用延迟连接策略：实例化后不立即连接，需显式调用 connect()。
    connect() 方法从全局配置 settings.redis_url 读取连接地址。

    特性：
        - 全局单例：模块级 redis_client 实例，全应用共享
        - client 属性：访问前校验连接状态，未连接时抛出 RuntimeError
        - 默认过期：set() 默认 259200 秒（3 天）
        - 结构化日志：使用 structlog 记录连接、错误等关键事件

    Attributes:
        _client: 内部持有的 redis.asyncio.Redis 实例，未连接时为 None
    """

    def __init__(self) -> None:
        """初始化 RedisClient，不立即建立连接。"""
        self._client: Redis | None = None

    # ------------------------------------------------------------------
    # 属性
    # ------------------------------------------------------------------

    @property
    def client(self) -> Redis:
        """
        获取内部 Redis 客户端实例。

        调用任何数据操作方法前，必须先通过 connect() 建立连接。
        若 _client 为 None，抛出 RuntimeError 以明确提示调用顺序。

        Returns:
            Redis: 已连接的 redis.asyncio.Redis 实例

        Raises:
            RuntimeError: 当客户端尚未连接时
        """
        if self._client is None:
            raise RuntimeError("Redis 客户端未连接，请先调用 connect()")
        return self._client

    # ------------------------------------------------------------------
    # 连接管理
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        """
        建立与 Redis 服务器的异步连接。

        连接参数从全局配置 settings.redis_url 读取。
        方法幂等：重复调用不会创建多个连接。

        连接成功时记录 info 日志，失败时记录 error 日志并抛出异常。

        Raises:
            redis.exceptions.ConnectionError: 当 Redis 服务不可达时
        """
        if self._client is not None:
            logger.info("Redis 客户端已连接，跳过重复连接", redis_url=settings.redis_url)
            return

        logger.info("正在连接 Redis...", redis_url=settings.redis_url)
        try:
            self._client = Redis.from_url(
                settings.redis_url,
                decode_responses=True,
            )
            # 立即 ping 验证连接可用性
            await self._client.ping()
            logger.info("Redis 连接成功", redis_url=settings.redis_url)
        except RedisConnectionError as exc:
            logger.error("Redis 连接失败", redis_url=settings.redis_url, error=str(exc))
            self._client = None
            raise
        except Exception as exc:
            logger.error("Redis 连接异常", redis_url=settings.redis_url, error=str(exc))
            self._client = None
            raise

    async def disconnect(self) -> None:
        """
        断开与 Redis 服务器的连接，释放资源。

        方法幂等：未连接时调用为安全空操作。
        连接关闭后 _client 置为 None，允许后续重新 connect()。

        关闭时记录 info 日志，异常时记录 error 日志但不抛出，
        确保应用关闭流程不被中断。
        """
        if self._client is None:
            return

        logger.info("正在断开 Redis 连接...")
        try:
            await self._client.aclose()
            logger.info("Redis 连接已断开")
        except Exception as exc:
            logger.error("Redis 断开连接时出错", error=str(exc))
        finally:
            self._client = None

    # ------------------------------------------------------------------
    # 数据操作
    # ------------------------------------------------------------------

    async def get(self, key: str) -> str | None:
        """
        获取指定键的字符串值。

        Args:
            key: Redis 键名

        Returns:
            键对应的字符串值；键不存在时返回 None

        Raises:
            RuntimeError: 当客户端尚未连接时（由 client 属性抛出）
        """
        try:
            value: Any = await self.client.get(key)
            logger.debug("Redis GET", key=key, hit=value is not None)
            return value
        except Exception as exc:
            logger.error("Redis GET 失败", key=key, error=str(exc))
            raise

    async def set(self, key: str, value: str, ex: int = 259200) -> None:
        """
        设置键值对，默认过期时间 3 天（259200 秒）。

        Args:
            key: Redis 键名
            value: 要存储的字符串值
            ex: 过期时间（秒），默认 259200（72 小时）

        Raises:
            RuntimeError: 当客户端尚未连接时（由 client 属性抛出）
        """
        try:
            await self.client.set(key, value, ex=ex)
            logger.debug("Redis SET", key=key, ttl=ex)
        except Exception as exc:
            logger.error("Redis SET 失败", key=key, error=str(exc))
            raise

    async def delete(self, key: str) -> None:
        """
        删除指定键。

        Args:
            key: 要删除的 Redis 键名

        Raises:
            RuntimeError: 当客户端尚未连接时（由 client 属性抛出）
        """
        try:
            await self.client.delete(key)
            logger.debug("Redis DELETE", key=key)
        except Exception as exc:
            logger.error("Redis DELETE 失败", key=key, error=str(exc))
            raise

    # ------------------------------------------------------------------
    # 健康检查
    # ------------------------------------------------------------------

    async def ping(self) -> bool:
        """
        测试 Redis 连接是否正常。

        PING 命令成功时 Redis 返回 True（decode_responses=True 时）。
        若客户端未连接或 PING 失败则返回 False，不抛出异常。

        Returns:
            True 表示连接正常，False 表示连接异常或未连接
        """
        if self._client is None:
            logger.warning("Redis ping 失败：客户端未连接")
            return False

        try:
            result = await self._client.ping()
            is_healthy = bool(result)
            logger.debug("Redis PING", healthy=is_healthy)
            return is_healthy
        except (RedisConnectionError, ResponseError, OSError) as exc:
            logger.warning("Redis PING 异常", error=str(exc))
            return False


# ------------------------------------------------------------------
# 全局单例
# ------------------------------------------------------------------

redis_client = RedisClient()
"""
全局 RedisClient 单例实例。

应用启动时调用 await redis_client.connect() 建立连接，
应用关闭时调用 await redis_client.disconnect() 释放资源。

用法示例：
    from src.infrastructure.cache.redis_client import redis_client

    # 应用启动事件中
    @app.on_event("startup")
    async def startup():
        await redis_client.connect()

    # 应用关闭事件中
    @app.on_event("shutdown")
    async def shutdown():
        await redis_client.disconnect()

    # 业务代码中
    await redis_client.set("user:1", json.dumps(data))
    cached = await redis_client.get("user:1")
"""

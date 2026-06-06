"""
DeepSeek API 适配器。

提供与 OpenAI 兼容的 DeepSeek API 交互能力，支持同步单次对话（chat）和
流式对话（chat_stream）两种模式。通过 httpx.AsyncClient 进行异步 HTTP 调用，
内置单次重试与指数退避机制，并统一使用 structlog 输出结构化日志。

用法::

    from src.infrastructure.ai import deepseek_client

    # 单次对话
    resp = await deepseek_client.chat([
        {"role": "user", "content": "你好"}
    ])

    # 流式对话
    async for chunk in deepseek_client.chat_stream([
        {"role": "user", "content": "讲个笑话"}
    ]):
        print(chunk, end="")
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Optional

import httpx
import structlog

from src.config import settings

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# 默认请求参数
DEFAULT_MODEL: str = "deepseek-chat"
DEFAULT_TEMPERATURE: float = 0.7
DEFAULT_MAX_TOKENS: int = 4096

# 重试配置
_MAX_RETRIES: int = 1
_BACKOFF_BASE: float = 1.0


class DeepSeekAPIError(Exception):
    """DeepSeek API 返回的错误。"""

    def __init__(self, status_code: int, message: str, body: Optional[dict[str, Any]] = None) -> None:
        self.status_code = status_code
        self.message = message
        self.body = body or {}
        super().__init__(f"[{status_code}] {message}")


class DeepSeekClient:
    """DeepSeek API 异步客户端。

    封装 httpx.AsyncClient，提供 `chat` 和 `chat_stream` 两个高层方法。
    全局应通过模块级单例 ``deepseek_client`` 使用，避免重复创建连接池。
    """

    def __init__(self) -> None:
        """初始化客户端，创建内部 httpx.AsyncClient。"""
        self._http_client: Optional[httpx.AsyncClient] = None

    @property
    def http_client(self) -> httpx.AsyncClient:
        """懒加载的 httpx.AsyncClient，确保复用连接池。"""
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                base_url=settings.deepseek_base_url,
                headers={
                    "Authorization": f"Bearer {settings.deepseek_api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                timeout=httpx.Timeout(60.0, connect=10.0),
            )
            logger.info(
                "DeepSeekClient httpx client created",
                base_url=settings.deepseek_base_url,
            )
        return self._http_client

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str = DEFAULT_MODEL,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """发送单次对话请求，返回完整的 API 响应字典。

        Args:
            messages: 对话消息列表，每项含 ``role`` 和 ``content``。
            model: 模型名称，默认 ``deepseek-chat``。
            temperature: 采样温度，默认 0.7。
            max_tokens: 最大生成 token 数，默认 4096。
            **kwargs: 透传给 API 的额外参数（如 top_p、stop 等）。

        Returns:
            API 响应体字典，格式与 OpenAI Chat Completions 一致。

        Raises:
            DeepSeekAPIError: API 返回非 2xx 状态码时抛出，或 API Key 未配置。
            httpx.RequestError: 网络层错误（已重试后仍失败）。
        """
        # ── API Key 校验 ──
        if not settings.deepseek_api_key or settings.deepseek_api_key.startswith("sk-your-key"):
            raise DeepSeekAPIError(
                401,
                "DeepSeek API Key 未配置。请在 backend/.env 中设置 DEEPSEEK_API_KEY=你的真实Key",
            )

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
            **kwargs,
        }

        logger.debug("DeepSeek chat request", model=model, msg_count=len(messages))

        for attempt in range(_MAX_RETRIES + 1):
            try:
                response: httpx.Response = await self.http_client.post(
                    "/chat/completions",
                    json=payload,
                )
                response.raise_for_status()
                data: dict[str, Any] = response.json()

                logger.debug(
                    "DeepSeek chat response",
                    model=data.get("model"),
                    usage=data.get("usage"),
                )
                return data

            except httpx.HTTPStatusError as exc:
                # API 层错误不重试，直接包装抛出
                try:
                    body: dict[str, Any] = exc.response.json()
                except Exception:
                    body = {}
                error_msg: str = body.get("error", {}).get("message", str(exc))
                logger.error(
                    "DeepSeek API error",
                    status_code=exc.response.status_code,
                    error=error_msg,
                )
                raise DeepSeekAPIError(
                    status_code=exc.response.status_code,
                    message=error_msg,
                    body=body,
                ) from exc

            except (httpx.RequestError, httpx.TimeoutException) as exc:
                logger.warning(
                    "DeepSeek network error",
                    attempt=attempt + 1,
                    error=str(exc),
                )
                if attempt >= _MAX_RETRIES:
                    logger.error(
                        "DeepSeek network error after all retries",
                        error=str(exc),
                    )
                    raise
                # 指数退避
                delay: float = _BACKOFF_BASE * (2 ** attempt)
                await asyncio.sleep(delay)

        # 理论上不会执行到这里，但保持类型安全
        raise RuntimeError("Unexpected: retry loop exhausted")

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        *,
        model: str = DEFAULT_MODEL,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """发送流式对话请求，逐块产出文本增量。

        Args:
            messages: 对话消息列表，每项含 ``role`` 和 ``content``。
            model: 模型名称，默认 ``deepseek-chat``。
            temperature: 采样温度，默认 0.7。
            max_tokens: 最大生成 token 数，默认 4096。
            **kwargs: 透传给 API 的额外参数。

        Yields:
            每次产出一个字符串，为当前增量内容片段（``choices[0].delta.content``）。

        Raises:
            DeepSeekAPIError: API 返回非 2xx 状态码时抛出。
            httpx.RequestError: 网络层错误（已重试后仍失败）。
        """
        # ── API Key 校验 ──
        if not settings.deepseek_api_key or settings.deepseek_api_key.startswith("sk-your-key"):
            raise DeepSeekAPIError(
                401,
                "DeepSeek API Key 未配置。请在 backend/.env 中设置 DEEPSEEK_API_KEY=你的真实Key",
            )

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            **kwargs,
        }

        logger.debug("DeepSeek stream request", model=model, msg_count=len(messages))

        for attempt in range(_MAX_RETRIES + 1):
            try:
                async with self.http_client.stream(
                    "POST",
                    "/chat/completions",
                    json=payload,
                    headers={"Accept": "text/event-stream"},
                ) as response:
                    response.raise_for_status()

                    async for line in response.aiter_lines():
                        # SSE 协议：每行以 "data: " 开头
                        if not line.startswith("data:"):
                            continue

                        data_str: str = line[len("data:"):].strip()

                        if not data_str:
                            # 空行或 keep-alive 心跳
                            continue

                        if data_str == "[DONE]":
                            logger.debug("DeepSeek stream finished")
                            return

                        try:
                            chunk: dict[str, Any] = json.loads(data_str)
                        except json.JSONDecodeError:
                            logger.warning(
                                "DeepSeek stream JSON decode error",
                                raw=data_str[:200],
                            )
                            continue

                        choices: list[dict[str, Any]] = chunk.get("choices", [])
                        if choices:
                            delta: dict[str, Any] = choices[0].get("delta", {})
                            content: Optional[str] = delta.get("content")
                            if content:
                                yield content

                # 流式成功完成，跳出重试循环
                return

            except httpx.HTTPStatusError as exc:
                try:
                    body = exc.response.json()
                except Exception:
                    body = {}
                error_msg = body.get("error", {}).get("message", str(exc))
                logger.error(
                    "DeepSeek stream API error",
                    status_code=exc.response.status_code,
                    error=error_msg,
                )
                raise DeepSeekAPIError(
                    status_code=exc.response.status_code,
                    message=error_msg,
                    body=body,
                ) from exc

            except (httpx.RequestError, httpx.TimeoutException) as exc:
                logger.warning(
                    "DeepSeek stream network error",
                    attempt=attempt + 1,
                    error=str(exc),
                )
                if attempt >= _MAX_RETRIES:
                    logger.error(
                        "DeepSeek stream network error after all retries",
                        error=str(exc),
                    )
                    raise
                delay = _BACKOFF_BASE * (2 ** attempt)
                await asyncio.sleep(delay)

    async def close(self) -> None:
        """关闭底层 httpx.AsyncClient，释放连接资源。"""
        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None
            logger.info("DeepSeekClient httpx client closed")


# 全局单例
deepseek_client: DeepSeekClient = DeepSeekClient()

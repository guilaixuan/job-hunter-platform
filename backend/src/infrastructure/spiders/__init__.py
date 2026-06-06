"""
招聘平台爬虫统一导出模块。

提供所有平台爬虫的注册、获取与公共基类的导出入口。
支持通过平台标识字符串动态获取对应的爬虫实例。
"""

from __future__ import annotations

from typing import Any

from src.infrastructure.spiders.base import BaseSpider
from src.infrastructure.spiders.boss import BossSpider
from src.infrastructure.spiders.zhilian import ZhilianSpider

# ---------------------------------------------------------------------------
# 爬虫注册表
# ---------------------------------------------------------------------------

SPIDER_REGISTRY: dict[str, type[BaseSpider]] = {
    "boss": BossSpider,
    "zhilian": ZhilianSpider,
}
"""
爬虫注册表。

以平台标识字符串为键，以对应的爬虫类为值。
添加新平台时在此注册即可通过 ``get_spider()`` 获取。

已注册平台：
- ``"boss"``  : BossSpider  （Boss 直聘）
- ``"zhilian"``: ZhilianSpider（智联招聘）
"""

# ---------------------------------------------------------------------------
# 工厂函数
# ---------------------------------------------------------------------------


def get_spider(
    platform: str,
    config: dict[str, Any] | None = None,
) -> BaseSpider:
    """根据平台标识获取对应的爬虫实例。

    Args:
        platform: 平台标识字符串，如 ``"boss"`` / ``"zhilian"``。
        config: 传递给爬虫构造函数的配置字典（手机号、Cookie、代理等）。

    Returns:
        对应平台标识的 BaseSpider 子类实例。

    Raises:
        KeyError: 当 ``platform`` 不在 ``SPIDER_REGISTRY`` 中时抛出，
            提示当前支持的平台列表。

    Example::

        from src.infrastructure.spiders import get_spider

        spider = get_spider("boss", config={"phone": "13800138000", "city": "北京"})

        # 异步上下文管理器自动管理浏览器生命周期
        async with spider:
            await spider.login()
            results = await spider.search_jobs(["Python", "后端开发"])

        # 或手动管理
        spider = get_spider("boss", config={"phone": "13800138000"})
        try:
            await spider._init_browser()
            await spider.login()
            jobs = await spider.search_jobs(["Python"])
        finally:
            await spider.close()
    """
    spider_cls = SPIDER_REGISTRY.get(platform)
    if spider_cls is None:
        available = ", ".join(sorted(SPIDER_REGISTRY.keys()))
        raise KeyError(
            f"未注册的平台: '{platform}'。"
            f"当前支持的平台: {available}"
        )
    return spider_cls(config=config)


def list_platforms() -> list[str]:
    """列出所有已注册的爬虫平台标识。

    Returns:
        按字母排序的平台标识列表。
    """
    return sorted(SPIDER_REGISTRY.keys())


# ---------------------------------------------------------------------------
# 模块导出
# ---------------------------------------------------------------------------

__all__ = [
    "BaseSpider",
    "BossSpider",
    "ZhilianSpider",
    "SPIDER_REGISTRY",
    "get_spider",
    "list_platforms",
]

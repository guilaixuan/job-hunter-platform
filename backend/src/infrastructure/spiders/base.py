"""
招聘平台爬虫抽象基类

定义所有招聘平台适配器必须实现的统一接口，
提供浏览器自动化、Cookie 管理、反检测等公共能力。

每个平台适配器继承此类并实现平台特定的登录、搜索、
职位详情获取、投递等业务逻辑。
"""

from __future__ import annotations

import asyncio
import json
import random
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

import structlog
from playwright.async_api import Browser, BrowserContext, Page, async_playwright

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

COOKIES_DIR = Path(__file__).resolve().parent / "cookies"

# 常见 User-Agent 池，用于模拟真实浏览器
USER_AGENTS: list[str] = [
    # Chrome 128 / Windows 11
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    # Chrome 127 / Windows 10
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
    # Edge 128 / Windows 11
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0",
    # Chrome 128 / macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6_1) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
]

# 常见视口尺寸
VIEWPORTS: list[dict[str, int]] = [
    {"width": 1920, "height": 1080},
    {"width": 1680, "height": 1050},
    {"width": 1536, "height": 864},
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
]

# 注入页面用于隐藏自动化痕迹的 JavaScript 脚本
ANTI_DETECTION_SCRIPT: str = """
// 覆盖 navigator.webdriver 属性
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined,
});

// 覆盖 chrome 对象
window.chrome = {
    runtime: {},
    loadTimes: function() {},
    csi: function() {},
    app: {},
};

// 覆盖 permissions 查询
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => (
    parameters.name === 'notifications' ?
        Promise.resolve({ state: Notification.permission }) :
        originalQuery(parameters)
);

// 覆盖 plugins 数组
Object.defineProperty(navigator, 'plugins', {
    get: () => [1, 2, 3, 4, 5],
});

// 覆盖 languages
Object.defineProperty(navigator, 'languages', {
    get: () => ['zh-CN', 'zh', 'en-US', 'en'],
});

// 移除 PhantomJS 痕迹
delete window.__phantomas;
delete window.callPhantom;
"""

# 网络重试配置
MAX_RETRIES: int = 3
RETRY_BASE_DELAY: float = 1.0  # 秒
RETRY_BACKOFF_FACTOR: float = 2.0


# ---------------------------------------------------------------------------
# BaseSpider — 抽象基类
# ---------------------------------------------------------------------------


class BaseSpider(ABC):
    """招聘平台爬虫抽象基类。

    所有平台适配器（Boss直聘、智联招聘等）必须继承此类并实现
    全部抽象方法。基类提供浏览器生命周期管理、Cookie 持久化、
    反检测注入、网络重试等公共能力。

    Attributes:
        platform_name: 平台标识，由子类赋值（如 "boss", "zhilian"）。
        base_url: 平台首页 URL，由子类赋值。
        login_url: 平台登录页 URL，由子类赋值。

    Usage::

        class BossSpider(BaseSpider):
            platform_name = "boss"
            base_url = "https://www.zhipin.com"
            login_url = "https://www.zhipin.com/web/user/?ka=header-login"

            async def login(self) -> bool:
                ...
    """

    # ---- 子类必须覆盖的类属性 ----
    platform_name: str = ""
    base_url: str = ""
    login_url: str = ""

    # ---- 构造函数 ----

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        """初始化爬虫实例。

        Args:
            config: 可选配置字典，支持的键：
                - cookies (dict | list[dict]): 预置 Cookie。
                - proxy (str): 代理地址，如 "http://user:pass@host:port"。
                - headless (bool): 是否启用无头模式，默认 True。
                - timeout (int): 默认等待超时（毫秒），默认 30000。
        """
        cfg = config or {}

        self._config = cfg
        self._headless: bool = cfg.get("headless", True)
        self._proxy: Optional[str] = cfg.get("proxy")
        self._timeout: int = cfg.get("timeout", 30000)
        self._preloaded_cookies: Optional[Any] = cfg.get("cookies")

        # 运行时状态
        self._playwright: Optional[Any] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None

        # 日志
        self.log = structlog.get_logger(__name__).bind(
            platform=self.platform_name,
        )

    # =======================================================================
    # 抽象方法 — 子类必须实现
    # =======================================================================

    @abstractmethod
    async def login(self) -> bool:
        """登录到招聘平台。

        实现建议：
        1. 优先尝试从配置文件或本地文件加载已有 Cookie 恢复会话。
        2. 若 Cookie 无效或不存在，则打开登录页执行浏览器登录流程。
        3. 登录成功后通过 ``_save_cookies`` 持久化 Cookie。

        Returns:
            True 表示登录成功，False 表示失败。

        Raises:
            NotImplementedError: 子类未实现该方法。
        """
        ...

    @abstractmethod
    async def search_jobs(
        self,
        keywords: list[str],
        filters: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        """按关键字与筛选条件搜索职位。

        Args:
            keywords: 搜索关键字列表，多个关键字以空格或 AND 连接。
            filters: 可选筛选条件字典，支持的键：
                - city (str): 城市名称或编码。
                - salary_min (int): 最低薪资（单位：千）。
                - salary_max (int): 最高薪资（单位：千）。
                - experience (str): 经验要求，如 "1-3年"。
                - education (str): 学历要求，如 "本科"。
                - page (int): 页码，从 1 开始，默认 1。
                - page_size (int): 每页条数，默认 20。

        Returns:
            职位原始数据字典列表，每个字典包含平台返回的职位基本信息。

        Raises:
            NotImplementedError: 子类未实现该方法。
        """
        ...

    @abstractmethod
    async def get_job_detail(self, job_id: str) -> dict[str, Any]:
        """获取职位完整详情。

        包括职位描述、公司信息、任职要求、福利待遇等。

        Args:
            job_id: 平台职位唯一标识。

        Returns:
            职位详情数据字典。

        Raises:
            NotImplementedError: 子类未实现该方法。
        """
        ...

    @abstractmethod
    async def apply(self, job_id: str, resume_id: str) -> dict[str, Any]:
        """向指定职位投递简历。

        Args:
            job_id: 目标职位唯一标识。
            resume_id: 要投递的简历标识。

        Returns:
            平台返回的投递结果字典，通常包含状态码和提示信息。

        Raises:
            NotImplementedError: 子类未实现该方法。
        """
        ...

    # =======================================================================
    # 具体方法 — 浏览器生命周期 & 公共工具
    # =======================================================================

    async def _init_browser(self) -> Browser:
        """启动 Playwright Chromium 浏览器实例。

        功能：
        - 支持有头/无头模式切换。
        - 随机选择视口大小与 User-Agent。
        - 注入反检测参数以绕过自动化检测。

        Returns:
            已启动的 Playwright Browser 实例。

        Raises:
            RuntimeError: 浏览器启动失败时抛出。
        """
        if self._browser is not None and self._browser.is_connected():
            self.log.debug("浏览器实例已存在，复用现有实例")
            return self._browser

        self.log.info(
            "正在启动浏览器",
            headless=self._headless,
            proxy=bool(self._proxy),
        )

        try:
            self._playwright = await async_playwright().start()

            launch_args: list[str] = [
                "--disable-blink-features=AutomationControlled",
                "--disable-features=IsolateOrigins,site-per-process",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-infobars",
                "--disable-dev-shm-usage",
                f"--window-size={random.choice(VIEWPORTS)['width']},{random.choice(VIEWPORTS)['height']}",
            ]

            if self._proxy:
                launch_args.append(f"--proxy-server={self._proxy}")

            self._browser = await self._playwright.chromium.launch(
                headless=self._headless,
                args=launch_args,
            )

            self.log.info("浏览器启动成功")
            return self._browser

        except Exception as exc:
            self.log.error("浏览器启动失败", error=str(exc))
            raise RuntimeError(f"无法启动浏览器: {exc}") from exc

    async def _new_page(self, browser: Optional[Browser] = None) -> Page:
        """创建带隐身反检测配置的新页面。

        在页面加载前注入 JavaScript 以隐藏 ``navigator.webdriver``
        等自动化痕迹，并设置随机 User-Agent 和视口。

        Args:
            browser: 可选浏览器实例，若未传入则使用 ``self._browser``。

        Returns:
            配置完成的 Playwright Page 实例。
        """
        b = browser or self._browser
        if b is None:
            raise RuntimeError("浏览器未初始化，请先调用 _init_browser()")

        viewport = random.choice(VIEWPORTS)
        user_agent = random.choice(USER_AGENTS)

        self._context = await b.new_context(
            viewport=viewport,
            user_agent=user_agent,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            # 部分平台检测权限 API，关闭无关权限提示
            permissions=[],
            # 禁用地理位置等敏感权限
            geolocation=None,
        )

        page = await self._context.new_page()

        # 注入反检测脚本（在页面任何脚本执行前运行）
        await page.add_init_script(ANTI_DETECTION_SCRIPT)

        self.log.debug(
            "新页面已创建",
            viewport=f"{viewport['width']}x{viewport['height']}",
            user_agent=user_agent[:60],
        )

        return page

    async def _random_delay(
        self,
        min_ms: float = 500,
        max_ms: float = 2000,
    ) -> None:
        """随机延迟以模拟人类操作节奏。

        在页面点击、滚动、输入之间插入随机间隔，
        降低被反爬系统识别的风险。

        Args:
            min_ms: 最小延迟（毫秒），默认 500。
            max_ms: 最大延迟（毫秒），默认 2000。
        """
        delay = random.uniform(min_ms, max_ms) / 1000.0
        await asyncio.sleep(delay)

    # ---- Cookie 管理 ----

    async def _save_cookies(self, page: Page, platform: Optional[str] = None) -> None:
        """将浏览器 Cookie 持久化到本地 JSON 文件。

        文件路径：``cookies/{platform}.json``

        Args:
            page: 当前已登录的 Playwright Page 实例。
            platform: 平台标识，默认使用 ``self.platform_name``。
        """
        p = platform or self.platform_name
        COOKIES_DIR.mkdir(parents=True, exist_ok=True)
        cookie_file = COOKIES_DIR / f"{p}.json"

        cookies = await page.context.cookies()
        with open(cookie_file, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)

        self.log.info(
            "Cookie 已保存",
            platform=p,
            path=str(cookie_file),
            count=len(cookies),
        )

    def _load_cookies(self, platform: Optional[str] = None) -> Optional[list[dict[str, Any]]]:
        """从本地文件加载已保存的 Cookie。

        不会自动校验 Cookie 是否过期；调用方应在使用后
        通过登录状态检测判断是否需要重新登录。

        Args:
            platform: 平台标识，默认使用 ``self.platform_name``。

        Returns:
            Cookie 字典列表；若文件不存在或解析失败则返回 None。
        """
        p = platform or self.platform_name
        cookie_file = COOKIES_DIR / f"{p}.json"

        if not cookie_file.exists():
            self.log.debug("Cookie 文件不存在", path=str(cookie_file))
            return None

        try:
            with open(cookie_file, "r", encoding="utf-8") as f:
                cookies: list[dict[str, Any]] = json.load(f)

            self.log.info(
                "Cookie 已加载",
                platform=p,
                count=len(cookies),
            )
            return cookies

        except (json.JSONDecodeError, OSError) as exc:
            self.log.warning("Cookie 文件读取失败", path=str(cookie_file), error=str(exc))
            return None

    # ---- 网络请求重试 ----

    async def _retry_goto(
        self,
        page: Page,
        url: str,
        *,
        max_retries: int = MAX_RETRIES,
        wait_until: str = "domcontentloaded",
        timeout: Optional[int] = None,
    ) -> bool:
        """带重试机制的页面导航。

        当网络超时或临时故障时自动重试，使用指数退避策略。

        Args:
            page: Playwright Page 实例。
            url: 目标 URL。
            max_retries: 最大重试次数，默认 3。
            wait_until: 等待策略，默认 "domcontentloaded"。
            timeout: 导航超时（毫秒），默认使用实例配置。

        Returns:
            True 表示导航成功，False 表示所有重试均失败。
        """
        t = timeout or self._timeout

        for attempt in range(1, max_retries + 1):
            try:
                await page.goto(url, wait_until=wait_until, timeout=t)
                self.log.debug("页面导航成功", url=url, attempt=attempt)
                return True

            except Exception as exc:
                delay = RETRY_BASE_DELAY * (RETRY_BACKOFF_FACTOR ** (attempt - 1))
                self.log.warning(
                    "页面导航失败，准备重试",
                    url=url,
                    attempt=attempt,
                    max_retries=max_retries,
                    retry_delay_s=delay,
                    error=str(exc),
                )

                if attempt < max_retries:
                    await asyncio.sleep(delay)
                else:
                    self.log.error(
                        "页面导航最终失败",
                        url=url,
                        attempts=attempt,
                        error=str(exc),
                    )

        return False

    async def _retry_click(
        self,
        page: Page,
        selector: str,
        *,
        max_retries: int = MAX_RETRIES,
        timeout: Optional[int] = None,
    ) -> bool:
        """带重试机制的元素点击。

        适用于可能出现延迟渲染、动态加载的场景。

        Args:
            page: Playwright Page 实例。
            selector: CSS / XPath 选择器。
            max_retries: 最大重试次数，默认 3。
            timeout: 等待元素可见的超时时间（毫秒）。

        Returns:
            True 表示点击成功，False 表示所有重试均失败。
        """
        t = timeout or self._timeout

        for attempt in range(1, max_retries + 1):
            try:
                await page.wait_for_selector(selector, state="visible", timeout=t)
                await page.click(selector)
                await self._random_delay(200, 600)
                self.log.debug("元素点击成功", selector=selector, attempt=attempt)
                return True

            except Exception as exc:
                delay = RETRY_BASE_DELAY * (RETRY_BACKOFF_FACTOR ** (attempt - 1))
                self.log.warning(
                    "元素点击失败，准备重试",
                    selector=selector,
                    attempt=attempt,
                    max_retries=max_retries,
                    retry_delay_s=delay,
                    error=str(exc),
                )

                if attempt < max_retries:
                    await asyncio.sleep(delay)
                else:
                    self.log.error(
                        "元素点击最终失败",
                        selector=selector,
                        attempts=attempt,
                        error=str(exc),
                    )

        return False

    # ---- 资源清理 ----

    async def close(self) -> None:
        """关闭浏览器并清理所有资源。

        按顺序关闭 Context -> Browser -> Playwright，
        确保资源完全释放。多次调用安全（幂等）。
        """
        self.log.info("正在关闭爬虫资源")

        if self._context is not None:
            try:
                await self._context.close()
                self.log.debug("BrowserContext 已关闭")
            except Exception as exc:
                self.log.warning("关闭 BrowserContext 时出错", error=str(exc))
            finally:
                self._context = None

        if self._browser is not None:
            try:
                await self._browser.close()
                self.log.debug("Browser 已关闭")
            except Exception as exc:
                self.log.warning("关闭 Browser 时出错", error=str(exc))
            finally:
                self._browser = None

        if self._playwright is not None:
            try:
                await self._playwright.stop()
                self.log.debug("Playwright 已停止")
            except Exception as exc:
                self.log.warning("停止 Playwright 时出错", error=str(exc))
            finally:
                self._playwright = None

        self.log.info("爬虫资源已全部释放")

    # ---- 上下文管理器支持 ----

    async def __aenter__(self) -> "BaseSpider":
        """异步上下文管理器入口。

        自动初始化浏览器，子类可在 ``__init__`` 之后
        在此处执行额外初始化逻辑。

        Returns:
            当前 BaseSpider 实例。
        """
        await self._init_browser()
        return self

    async def __aexit__(self, *args: Any) -> None:
        """异步上下文管理器出口，自动调用 ``close()`` 清理资源。"""
        await self.close()

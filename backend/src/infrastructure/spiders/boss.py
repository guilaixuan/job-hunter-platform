"""
Boss直聘 (zhipin.com) 爬虫实现。

基于 Playwright 异步 API，扩展 BaseSpider 提供的通用反反爬、
Cookie 持久化、随机延时等基础能力。

Boss 直聘有较强的反爬机制，本爬虫通过以下措施降低被检测风险：
- 真实分辨率（1920×1080 / 1440×900）
- 常见中文浏览器 User-Agent
- 模拟人类浏览速度（页面间随机延时 2~5 秒）
- 滑块验证码识别并跳过（无法自动通过）
- 频率限制检测与等待
"""

from __future__ import annotations

import asyncio
import random
import re
from typing import Any

import structlog
from playwright.asyncio import Page
from playwright.asyncio import TimeoutError as PlaywrightTimeoutError

from src.config import settings
from src.infrastructure.spiders.base import BaseSpider

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常用中文 User-Agent 列表（降低指纹一致性）
# ---------------------------------------------------------------------------

_USER_AGENTS: list[str] = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
]

# ---------------------------------------------------------------------------
# 城市名称 -> Boss 直聘城市编码 映射
# ---------------------------------------------------------------------------

_CITY_CODE_MAP: dict[str, str] = {
    "全国": "100010000",
    "北京": "101010100",
    "上海": "101020100",
    "广州": "101280100",
    "深圳": "101280200",
    "杭州": "101210100",
    "成都": "101270100",
    "南京": "101190100",
    "武汉": "101200100",
    "西安": "101110100",
    "苏州": "101190400",
    "天津": "101030100",
    "重庆": "101040100",
    "长沙": "101250100",
    "郑州": "101180100",
    "东莞": "101281600",
    "青岛": "101120100",
    "合肥": "101220100",
    "佛山": "101280400",
    "宁波": "101210200",
    "昆明": "101290100",
    "福州": "101230100",
    "无锡": "101190200",
    "厦门": "101230200",
    "济南": "101120200",
    "大连": "101070200",
    "沈阳": "101070100",
}

# ---------------------------------------------------------------------------
# Boss 直聘常用 CSS 选择器
# ---------------------------------------------------------------------------

SELECTORS = {
    "login_qr": ".login-scan-wrap, .scan-code, .qr-code, img[src*='qr']",
    "job_list": ".job-list-box, .search-job-result, .job-list, ul.job-list-box li",
    "job_card": ".job-card-wrapper, .job-list-box li, [class*='job-card']",
    "job_name": ".job-name, .job-title, [class*='job-name']",
    "company_name": ".company-name, .company-text, [class*='company-name']",
    "salary": ".salary, .red, [class*='salary']",
    "location": ".job-area, .job-location, [class*='job-area']",
    "job_tags": ".tag-list, .job-tags, .tags",
    "job_limit": ".job-limit, .condition-list, .job-conditions",
    "apply_btn": "text=立即沟通, text=申请职位, .btn-apply, .btn-chat, .start-chat-btn",
    "detail_desc": ".job-detail-section, .job-sec-text, .detail-section",
    "company_info": ".company-info, .detail-company, .company-detail",
    "captcha": ".safety-verify, .slider-captcha, .captcha-container, .geetest",
}


class BossSpider(BaseSpider):
    """Boss 直聘爬虫。

    通过 Playwright 控制 Chromium 浏览器，模拟用户在 Boss 直聘
    (zhipin.com) 上的操作：登录、搜索职位、查看详情、投递简历。

    Attributes:
        platform_name: 平台标识，固定为 "boss"。
        base_url: Boss 直聘首页 URL。
        login_url: 登录页面 URL（跳转至二维码扫码页）。
    """

    platform_name: str = "boss"
    base_url: str = "https://www.zhipin.com"
    login_url: str = "https://www.zhipin.com/web/user/?ka=header-login"

    # ------------------------------------------------------------------
    # 登录
    # ------------------------------------------------------------------

    async def login(self) -> bool:
        """登录 Boss 直聘——优先恢复Cookie，失败则二维码扫码。

        1. 尝试加载本地保存的 Cookie 并验证是否还有效
        2. Cookie 有效则直接返回，无需重复扫码
        3. Cookie 无效则进入二维码扫码流程
        最长等待 120 秒，超时则返回 False。

        Returns:
            True 表示登录成功，False 表示超时或失败。
        """
        logger.info("开始 Boss 直聘登录流程", login_url=self.login_url)

        try:
            page: Page = await self._new_page()

            # ── 第一步：尝试恢复已保存的 Cookie ──
            cookies_loaded = await self._load_cookies(page)
            if cookies_loaded:
                logger.info("已加载本地 Cookie，尝试验证有效性...")
                try:
                    await page.goto(
                        "https://www.zhipin.com/web/geek/chat",
                        wait_until="domcontentloaded",
                        timeout=20_000,
                    )
                    await self._random_delay(1.0, 2.0)

                    # 检查是否跳转到登录页
                    current_url = page.url
                    if "/web/user" not in current_url and "login" not in current_url.lower():
                        cookies_now = await page.context.cookies()
                        cookie_names = {c["name"] for c in cookies_now}
                        auth_cookies = cookie_names & {
                            "wtsid", "wt2", "zp_token", "boss_token",
                            "__zp_stoken__", "__zp_sseed__",
                        }
                        if auth_cookies:
                            logger.info("Cookie 有效，已恢复登录状态", auth_cookies=sorted(auth_cookies))
                            return True
                        else:
                            logger.info("Cookie 过期（无登录态标识），需要重新扫码")
                    else:
                        logger.info("Cookie 已过期（跳转到登录页），需要重新扫码")
                except Exception as exc:
                    logger.warning("Cookie 验证请求失败，进入扫码流程", error=str(exc))

            # ── 第二步：二维码扫码登录 ──
            cookies_before: list[dict[str, Any]] = await page.context.cookies()

            logger.info("正在导航至登录页...")
            await page.goto(self.login_url, wait_until="domcontentloaded", timeout=30_000)
            await self._random_delay(1.0, 2.0)

            # 等待二维码加载
            qr_loaded: bool = False
            for _attempt in range(10):
                qr_element = await page.query_selector(SELECTORS["login_qr"])
                if qr_element:
                    qr_loaded = True
                    logger.info("二维码已加载，请使用微信/Boss直聘 App 扫码登录")
                    break
                await asyncio.sleep(1.0)

            if not qr_loaded:
                logger.warning("未检测到二维码元素，尝试继续等待登录...")

            # 等待登录完成：轮询检测 Cookie 变化或 URL 跳转
            login_success: bool = False
            max_wait: float = 120.0
            poll_interval: float = 2.0
            elapsed: float = 0.0

            current_url: str = page.url

            while elapsed < max_wait:
                await asyncio.sleep(poll_interval)
                elapsed += poll_interval

                # 检查 URL 是否已从登录页跳转（登录成功后通常跳回首页）
                new_url: str = page.url
                if new_url != current_url and "/web/user" not in new_url:
                    logger.info("检测到页面跳转，登录可能已完成", url=new_url)
                    login_success = True
                    break

                # 检查 Cookie 是否增加（登录后通常会有 session/wt 等 Cookie）
                cookies_now: list[dict[str, Any]] = await page.context.cookies()
                if len(cookies_now) > len(cookies_before):
                    # 检查是否有登录态 Cookie（wtsid / wt2 / zp_token 等）
                    cookie_names: set[str] = {c["name"] for c in cookies_now}
                    auth_cookies: set[str] = cookie_names & {
                        "wtsid", "wt2", "zp_token", "boss_token",
                        "__zp_stoken__", "__zp_sseed__",
                    }
                    if auth_cookies:
                        logger.info(
                            "检测到登录态 Cookie，登录成功",
                            auth_cookies=sorted(auth_cookies),
                        )
                        login_success = True
                        break

                # 每 30 秒打印一次等待提示
                if elapsed % 30 < poll_interval:
                    remaining: float = max_wait - elapsed
                    logger.info(
                        "等待扫码登录中...",
                        elapsed=int(elapsed),
                        remaining=int(remaining),
                    )

            if login_success:
                await self._save_cookies(page)
                logger.info("Boss 直聘登录成功并保存 Cookie")
                return True

            logger.error("Boss 直聘登录超时，已等待 %.0f 秒", max_wait)
            return False

        except PlaywrightTimeoutError as exc:
            logger.error("Boss 直聘登录页面加载超时", error=str(exc))
            return False
        except Exception as exc:
            logger.exception("Boss 直聘登录异常", error=str(exc))
            return False

    # ------------------------------------------------------------------
    # 搜索职位
    # ------------------------------------------------------------------

    async def search_jobs(
        self, keywords: list[str], filters: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """按关键词和筛选条件搜索职位列表。

        导航至 Boss 直聘搜索页面，滚动加载更多结果，
        解析职位卡片并返回结构化数据。

        Args:
            keywords: 搜索关键词（职位名称）。
            filters: 可选筛选条件，支持：
                - city (str): 城市名称，默认 "全国"。
                - city_code (str): 城市编码，优先级高于 city。
                - experience (str): 经验要求，如 "1-3年"。
                - education (str): 学历要求，如 "本科"。
                - salary (str): 薪资范围，如 "15k-25k"。

        Returns:
            职位字典列表，每个字典包含 job_id、title、company 等字段。
            最多返回 50 条结果。
        """
        filters = filters or {}

        # 城市编码：优先使用直接传入的 city_code
        city_name: str = filters.get("city", "全国")
        city_code: str = filters.get("city_code") or self._get_city_code(city_name)

        keyword_str: str = " ".join(keywords)
        search_url: str = (
            f"{self.base_url}/web/geek/job"
            f"?query={keyword_str}"
            f"&city={city_code}"
        )
        if filters.get("experience"):
            search_url += f"&experience={filters['experience']}"
        if filters.get("education"):
            search_url += f"&degree={filters['education']}"
        if filters.get("salary"):
            search_url += f"&salary={filters['salary']}"

        logger.info("开始搜索 Boss 直聘职位", keywords=keywords, city_code=city_code)

        try:
            page: Page = await self._new_page()

            logger.info("正在导航至搜索页...", url=search_url)
            await page.goto(search_url, wait_until="domcontentloaded", timeout=30_000)
            await self._random_delay(2.0, 4.0)

            # ---- 反爬检测 ----
            captcha_detected: bool = await self._detect_captcha(page)
            if captcha_detected:
                logger.error("检测到 Boss 直聘滑块验证码，无法自动通过，跳过本次搜索")
                return []

            # 检查是否被重定向到登录页
            if "/web/user" in page.url or "login" in page.url.lower():
                logger.warning("检测到需要登录，请先调用 login() 方法")
                return []

            # ---- 等待职位列表加载 ----
            job_loaded: bool = False
            for _attempt in range(8):
                job_element = await page.query_selector(SELECTORS["job_list"])
                if job_element:
                    job_loaded = True
                    break
                if await self._detect_captcha(page):
                    logger.error("搜索期间检测到滑块验证码")
                    return []
                await asyncio.sleep(1.5)

            if not job_loaded:
                # 可能是空结果页
                empty_text: str = (await page.text_content("body")) or ""
                if "暂无" in empty_text or "没有找到" in empty_text:
                    logger.info("Boss 直聘搜索无结果", keywords=keywords)
                    return []
                logger.warning("职位列表未能在预期时间内加载", keywords=keywords)

            # ---- 滚动加载更多（最多20次，自适应停止） ----
            MAX_SCROLLS = 20
            prev_card_count = 0
            no_new_cards_count = 0
            for scroll_index in range(MAX_SCROLLS):
                logger.debug(
                    "滚动加载更多职位",
                    scroll=scroll_index + 1,
                    total_scrolls=MAX_SCROLLS,
                )
                # 随机化滚动距离，更贴近真人行为
                random_ratio = 0.5 + __import__("random").random() * 0.45
                await page.evaluate(f"window.scrollBy(0, window.innerHeight * {random_ratio:.2f})")
                await self._random_delay(1.0, 2.5)

                # 滚动 3 次后检查验证码
                if scroll_index >= 2 and await self._detect_captcha(page):
                    logger.warning("滚动加载期间检测到验证码，返回已抓取结果")
                    break

                # 尝试点击"加载更多"按钮
                load_more = await page.query_selector(
                    "text=查看更多, text=加载更多, .load-more, .more-job"
                )
                if load_more:
                    try:
                        await load_more.click()
                        await self._random_delay(1.5, 3.0)
                    except Exception:
                        pass

                # 检测是否还有新卡片加载（自适应停止）
                current_cards = await page.query_selector_all(SELECTORS["job_card"])
                if len(current_cards) == prev_card_count:
                    no_new_cards_count += 1
                    if no_new_cards_count >= 3:
                        logger.info("连续3次无新卡片，停止滚动", card_count=len(current_cards))
                        break
                else:
                    no_new_cards_count = 0
                    prev_card_count = len(current_cards)

            # ---- 提取职位卡片 ----
            job_cards = await page.query_selector_all(SELECTORS["job_card"])
            logger.info("找到 %d 个职位卡片", len(job_cards))

            results: list[dict[str, Any]] = []
            for card in job_cards[:50]:
                try:
                    job_data: dict[str, Any] | None = await self._extract_job_card(card)
                    if job_data:
                        results.append(job_data)
                except Exception as exc:
                    logger.debug("解析单个职位卡片失败", error=str(exc))
                    continue

            logger.info(
                "Boss 直聘搜索完成",
                keywords=keywords,
                result_count=len(results),
            )
            return results

        except PlaywrightTimeoutError as exc:
            logger.error("Boss 直聘搜索页面加载超时", error=str(exc))
            return []
        except Exception as exc:
            logger.exception("Boss 直聘搜索异常", error=str(exc))
            return []

    # ------------------------------------------------------------------
    # 职位详情
    # ------------------------------------------------------------------

    async def get_job_detail(self, job_id: str) -> dict[str, Any]:
        """获取单个职位详情。

        导航至职位详情页，提取完整职位描述、任职要求、
        公司信息和福利标签。

        Args:
            job_id: Boss 直聘职位 ID，对应 URL 中的 job_detail/{job_id}.html。

        Returns:
            包含 description_raw、responsibilities、requirements、
            company_info、work_address、benefits 的字典。

        Raises:
            ValueError: 当 job_id 为空时抛出。
        """
        if not job_id:
            raise ValueError("job_id 不能为空")

        detail_url: str = f"{self.base_url}/job_detail/{job_id}.html"
        logger.info("获取 Boss 直聘职位详情", job_id=job_id, url=detail_url)

        try:
            page: Page = await self._new_page()
            await page.goto(detail_url, wait_until="domcontentloaded", timeout=30_000)
            await self._random_delay(1.5, 3.0)

            # 反爬检测
            if await self._detect_captcha(page):
                logger.error("职位详情页检测到验证码", job_id=job_id)
                return self._empty_detail(job_id, detail_url)

            # 检查是否被重定向到登录页
            if "/web/user" in page.url:
                logger.warning("职位详情需要登录", job_id=job_id)
                return self._empty_detail(job_id, detail_url)

            # ---- 提取职位描述 ----
            description_raw: str = ""
            desc_element = await page.query_selector(SELECTORS["detail_desc"])
            if desc_element:
                description_raw = (await desc_element.text_content()) or ""
                description_raw = description_raw.strip()
            else:
                # 回退：取 body 中职位相关区域的文本
                body_text: str = (await page.text_content("body")) or ""
                description_raw = body_text.strip()

            # ---- 拆分岗位职责 / 任职要求 ----
            responsibilities: str = ""
            requirements: str = ""
            if description_raw:
                resp_match: re.Match[str] | None = re.search(
                    r"岗位职责[：:]\s*(.*?)(?=任职要求|任职资格|岗位要求|职位要求|$)",
                    description_raw,
                    re.DOTALL,
                )
                if resp_match:
                    responsibilities = resp_match.group(1).strip()

                req_match: re.Match[str] | None = re.search(
                    r"任职要求[：:]\s*(.*?)(?=岗位职责|薪资|工作地址|公司|福利|$)",
                    description_raw,
                    re.DOTALL,
                )
                if not req_match:
                    req_match = re.search(
                        r"(?:任职资格|岗位要求|职位要求)[：:]\s*(.*?)(?=岗位职责|薪资|工作地址|公司|福利|$)",
                        description_raw,
                        re.DOTALL,
                    )
                if req_match:
                    requirements = req_match.group(1).strip()

            # ---- 公司信息 ----
            company_info: dict[str, str] = {}
            company_elem = await page.query_selector(SELECTORS["company_info"])
            if company_elem:
                company_text: str = (await company_elem.text_content()) or ""
                company_info["raw"] = company_text.strip()

                # 提取公司规模
                scale_elem = await company_elem.query_selector(
                    ".scale-text, [class*='scale'], [class*='size']"
                )
                if scale_elem:
                    company_info["size"] = (
                        (await scale_elem.text_content()) or ""
                    ).strip()

                # 提取行业
                industry_elem = await company_elem.query_selector(
                    ".industry-text, [class*='industry'], [class*='trade']"
                )
                if industry_elem:
                    company_info["industry"] = (
                        (await industry_elem.text_content()) or ""
                    ).strip()

                # 提取公司主页
                homepage_elem = await company_elem.query_selector(
                    "a[href*='http'], .home-page, [class*='homepage']"
                )
                if homepage_elem:
                    company_info["homepage"] = (
                        (await homepage_elem.get_attribute("href")) or ""
                    )

            # ---- 工作地址 ----
            work_address: str = ""
            addr_elem = await page.query_selector(
                ".job-address, .location-address, [class*='address']"
            )
            if addr_elem:
                work_address = ((await addr_elem.text_content()) or "").strip()

            # ---- 福利标签 ----
            benefits: list[str] = []
            benefit_elems = await page.query_selector_all(
                ".welfare-tag, .tag-item, .benefit-tag, [class*='welfare'] span"
            )
            benefits = [
                (await tag.text_content() or "").strip()
                for tag in benefit_elems
                if tag
            ]
            benefits = [b for b in benefits if b]

            detail: dict[str, Any] = {
                "job_id": job_id,
                "url": detail_url,
                "description_raw": description_raw,
                "responsibilities": responsibilities,
                "requirements": requirements,
                "company_info": company_info,
                "work_address": work_address,
                "benefits": benefits,
                "platform": self.platform_name,
            }

            logger.info("Boss 直聘职位详情获取完成", job_id=job_id)
            return detail

        except PlaywrightTimeoutError as exc:
            logger.error("职位详情页加载超时", job_id=job_id, error=str(exc))
            return self._empty_detail(job_id, detail_url)
        except Exception as exc:
            logger.exception("获取职位详情异常", job_id=job_id, error=str(exc))
            return self._empty_detail(job_id, detail_url)

    # ------------------------------------------------------------------
    # 投递简历
    # ------------------------------------------------------------------

    async def apply(self, job_id: str, resume_id: str) -> dict[str, Any]:
        """向指定职位投递简历。

        导航至职位详情页，点击"立即沟通"或"申请职位"按钮，
        处理可能弹出的简历选择对话框。

        Args:
            job_id: 目标职位 ID。
            resume_id: 要投递的简历 ID（用于 Boss 直聘简历选择）。

        Returns:
            投递结果字典：
            {"success": bool, "message": str, "platform_response": dict}
        """
        detail_url: str = f"{self.base_url}/job_detail/{job_id}.html"
        logger.info(
            "开始投递 Boss 直聘职位",
            job_id=job_id,
            resume_id=resume_id,
        )

        try:
            page: Page = await self._new_page()

            # 导航至职位详情页
            await page.goto(detail_url, wait_until="domcontentloaded", timeout=30_000)
            await self._random_delay(2.0, 4.0)

            # 反爬检测
            if await self._detect_captcha(page):
                logger.error("投递时检测到验证码，无法继续", job_id=job_id)
                return {
                    "success": False,
                    "message": "检测到滑块验证码，需要人工处理",
                    "platform_response": {"blocked_by_captcha": True},
                }

            # 检查登录状态
            if "/web/user" in page.url:
                logger.error("投递需要登录，请先调用 login() 方法", job_id=job_id)
                return {
                    "success": False,
                    "message": "未登录，请先调用 login() 方法",
                    "platform_response": {"require_login": True},
                }

            # ---- 点击投递按钮 ----
            apply_button = await page.query_selector(SELECTORS["apply_btn"])
            if not apply_button:
                logger.warning("未找到投递按钮，尝试宽泛匹配", job_id=job_id)
                apply_button = await page.query_selector(
                    "a:has-text('沟通'), button:has-text('沟通')"
                )

            if not apply_button:
                logger.error("确认无投递按钮，可能职位已下架或已投递", job_id=job_id)
                return {
                    "success": False,
                    "message": "未找到投递按钮，职位可能已下架或已投递",
                    "platform_response": {"button_not_found": True},
                }

            await apply_button.click()
            await self._random_delay(1.5, 3.0)

            # ---- 处理可能弹出的对话框 ----
            platform_response: dict[str, Any] = {}
            dialog_handled: bool = False

            # 简历选择对话框
            resume_dialog = await page.query_selector(
                ".dialog-resume, .resume-select-dialog, .choose-resume, .dialog-choose"
            )
            if resume_dialog:
                logger.info("检测到简历选择对话框", job_id=job_id)
                platform_response["dialog_type"] = "resume_select"

                # 尝试选择匹配的在线简历
                resume_option = await page.query_selector(
                    f"[data-resume-id='{resume_id}'], "
                    f"[data-id='{resume_id}'], "
                    ".online-resume-item"
                )
                if resume_option:
                    await resume_option.click()
                    await self._random_delay(0.5, 1.5)

                # 点击确认按钮
                confirm_btn = await page.query_selector(
                    "text=确认, text=确定, text=发送, .btn-confirm, .btn-send"
                )
                if confirm_btn:
                    await confirm_btn.click()
                    await self._random_delay(1.0, 2.0)
                dialog_handled = True

            # 打招呼对话框（Boss 直聘特有）
            greet_dialog = await page.query_selector(
                ".greet-dialog, .chat-dialog, .start-chat-dialog"
            )
            if greet_dialog:
                logger.info("检测到打招呼对话框", job_id=job_id)
                platform_response["dialog_type"] = "greeting"

                # 发送打招呼消息
                send_btn = await page.query_selector(
                    "text=发送, text=立即沟通, .btn-send, .btn-start-chat"
                )
                if send_btn:
                    await send_btn.click()
                    await self._random_delay(1.0, 2.0)
                dialog_handled = True

            if dialog_handled:
                platform_response["dialog_handled"] = True

            # ---- 确认投递结果 ----
            await asyncio.sleep(2.0)
            success_indicators: list[str] = [
                "已发送",
                "投递成功",
                "沟通中",
                "消息已发送",
                "简历已发送",
                "已投递",
            ]
            page_text: str = (await page.text_content("body")) or ""

            success: bool = any(ind in page_text for ind in success_indicators)

            if not success:
                # 检查是否有限制/错误提示
                error_indicators: list[str] = [
                    "今日沟通人数已达上限",
                    "投递失败",
                    "出错了",
                    "系统繁忙",
                    "请先完善简历",
                ]
                for error_msg in error_indicators:
                    if error_msg in page_text:
                        logger.warning("投递被限制", job_id=job_id, error=error_msg)
                        return {
                            "success": False,
                            "message": error_msg,
                            "platform_response": {
                                **platform_response,
                                "error": error_msg,
                            },
                        }

                # 无法明确判断但处理了对话框 → 乐观认为成功
                if dialog_handled:
                    success = True

            logger.info(
                "Boss 直聘投递完成",
                job_id=job_id,
                success=success,
            )

            return {
                "success": success,
                "message": "投递成功" if success else "投递状态未知",
                "platform_response": platform_response,
            }

        except PlaywrightTimeoutError as exc:
            logger.error("投递页面加载超时", job_id=job_id, error=str(exc))
            return {
                "success": False,
                "message": f"页面加载超时: {exc}",
                "platform_response": {},
            }
        except Exception as exc:
            logger.exception("投递异常", job_id=job_id, error=str(exc))
            return {
                "success": False,
                "message": f"投递异常: {exc}",
                "platform_response": {},
            }

    # ------------------------------------------------------------------
    # 城市编码
    # ------------------------------------------------------------------

    @staticmethod
    def _get_city_code(city_name: str) -> str:
        """将中文城市名称映射为 Boss 直聘城市编码。

        支持模糊匹配：去除"市"后缀后查找，未命中时返回全国编码。

        Args:
            city_name: 城市名称，如 "北京"、"深圳市"、"杭州"。

        Returns:
            Boss 直聘城市编码字符串。未匹配到城市时返回 "100010000"（全国）。
        """
        if not city_name:
            return "100010000"

        # 精确匹配
        code: str | None = _CITY_CODE_MAP.get(city_name)
        if code:
            return code

        # 去除"市"后缀后匹配
        if city_name.endswith("市"):
            code = _CITY_CODE_MAP.get(city_name[:-1])
            if code:
                return code

        # 模糊查找：遍历 dict 看是否部分匹配
        for known_city, known_code in _CITY_CODE_MAP.items():
            if known_city in city_name or city_name in known_city:
                logger.debug(
                    "城市编码模糊匹配",
                    input=city_name,
                    matched=known_city,
                    code=known_code,
                )
                return known_code

        logger.warning("未找到城市编码，使用全国编码", city_name=city_name)
        return "100010000"

    # ------------------------------------------------------------------
    # 薪资解析
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_salary(salary_str: str) -> tuple[int | None, int | None]:
        """解析 Boss 直聘薪资字符串为 (最低, 最高) 元/月。

        支持格式：
        - "15K-25K" → (15000, 25000)
        - "8千-1.2万" → (8000, 12000)
        - "面议" → (None, None)
        - "200-300元/天" → 按天计算（x21.75 工作日）
        - "8K-12K·13薪" → (8000, 12000)（忽略 13 薪后缀）

        Args:
            salary_str: 原始薪资字符串。

        Returns:
            (min_salary, max_salary) 元组，单位为元。面议时均为 None。
        """
        if not salary_str or "面议" in salary_str:
            return (None, None)

        cleaned: str = salary_str.strip()

        # 去除 ·13薪、·14薪 等后缀
        cleaned = re.sub(r"·\d+薪", "", cleaned)

        # 匹配范围模式: 数字[Kk千]? - 数字[Kk万千]?
        pattern: str = r"([\d.]+)\s*[Kk千]?\s*[-~至到]\s*([\d.]+)\s*([Kk万千])?"
        match: re.Match[str] | None = re.search(pattern, cleaned)

        if not match:
            # 单一数字模式: "8K以上", "15K起"
            single_match = re.search(r"([\d.]+)\s*([Kk万千])", cleaned)
            if single_match:
                num: float = float(single_match.group(1))
                unit: str = single_match.group(2)
                if unit.upper() == "K":
                    return (int(num * 1000), None)
                if unit == "万":
                    return (int(num * 10000), None)
                if unit == "千":
                    return (int(num * 1000), None)
            return (None, None)

        min_val: float = float(match.group(1))
        max_val: float = float(match.group(2))
        unit: str = match.group(3) or ""

        if "K" in cleaned.upper() or unit.upper() == "K":
            min_salary: int = int(min_val * 1000)
            max_salary: int = int(max_val * 1000)
        elif unit == "万" or "万" in cleaned:
            min_salary = int(min_val * 10000)
            max_salary = int(max_val * 10000)
        elif unit == "千" or "千" in cleaned:
            min_salary = int(min_val * 1000)
            max_salary = int(max_val * 1000)
        elif "元/天" in cleaned or "/天" in cleaned:
            # 日薪 x21.75 工作日换算成月薪
            min_salary = int(min_val * 21.75)
            max_salary = int(max_val * 21.75)
        else:
            # 纯数字：值 < 100 大概率是 K 单位简写
            if min_val < 100:
                min_salary = int(min_val * 1000)
                max_salary = int(max_val * 1000)
            else:
                min_salary = int(min_val)
                max_salary = int(max_val)

        return (min_salary, max_salary)

    # ------------------------------------------------------------------
    # 内部工具方法
    # ------------------------------------------------------------------

    async def _extract_job_card(self, card: Any) -> dict[str, Any] | None:
        """从单个职位卡片元素中提取结构化数据。

        Args:
            card: Playwright ElementHandle，职位卡片的 DOM 元素。

        Returns:
            结构化职位字典；解析失败返回 None。
        """
        try:
            # ---- job_id ----
            job_id: str = ""
            # 优先从链接 href 中提取
            link_element = await card.query_selector("a[href*='job_detail']")
            if link_element:
                href: str = (await link_element.get_attribute("href")) or ""
                id_match = re.search(r"job_detail/([a-f0-9]+)\.html", href)
                if id_match:
                    job_id = id_match.group(1)

            if not job_id:
                # 从 data-id 或 data-jobid 属性提取
                for attr in ("data-id", "data-jobid", "data-job-id"):
                    val: str = (await card.get_attribute(attr)) or ""
                    if val:
                        job_id = val
                        break

            # ---- 标题 ----
            title: str = ""
            title_el = await card.query_selector(SELECTORS["job_name"])
            if title_el:
                title = ((await title_el.text_content()) or "").strip()

            # ---- 公司 ----
            company: str = ""
            company_el = await card.query_selector(SELECTORS["company_name"])
            if company_el:
                company = ((await company_el.text_content()) or "").strip()

            # ---- 薪资 ----
            salary: str = ""
            salary_el = await card.query_selector(SELECTORS["salary"])
            if salary_el:
                salary = ((await salary_el.text_content()) or "").strip()

            # ---- 地点 ----
            location: str = ""
            location_el = await card.query_selector(SELECTORS["location"])
            if location_el:
                location = ((await location_el.text_content()) or "").strip()

            # ---- 经验 / 学历 ----
            experience: str = ""
            education: str = ""
            limit_el = await card.query_selector(SELECTORS["job_limit"])
            if limit_el:
                limit_text: str = ((await limit_el.text_content()) or "").strip()
                # Boss 直聘常见格式: "经验不限 / 本科"
                parts: list[str] = [p.strip() for p in limit_text.split("/")]
                if len(parts) >= 1:
                    experience = parts[0]
                if len(parts) >= 2:
                    education = parts[1]

            # ---- 标签 ----
            tags: list[str] = []
            tag_el = await card.query_selector(SELECTORS["job_tags"])
            if tag_el:
                tag_text: str = ((await tag_el.text_content()) or "").strip()
                tags = [t.strip() for t in re.split(r"\s+", tag_text) if t.strip()]

            # ---- 发布时间 ----
            posted_at: str = ""
            time_el = await card.query_selector(
                ".job-time, .publish-time, [class*='time'], .date"
            )
            if time_el:
                posted_at = ((await time_el.text_content()) or "").strip()

            # ---- 详情 URL ----
            detail_url: str = (
                f"{self.base_url}/job_detail/{job_id}.html"
                if job_id
                else ""
            )

            return {
                "job_id": job_id,
                "title": title,
                "company": company,
                "salary": salary,
                "salary_parsed": self._parse_salary(salary),
                "location": location,
                "experience": experience,
                "education": education,
                "tags": tags,
                "posted_at": posted_at,
                "url": detail_url,
                "platform": self.platform_name,
            }

        except Exception as exc:
            logger.debug("提取职位卡片信息失败", error=str(exc))
            return None

    @staticmethod
    async def _detect_captcha(page: Page) -> bool:
        """检测页面是否出现了滑块验证码。

        Boss 直聘使用滑块验证码（类似极验/网易易盾），
        检测关键验证码容器元素是否存在且可见。

        Args:
            page: 当前 Playwright Page 对象。

        Returns:
            True 表示检测到验证码，False 表示未检测到。
        """
        captcha_selectors: list[str] = [
            ".safety-verify",
            ".slider-captcha",
            ".captcha-container",
            ".geetest",
            ".yidun",
            "#captcha",
            "[class*='verify']",
            ".boss-safety-verify",
        ]
        for selector in captcha_selectors:
            element = await page.query_selector(selector)
            if element:
                try:
                    visible: bool = await element.is_visible()
                    if visible:
                        logger.warning("检测到滑块验证码", selector=selector)
                        return True
                except Exception:
                    continue
        return False

    @staticmethod
    def _empty_detail(job_id: str, url: str) -> dict[str, Any]:
        """生成空职位详情字典（用于错误/被拦截场景）。

        Args:
            job_id: 职位 ID。
            url: 职位详情页 URL。

        Returns:
            各字段为空的详情字典，platform 固定为 "boss"。
        """
        return {
            "job_id": job_id,
            "url": url,
            "description_raw": "",
            "responsibilities": "",
            "requirements": "",
            "company_info": {},
            "work_address": "",
            "benefits": [],
            "platform": "boss",
        }

    # ------------------------------------------------------------------
    # 反检测辅助
    # ------------------------------------------------------------------

    @staticmethod
    def _get_random_user_agent() -> str:
        """随机返回一个常见中文浏览器 User-Agent。

        Returns:
            User-Agent 字符串。
        """
        return random.choice(_USER_AGENTS)

    @staticmethod
    def _get_viewport() -> dict[str, int]:
        """随机返回一个常见桌面分辨率。

        Returns:
            包含 width 和 height 的字典。
        """
        viewports: list[dict[str, int]] = [
            {"width": 1920, "height": 1080},
            {"width": 1440, "height": 900},
            {"width": 1536, "height": 864},
            {"width": 1366, "height": 768},
        ]
        return random.choice(viewports)

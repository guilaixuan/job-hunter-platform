"""
智联招聘 (zhaopin.com) 爬虫适配器

实现智联招聘平台的登录、搜索、职位详情获取、简历投递功能。
基于 Playwright 浏览器自动化，适配智联的 HTML 结构与反爬策略。
"""

from __future__ import annotations

import asyncio
import re
from typing import Any, Optional

from playwright.async_api import Page
from playwright.async_api import TimeoutError as PlaywrightTimeout

from src.infrastructure.spiders.base import BaseSpider

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 智联招聘城市编码映射（部分常用城市）
ZHILIAN_CITY_MAP: dict[str, str] = {
    "北京": "530",
    "上海": "538",
    "广州": "763",
    "深圳": "765",
    "杭州": "653",
    "成都": "801",
    "南京": "635",
    "武汉": "736",
    "西安": "854",
    "重庆": "551",
    "苏州": "639",
    "天津": "531",
    "长沙": "749",
    "郑州": "498",
    "东莞": "769",
    "青岛": "555",
    "合肥": "553",
    "宁波": "658",
    "佛山": "241",
    "厦门": "595",
    "济南": "531",
    "福州": "593",
    "大连": "571",
    "无锡": "643",
    "昆明": "868",
    "沈阳": "559",
    "石家庄": "532",
    "哈尔滨": "566",
    "长春": "555",
    "太原": "533",
    "南昌": "793",
    "贵阳": "853",
    "南宁": "771",
    "海口": "693",
    "兰州": "933",
    "银川": "953",
    "西宁": "973",
    "呼和浩特": "563",
    "乌鲁木齐": "999",
}

ZHILIAN_MAX_PAGES: int = 5
ZHILIAN_RESULTS_PER_PAGE: int = 20
ZHILIAN_MAX_RESULTS: int = 100

# 智联薪资格式: "8千-1.2万/月", "1万-1.5万·13薪", "200-300/天"
ZHILIAN_SALARY_MONTHLY_RE = re.compile(
    r"(?P<min>[\d.]+)\s*[千百万元wWkK]?\s*[-~—到至]\s*(?P<max>[\d.]+)\s*[千百万元wWkK]"
)
ZHILIAN_SALARY_DAILY_RE = re.compile(
    r"(?P<min>[\d.]+)\s*[-~—到至]\s*(?P<max>[\d.]+)\s*元?\s*/\s*[天日]"
)
ZHILIAN_SALARY_YEARLY_RE = re.compile(
    r"(?P<min>[\d.]+)\s*[-~—到至]\s*(?P<max>[\d.]+)\s*[万元wW]\s*/\s*年"
)
ZHILIAN_FACE_TO_FACE = re.compile(r"面议|薪资面议|薪资面谈")


# ---------------------------------------------------------------------------
# ZhilianSpider
# ---------------------------------------------------------------------------


class ZhilianSpider(BaseSpider):
    """智联招聘爬虫适配器。

    提供短信验证码登录、多关键词搜索、职位详情获取、在线简历投递能力。
    智联招聘的反爬机制较 Boss 直聘更严格，本实现包含额外的验证码处理
    与访问频率控制策略。

    Attributes:
        platform_name: "zhilian"
        base_url: 智联招聘主站
        login_url: 智联招聘 passport 登录页
    """

    platform_name: str = "zhilian"
    base_url: str = "https://www.zhaopin.com"
    login_url: str = "https://passport.zhaopin.com/login"

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        super().__init__(config)
        self._phone: str = self._config.get("phone", "")
        self._city: str = self._config.get("city", "北京")
        # 智联特有的额外配置
        self._cool_down_seconds: int = self._config.get("cool_down_seconds", 8)
        self._max_login_wait_seconds: int = self._config.get("max_login_wait_seconds", 60)

    # =======================================================================
    # login — 短信验证码登录
    # =======================================================================

    async def login(self) -> bool:
        """智联招聘短信验证码登录。

        流程：
        1. 导航到智联 passport 登录页。
        2. 优先尝试从本地 Cookie 恢复会话。
        3. 若 Cookie 无效，点击"短信登录"标签。
        4. 输入手机号，点击获取验证码。
        5. 等待用户手动输入验证码（最长 60 秒，由 ``_max_login_wait_seconds`` 控制）。
        6. 检测登录成功后保存 Cookie。

        智联可能会弹出滑块验证码；此方法会检测并提示用户手动完成。

        Returns:
            True 表示登录成功，False 表示登录失败。
        """
        page = await self._new_page()

        try:
            # 1. 尝试 Cookie 恢复会话
            if await self._try_restore_session(page):
                self.log.info("Cookie 会话恢复成功")
                return True

            # 2. 导航到登录页
            self.log.info("导航到智联登录页", url=self.login_url)
            ok = await self._retry_goto(page, self.login_url)
            if not ok:
                self.log.error("登录页导航失败")
                return False

            await self._random_delay(1_500, 3_000)

            # 3. 点击"短信登录"标签
            sms_tab_clicked = await self._click_sms_login_tab(page)
            if not sms_tab_clicked:
                self.log.warning(
                    "未找到短信登录标签，尝试在当前页面继续操作"
                )

            await self._random_delay(600, 1_200)

            # 4. 输入手机号
            phone_filled = await self._fill_phone_number(page)
            if not phone_filled:
                self.log.error("无法填写手机号")
                return False

            await self._random_delay(400, 800)

            # 5. 点击"获取验证码"
            code_sent = await self._click_get_code(page)
            if not code_sent:
                self.log.error("无法发送验证码")
                return False

            # 6. 处理可能出现的滑块验证码
            captcha_detected = await self._detect_and_warn_captcha(page)
            if captcha_detected:
                self.log.warning(
                    "检测到验证码，请手动完成滑块验证后等待自动登录"
                )

            # 7. 等待用户输入验证码并自动登录
            self.log.info(
                "等待用户输入短信验证码",
                max_wait_s=self._max_login_wait_seconds,
            )

            for elapsed in range(self._max_login_wait_seconds):
                await asyncio.sleep(1)

                # 检查是否已登录（页面发生了跳转或关键元素变化）
                if await self._check_logged_in(page):
                    self.log.info("智联招聘登录成功", elapsed_s=elapsed)
                    await self._save_cookies(page)
                    return True

                # 每隔 10 秒输出一次等待进度
                if elapsed > 0 and elapsed % 10 == 0:
                    self.log.info(
                        "仍在等待登录完成",
                        elapsed_s=elapsed,
                        remaining_s=self._max_login_wait_seconds - elapsed,
                    )

            # 8. 兜底检测
            if await self._check_logged_in(page):
                await self._save_cookies(page)
                return True

            self.log.warning(
                "登录等待超时",
                max_wait_s=self._max_login_wait_seconds,
            )
            return False

        except Exception as exc:
            self.log.error("登录流程异常", error=str(exc))
            return False

    # =======================================================================
    # search_jobs — 职位搜索
    # =======================================================================

    async def search_jobs(
        self,
        keywords: list[str],
        filters: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        """按关键词搜索智联招聘职位。

        搜索结果最多 5 页，总计不超过 100 条。
        页面间穿插冷却等待以降低反爬触发概率。

        Args:
            keywords: 搜索关键词列表。
            filters: 可选筛选条件，支持的键：
                - city (str): 城市名称（中文）。
                - salary_min (int): 最低薪资（元）。
                - salary_max (int): 最高薪资（元）。
                - experience (str): 经验要求。
                - education (str): 学历要求。
                - max_pages (int): 最大翻页数，默认 5。

        Returns:
            标准化职位字典列表，每项与 BossSpider.search_jobs 输出格式一致。
        """
        filters = filters or {}
        page = await self._new_page()

        # 恢复会话（若已登录）
        await self._try_restore_session(page)

        keyword = " ".join(keywords)
        city = filters.get("city", self._city)
        city_code = self._get_city_code(city)
        max_pages = min(
            filters.get("max_pages", ZHILIAN_MAX_PAGES),
            ZHILIAN_MAX_PAGES,
        )

        all_results: list[dict[str, Any]] = []

        try:
            for page_num in range(1, max_pages + 1):
                search_url = self._build_search_url(
                    keyword=keyword,
                    city_code=city_code,
                    page=page_num,
                    filters=filters,
                )

                self.log.debug(
                    "搜索请求",
                    url=search_url,
                    page=page_num,
                    keyword=keyword,
                )

                ok = await self._retry_goto(page, search_url)
                if not ok:
                    self.log.warning("搜索页导航失败", page=page_num)
                    break

                await self._random_delay(1_500, 3_500)

                # 检测反爬验证
                if await self._check_captcha(page):
                    self.log.warning(
                        "智联招聘触发反爬验证，暂停搜索",
                        page=page_num,
                    )
                    break

                # 检测是否返回空结果
                if await self._is_empty_result(page):
                    self.log.info("当前页无搜索结果", page=page_num)
                    break

                # 解析职位卡片
                job_items = await self._parse_search_results(page)
                if not job_items:
                    self.log.info("解析结果为空，终止翻页", page=page_num)
                    break

                all_results.extend(job_items)
                self.log.info(
                    "已抓取页",
                    page=page_num,
                    page_count=len(job_items),
                    total=len(all_results),
                )

                if len(all_results) >= ZHILIAN_MAX_RESULTS:
                    self.log.info("已达最大结果数上限", count=ZHILIAN_MAX_RESULTS)
                    break

                # 跨页冷却（智联对高频访问敏感）
                await self._cool_down()

        except Exception as exc:
            self.log.error("搜索异常", error=str(exc))

        self.log.info(
            "智联搜索完成",
            keyword=keyword,
            city=city,
            result_count=len(all_results),
        )
        return all_results

    # =======================================================================
    # get_job_detail — 职位详情
    # =======================================================================

    async def get_job_detail(self, job_id: str) -> dict[str, Any]:
        """获取智联招聘职位完整详情。

        智联职位详情页结构包含：
        - 顶部：职位名称、薪资、公司名
        - 基本信息栏：地点、经验、学历、人数
        - 职位描述区域（HTML 格式）
        - 公司信息卡片

        Args:
            job_id: 智联招聘职位 ID。

        Returns:
            标准化职位详情字典，字段与 BossSpider.get_job_detail 对齐。
        """
        page = await self._new_page()
        await self._try_restore_session(page)

        detail_url = f"{self.base_url}/job_detail/{job_id}.html"
        self.log.debug("获取职位详情", url=detail_url, job_id=job_id)

        ok = await self._retry_goto(page, detail_url)
        if not ok:
            self.log.error("职位详情页导航失败", job_id=job_id)
            return self._empty_detail(job_id, detail_url)

        await self._random_delay(1_000, 2_000)

        try:
            # --- 职位标题 ---
            title = await self._safe_text(
                page,
                ".job-detail__title",
                ".job-name",
                "h1",
                ".job-detail-header__title",
            )

            # --- 薪资 ---
            salary_text = await self._safe_text(
                page,
                ".job-detail__salary",
                ".salary-text",
                ".salary",
                ".job-detail-header__salary",
            )
            salary_min, salary_max, salary_unit = self._parse_salary(salary_text)

            # --- 公司名称 ---
            company = await self._safe_text(
                page,
                ".company-name",
                ".job-detail__company-name",
                ".company__name",
                "a[class*='company']",
            )

            # --- 基础信息（地点 / 经验 / 学历）---
            info_text = await self._safe_text(
                page,
                ".job-detail__info",
                ".job-basic-info",
                ".job-detail-header__info",
                ".job-welfare",
            )
            location, experience, education = self._parse_info_line(info_text)

            # 如果信息行未解析出地点，从其他选择器补充
            if not location:
                location = await self._safe_text(
                    page,
                    ".job-detail__location",
                    ".work-address",
                    ".address-text",
                )

            # --- 职位描述 ---
            description_raw = await self._safe_text(
                page,
                ".job-detail__content",
                ".job-detail__description",
                ".describtion",
                ".job-desc",
                ".responsibility",
            )

            # 智联描述可能是 HTML 富文本
            description_clean = self._clean_html(description_raw)

            # --- 职责与要求（尝试从描述中结构化拆分）---
            responsibilities, requirements = self._split_duties_requirements(
                description_clean
            )

            # --- 标签 / 福利 ---
            tags = await self._safe_texts(
                page,
                ".job-detail__tags .tag-item",
                ".welfare-tag",
                ".job-welfare .welfare-item",
                ".tag-container span",
            )

            # 若标签为空，尝试从单个福利行解析
            if not tags:
                welfare_text = await self._safe_text(
                    page,
                    ".job-detail__welfare",
                    ".welfare",
                )
                if welfare_text:
                    tags = [t.strip() for t in re.split(r"[，,、\s]+", welfare_text) if t.strip()]

            # --- 公司信息 ---
            company_size = await self._safe_text(
                page,
                ".company-scale",
                ".company__scale",
                ".company-info__scale",
            )
            company_industry = await self._safe_text(
                page,
                ".company-industry",
                ".company__industry",
                ".company-info__industry",
            )
            company_description = await self._safe_text(
                page,
                ".company-info__desc",
                ".company__description",
                ".company-desc",
            )

            # --- 发布时间 ---
            posted_at = await self._safe_text(
                page,
                ".job-detail__publish-time",
                ".publish-time",
                ".update-time",
                ".time",
            )

            return {
                "platform": self.platform_name,
                "platform_id": job_id,
                "title": title,
                "company": company,
                "salary_min": salary_min,
                "salary_max": salary_max,
                "salary_unit": salary_unit,
                "location": location,
                "city": self._extract_city(location),
                "district": self._extract_district(location),
                "experience_required": experience,
                "education_required": education,
                "job_type": "fulltime",
                "tags": tags,
                "description_raw": description_raw,
                "description_clean": description_clean,
                "responsibilities": responsibilities,
                "requirements": requirements,
                "company_size": company_size,
                "company_industry": company_industry,
                "company_description": company_description,
                "posted_at": posted_at,
                "url": detail_url,
            }

        except Exception as exc:
            self.log.error("解析智联职位详情失败", job_id=job_id, error=str(exc))
            return self._empty_detail(job_id, detail_url)

    # =======================================================================
    # apply — 投递简历
    # =======================================================================

    async def apply(self, job_id: str, resume_id: str) -> dict[str, Any]:
        """向智联招聘目标职位投递在线简历。

        智联投递流程：
        1. 打开职位详情页。
        2. 点击"立即投递"按钮。
        3. 若弹出简历选择弹窗，选择对应的在线简历。
        4. 确认投递并检测结果。

        注意：智联可能要求选择"默认简历"或"在线简历"；
        本方法会优先尝试选择与 ``resume_id`` 匹配的简历。

        Args:
            job_id: 智联招聘职位 ID。
            resume_id: 系统内部简历 ID。

        Returns:
            标准化投递结果字典：
            - success (bool)
            - platform (str)
            - job_id (str)
            - status (str): "success" / "failed" / "blocked"
            - error_message (str | None)
            - platform_response (str)
        """
        page = await self._new_page()
        await self._try_restore_session(page)

        detail_url = f"{self.base_url}/job_detail/{job_id}.html"
        self.log.debug("投递目标", url=detail_url, job_id=job_id)

        ok = await self._retry_goto(page, detail_url)
        if not ok:
            return self._apply_failed(
                job_id,
                "职位详情页加载失败",
            )

        await self._random_delay(1_500, 3_000)

        try:
            # 1. 点击"立即投递"按钮
            apply_selectors = [
                'button:has-text("立即投递")',
                'a:has-text("立即投递")',
                'span:has-text("立即投递")',
                '.btn-apply',
                '.job-apply-btn',
                '[class*="apply-btn"]',
                '.deliver-btn',
                '[data-action="apply"]',
            ]

            clicked = False
            for sel in apply_selectors:
                try:
                    await page.wait_for_selector(sel, state="visible", timeout=5_000)
                    await page.click(sel)
                    clicked = True
                    self.log.info("已点击投递按钮", selector=sel)
                    break
                except Exception:
                    continue

            if not clicked:
                # 智联可能已经在详情页显示了投递面板
                self.log.info("未找到独立投递按钮，检测内嵌投递表单")
                form_exists = await page.query_selector(
                    '.deliver-dialog, .apply-form, [class*="apply"]'
                )
                if not form_exists:
                    return self._apply_failed(
                        job_id,
                        "未找到投递按钮或表单",
                    )

            await self._random_delay(1_000, 2_000)

            # 2. 处理简历选择弹窗
            await self._handle_resume_selection(page, resume_id)

            await self._random_delay(800, 1_500)

            # 3. 确认投递
            confirm_selectors = [
                'button:has-text("确认投递")',
                'button:has-text("投递")',
                'a:has-text("确认")',
                '.confirm-btn',
                '.btn-confirm',
                '[data-action="confirm"]',
            ]
            for sel in confirm_selectors:
                try:
                    await page.click(sel, timeout=3_000)
                    self.log.info("已点击确认投递", selector=sel)
                    break
                except Exception:
                    continue

            await asyncio.sleep(2)

            # 4. 检测投递结果
            return await self._detect_apply_result(page, job_id)

        except Exception as exc:
            self.log.error("投递流程异常", job_id=job_id, error=str(exc))
            return self._apply_failed(job_id, str(exc))

    # =======================================================================
    # 私有方法 —— 登录辅助
    # =======================================================================

    async def _try_restore_session(self, page: Page) -> bool:
        """尝试从本地文件加载 Cookie 并验证会话有效性。

        若 Cookie 有效（能正常访问个人中心等登录后页面），
        则无需重新登录。

        Args:
            page: 当前 Playwright Page。

        Returns:
            True 表示会话已恢复，False 表示需要重新登录。
        """
        cookies = self._load_cookies()
        if not cookies:
            return False

        try:
            await page.context.add_cookies(cookies)
        except Exception as exc:
            self.log.warning("Cookie 加载失败", error=str(exc))
            return False

        # 访问一个需要登录的页面以验证 Cookie
        await self._retry_goto(page, f"{self.base_url}/profile/")
        await self._random_delay(1_000, 2_000)

        if await self._check_logged_in(page):
            self.log.info("智联会话恢复成功")
            return True

        self.log.info("智联 Cookie 已过期")
        await page.context.clear_cookies()
        return False

    async def _click_sms_login_tab(self, page: Page) -> bool:
        """点击智联登录页的"短信登录"标签。

        Args:
            page: Playwright Page。

        Returns:
            True 表示点击成功。
        """
        sms_selectors = [
            'text="短信登录"',
            'text="短信验证登录"',
            'span:has-text("短信登录")',
            '.login-tab__sms',
            '.sms-login',
            '[data-tab="sms"]',
            'li:has-text("短信")',
        ]
        for sel in sms_selectors:
            try:
                await page.click(sel, timeout=5_000)
                self.log.debug("已点击短信登录标签", selector=sel)
                return True
            except Exception:
                continue
        return False

    async def _fill_phone_number(self, page: Page) -> bool:
        """填写手机号码到智联登录表单。

        Args:
            page: Playwright Page。

        Returns:
            True 表示填写成功。
        """
        phone_selectors = [
            'input[placeholder*="手机"]',
            'input[placeholder*="手机号"]',
            'input[name="phone"]',
            'input[name="mobile"]',
            'input[type="tel"]',
            '.phone-input input',
        ]
        for sel in phone_selectors:
            try:
                await page.wait_for_selector(sel, state="visible", timeout=8_000)
                await page.fill(sel, "")
                await page.type(sel, self._phone, delay=80)
                self.log.debug("手机号已填写")
                return True
            except Exception:
                continue
        return False

    async def _click_get_code(self, page: Page) -> bool:
        """点击"获取验证码"按钮。

        Args:
            page: Playwright Page。

        Returns:
            True 表示点击成功。
        """
        code_btn_selectors = [
            'button:has-text("获取验证码")',
            'text="获取验证码"',
            '.get-code-btn',
            '.sms-code-btn',
            '[data-action="sendCode"]',
        ]
        for sel in code_btn_selectors:
            try:
                await page.click(sel, timeout=5_000)
                self.log.debug("已点击获取验证码")
                return True
            except Exception:
                continue
        return False

    async def _detect_and_warn_captcha(self, page: Page) -> bool:
        """检测页面是否弹出了验证码（滑块/图形等）。

        如果检测到，记录警告日志并等待一段时间使用户能够手动完成。

        Args:
            page: Playwright Page。

        Returns:
            True 表示检测到了验证码。
        """
        captcha_indicators = [
            "请完成安全验证",
            "请拖动滑块",
            "请按顺序点击",
            "请点击图中",
            "验证码",
            "geetest",
            "captcha",
            "verify",
            "verification",
        ]
        try:
            body_text = await page.inner_text("body")
            detected = any(ind in body_text for ind in captcha_indicators)
            if detected:
                self.log.warning(
                    "检测到验证码弹窗，请手动完成",
                    body_snippet=body_text[:200],
                )
                # 给用户额外时间处理验证码
                await asyncio.sleep(3)
            return detected
        except Exception:
            return False

    async def _check_logged_in(self, page: Page) -> bool:
        """判断智联招聘当前是否为已登录状态。

        检测逻辑：已登录时页面不应出现"登录/注册"链接，
        而应该出现用户名/头像/消息等元素。

        Args:
            page: Playwright Page。

        Returns:
            True 表示已登录。
        """
        try:
            # 检查是否存在登录入口（未登录标志）
            login_elements = await page.query_selector_all(
                'a:has-text("登录"), '
                'text="登录 / 注册", '
                'text="登录/注册", '
                '[class*="unlogin"]'
            )
            if login_elements:
                return False

            # 检查是否存在用户相关元素（已登录标志）
            user_elements = await page.query_selector_all(
                '.user-name, '
                '.user-avatar, '
                '.header__user, '
                '[class*="user-center"], '
                '.my-resume, '
                'text="我的简历"'
            )
            if user_elements:
                return True

            # 检查 URL 是否已经跳离登录页
            current_url = page.url
            if "passport" not in current_url and "login" not in current_url:
                return True

            return False
        except Exception:
            return False

    # =======================================================================
    # 私有方法 —— 搜索辅助
    # =======================================================================

    def _build_search_url(
        self,
        keyword: str,
        city_code: str,
        page: int,
        filters: dict[str, Any],
    ) -> str:
        """构建智联招聘搜索页 URL。

        智联搜索 URL 格式：
        /sou/?kw={keyword}&city={city_code}&p={page}

        Args:
            keyword: 搜索关键词。
            city_code: 智联城市编码。
            page: 页码（从 1 开始）。
            filters: 额外筛选条件。

        Returns:
            完整搜索 URL。
        """
        params: list[tuple[str, str]] = [
            ("kw", keyword),
            ("city", city_code),
            ("p", str(page)),
        ]

        # 可选筛选参数
        salary_min = filters.get("salary_min")
        if salary_min is not None:
            params.append(("sal", str(salary_min)))

        experience = filters.get("experience")
        if experience:
            params.append(("we", experience))

        education = filters.get("education")
        if education:
            params.append(("xl", education))

        query = "&".join(f"{k}={v}" for k, v in params)
        return f"{self.base_url}/sou/?{query}"

    async def _is_empty_result(self, page: Page) -> bool:
        """检查搜索页是否无结果。

        Args:
            page: Playwright Page。

        Returns:
            True 表示无结果。
        """
        empty_indicators = [
            "暂无职位",
            "没有找到相关职位",
            "未找到相关结果",
            "换个条件试试",
        ]
        try:
            body_text = await page.inner_text("body")
            return any(ind in body_text for ind in empty_indicators)
        except Exception:
            return False

    async def _parse_search_results(self, page: Page) -> list[dict[str, Any]]:
        """解析智联招聘搜索结果列表。

        智联搜索结果的典型 HTML 结构：
        <div class="joblist-box__item">     <!-- 单个职位卡片 -->
            <div class="joblist-box__item-title">职位名称</div>
            <div class="joblist-box__item-company">公司名</div>
            <div class="joblist-box__item-salary">8千-1.2万/月</div>
            ...
        </div>

        Args:
            page: 已加载搜索结果页的 Playwright Page。

        Returns:
            标准化职位字典列表。
        """
        results: list[dict[str, Any]] = []

        # 智联搜索结果卡片选择器（多个备选以适应不同页面版本）
        card_selectors = [
            ".joblist-box__item",
            ".joblist-item",
            ".job-card",
            ".job-list-box .job-item",
            "li[class*='joblist']",
            ".sou-result .job-info",
        ]

        cards = []
        for sel in card_selectors:
            cards = await page.query_selector_all(sel)
            if cards:
                self.log.debug("匹配到职位卡片", selector=sel, count=len(cards))
                break

        if not cards:
            self.log.debug("未匹配到任何职位卡片，尝试通用兜底")
            # 兜底：尝试抓取所有包含链接的卡片
            cards = await page.query_selector_all(
                "div[class*='job'] a[href*='job_detail']"
            )

        for card in cards:
            try:
                result = await self._parse_single_card(card)
                if result:
                    results.append(result)
            except Exception as exc:
                self.log.debug("解析单条职位卡片失败", error=str(exc))
                continue

        return results

    async def _parse_single_card(self, card) -> Optional[dict[str, Any]]:
        """解析单个职位卡片元素。

        Args:
            card: Playwright ElementHandle。

        Returns:
            标准化职位字典；若关键字段缺失则返回 None。
        """
        # 标题
        title_selectors = [
            ".joblist-box__item-title",
            ".job-title",
            ".job-name",
            "a[class*='title']",
            "h3",
        ]
        title = ""
        for sel in title_selectors:
            el = await card.query_selector(sel)
            if el:
                title = (await el.inner_text()).strip()
                break

        # 公司名
        company_selectors = [
            ".joblist-box__item-company",
            ".company-name",
            ".company",
            ".corp-name",
        ]
        company = ""
        for sel in company_selectors:
            el = await card.query_selector(sel)
            if el:
                company = (await el.inner_text()).strip()
                break

        # 薪资
        salary_selectors = [
            ".joblist-box__item-salary",
            ".salary",
            ".salary-text",
            ".pay",
        ]
        salary_text = ""
        for sel in salary_selectors:
            el = await card.query_selector(sel)
            if el:
                salary_text = (await el.inner_text()).strip()
                break

        # 信息行（地点/经验/学历）
        info_selectors = [
            ".joblist-box__item-info",
            ".job-info",
            ".job-params",
            ".job-condition",
        ]
        info_text = ""
        for sel in info_selectors:
            el = await card.query_selector(sel)
            if el:
                info_text = (await el.inner_text()).strip()
                break

        # 链接
        link_el = await card.query_selector("a[href]")
        href = await link_el.get_attribute("href") if link_el else ""

        if not title and not company:
            return None

        salary_min, salary_max, salary_unit = self._parse_salary(salary_text)
        location, experience, education = self._parse_info_line(info_text)
        job_id = self._extract_job_id(href)

        if not job_id:
            # 兜底：尝试从卡片的 data 属性获取
            data_id = await card.get_attribute("data-id")
            job_id = data_id or href

        url = href if href.startswith("http") else f"{self.base_url}{href}"

        return {
            "platform": self.platform_name,
            "platform_id": job_id,
            "title": title,
            "company": company,
            "salary_min": salary_min,
            "salary_max": salary_max,
            "salary_unit": salary_unit,
            "location": location,
            "city": self._extract_city(location),
            "district": self._extract_district(location),
            "experience_required": experience,
            "education_required": education,
            "url": url,
        }

    # =======================================================================
    # 私有方法 —— 投递辅助
    # =======================================================================

    async def _handle_resume_selection(
        self,
        page: Page,
        resume_id: str,
    ) -> None:
        """处理投递时可能出现的简历选择弹窗。

        智联会弹出"选择简历"对话框，默认使用在线简历。
        本方法尝试选择并确认。

        Args:
            page: Playwright Page。
            resume_id: 目标简历 ID。
        """
        # 检测简历选择弹窗
        dialog_selectors = [
            ".resume-select-dialog",
            ".choose-resume",
            ".resume-list",
            ".dialog-resume",
            "[class*='resume-dialog']",
        ]

        dialog_found = False
        for sel in dialog_selectors:
            try:
                await page.wait_for_selector(sel, timeout=3_000)
                dialog_found = True
                self.log.info("检测到简历选择弹窗", selector=sel)
                break
            except Exception:
                continue

        if not dialog_found:
            return

        # 选择在线简历（通常是第一个或标记为"默认"的）
        resume_item_selectors = [
            '.resume-item:first-child',
            '.resume-item[class*="default"]',
            '.online-resume',
            'li:has-text("在线简历")',
            '.resume-item',
        ]
        for sel in resume_item_selectors:
            try:
                await page.click(sel, timeout=3_000)
                self.log.info("已选择简历", selector=sel)
                break
            except Exception:
                continue

        await self._random_delay(500, 1_000)

    async def _detect_apply_result(
        self,
        page: Page,
        job_id: str,
    ) -> dict[str, Any]:
        """检测投递后的页面反馈，判断投递结果。

        Args:
            page: Playwright Page。
            job_id: 投递的职位 ID。

        Returns:
            标准化投递结果字典。
        """
        try:
            body_text = await page.inner_text("body")
        except Exception:
            body_text = ""

        # 被拦截情况
        blocked_keywords = [
            "今日投递次数已用完",
            "投递过于频繁",
            "投递次数已达上限",
            "请完善简历后再投递",
            "简历完整度不足",
            "账号异常",
            "操作频繁",
            "请稍后再试",
        ]
        for kw in blocked_keywords:
            if kw in body_text:
                self.log.warning("投递被拦截", job_id=job_id, reason=kw)
                return {
                    "success": False,
                    "platform": self.platform_name,
                    "job_id": job_id,
                    "status": "blocked",
                    "error_message": kw,
                    "platform_response": body_text[:500],
                }

        # 成功情况
        success_keywords = [
            "投递成功",
            "已投递",
            "简历已发送",
            "投递完成",
            "我们会尽快处理",
            "等待HR反馈",
            "已收藏",  # 部分情况表示成功
        ]
        for kw in success_keywords:
            if kw in body_text:
                self.log.info("投递成功", job_id=job_id, indicator=kw)
                return {
                    "success": True,
                    "platform": self.platform_name,
                    "job_id": job_id,
                    "status": "success",
                    "platform_response": body_text[:500],
                }

        # 无法明确判断，默认为成功（HTTP 层面无异常）
        self.log.info(
            "投递结果不明确，默认为成功",
            job_id=job_id,
            body_snippet=body_text[:200],
        )
        return {
            "success": True,
            "platform": self.platform_name,
            "job_id": job_id,
            "status": "success",
            "platform_response": body_text[:500],
        }

    def _apply_failed(self, job_id: str, reason: str) -> dict[str, Any]:
        """构建投递失败结果。

        Args:
            job_id: 职位 ID。
            reason: 失败原因。

        Returns:
            标准化失败结果。
        """
        return {
            "success": False,
            "platform": self.platform_name,
            "job_id": job_id,
            "status": "failed",
            "error_message": reason,
            "platform_response": "",
        }

    # =======================================================================
    # 私有方法 —— 城市 / 薪资 / 信息行解析
    # =======================================================================

    def _get_city_code(self, city_name: str) -> str:
        """将城市中文名映射为智联招聘城市编码。

        Args:
            city_name: 城市名称（如"北京"、"上海"）。

        Returns:
            智联城市编码字符串；未匹配时返回北京的编码 "530"。
        """
        if not city_name:
            return "530"

        # 精确匹配
        if city_name in ZHILIAN_CITY_MAP:
            return ZHILIAN_CITY_MAP[city_name]

        # 模糊匹配（如"北京市"匹配"北京"）
        for name, code in ZHILIAN_CITY_MAP.items():
            if name in city_name or city_name in name:
                return code

        self.log.warning("未匹配城市编码，使用北京作为默认值", city_name=city_name)
        return "530"

    def _parse_salary(
        self, salary_str: str
    ) -> tuple[Optional[int], Optional[int], str]:
        """解析智联招聘薪资字符串。

        智联特有的薪资格式：
        - "8千-1.2万/月"  -> (8000, 12000, "monthly")
        - "1万-1.5万·13薪" -> (10000, 15000, "monthly")
        - "200-300/天"     -> (200, 300, "daily")
        - "15-25万/年"     -> (150000, 250000, "yearly")
        - "薪资面议"       -> (None, None, "monthly")
        - "8千-1.2万"      -> (8000, 12000, "monthly")

        Args:
            salary_str: 原始薪资文本。

        Returns:
            (salary_min, salary_max, salary_unit) 三元组。
        """
        if not salary_str or ZHILIAN_FACE_TO_FACE.search(salary_str):
            return None, None, "monthly"

        s = salary_str.strip()

        # 确定单位
        unit = "monthly"
        if "/天" in s or "/日" in s:
            unit = "daily"
            s = s.replace("/天", "").replace("/日", "")
        elif "/时" in s or "/小时" in s:
            unit = "hourly"
            s = s.replace("/时", "").replace("/小时", "")
        elif "万/年" in s or "W/年" in s:
            unit = "yearly"
            s = s.replace("万/年", "").replace("W/年", "")
        elif "/月" in s:
            s = s.replace("/月", "")
        elif "/年" in s:
            unit = "yearly"
            s = s.replace("/年", "")

        # 去除 "·13薪" 等后缀
        s = re.sub(r"[·•]\d+\s*薪", "", s)

        # 分割上下限
        parts = re.split(r"\s*[-~—到至]\s*", s, maxsplit=1)
        if len(parts) != 2:
            # 可能是单值如 "8千/月"
            single = self._cn_salary_to_int(parts[0].strip()) if parts else None
            return single, single, unit

        left = parts[0].strip()
        right = parts[1].strip()

        # 若右侧无单位但左侧有千/万标识，右侧应继承左侧单位
        # 例如 "8千-1.2万"：左侧明确千，右侧明确万
        left_val = self._cn_salary_to_int(left)
        right_val = self._cn_salary_to_int(right)

        return left_val, right_val, unit

    @staticmethod
    def _cn_salary_to_int(val: str) -> Optional[int]:
        """将中文薪资数值转为整数元。

        支持的格式：
        - "8千"  -> 8000
        - "1.2万" -> 12000
        - "8000"  -> 8000
        - "10K" / "10k" -> 10000
        - "1w" / "1W"   -> 10000

        Args:
            val: 薪资字符串片段。

        Returns:
            整数薪资值；解析失败返回 None。
        """
        if not val:
            return None
        val = val.strip().replace(",", "").replace("，", "")

        try:
            if "万" in val:
                return int(float(val.replace("万", "")) * 10_000)
            if "千" in val:
                return int(float(val.replace("千", "")) * 1_000)
            if "百" in val:
                return int(float(val.replace("百", "")) * 100)
            if "元" in val:
                return int(float(val.replace("元", "")))
            if val.lower().endswith("w"):
                return int(float(val[:-1]) * 10_000)
            if val.lower().endswith("k"):
                return int(float(val[:-1]) * 1_000)
            return int(float(val))
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_info_line(info_text: str) -> tuple[str, str, str]:
        """解析智联招聘职位基础信息行。

        智联信息行示例：
        "北京 朝阳区  |  3-5年  |  本科"
        "北京-朝阳区  3-5年  本科  招5人"
        "北京 | 经验不限 | 本科及以上"

        Args:
            info_text: 原始信息文本。

        Returns:
            (location, experience, education) 三元组。
        """
        if not info_text:
            return "", "", ""

        # 按常见分隔符拆分
        parts = re.split(r"\s{2,}|\s?\|\s?|\s{2,}", info_text.strip())
        parts = [p.strip() for p in parts if p.strip()]

        location = ""
        experience = ""
        education = ""

        for part in parts:
            # 跳过人数信息（如 "招5人"）
            if re.match(r"招\d+人", part):
                continue
            # 经验
            if any(kw in part for kw in ["年", "经验", "应届", "在校"]):
                experience = part
            # 学历
            elif any(kw in part for kw in ["本科", "硕士", "博士", "大专", "高中", "中专", "学历"]):
                education = part
            # 其余当作地点
            elif not location and not re.match(r"^\d", part):
                location = part

        # 如果仍未识别出地点，取第一个非数字开头的部分
        if not location:
            for part in parts:
                if not re.match(r"^\d", part) and not any(
                    kw in part for kw in ["年", "经验", "本科", "硕士", "博士", "大专"]
                ):
                    location = part
                    break

        return location, experience, education

    @staticmethod
    def _extract_city(location: str) -> Optional[str]:
        """从位置信息中提取城市名称。

        Args:
            location: 位置文本，如"北京-朝阳区"。

        Returns:
            城市名称或 None。
        """
        if not location:
            return None
        return location.split("-")[0].split(" ")[0].split("|")[0].strip() or None

    @staticmethod
    def _extract_district(location: str) -> Optional[str]:
        """从位置信息中提取区/县名称。

        Args:
            location: 位置文本。

        Returns:
            区/县名称或 None。
        """
        if not location or "-" not in location:
            return None
        parts = location.split("-", 1)
        if len(parts) > 1:
            return parts[1].split("|")[0].strip() or None
        return None

    @staticmethod
    def _extract_job_id(href: str) -> str:
        """从职位链接提取智联职位 ID。

        智联 URL 格式如：
        - /job_detail/CC1234567890J1234567890.html
        - https://jobs.zhaopin.com/CC1234567890J1234567890.htm

        Args:
            href: 职位链接。

        Returns:
            职位 ID 字符串。
        """
        if not href:
            return ""
        patterns = [
            r"/job_detail/([A-Za-z0-9]+)",
            r"jobs\.zhaopin\.com/([A-Za-z0-9]+)",
        ]
        for pattern in patterns:
            m = re.search(pattern, href)
            if m:
                return m.group(1)
        return href

    # =======================================================================
    # 私有方法 —— 页面文本提取工具
    # =======================================================================

    async def _safe_text(self, page: Page, *selectors: str) -> str:
        """安全获取页面文本 —— 按多个备选选择器依次尝试。

        Args:
            page: Playwright Page。
            selectors: 备选 CSS 选择器列表。

        Returns:
            首个成功匹配元素的 inner_text，均失败返回 ""。
        """
        for sel in selectors:
            try:
                el = await page.wait_for_selector(sel, timeout=3_000)
                if el:
                    text = await el.inner_text()
                    return text.strip()
            except Exception:
                continue
        return ""

    async def _safe_texts(self, page: Page, *selectors: str) -> list[str]:
        """安全获取页面中所有匹配元素的文本列表。

        Args:
            page: Playwright Page。
            selectors: 备选 CSS 选择器列表。

        Returns:
            文本列表，均失败返回空列表。
        """
        for sel in selectors:
            try:
                els = await page.query_selector_all(sel)
                if els:
                    return [(await el.inner_text()).strip() for el in els]
            except Exception:
                continue
        return []

    @staticmethod
    def _clean_html(text: str) -> str:
        """清洗 HTML 标签和常见转义字符。

        Args:
            text: 含 HTML 的原始文本。

        Returns:
            清洗后的纯文本。
        """
        if not text:
            return ""
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", "", text)
        text = text.replace("&nbsp;", " ")
        text = text.replace("&amp;", "&")
        text = text.replace("&lt;", "<")
        text = text.replace("&gt;", ">")
        text = text.replace("&quot;", '"')
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def _split_duties_requirements(
        description: str,
    ) -> tuple[Optional[str], Optional[str]]:
        """从职位描述文本中拆分岗位职责和任职要求。

        匹配常见标题模式：
        - 【岗位职责】/ 岗位职责：
        - 【任职要求】/ 任职要求：
        - Responsibilities / Requirements

        Args:
            description: 清洗后的职位描述全文。

        Returns:
            (responsibilities, requirements) 元组。
        """
        if not description:
            return None, None

        duties = None
        reqs = None

        # 中文标题模式
        duties_patterns = [
            r"【岗位职责】(.*?)(?=【|$)",
            r"岗位职责[：:]\s*(.*?)(?=\n\s*(?:【|任职|岗位要求|$))",
            r"工作职责[：:]\s*(.*?)(?=\n\s*(?:【|任职|岗位要求|$))",
            r"职位描述[：:]\s*(.*?)(?=\n\s*(?:【|任职|岗位要求|$))",
        ]
        reqs_patterns = [
            r"【任职要求】(.*?)(?=【|$)",
            r"任职要求[：:]\s*(.*?)(?=\n\s*(?:【|岗位职责|福利|$))",
            r"任职资格[：:]\s*(.*?)(?=\n\s*(?:【|岗位职责|福利|$))",
            r"岗位要求[：:]\s*(.*?)(?=\n\s*(?:【|岗位职责|福利|$))",
            r"职位要求[：:]\s*(.*?)(?=\n\s*(?:【|岗位职责|福利|$))",
        ]

        for pattern in duties_patterns:
            m = re.search(pattern, description, re.DOTALL)
            if m:
                duties = m.group(1).strip()
                break

        for pattern in reqs_patterns:
            m = re.search(pattern, description, re.DOTALL)
            if m:
                reqs = m.group(1).strip()
                break

        # 若未匹配到结构化标题，尝试英文模式
        if not duties:
            m = re.search(
                r"(?:Responsibilities|Job\s+Description)[：:]\s*(.+?)(?=\n\s*(?:Requirements|Qualifications|$))",
                description,
                re.DOTALL | re.IGNORECASE,
            )
            if m:
                duties = m.group(1).strip()

        if not reqs:
            m = re.search(
                r"(?:Requirements|Qualifications)[：:]\s*(.+?)(?=\n\s*(?:Responsibilities|Benefits|$))",
                description,
                re.DOTALL | re.IGNORECASE,
            )
            if m:
                reqs = m.group(1).strip()

        return duties, reqs

    # =======================================================================
    # 私有方法 —— 反爬 & 等待
    # =======================================================================

    async def _cool_down(self) -> None:
        """访问冷却等待 —— 降低同一 IP 高频访问触发的反爬风险。

        智联招聘对爬取频率较为敏感，页面间切换需增加额外间隔。
        """
        seconds = self._cool_down_seconds
        self.log.debug("冷却等待", seconds=seconds)
        await asyncio.sleep(seconds)

    async def _check_captcha(self, page: Page) -> bool:
        """检查当前页面是否出现验证码/人机验证。

        Args:
            page: Playwright Page。

        Returns:
            True 表示触发了验证码页面。
        """
        captcha_signs = [
            "验证码",
            "滑块验证",
            "请完成安全验证",
            "人机验证",
            "captcha",
            "geetest",
            "请点击",
            "拖动下方滑块",
            "请输入验证码",
        ]
        try:
            body_text = await page.inner_text("body")
            return any(sign in body_text for sign in captcha_signs)
        except Exception:
            return False

    # =======================================================================
    # 私有方法 —— 详情占位
    # =======================================================================

    def _empty_detail(self, job_id: str, url: str) -> dict[str, Any]:
        """返回空的职位详情占位字典。

        Args:
            job_id: 职位 ID。
            url: 详情页 URL。

        Returns:
            仅有 platform / platform_id / url 的详情字典。
        """
        return {
            "platform": self.platform_name,
            "platform_id": job_id,
            "title": "",
            "company": "",
            "salary_min": None,
            "salary_max": None,
            "salary_unit": "monthly",
            "location": "",
            "city": None,
            "district": None,
            "experience_required": None,
            "education_required": None,
            "job_type": "fulltime",
            "tags": [],
            "description_raw": "",
            "description_clean": None,
            "responsibilities": None,
            "requirements": None,
            "company_size": None,
            "company_industry": None,
            "company_description": None,
            "posted_at": None,
            "url": url,
        }

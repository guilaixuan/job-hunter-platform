"""
数据清洗管道

使用 DeepSeek AI 从原始岗位描述中提取结构化字段，
涵盖字段映射、薪资解析、HTML 清洗、AI 结构化提取等环节。

提供两个核心类：
- ``JobDataCleaner``：单条岗位数据清洗器，负责字段映射、薪资解析、
  AI 结构化提取、描述清洗。
- ``DataCleaningPipeline``：批量清洗编排器，协调清洗、去重、入库全流程，
  跟踪统计信息（新增、更新、跳过、错误）。

用法::

    from src.infrastructure.pipeline.cleaner import JobDataCleaner

    cleaner = JobDataCleaner()
    cleaned = await cleaner.clean_job(raw_job, platform="boss")

    # 批量处理
    from src.infrastructure.pipeline.cleaner import DataCleaningPipeline

    pipeline = DataCleaningPipeline(db=session)
    stats = await pipeline.process_batch(raw_jobs, platform="zhilian")
"""

from __future__ import annotations

import asyncio
import html as html_mod
import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.deepseek_client import DeepSeekAPIError, deepseek_client

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 薪资解析：中文单位 → 倍数映射
_UNIT_MULTIPLIERS: dict[str, int] = {
    "万": 10_000,
    "千": 1_000,
    "百": 100,
    "元": 1,
    "k": 1_000,
    "w": 10_000,
}

# 面议关键词
_NEGOTIABLE_KEYWORDS: tuple[str, ...] = (
    "面议", "薪资面议", "薪资面谈", "待遇面议", "薪酬面议",
)

# 月工作日（日薪 → 月薪换算）
_WORK_DAYS_PER_MONTH: float = 21.75

# DeepSeek 提取提示词模板
_EXTRACTION_PROMPT_TEMPLATE: str = """你是一个数据提取助手。请从以下招聘岗位描述中提取结构化信息。

岗位名称：{title}
岗位描述：{description}

请提取以下字段并返回严格JSON（不要输出任何其他内容）：
{{
  "responsibilities": "岗位职责（简洁概括，200字以内）",
  "requirements": "任职要求（简洁概括，200字以内）",
  "benefits": ["福利1", "福利2"],
  "tags": ["标签1", "标签2", "标签3"],
  "experience_level": "初级/中级/高级/不限",
  "education_level": "大专/本科/硕士/博士/不限"
}}

注意：
- responsibilities 和 requirements 必须从描述中提炼，不要编造
- benefits 列出描述中明确提到的福利（如五险一金、双休、年终奖等），没有则返回空数组
- tags 提取岗位关键标签（如技术栈、行业领域、工作方式等）
- experience_level 根据描述中经验要求判断，没有明确要求则为"不限"
- education_level 根据描述中学历要求判断，没有明确要求则为"不限"
- 只返回 JSON，不要输出任何解释、说明或 markdown 标记"""

# AI 提取超时（秒）
_AI_EXTRACTION_TIMEOUT: float = 30.0

# AI 提取的 max_tokens
_AI_EXTRACTION_MAX_TOKENS: int = 1024

# 描述清洗：HTML 标签正则
_HTML_TAG_RE: re.Pattern[str] = re.compile(r"<[^>]+>", re.DOTALL)
_BR_TAG_RE: re.Pattern[str] = re.compile(r"<br\s*/?>", re.IGNORECASE)
_MULTI_NEWLINE_RE: re.Pattern[str] = re.compile(r"\n{3,}")
_MULTI_SPACE_RE: re.Pattern[str] = re.compile(r"[ \t]{2,}")

# 平台字段映射表
# 键为标准化字段名，值为各平台对应的字段名列表（按优先级排列）
_PLATFORM_FIELD_MAP: dict[str, dict[str, list[str]]] = {
    "boss": {
        "platform_id": ["job_id", "platform_id", "id"],
        "title": ["title", "job_name", "name", "position_name"],
        "company": ["company", "company_name", "corp_name"],
        "salary_text": ["salary", "salary_text", "salary_desc"],
        "salary_min": ["salary_parsed_min", "salary_min"],
        "salary_max": ["salary_parsed_max", "salary_max"],
        "location": ["location", "work_address", "address", "job_area"],
        "city": ["city"],
        "district": ["district"],
        "experience_required": ["experience", "experience_required", "work_experience"],
        "education_required": ["education", "education_required", "degree"],
        "tags": ["tags", "job_tags", "welfare_tags"],
        "description_raw": ["description_raw", "description", "job_desc", "detail"],
        "responsibilities": ["responsibilities", "duties"],
        "requirements": ["requirements", "job_requirements"],
        "benefits": ["benefits", "welfare", "benefit_list"],
        "posted_at": ["posted_at", "publish_time", "create_time", "post_date"],
        "url": ["url", "detail_url", "link", "job_url"],
        "company_info": ["company_info", "company_detail"],
        "company_size": ["company_info.size", "company_size", "scale"],
        "company_industry": ["company_info.industry", "company_industry", "industry"],
    },
    "zhilian": {
        "platform_id": ["platform_id", "job_id", "id"],
        "title": ["title", "job_name", "name"],
        "company": ["company", "company_name"],
        "salary_text": ["salary", "salary_text"],
        "salary_min": ["salary_min"],
        "salary_max": ["salary_max"],
        "salary_unit": ["salary_unit"],
        "location": ["location", "work_address", "address"],
        "city": ["city"],
        "district": ["district"],
        "experience_required": ["experience_required", "experience"],
        "education_required": ["education_required", "education"],
        "tags": ["tags", "job_tags"],
        "description_raw": ["description_raw", "description"],
        "description_clean": ["description_clean"],
        "responsibilities": ["responsibilities"],
        "requirements": ["requirements"],
        "benefits": ["benefits", "welfare"],
        "posted_at": ["posted_at", "publish_time", "create_time"],
        "url": ["url", "detail_url", "link"],
        "company_size": ["company_size", "scale"],
        "company_industry": ["company_industry", "industry"],
        "company_description": ["company_description", "company_desc"],
    },
    "qiancheng": {
        "platform_id": ["platform_id", "job_id", "id", "jobid"],
        "title": ["title", "job_name", "positionname"],
        "company": ["company", "company_name", "companyname"],
        "salary_text": ["salary", "salary_text", "providesalary"],
        "location": ["location", "work_address", "workplace"],
        "experience_required": ["experience_required", "experience", "workyear"],
        "education_required": ["education_required", "education", "degreefrom"],
        "tags": ["tags", "job_tags", "jobwelf"],
        "description_raw": ["description_raw", "description", "job_detail"],
        "posted_at": ["posted_at", "publish_time", "issuedate"],
        "url": ["url", "detail_url", "link"],
        "company_size": ["company_size", "companysize"],
        "company_industry": ["company_industry", "companyind"],
    },
    "lagou": {
        "platform_id": ["platform_id", "job_id", "id", "positionId"],
        "title": ["title", "job_name", "positionName"],
        "company": ["company", "company_name", "companyFullName"],
        "salary_text": ["salary", "salary_text"],
        "location": ["location", "work_address", "city", "district"],
        "experience_required": ["experience_required", "experience", "workYear"],
        "education_required": ["education_required", "education", "education"],
        "tags": ["tags", "job_tags", "positionAdvantage", "labels"],
        "description_raw": ["description_raw", "description", "job_detail"],
        "posted_at": ["posted_at", "publish_time", "createTime"],
        "url": ["url", "detail_url", "link"],
        "company_size": ["company_size", "companySize"],
        "company_industry": ["company_industry", "industryField"],
    },
}


# ---------------------------------------------------------------------------
# JobDataCleaner — 单条岗位清洗器
# ---------------------------------------------------------------------------


class JobDataCleaner:
    """单条岗位数据清洗器。

    负责将爬虫产出的原始岗位字典转换为标准化的结构化数据，
    包括字段映射、薪资解析、AI 结构化提取、描述清洗四个步骤。

    Attributes:
        client: DeepSeek API 客户端实例，用于 AI 结构化提取。
    """

    def __init__(self) -> None:
        """初始化清洗器，绑定 DeepSeek 客户端单例。"""
        self.client = deepseek_client
        logger.info("JobDataCleaner 已初始化")

    # ------------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------------

    async def clean_job(self, raw_job: dict[str, Any], platform: str) -> dict[str, Any]:
        """清洗单条原始岗位数据，返回结构化字典。

        处理流程：
        1. 字段映射：将平台特有字段名映射为标准字段名。
        2. 薪资解析：解析中文薪资字符串为 (min, max) 整数（月薪）。
        3. AI 结构化提取：从描述中提取职责、要求、福利、标签。
        4. 描述清洗：去除 HTML 标签，规范化空白字符。
        5. 补充元数据：添加 fetched_at、updated_at 等时间戳。

        Args:
            raw_job: 爬虫产出的原始岗位字典，字段名因平台而异。
            platform: 招聘平台标识（boss / zhilian / qiancheng / lagou 等）。

        Returns:
            标准化岗位字典，可直接用于创建 Job 领域实体。

        Raises:
            ValueError: 当 raw_job 缺少必要字段（title、platform_id）时抛出。
        """
        log = logger.bind(platform=platform)

        # 0. 前置校验
        if not raw_job:
            raise ValueError("raw_job 不能为空")

        # 1. 字段映射
        mapped: dict[str, Any] = self._map_fields(raw_job, platform)
        log.debug("字段映射完成", field_count=len(mapped))

        # 前置校验：必须包含标题
        if not mapped.get("title"):
            raise ValueError(
                f"岗位数据缺少标题字段，platform={platform}，"
                f"available_keys={list(raw_job.keys())[:10]}"
            )

        # 2. 薪资解析
        salary_text: Optional[str] = mapped.pop("salary_text", None)
        if salary_text:
            min_salary, max_salary = self._parse_salary(salary_text)
            if mapped.get("salary_min") is None:
                mapped["salary_min"] = min_salary
            if mapped.get("salary_max") is None:
                mapped["salary_max"] = max_salary
            log.debug(
                "薪资解析完成",
                raw=salary_text,
                min=min_salary,
                max=max_salary,
            )

        # 确保 salary_unit 有默认值
        mapped.setdefault("salary_unit", "monthly")

        # 3. 描述清洗
        description_raw: str = mapped.get("description_raw", "") or ""
        if description_raw:
            mapped["description_clean"] = self._clean_description(description_raw)

        # 4. AI 结构化提取（仅当有描述文本时）
        title: str = mapped.get("title", "")
        description_for_ai: str = mapped.get("description_clean") or description_raw
        if description_for_ai and title:
            try:
                extracted: dict[str, Any] = await asyncio.wait_for(
                    self._extract_structured_fields(description_for_ai, title),
                    timeout=_AI_EXTRACTION_TIMEOUT,
                )

                # 合并提取结果（不覆盖已有非空值）
                if extracted.get("responsibilities") and not mapped.get("responsibilities"):
                    mapped["responsibilities"] = extracted["responsibilities"]
                if extracted.get("requirements") and not mapped.get("requirements"):
                    mapped["requirements"] = extracted["requirements"]
                if extracted.get("benefits"):
                    existing_benefits: list[str] = mapped.get("benefits") or []
                    mapped["benefits"] = existing_benefits + [
                        b for b in extracted["benefits"] if b not in existing_benefits
                    ]
                if extracted.get("tags"):
                    existing_tags: list[str] = mapped.get("tags") or []
                    mapped["tags"] = existing_tags + [
                        t for t in extracted["tags"] if t not in existing_tags
                    ]
                if extracted.get("experience_level") and not mapped.get("experience_level"):
                    mapped["experience_level"] = extracted["experience_level"]
                if extracted.get("education_level") and not mapped.get("education_level"):
                    mapped["education_level"] = extracted["education_level"]

                log.debug("AI 结构化提取完成", extracted_keys=list(extracted.keys()))

            except asyncio.TimeoutError:
                log.warning(
                    "AI 结构化提取超时",
                    timeout_s=_AI_EXTRACTION_TIMEOUT,
                    title=title[:50],
                )
            except DeepSeekAPIError as exc:
                log.error(
                    "AI 结构化提取 API 错误",
                    status_code=exc.status_code,
                    error=exc.message,
                )
            except Exception:
                log.exception("AI 结构化提取未知异常")

        # 5. 补充元数据
        now: datetime = datetime.now(timezone.utc)
        mapped.setdefault("fetched_at", now)
        mapped.setdefault("updated_at", now)
        mapped.setdefault("platform", platform)
        mapped.setdefault("is_active", True)
        mapped.setdefault("is_verified", False)
        mapped.setdefault("tags", [])
        mapped.setdefault("benefits", [])
        mapped.setdefault("job_type", "fulltime")

        log.info("岗位清洗完成", title=mapped.get("title", "")[:50])
        return mapped

    # ------------------------------------------------------------------
    # AI 结构化提取
    # ------------------------------------------------------------------

    async def _extract_structured_fields(
        self,
        description: str,
        title: str,
    ) -> dict[str, Any]:
        """调用 DeepSeek AI 从岗位描述中提取结构化字段。

        向 DeepSeek 发送中文提示词，要求返回严格 JSON 格式的结构化数据。
        对返回结果进行 JSON 解析和字段校验，解析失败时返回空字典。

        Args:
            description: 岗位描述文本（已清洗）。
            title: 岗位名称/标题。

        Returns:
            包含 responsibilities、requirements、benefits、tags、
            experience_level、education_level 的字典。
            解析失败时返回空字典。
        """
        # 截断过长描述（控制 token 消耗）
        desc_truncated: str = description[:3000] if len(description) > 3000 else description
        title_truncated: str = title[:200] if len(title) > 200 else title

        prompt: str = _EXTRACTION_PROMPT_TEMPLATE.format(
            title=title_truncated,
            description=desc_truncated,
        )

        logger.debug(
            "发送 AI 提取请求",
            title=title_truncated[:50],
            desc_len=len(desc_truncated),
        )

        try:
            response: dict[str, Any] = await self.client.chat(
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个精确的数据提取助手。只返回 JSON，不输出任何其他内容。",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,  # 低温度以获得更确定性的输出
                max_tokens=_AI_EXTRACTION_MAX_TOKENS,
            )

            # 提取助手回复文本
            choices: list[dict[str, Any]] = response.get("choices", [])
            if not choices:
                logger.warning("AI 提取响应中无 choices")
                return {}

            content: str = choices[0].get("message", {}).get("content", "")
            if not content:
                logger.warning("AI 提取响应中无 content")
                return {}

            # 尝试解析 JSON（处理可能的 markdown 代码块包裹）
            parsed: dict[str, Any] = self._parse_json_response(content)

            # 类型校验与规范化
            result: dict[str, Any] = {}
            for key in (
                "responsibilities",
                "requirements",
                "experience_level",
                "education_level",
            ):
                val = parsed.get(key)
                if isinstance(val, str) and val.strip():
                    result[key] = val.strip()

            for key in ("benefits", "tags"):
                val = parsed.get(key)
                if isinstance(val, list):
                    result[key] = [
                        str(item).strip()
                        for item in val
                        if item and str(item).strip()
                    ]
                elif isinstance(val, str) and val.strip():
                    result[key] = [val.strip()]

            logger.debug(
                "AI 提取响应解析成功",
                fields=list(result.keys()),
                usage=response.get("usage"),
            )
            return result

        except DeepSeekAPIError:
            raise
        except json.JSONDecodeError as exc:
            logger.warning("AI 提取响应 JSON 解析失败", error=str(exc))
            return {}
        except Exception as exc:
            logger.error("AI 提取请求异常", error=str(exc))
            return {}

    # ------------------------------------------------------------------
    # 薪资解析
    # ------------------------------------------------------------------

    def _parse_salary(self, salary_str: str) -> tuple[Optional[int], Optional[int]]:
        """解析各种中文薪资格式，返回月薪 (min, max) 元组。

        支持的格式：
        - ``"15K-25K"`` → (15000, 25000)
        - ``"8千-1.2万/月"`` → (8000, 12000)
        - ``"面议"`` → (None, None)
        - ``"200-300元/天"`` → (4350, 6525)  按 21.75 工作日换算
        - ``"15K-25K·13薪"`` → (15000, 25000)  忽略年终奖后缀
        - ``"1万-1.5万/月"`` → (10000, 15000)
        - ``"8000-12000"`` → (8000, 12000)  纯数字
        - ``"8K以上"`` → (8000, None)  仅下限
        - ``"15K"`` → (15000, 15000)  单一值
        - ``"20-30万/年"`` → (16667, 25000)  年薪换算为月薪
        - ``"50-80元/时"`` → (8800, 14080)  时薪换算为月薪（按 176 小时/月）

        Args:
            salary_str: 原始薪资字符串，来自招聘平台。

        Returns:
            (min_monthly_yuan, max_monthly_yuan) 元组。
            面议或无法解析时均为 None。
        """
        if not salary_str or not isinstance(salary_str, str):
            return (None, None)

        s: str = salary_str.strip()

        # 面议检测
        for keyword in _NEGOTIABLE_KEYWORDS:
            if keyword in s:
                logger.debug("薪资为面议", raw=s)
                return (None, None)

        # 去除 ·13薪、·14薪、·15薪 等后缀
        s = re.sub(r"[·•]\s*\d+\s*薪", "", s)

        # 检测薪资单位
        unit: str = "monthly"
        if re.search(r"/[天日]", s):
            unit = "daily"
            s = re.sub(r"/[天日]", "", s)
        elif re.search(r"/[时小]时", s):
            unit = "hourly"
            s = re.sub(r"/[时小]时", "", s)
        elif re.search(r"[万wW]\s*/\s*年", s):
            unit = "yearly"
            s = re.sub(r"[万wW]\s*/\s*年", "万", s)
        elif re.search(r"/\s*年", s):
            unit = "yearly"
            s = re.sub(r"/\s*年", "", s)
        elif re.search(r"/\s*月", s):
            s = re.sub(r"/\s*月", "", s)

        # 提取数值范围
        # 模式 1："数字 单位 - 数字 单位"
        range_pattern: re.Pattern[str] = re.compile(
            r"([\d.]+)\s*([万千百元kKwW]?)\s*[-~—到至]\s*([\d.]+)\s*([万千百元kKwW]?)",
        )
        range_match: Optional[re.Match[str]] = range_pattern.search(s)

        if range_match:
            min_val: float = float(range_match.group(1))
            min_unit: str = range_match.group(2).lower() if range_match.group(2) else ""
            max_val: float = float(range_match.group(3))
            max_unit: str = range_match.group(4).lower() if range_match.group(4) else ""

            min_yuan: int = self._value_to_yuan(min_val, min_unit, s)
            max_yuan: int = self._value_to_yuan(max_val, max_unit or min_unit, s)

            # 根据薪资单位换算为月薪
            return self._convert_to_monthly(min_yuan, max_yuan, unit)

        # 模式 2："数字 单位 以上/起" 或单一值
        single_pattern: re.Pattern[str] = re.compile(
            r"([\d.]+)\s*([万千百元kKwW]?)",
        )
        single_match: Optional[re.Match[str]] = single_pattern.search(s)
        if single_match:
            val: float = float(single_match.group(1))
            val_unit: str = single_match.group(2).lower() if single_match.group(2) else ""
            yuan: int = self._value_to_yuan(val, val_unit, s)

            if any(kw in s for kw in ("以上", "起", "至少", "不低于")):
                return self._convert_to_monthly(yuan, None, unit)
            else:
                return self._convert_to_monthly(yuan, yuan, unit)

        # 无法解析
        logger.debug("无法解析薪资字符串", raw=salary_str)
        return (None, None)

    @staticmethod
    def _value_to_yuan(value: float, unit: str, full_str: str) -> int:
        """将带单位的数值转换为元。

        Args:
            value: 数值。
            unit: 单位标识（万/千/百/元/k/w）。
            full_str: 完整薪资字符串，用于上下文判断。

        Returns:
            转换后的元值（整数）。
        """
        if unit in _UNIT_MULTIPLIERS:
            return int(value * _UNIT_MULTIPLIERS[unit])

        # 无单位时根据上下文判断
        # 如果原始字符串中包含 K/k 标识
        if re.search(r"[Kk]", full_str, re.IGNORECASE):
            return int(value * 1_000)
        # 如果原始字符串中包含 万 标识
        if "万" in full_str:
            return int(value * 10_000)
        # 如果原始字符串中包含 千 标识
        if "千" in full_str:
            return int(value * 1_000)

        # 纯数字：值 < 200 大概率是 K 单位简写（如 "15-25" 表示 15K-25K）
        if value < 200:
            return int(value * 1_000)

        return int(value)

    @staticmethod
    def _convert_to_monthly(
        min_val: int,
        max_val: Optional[int],
        unit: str,
    ) -> tuple[Optional[int], Optional[int]]:
        """将薪资值统一换算为月薪。

        Args:
            min_val: 最低薪资（原始单位）。
            max_val: 最高薪资（原始单位），可为 None。
            unit: 原始单位（monthly / yearly / daily / hourly）。

        Returns:
            (min_monthly, max_monthly) 元组。
        """
        if unit == "yearly":
            min_monthly: int = int(min_val / 12)
            max_monthly: Optional[int] = int(max_val / 12) if max_val is not None else None
            return (min_monthly, max_monthly)

        if unit == "daily":
            min_monthly = int(min_val * _WORK_DAYS_PER_MONTH)
            max_monthly = int(max_val * _WORK_DAYS_PER_MONTH) if max_val is not None else None
            return (min_monthly, max_monthly)

        if unit == "hourly":
            # 按每月 22 工作日 × 8 小时 = 176 小时换算
            min_monthly = int(min_val * 176)
            max_monthly = int(max_val * 176) if max_val is not None else None
            return (min_monthly, max_monthly)

        # 月薪无需换算
        return (min_val, max_val)

    # ------------------------------------------------------------------
    # 字段映射
    # ------------------------------------------------------------------

    def _map_fields(self, raw: dict[str, Any], platform: str) -> dict[str, Any]:
        """将平台特有字段名映射为标准化字段名。

        根据平台标识查找对应的字段映射表，将原始字段名重命名为标准字段名。
        未在映射表中的字段原样保留，不会丢失数据。

        支持嵌套字段访问（以 ``.`` 分隔），如 ``company_info.size``
        会访问 ``raw["company_info"]["size"]``。

        Args:
            raw: 爬虫产出的原始字段字典。
            platform: 平台标识。

        Returns:
            字段名已标准化的字典。原始字段名不再出现。
        """
        if not raw:
            return {}

        field_map: dict[str, list[str]] = _PLATFORM_FIELD_MAP.get(
            platform,
            _PLATFORM_FIELD_MAP.get("boss", {}),
        )

        result: dict[str, Any] = {}

        # 需要映射的原始键集合（避免在 result 中重复出现）
        mapped_raw_keys: set[str] = set()

        for standard_name, source_names in field_map.items():
            for src in source_names:
                value: Any = None
                raw_key: str = src

                # 处理嵌套字段（如 "company_info.size"）
                if "." in src:
                    parts: list[str] = src.split(".")
                    current: Any = raw
                    for part in parts:
                        if isinstance(current, dict):
                            current = current.get(part)
                            raw_key = parts[0]  # 顶层键用于去重
                        else:
                            current = None
                            break
                    value = current
                else:
                    value = raw.get(src)

                if value is not None and value != "":
                    result[standard_name] = value
                    mapped_raw_keys.add(raw_key)
                    break

        # 保留未映射的字段（但排除已映射的顶层键）
        for key, value in raw.items():
            if key not in mapped_raw_keys and key not in result:
                result[key] = value

        logger.debug(
            "字段映射完成",
            platform=platform,
            original_fields=len(raw),
            mapped_fields=len(result),
        )
        return result

    # ------------------------------------------------------------------
    # 描述清洗
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_description(description: str) -> str:
        """清洗原始职位描述文本。

        处理步骤：
        1. HTML 实体解码（&nbsp; &amp; &lt; &gt; &quot; 等）。
        2. ``<br>`` 标签替换为换行符。
        3. 移除所有 HTML 标签。
        4. 合并多余空白字符。
        5. 合并多余连续换行。
        6. 去除首尾空白。

        Args:
            description: 原始描述文本，可能包含 HTML。

        Returns:
            清洗后的纯文本。
        """
        if not description:
            return ""

        # 1. HTML 实体解码
        text: str = html_mod.unescape(description)

        # 2. <br> → 换行
        text = _BR_TAG_RE.sub("\n", text)

        # 3. 移除 HTML 标签
        text = _HTML_TAG_RE.sub("", text)

        # 4. 合并多余空白字符（保留换行）
        text = _MULTI_SPACE_RE.sub(" ", text)

        # 5. 合并多余连续换行（最多保留两个连续换行）
        text = _MULTI_NEWLINE_RE.sub("\n\n", text)

        # 6. 去除每行首尾空白
        lines: list[str] = [line.strip() for line in text.split("\n")]
        text = "\n".join(lines)

        # 7. 去除首尾空白
        text = text.strip()

        return text

    # ------------------------------------------------------------------
    # JSON 响应解析
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_json_response(content: str) -> dict[str, Any]:
        """从 AI 响应文本中解析 JSON 对象。

        处理常见的 AI 输出格式：
        - 纯 JSON：``{"key": "value"}``
        - Markdown 代码块包裹：`` ```json {...} ``` ``
        - 带前缀/后缀文本：``这是结果：{"key": "value"}``

        Args:
            content: AI 返回的原始文本内容。

        Returns:
            解析后的字典。解析失败返回空字典。

        Raises:
            json.JSONDecodeError: JSON 格式无效时抛出。
        """
        if not content:
            return {}

        text: str = content.strip()

        # 尝试 1：移除 markdown 代码块标记
        code_block_pattern: re.Pattern[str] = re.compile(
            r"```(?:json)?\s*\n?(.*?)\n?```",
            re.DOTALL,
        )
        code_match: Optional[re.Match[str]] = code_block_pattern.search(text)
        if code_match:
            text = code_match.group(1).strip()

        # 尝试 2：从第一个 { 到最后一个 } 提取 JSON
        first_brace: int = text.find("{")
        last_brace: int = text.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            text = text[first_brace : last_brace + 1]

        # 解析 JSON
        try:
            result: Any = json.loads(text)
            if isinstance(result, dict):
                return result
            logger.warning("AI 返回的 JSON 不是对象类型", type=type(result).__name__)
            return {}
        except json.JSONDecodeError:
            # 尝试修复常见 JSON 错误
            fixed: Optional[str] = JobDataCleaner._try_fix_json(text)
            if fixed:
                try:
                    result = json.loads(fixed)
                    if isinstance(result, dict):
                        logger.debug("JSON 修复后解析成功")
                        return result
                except json.JSONDecodeError:
                    pass
            raise

    @staticmethod
    def _try_fix_json(text: str) -> Optional[str]:
        """尝试修复常见的 JSON 格式错误。

        修复项：
        - 单引号替换为双引号。
        - 尾部多余逗号移除。
        - 未加引号的键名补引号。
        - 中文引号替换为英文引号。

        Args:
            text: 可能有格式错误的 JSON 文本。

        Returns:
            修复后的文本，若无法修复则返回 None。
        """
        if not text:
            return None

        fixed: str = text

        # 中文引号 → 英文引号
        fixed = fixed.replace("“", '"').replace("”", '"')
        fixed = fixed.replace("‘", "'").replace("’", "'")

        # 单引号键/值 → 双引号（简单策略：替换所有外围单引号）
        # 仅当文本看上去像使用了单引号时才处理
        if '"' not in fixed and "'" in fixed:
            fixed = fixed.replace("'", '"')

        # 移除尾部逗号（在 } 或 ] 之前）
        fixed = re.sub(r",\s*([}\]])", r"\1", fixed)

        return fixed if fixed != text else None


# ---------------------------------------------------------------------------
# DataCleaningPipeline — 批量清洗编排器
# ---------------------------------------------------------------------------


class DataCleaningPipeline:
    """批量岗位数据清洗编排器。

    协调 JobDataCleaner 和 JobDeduplicator 完成从原始数据到入库的
    全流程处理，跟踪每批处理的统计数据（总数、新增、更新、跳过、错误）。

    Attributes:
        db: 异步数据库会话。
        cleaner: JobDataCleaner 实例。

    Usage::

        from sqlalchemy.ext.asyncio import AsyncSession

        async def run_pipeline(db: AsyncSession, raw_jobs: list[dict]):
            pipeline = DataCleaningPipeline(db)
            stats = await pipeline.process_batch(raw_jobs, platform="boss")
            print(f"新增 {stats['new']} 条，跳过 {stats['skipped']} 条")
    """

    # 批量入库的块大小
    _INSERT_CHUNK_SIZE: int = 50

    def __init__(self, db: AsyncSession) -> None:
        """初始化批量清洗编排器。

        Args:
            db: 异步 SQLAlchemy 会话，用于去重查询与数据入库。
        """
        self.db: AsyncSession = db
        self.cleaner: JobDataCleaner = JobDataCleaner()
        self._log: structlog.stdlib.BoundLogger = logger.bind(
            component="DataCleaningPipeline",
        )

    async def process_batch(
        self,
        raw_jobs: list[dict[str, Any]],
        platform: str,
    ) -> dict[str, Any]:
        """处理一批原始岗位数据。

        对每一条原始数据依次执行清洗、去重、入库操作，
        跟踪并返回处理统计信息。

        处理逻辑：
        - 清洗失败（抛出异常）→ 计入 errors，跳过入库。
        - 已存在（platform + platform_id 重复）→ 尝试更新，计入 updated。
        - 不存在 → 新增入库，计入 new。
        - 清洗后无 platform_id → 计入 skipped。

        Args:
            raw_jobs: 爬虫产出的原始岗位字典列表。
            platform: 招聘平台标识。

        Returns:
            统计字典：
            - total (int): 输入总数。
            - new (int): 新增入库数。
            - updated (int): 更新已有记录数。
            - skipped (int): 跳过数（缺少必要字段）。
            - errors (int): 处理异常数。
            - error_details (list[dict]): 异常详情列表。
            - elapsed_s (float): 处理耗时（秒）。
        """
        from src.infrastructure.pipeline.dedup import JobDeduplicator

        start_time: datetime = datetime.now(timezone.utc)
        deduplicator: JobDeduplicator = JobDeduplicator(self.db)

        stats: dict[str, Any] = {
            "total": len(raw_jobs),
            "new": 0,
            "updated": 0,
            "skipped": 0,
            "errors": 0,
            "error_details": [],
        }

        self._log.info(
            "开始批量清洗",
            platform=platform,
            total=len(raw_jobs),
        )

        # 收集待入库的清洗后数据
        to_insert: list[dict[str, Any]] = []
        to_update: list[dict[str, Any]] = []

        for idx, raw_job in enumerate(raw_jobs):
            job_log = self._log.bind(index=idx)

            try:
                # 步骤 1：清洗
                cleaned: dict[str, Any] = await self.cleaner.clean_job(
                    raw_job, platform
                )

                platform_id: Optional[str] = cleaned.get("platform_id")
                if not platform_id:
                    job_log.warning("清洗后缺少 platform_id，跳过")
                    stats["skipped"] += 1
                    continue

                # 步骤 2：去重检查
                is_dup: bool = await deduplicator.is_duplicate(platform, platform_id)
                if is_dup:
                    # 已存在 → 标记为更新
                    # 更新部分字段（描述、标签等可能变化的内容）
                    to_update.append(cleaned)
                    stats["updated"] += 1
                    job_log.debug("岗位已存在，标记为更新", platform_id=platform_id)
                else:
                    to_insert.append(cleaned)
                    stats["new"] += 1
                    job_log.debug("新岗位，标记为新增", platform_id=platform_id)

            except ValueError as exc:
                job_log.warning("岗位数据校验失败", error=str(exc))
                stats["skipped"] += 1
                stats["error_details"].append({
                    "index": idx,
                    "error": str(exc),
                    "type": "validation_error",
                    "title": raw_job.get("title", raw_job.get("job_name", "unknown")),
                })
            except Exception as exc:
                job_log.error("岗位处理异常", error=str(exc))
                stats["errors"] += 1
                stats["error_details"].append({
                    "index": idx,
                    "error": str(exc),
                    "type": type(exc).__name__,
                })

        # 步骤 3：批量入库
        if to_insert:
            await self._batch_insert(to_insert)
            self._log.info("批量新增完成", count=len(to_insert))

        if to_update:
            await self._batch_update(to_update, platform)
            self._log.info("批量更新完成", count=len(to_update))

        elapsed: float = (datetime.now(timezone.utc) - start_time).total_seconds()
        stats["elapsed_s"] = round(elapsed, 2)

        self._log.info(
            "批量清洗完成",
            platform=platform,
            total=stats["total"],
            new=stats["new"],
            updated=stats["updated"],
            skipped=stats["skipped"],
            errors=stats["errors"],
            elapsed_s=stats["elapsed_s"],
        )

        return stats

    # ------------------------------------------------------------------
    # 批量入库辅助
    # ------------------------------------------------------------------

    async def _batch_insert(self, jobs: list[dict[str, Any]]) -> None:
        """批量插入清洗后的岗位数据到数据库。

        使用分块插入以避免单次 INSERT 语句过大。
        表名根据领域实体约定为 ``job``（由 Job 类映射）。

        Args:
            jobs: 待插入的清洗后岗位字典列表。
        """
        if not jobs:
            return

        # 字段名列表（snake_case，对应 Job 实体和数据库列）
        columns: list[str] = [
            "platform", "platform_id", "title", "company",
            "salary_min", "salary_max", "salary_unit",
            "location", "city", "district",
            "experience_required", "education_required",
            "job_type", "tags", "benefits",
            "description_raw", "description_clean",
            "responsibilities", "requirements",
            "is_active", "is_verified",
            "posted_at", "fetched_at", "updated_at",
        ]

        col_identifiers: str = ", ".join(f'"{c}"' for c in columns)

        for chunk_start in range(0, len(jobs), self._INSERT_CHUNK_SIZE):
            chunk: list[dict[str, Any]] = jobs[chunk_start : chunk_start + self._INSERT_CHUNK_SIZE]

            # 构建 VALUES 子句
            value_rows: list[str] = []
            params: dict[str, Any] = {}

            for i, job in enumerate(chunk):
                placeholders: list[str] = []
                for col in columns:
                    param_name: str = f"{col}_{chunk_start + i}"
                    params[param_name] = job.get(col)
                    placeholders.append(f":{param_name}")
                value_rows.append(f"({', '.join(placeholders)})")

            values_clause: str = ",\n".join(value_rows)
            sql: str = (
                f'INSERT INTO "jobs" ({col_identifiers})\n'
                f"VALUES {values_clause}\n"
                f"ON CONFLICT (platform, platform_id) DO NOTHING"
            )

            try:
                await self.db.execute(text(sql), params)
                await self.db.commit()
                self._log.debug("分块插入完成", chunk_size=len(chunk))
            except Exception as exc:
                await self.db.rollback()
                self._log.error("分块插入失败", error=str(exc), chunk_size=len(chunk))
                raise

    async def _batch_update(
        self,
        jobs: list[dict[str, Any]],
        platform: str,
    ) -> None:
        """批量更新已存在岗位的可变字段。

        更新的字段包括：标题、薪资、标签、描述、职责、要求等
        可能在岗位刷新时变化的字段。platform + platform_id 作为定位条件。

        Args:
            jobs: 待更新的清洗后岗位字典列表。
            platform: 平台标识。
        """
        if not jobs:
            return

        update_columns: list[str] = [
            "title", "company",
            "salary_min", "salary_max", "salary_unit",
            "location", "city", "district",
            "experience_required", "education_required",
            "job_type", "tags", "benefits",
            "description_raw", "description_clean",
            "responsibilities", "requirements",
            "is_active", "posted_at", "updated_at",
        ]

        for job in jobs:
            platform_id: Optional[str] = job.get("platform_id")
            if not platform_id:
                continue

            set_clauses: list[str] = []
            params: dict[str, Any] = {
                "p_platform": platform,
                "p_platform_id": str(platform_id),
            }

            for col in update_columns:
                val = job.get(col)
                param_name: str = f"u_{col}"
                if val is not None:
                    set_clauses.append(f'"{col}" = :{param_name}')
                    params[param_name] = val
                else:
                    set_clauses.append(f'"{col}" = NULL')

            if not set_clauses:
                continue

            # 确保 updated_at 更新
            set_clauses.append('"updated_at" = NOW()')

            set_str: str = ",\n  ".join(set_clauses)
            sql: str = (
                f'UPDATE "jobs"\n'
                f"SET {set_str}\n"
                f'WHERE "platform" = :p_platform AND "platform_id" = :p_platform_id'
            )

            try:
                await self.db.execute(text(sql), params)
            except Exception as exc:
                self._log.error(
                    "单条更新失败",
                    platform=platform,
                    platform_id=platform_id,
                    error=str(exc),
                )
                continue

        try:
            await self.db.commit()
        except Exception as exc:
            await self.db.rollback()
            self._log.error("批量更新提交失败", error=str(exc))
            raise

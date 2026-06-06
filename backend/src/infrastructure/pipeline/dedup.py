"""
岗位去重逻辑

提供基于平台 ID 的精确去重、基于标题和公司名的模糊匹配去重，
以及批量去重过滤能力。支持 pgvector 余弦相似度（若嵌入向量可用）
和 LIKE 模糊查询两种相似度计算模式。

核心类：
- ``JobDeduplicator``：岗位去重器，封装精确去重、相似查找、批量过滤。

用法::

    from sqlalchemy.ext.asyncio import AsyncSession
    from src.infrastructure.pipeline.dedup import JobDeduplicator

    dedup = JobDeduplicator(db=session)

    # 精确去重
    exists: bool = await dedup.is_duplicate("boss", "abc123")

    # 模糊相似查找
    similar = await dedup.find_similar("前端开发工程师", "字节跳动")

    # 批量去重
    new_jobs = await dedup.deduplicate_batch(raw_jobs, "boss")
"""

from __future__ import annotations

import re
from typing import Any, Optional

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 相似度查询的默认返回上限
_DEFAULT_SIMILAR_LIMIT: int = 10

# LIKE 查询的相似度权重
_LIKE_TITLE_WEIGHT: float = 0.6   # 标题匹配权重
_LIKE_COMPANY_WEIGHT: float = 0.4  # 公司匹配权重

# 用于标题规范化的正则：去除括号及内容、特殊字符
_NORMALIZE_BRACKETS_RE: re.Pattern[str] = re.compile(r"[（(][^)）]*[)）]")
_NORMALIZE_SPECIAL_RE: re.Pattern[str] = re.compile(r"[·•\-\s]+")
_NORMALIZE_WHITESPACE_RE: re.Pattern[str] = re.compile(r"\s+")

# 停用词（标题/公司名中常见的无意义词，用于相似度计算时忽略）
_TITLE_STOP_WORDS: set[str] = {
    "招聘", "急招", "高薪", "诚聘", "诚招", "急聘",
    "五险一金", "双休", "周末双休", "年终奖",
}


# ---------------------------------------------------------------------------
# JobDeduplicator — 岗位去重器
# ---------------------------------------------------------------------------


class JobDeduplicator:
    """岗位去重器。

    提供两层去重能力：
    1. **精确去重**：通过 ``(platform, platform_id)`` 唯一键判断是否已入库。
    2. **模糊去重**：通过标题和公司名的文本相似度检测疑似重复岗位，
       支持 pgvector 余弦相似度（优先）和 LIKE 子串匹配（回退）。

    Attributes:
        db: 异步 SQLAlchemy 会话，用于执行去重查询。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化去重器。

        Args:
            db: 异步数据库会话，通过依赖注入传入。
        """
        self.db: AsyncSession = db
        self._log: structlog.stdlib.BoundLogger = logger.bind(
            component="JobDeduplicator",
        )

    # ------------------------------------------------------------------
    # 精确去重
    # ------------------------------------------------------------------

    async def is_duplicate(self, platform: str, platform_id: str) -> bool:
        """检查指定平台 ID 的岗位是否已存在于数据库。

        通过 ``(platform, platform_id)`` 唯一键进行精确匹配。
        这是最可靠、性能最好的去重方式，应在所有其他检查之前使用。

        Args:
            platform: 招聘平台标识（如 "boss"、"zhilian"）。
            platform_id: 平台上的岗位唯一 ID。

        Returns:
            True 表示该岗位已存在（重复），False 表示不存在（新岗位）。

        Raises:
            ValueError: 当 platform 或 platform_id 为空时抛出。
        """
        if not platform:
            raise ValueError("platform 不能为空")
        if not platform_id:
            raise ValueError("platform_id 不能为空")

        try:
            result = await self.db.execute(
                text(
                    'SELECT 1 FROM "jobs" '
                    'WHERE "platform" = :platform AND "platform_id" = :platform_id '
                    "LIMIT 1"
                ),
                {"platform": platform, "platform_id": str(platform_id)},
            )
            row = result.fetchone()
            is_dup: bool = row is not None

            self._log.debug(
                "精确去重检查",
                platform=platform,
                platform_id=platform_id,
                is_duplicate=is_dup,
            )
            return is_dup

        except Exception as exc:
            self._log.error(
                "精确去重查询失败",
                platform=platform,
                platform_id=platform_id,
                error=str(exc),
            )
            # 查询失败时保守处理：不视为重复，避免丢失数据
            return False

    # ------------------------------------------------------------------
    # 模糊相似查找
    # ------------------------------------------------------------------

    async def find_similar(
        self,
        title: str,
        company: str,
        threshold: float = 0.85,
    ) -> list[dict[str, Any]]:
        """查找与给定标题和公司名相似的历史岗位。

        支持两种查询策略：

        1. **pgvector 余弦相似度**（优先）：
           如果 ``job`` 表存在 ``title_embedding`` 列且不为空，
           使用 pgvector 的 ``cosine_distance`` 计算语义相似度。

        2. **LIKE 模糊匹配**（回退）：
           当 pgvector 不可用或嵌入向量为空时，使用 SQL LIKE
           子串匹配结合 Jaccard 系数估算文本相似度。

        相似度达到 ``threshold`` 以上（默认 0.85）的岗位才会被返回，
        按相似度降序排列。

        Args:
            title: 岗位标题。
            company: 公司名称。
            threshold: 相似度阈值，范围 [0, 1]，默认 0.85。

        Returns:
            相似岗位字典列表，每项包含 id、title、company、platform、
            platform_id、similarity 字段。按 similarity 降序排列。

        Raises:
            ValueError: 当 title 和 company 均为空时抛出。
        """
        if not title and not company:
            raise ValueError("title 和 company 不能同时为空")

        # 预处理
        title_normalized: str = self._normalize_text(title)
        company_normalized: str = self._normalize_text(company)

        # 策略 1：尝试 pgvector 余弦相似度
        try:
            pgvector_results: Optional[list[dict[str, Any]]] = (
                await self._find_similar_by_pgvector(
                    title, company, threshold
                )
            )
            if pgvector_results is not None:
                self._log.debug(
                    "pgvector 相似度查询完成",
                    title=title[:50],
                    company=company[:30],
                    result_count=len(pgvector_results),
                )
                return pgvector_results
        except Exception as exc:
            self._log.debug(
                "pgvector 相似度查询不可用，回退到 LIKE 查询",
                error=str(exc),
            )

        # 策略 2：回退到 LIKE 模糊匹配
        like_results: list[dict[str, Any]] = await self._find_similar_by_like(
            title_normalized, company_normalized, title, company, threshold
        )

        self._log.debug(
            "LIKE 相似度查询完成",
            title=title[:50],
            company=company[:30],
            result_count=len(like_results),
        )
        return like_results

    async def _find_similar_by_pgvector(
        self,
        title: str,
        company: str,
        threshold: float,
    ) -> Optional[list[dict[str, Any]]]:
        """使用 pgvector 扩展进行余弦相似度查询。

        先检查 title_embedding 列是否存在且有数据，
        然后生成查询标题的嵌入向量并与已有向量计算相似度。

        Args:
            title: 原始岗位标题。
            company: 公司名称（用于二次过滤）。
            threshold: 相似度阈值。

        Returns:
            相似岗位列表；pgvector 不可用时返回 None。
        """
        # 检查 title_embedding 列是否存在
        check_result = await self.db.execute(
            text(
                "SELECT EXISTS ("
                "  SELECT 1 FROM information_schema.columns "
                "  WHERE table_name = 'job' AND column_name = 'title_embedding'"
                ") AS has_column"
            )
        )
        has_column: bool = bool(check_result.scalar())

        if not has_column:
            self._log.debug("job 表无 title_embedding 列，跳过 pgvector 查询")
            return None

        # 检查是否有带嵌入向量的记录
        count_result = await self.db.execute(
            text('SELECT COUNT(*) FROM "jobs" WHERE "title_embedding" IS NOT NULL')
        )
        embedding_count: int = count_result.scalar() or 0
        if embedding_count == 0:
            self._log.debug("job 表中无有效嵌入向量，跳过 pgvector 查询")
            return None

        # 生成查询文本的嵌入向量
        # 使用 DeepSeek 嵌入 API（或任何可用的嵌入服务）
        query_embedding: Optional[list[float]] = await self._generate_embedding(title)
        if query_embedding is None:
            self._log.debug("无法生成查询嵌入向量，回退到 LIKE 查询")
            return None

        # pgvector 余弦相似度查询
        # cosine_distance 返回值范围 [0, 2]，0 表示完全相同
        # 转换为相似度：similarity = 1 - cosine_distance / 2
        distance_threshold: float = 2.0 * (1.0 - threshold)

        try:
            result = await self.db.execute(
                text(
                    'SELECT '
                    '  "id", "platform", "platform_id", "title", "company", '
                    '  "location", "salary_min", "salary_max", '
                    '  1.0 - (cosine_distance("title_embedding", :embedding) / 2.0) '
                    '    AS "similarity" '
                    'FROM "jobs" '
                    'WHERE "title_embedding" IS NOT NULL '
                    '  AND cosine_distance("title_embedding", :embedding) <= :distance_threshold '
                    'ORDER BY "similarity" DESC '
                    'LIMIT :limit'
                ),
                {
                    "embedding": query_embedding,
                    "distance_threshold": distance_threshold,
                    "limit": _DEFAULT_SIMILAR_LIMIT,
                },
            )

            rows = result.fetchall()
            if not rows:
                return []

            similar_jobs: list[dict[str, Any]] = []
            for row in rows:
                row_dict: dict[str, Any] = dict(row._mapping)
                row_similarity: float = float(row_dict.get("similarity", 0))

                # 公司名不匹配时降低相似度
                if company and company.strip():
                    row_company: str = str(row_dict.get("company", "") or "")
                    company_sim: float = self._text_similarity(
                        self._normalize_text(company),
                        self._normalize_text(row_company),
                    )
                    # 加权综合相似度
                    row_similarity = row_similarity * 0.7 + company_sim * 0.3

                if row_similarity >= threshold:
                    row_dict["similarity"] = round(row_similarity, 4)
                    similar_jobs.append(row_dict)

            return similar_jobs

        except Exception as exc:
            self._log.warning("pgvector 查询执行失败", error=str(exc))
            return None

    async def _find_similar_by_like(
        self,
        title_normalized: str,
        company_normalized: str,
        title_original: str,
        company_original: str,
        threshold: float,
    ) -> list[dict[str, Any]]:
        """使用 SQL LIKE 模糊匹配查找相似岗位。

        对标题做多段 LIKE 匹配（完整匹配、去除括号后匹配、
        关键词匹配），对公司名做 LIKE 匹配，加权计算相似度。

        Args:
            title_normalized: 规范化后的标题。
            company_normalized: 规范化后的公司名。
            title_original: 原始标题。
            company_original: 原始公司名。
            threshold: 相似度阈值。

        Returns:
            相似岗位列表，按 similarity 降序排列。
        """
        # 提取标题中的关键词（去除停用词）
        title_keywords: list[str] = self._extract_keywords(title_normalized)

        if not title_keywords and not company_normalized:
            return []

        # 构建 OR 条件：多个 LIKE 子句
        conditions: list[str] = []
        params: dict[str, Any] = {}

        # 标题完整匹配
        if title_normalized:
            conditions.append('"title" ILIKE :title_full')
            params["title_full"] = f"%{title_normalized}%"

        # 标题核心词匹配（去除括号后的内容）
        title_core: str = _NORMALIZE_BRACKETS_RE.sub("", title_original).strip()
        if title_core and title_core != title_original:
            title_core_norm: str = self._normalize_text(title_core)
            if title_core_norm and title_core_norm != title_normalized:
                conditions.append('"title" ILIKE :title_core')
                params["title_core"] = f"%{title_core_norm}%"

        # 标题关键词匹配（取前 3 个最有区分度的词）
        for i, kw in enumerate(title_keywords[:3]):
            if len(kw) >= 2:  # 忽略单字关键词
                param_name: str = f"kw_{i}"
                conditions.append(f'"title" ILIKE :{param_name}')
                params[param_name] = f"%{kw}%"

        # 公司名匹配
        if company_normalized:
            conditions.append('"company" ILIKE :company')
            params["company"] = f"%{company_normalized}%"

        if not conditions:
            return []

        where_clause: str = " OR ".join(conditions)

        try:
            result = await self.db.execute(
                text(
                    f'SELECT '
                    f'  "id", "platform", "platform_id", "title", "company", '
                    f'  "location", "salary_min", "salary_max" '
                    f'FROM "jobs" '
                    f'WHERE {where_clause} '
                    f'LIMIT :limit'
                ),
                {**params, "limit": _DEFAULT_SIMILAR_LIMIT * 3},
            )

            rows = result.fetchall()
            if not rows:
                return []

            # 计算相似度并过滤
            similar_jobs: list[dict[str, Any]] = []
            for row in rows:
                row_dict: dict[str, Any] = dict(row._mapping)
                row_title: str = str(row_dict.get("title", "") or "")
                row_company: str = str(row_dict.get("company", "") or "")

                # 计算标题相似度
                title_sim: float = self._text_similarity(
                    title_normalized,
                    self._normalize_text(row_title),
                )
                # 计算公司名相似度
                company_sim: float = self._text_similarity(
                    company_normalized,
                    self._normalize_text(row_company),
                )

                # 加权综合相似度
                similarity: float = (
                    title_sim * _LIKE_TITLE_WEIGHT
                    + company_sim * _LIKE_COMPANY_WEIGHT
                )

                if similarity >= threshold:
                    row_dict["similarity"] = round(similarity, 4)
                    similar_jobs.append(row_dict)

            # 按相似度降序排列
            similar_jobs.sort(key=lambda x: x.get("similarity", 0), reverse=True)

            return similar_jobs[: _DEFAULT_SIMILAR_LIMIT]

        except Exception as exc:
            self._log.error("LIKE 相似度查询失败", error=str(exc))
            return []

    # ------------------------------------------------------------------
    # 批量去重
    # ------------------------------------------------------------------

    async def deduplicate_batch(
        self,
        jobs: list[dict[str, Any]],
        platform: str,
    ) -> list[dict[str, Any]]:
        """从一批岗位中过滤掉已存在的重复项。

        处理逻辑：
        1. 提取所有 ``platform_id``，一次查询数据库中已存在的集合。
        2. 过滤掉已存在的岗位。
        3. 对剩余岗位进行模糊相似检查，标记高度相似的疑似重复项。
        4. 返回去重后的新岗位列表（保留模糊检查结果作为元数据）。

        Args:
            jobs: 待去重的岗位字典列表，每项至少包含 platform_id 和 title。
            platform: 招聘平台标识。

        Returns:
            去重后的岗位列表，每项会追加 ``_dedup`` 元数据字段：
            - ``_dedup.exact_dup`` (bool): 是否为精确重复（已被过滤，不会出现）。
            - ``_dedup.has_similar`` (bool): 是否存在高度相似的历史岗位。
            - ``_dedup.similar_jobs`` (list[dict]): 相似岗位摘要列表。

        Raises:
            ValueError: 当 platform 为空时抛出。
        """
        if not platform:
            raise ValueError("platform 不能为空")
        if not jobs:
            return []

        self._log.info(
            "开始批量去重",
            platform=platform,
            job_count=len(jobs),
        )

        # 步骤 1：精确去重 —— 一次查询获取所有已存在的 platform_id
        platform_ids: list[str] = [
            str(j.get("platform_id", ""))
            for j in jobs
            if j.get("platform_id")
        ]

        existing_ids: set[str] = set()
        if platform_ids:
            try:
                # 分批查询以避免 IN 子句过长
                chunk_size: int = 500
                for i in range(0, len(platform_ids), chunk_size):
                    chunk: list[str] = platform_ids[i : i + chunk_size]
                    placeholders: str = ", ".join(
                        f":id_{j}" for j in range(len(chunk))
                    )
                    params: dict[str, str] = {
                        f"id_{j}": chunk[j] for j in range(len(chunk))
                    }
                    params["platform"] = platform

                    result = await self.db.execute(
                        text(
                            f'SELECT "platform_id" FROM "jobs" '
                            f'WHERE "platform" = :platform '
                            f'AND "platform_id" IN ({placeholders})'
                        ),
                        params,
                    )
                    for row in result.fetchall():
                        existing_ids.add(str(row[0]))

                self._log.debug(
                    "精确去重查询完成",
                    checked=len(platform_ids),
                    found_existing=len(existing_ids),
                )
            except Exception as exc:
                self._log.error("批量精确去重查询失败", error=str(exc))
                # 查询失败时保守处理：返回全部岗位，避免数据丢失
                return jobs

        # 步骤 2：过滤精确重复
        deduped: list[dict[str, Any]] = []
        exact_dup_count: int = 0

        for job in jobs:
            pid: str = str(job.get("platform_id", ""))
            if pid and pid in existing_ids:
                exact_dup_count += 1
                continue
            # 追加去重元数据
            job["_dedup"] = {
                "exact_dup": False,
                "has_similar": False,
                "similar_jobs": [],
            }
            deduped.append(job)

        self._log.debug(
            "精确去重过滤完成",
            removed=exact_dup_count,
            remaining=len(deduped),
        )

        # 步骤 3：模糊相似检查（仅对剩余岗位）
        if deduped:
            similar_checked: int = 0
            similar_found: int = 0

            for job in deduped:
                title: str = str(job.get("title", "") or "")
                company: str = str(job.get("company", "") or "")

                if not title:
                    continue

                try:
                    similar = await self.find_similar(title, company)
                    if similar:
                        job["_dedup"]["has_similar"] = True
                        job["_dedup"]["similar_jobs"] = [
                            {
                                "id": s.get("id"),
                                "platform": s.get("platform"),
                                "platform_id": s.get("platform_id"),
                                "title": s.get("title"),
                                "company": s.get("company"),
                                "similarity": s.get("similarity"),
                            }
                            for s in similar
                        ]
                        similar_found += 1
                    similar_checked += 1
                except Exception as exc:
                    self._log.debug(
                        "模糊相似检查单条失败",
                        title=title[:50],
                        error=str(exc),
                    )
                    continue

            self._log.debug(
                "模糊相似检查完成",
                checked=similar_checked,
                found_similar=similar_found,
            )

        self._log.info(
            "批量去重完成",
            platform=platform,
            input_count=len(jobs),
            exact_duplicates=exact_dup_count,
            output_count=len(deduped),
        )

        return deduped

    # ------------------------------------------------------------------
    # 文本工具方法
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_text(text: str) -> str:
        """规范化文本用于相似度比较。

        处理步骤：
        1. 转为小写。
        2. 去除括号及其内容（如 "（急招）"、"【双休】"）。
        3. 去除特殊符号（·、-、• 等）。
        4. 合并多余空白。

        Args:
            text: 原始文本。

        Returns:
            规范化后的文本。
        """
        if not text:
            return ""

        t: str = text.lower().strip()
        t = _NORMALIZE_BRACKETS_RE.sub(" ", t)
        t = _NORMALIZE_SPECIAL_RE.sub(" ", t)
        t = _NORMALIZE_WHITESPACE_RE.sub(" ", t)
        return t.strip()

    @staticmethod
    def _extract_keywords(text: str) -> list[str]:
        """从规范化文本中提取有区分度的关键词。

        过滤掉停用词、单字词、纯数字词，保留有意义的词汇。

        Args:
            text: 规范化后的文本。

        Returns:
            关键词列表，按原顺序排列。
        """
        if not text:
            return []

        words: list[str] = text.split()
        keywords: list[str] = []

        for word in words:
            word = word.strip()
            # 过滤条件
            if len(word) < 2:
                continue
            if word.isdigit():
                continue
            if word in _TITLE_STOP_WORDS:
                continue
            keywords.append(word)

        return keywords

    @staticmethod
    def _text_similarity(a: str, b: str) -> float:
        """计算两段文本的 Jaccard 相似度（基于字符三元组）。

        以字符三元组（trigram）为特征集合，计算 Jaccard 系数。
        这种方法对短文本（标题、公司名）效果较好，且不依赖分词器。

        Args:
            a: 文本 A。
            b: 文本 B。

        Returns:
            相似度值，范围 [0, 1]。
        """
        if not a and not b:
            return 1.0
        if not a or not b:
            return 0.0

        # 如果两段文本完全相同
        if a == b:
            return 1.0

        # 如果一段文本完全包含另一段
        if a in b or b in a:
            shorter: str = a if len(a) <= len(b) else b
            longer: str = b if len(a) <= len(b) else a
            return len(shorter) / len(longer) if len(longer) > 0 else 0.0

        # 字符三元组 Jaccard 相似度
        def trigrams(s: str) -> set[str]:
            """生成字符串的字符三元组集合。"""
            if len(s) < 3:
                return {s}
            return {s[i : i + 3] for i in range(len(s) - 2)}

        set_a: set[str] = trigrams(a)
        set_b: set[str] = trigrams(b)

        if not set_a or not set_b:
            return 0.0

        intersection: int = len(set_a & set_b)
        union: int = len(set_a | set_b)

        return intersection / union if union > 0 else 0.0

    # ------------------------------------------------------------------
    # 嵌入向量生成
    # ------------------------------------------------------------------

    async def _generate_embedding(self, text: str) -> Optional[list[float]]:
        """为给定文本生成嵌入向量。

        尝试调用 DeepSeek 嵌入 API 生成向量。
        若 API 不可用或调用失败，返回 None 以便回退到其他策略。

        Args:
            text: 待向量化的文本。

        Returns:
            嵌入向量（浮点数列表）；失败返回 None。
        """
        if not text or not text.strip():
            return None

        try:
            from src.infrastructure.ai.deepseek_client import deepseek_client

            response: dict[str, Any] = await deepseek_client.chat(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是一个文本嵌入生成器。"
                            "请将以下文本转换为嵌入向量表示。"
                        ),
                    },
                    {"role": "user", "content": text},
                ],
                temperature=0.0,
                max_tokens=512,
            )

            # 从响应中尝试提取嵌入（取决于 DeepSeek API 的返回格式）
            # 如果 API 不直接返回嵌入，则尝试从 usage 或其他字段提取
            data_list: Optional[list[Any]] = response.get("data")
            if data_list and isinstance(data_list, list) and len(data_list) > 0:
                embedding: Optional[Any] = data_list[0].get("embedding")
                if embedding and isinstance(embedding, list):
                    return [float(v) for v in embedding]

            self._log.debug("DeepSeek 响应中无嵌入向量，数据格式不匹配")
            return None

        except ImportError:
            self._log.debug("deepseek_client 不可用，无法生成嵌入向量")
            return None
        except Exception as exc:
            self._log.warning("嵌入向量生成失败", error=str(exc))
            return None

"""
岗位向量化与语义搜索模块。

提供两个核心类：

1. **JobVectorizer** — 底层向量化器
   - 调用 DeepSeek Embeddings API 生成文本嵌入向量
   - API 不可用时自动降级为本地 TF-IDF + 哈希回退方案
   - 支持单条向量化、批量向量化、基于 pgvector 的相似度搜索

2. **VectorSearchService** — 高层向量搜索服务
   - 基于简历文本搜索匹配岗位
   - 基于自然语言查询搜索岗位
   - 支持按城市、薪资等条件过滤
   - 返回带相似度评分的排序结果

依赖：
    - DeepSeek Embeddings API（主方案）
    - pgvector 扩展（PostgreSQL 向量索引）
    - SQLAlchemy AsyncSession（异步数据库访问）
    - structlog（结构化日志）

用法::

    from src.infrastructure.pipeline.vectorizer import JobVectorizer, VectorSearchService
    from src.infrastructure.database.session import get_db

    # 单条向量化
    vectorizer = JobVectorizer()
    embedding = await vectorizer.embed_job(job_dict)

    # 向量搜索
    async for db in get_db():
        service = VectorSearchService(db)
        results = await service.search_by_resume("Python 后端开发工程师简历...")
"""

from __future__ import annotations

import hashlib
import re
import struct
from typing import Any, Optional
from uuid import UUID

import httpx
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.domain.entities.job import Job

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 嵌入向量维度（与 DeepSeek embedding 模型对齐，同时兼容 text-embedding-ada-002）
EMBEDDING_DIM: int = 1536

# DeepSeek Embeddings API 端点与模型名
EMBEDDINGS_ENDPOINT: str = "/embeddings"
EMBEDDINGS_MODEL: str = "deepseek-embedding"

# 回退方案中 TF-IDF 词汇表最大尺寸
_FALLBACK_VOCAB_SIZE: int = 10000

# HTTP 请求超时（秒）
_HTTP_TIMEOUT: float = 30.0

# 用于构建岗位组合文本的字段列表
_JOB_TEXT_FIELDS: list[str] = [
    "title",
    "company",
    "description_clean",
    "responsibilities",
    "requirements",
    "tags",
]


# ---------------------------------------------------------------------------
# 异常定义
# ---------------------------------------------------------------------------

class VectorizerError(Exception):
    """向量化过程中发生的错误。"""

    def __init__(self, message: str, *, original_error: Optional[Exception] = None) -> None:
        self.original_error = original_error
        super().__init__(message)


class EmbeddingAPIError(VectorizerError):
    """调用 Embeddings API 失败时抛出的异常。"""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        original_error: Optional[Exception] = None,
    ) -> None:
        self.status_code = status_code
        super().__init__(message, original_error=original_error)


# ---------------------------------------------------------------------------
# TF-IDF 回退方案（本地向量化，不依赖外部 API）
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list[str]:
    """
    对文本进行简单分词。

    规则：
    1. 统一转为小写
    2. 使用正则提取中文字符序列、英文单词、数字序列
    3. 过滤长度小于 2 的 token（去除无意义单字/单字符）

    Args:
        text: 待分词文本。

    Returns:
        token 列表。
    """
    if not text:
        return []

    text = text.lower()
    # 匹配：中文字符序列（2+ 字）、英文单词（2+ 字母）、数字序列（2+ 位）
    tokens: list[str] = re.findall(r"[一-鿿]{2,}|[a-z]{2,}|\d{2,}", text)
    return tokens


def _compute_tf(tokens: list[str]) -> dict[str, float]:
    """
    计算词频（Term Frequency）。

    每个 token 的频率 = 该 token 出现次数 / 总 token 数。

    Args:
        tokens: token 列表。

    Returns:
        token → TF 值 的映射字典。
    """
    if not tokens:
        return {}

    total: int = len(tokens)
    freq: dict[str, int] = {}
    for t in tokens:
        freq[t] = freq.get(t, 0) + 1

    return {token: count / total for token, count in freq.items()}


def _hash_token(token: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """
    将 token 哈希映射到固定维度的稠密向量。

    使用 SHA-256 哈希，将哈希值拆分为多个 4 字节片段，
    每个片段转换为 [-1, 1] 范围内的浮点数。

    Args:
        token: 待哈希的 token。
        dim: 目标向量维度，默认 EMBEDDING_DIM。

    Returns:
        长度为 dim 的浮点数列表，每个元素在 [-1, 1] 范围内。
    """
    hash_bytes: bytes = hashlib.sha256(token.encode("utf-8")).digest()

    vec: list[float] = []
    byte_idx: int = 0
    hash_len: int = len(hash_bytes)

    for _ in range(dim):
        if byte_idx + 4 > hash_len:
            byte_idx = 0  # 回绕复用哈希字节

        # 取 4 个字节组装为有符号 32 位整数
        chunk: bytes = hash_bytes[byte_idx : byte_idx + 4]
        if len(chunk) < 4:
            chunk = chunk + b"\x00" * (4 - len(chunk))

        int_val: int = struct.unpack(">i", chunk)[0]
        # 归一化到 [-1, 1]
        vec.append(int_val / (2 ** 31))
        byte_idx += 4

    return vec


def _normalize(vec: list[float]) -> list[float]:
    """
    L2 归一化向量。

    Args:
        vec: 原始浮点数向量。

    Returns:
        L2 归一化后的向量（单位向量）。
    """
    magnitude: float = sum(v * v for v in vec) ** 0.5
    if magnitude == 0.0:
        return vec
    return [v / magnitude for v in vec]


def _tfidf_hash_embed(text: str) -> list[float]:
    """
    使用 TF-IDF + 哈希方法生成本地嵌入向量（回退方案）。

    算法：
    1. 分词
    2. 计算每个 token 的 TF 值
    3. 对每个 token 生成哈希向量，按 TF 加权求和
    4. L2 归一化

    这是一个确定性方法：相同输入始终产生相同输出。

    Args:
        text: 待向量化的文本。

    Returns:
        长度为 EMBEDDING_DIM 的 L2 归一化向量。
    """
    tokens: list[str] = _tokenize(text)
    tf: dict[str, float] = _compute_tf(tokens)

    if not tf:
        # 空文本返回零向量
        return [0.0] * EMBEDDING_DIM

    combined: list[float] = [0.0] * EMBEDDING_DIM
    for token, weight in tf.items():
        token_vec: list[float] = _hash_token(token)
        for i in range(EMBEDDING_DIM):
            combined[i] += token_vec[i] * weight

    return _normalize(combined)


# ---------------------------------------------------------------------------
# JobVectorizer
# ---------------------------------------------------------------------------

class JobVectorizer:
    """
    岗位向量化器。

    负责将岗位文本转换为嵌入向量，底层优先使用 DeepSeek Embeddings API，
    API 不可用时自动降级为本地 TF-IDF + 哈希回退方案（确定性算法）。

    Attributes:
        embedding_dim: 嵌入向量维度（默认 1536）。

    用法::

        vectorizer = JobVectorizer()
        vec = await vectorizer.embed_text("Python 后端开发工程师")
        similar = await vectorizer.search_similar(db, vec, limit=10)
    """

    def __init__(self) -> None:
        """初始化向量化器，设置嵌入维度。"""
        self.embedding_dim: int = EMBEDDING_DIM
        self._http_client: Optional[httpx.AsyncClient] = None
        logger.info(
            "JobVectorizer 初始化完成",
            embedding_dim=self.embedding_dim,
        )

    # ------------------------------------------------------------------
    # HTTP 客户端（懒加载，复用连接池）
    # ------------------------------------------------------------------

    @property
    def http_client(self) -> httpx.AsyncClient:
        """
        懒加载的 httpx.AsyncClient。

        复用连接池以减少 TCP 握手开销，与 DeepSeekClient 保持一致的配置风格。

        Returns:
            配置好 Authorization 头的异步 HTTP 客户端。
        """
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                base_url=settings.deepseek_base_url,
                headers={
                    "Authorization": f"Bearer {settings.deepseek_api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                timeout=httpx.Timeout(_HTTP_TIMEOUT, connect=10.0),
            )
            logger.debug(
                "JobVectorizer HTTP 客户端已创建",
                base_url=settings.deepseek_base_url,
            )
        return self._http_client

    async def close(self) -> None:
        """关闭底层 httpx.AsyncClient，释放连接资源。"""
        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None
            logger.info("JobVectorizer HTTP 客户端已关闭")

    # ------------------------------------------------------------------
    # 嵌入生成
    # ------------------------------------------------------------------

    async def embed_text(self, text: str) -> list[float]:
        """
        为给定文本生成嵌入向量。

        策略：
        1. **主方案**：调用 DeepSeek Embeddings API（POST /embeddings），
           使用模型 ``deepseek-embedding``。
        2. **回退方案**：API 不可用时（网络错误、认证失败、超时等），
           使用本地 TF-IDF + 哈希方法生成向量，并记录警告日志。

        Args:
            text: 待向量化的文本。建议在调用前进行适当的清洗和截断。

        Returns:
            长度为 ``self.embedding_dim`` 的浮点数列表（L2 归一化）。

        Raises:
            EmbeddingAPIError: API 返回非 2xx 且非网络层错误时抛出。
            VectorizerError: 其他不可恢复的错误。
        """
        if not text or not text.strip():
            logger.warning("embed_text 收到空文本，返回零向量")
            return [0.0] * self.embedding_dim

        text = text.strip()

        # 尝试调用 DeepSeek Embeddings API
        try:
            return await self._embed_via_api(text)
        except (httpx.RequestError, httpx.TimeoutException) as exc:
            logger.warning(
                "DeepSeek Embeddings API 不可用，降级为本地 TF-IDF 回退方案",
                error=str(exc),
                text_preview=text[:100],
            )
            return _tfidf_hash_embed(text)
        except EmbeddingAPIError:
            # API 层错误（如 401、403、500）直接抛出，不降级
            raise
        except Exception as exc:
            logger.warning(
                "调用 Embeddings API 时发生未预期错误，降级为本地回退方案",
                error=str(exc),
                error_type=type(exc).__name__,
            )
            return _tfidf_hash_embed(text)

    async def _embed_via_api(self, text: str) -> list[float]:
        """
        通过 DeepSeek Embeddings API 生成嵌入向量（内部方法）。

        Args:
            text: 待向量化的文本。

        Returns:
            L2 归一化的嵌入向量。

        Raises:
            httpx.RequestError: 网络层错误。
            EmbeddingAPIError: API 返回非 2xx 状态码。
        """
        payload: dict[str, Any] = {
            "model": EMBEDDINGS_MODEL,
            "input": text,
        }

        logger.debug(
            "调用 DeepSeek Embeddings API",
            model=EMBEDDINGS_MODEL,
            text_len=len(text),
        )

        response: httpx.Response = await self.http_client.post(
            EMBEDDINGS_ENDPOINT,
            json=payload,
        )

        if not response.is_success:
            try:
                body: dict[str, Any] = response.json()
            except Exception:
                body = {}
            error_msg: str = body.get("error", {}).get("message", f"HTTP {response.status_code}")
            logger.error(
                "Embeddings API 返回错误",
                status_code=response.status_code,
                error=error_msg,
            )
            raise EmbeddingAPIError(
                f"Embeddings API 错误: {error_msg}",
                status_code=response.status_code,
            )

        data: dict[str, Any] = response.json()

        # 提取嵌入向量（兼容 OpenAI 格式）
        data_list: list[dict[str, Any]] = data.get("data", [])
        if not data_list:
            raise VectorizerError("Embeddings API 返回空 data 列表")

        embedding: list[float] = data_list[0].get("embedding", [])

        if len(embedding) != self.embedding_dim:
            logger.warning(
                "API 返回的嵌入维度与预期不一致",
                expected=self.embedding_dim,
                actual=len(embedding),
            )

        logger.debug(
            "Embeddings API 调用成功",
            model=data.get("model"),
            usage=data.get("usage"),
            embedding_dim=len(embedding),
        )

        # 返回前做 L2 归一化，确保后续余弦距离计算准确
        return _normalize(embedding)

    # ------------------------------------------------------------------
    # 岗位向量化
    # ------------------------------------------------------------------

    async def embed_job(self, job: dict[str, Any]) -> list[float]:
        """
        为一条岗位记录生成嵌入向量。

        组合以下字段为一个文本块后调用 ``embed_text()``：
        title、company、description_clean、responsibilities、
        requirements、tags。

        Args:
            job: 岗位字典，应包含上述字段（缺失字段以空字符串替代）。

        Returns:
            长度为 ``self.embedding_dim`` 的浮点数列表。

        Example:
            >>> vec = await vectorizer.embed_job({
            ...     "title": "Python 后端",
            ...     "company": "ABC 科技",
            ...     "description_clean": "负责后端 API 开发...",
            ...     "responsibilities": "设计和实现 RESTful API",
            ...     "requirements": "熟悉 Python、FastAPI",
            ...     "tags": ["五险一金", "双休"],
            ... })
        """
        parts: list[str] = []

        for field in _JOB_TEXT_FIELDS:
            value = job.get(field)
            if value is None:
                continue
            if isinstance(value, list):
                # tags 等列表字段用空格连接
                parts.append(" ".join(str(item) for item in value))
            else:
                parts.append(str(value))

        combined_text: str = " ".join(parts)

        if not combined_text.strip():
            logger.warning(
                "embed_job 组合文本为空",
                job_id=job.get("id"),
            )
            return [0.0] * self.embedding_dim

        logger.debug(
            "生成岗位嵌入向量",
            job_id=job.get("id"),
            combined_text_len=len(combined_text),
        )

        return await self.embed_text(combined_text)

    # ------------------------------------------------------------------
    # 相似度搜索（pgvector）
    # ------------------------------------------------------------------

    async def search_similar(
        self,
        db: AsyncSession,
        embedding: list[float],
        limit: int = 20,
    ) -> list[Job]:
        """
        使用 pgvector 余弦距离搜索相似岗位。

        执行 SQL::

            SELECT * FROM jobs
            WHERE is_active = true
            ORDER BY embedding <=> :embedding
            LIMIT :limit

        pgvector ``<=>`` 运算符计算余弦距离（值越小越相似），
        结果按相似度从高到低排列。

        Args:
            db: SQLAlchemy 异步数据库会话。
            embedding: 查询嵌入向量（需已 L2 归一化）。
            limit: 返回的最大记录数，默认 20。

        Returns:
            按相似度降序排列的 Job 实体列表（最相似的在前）。

        Raises:
            VectorizerError: 数据库查询失败时抛出。
        """
        if not embedding or all(v == 0.0 for v in embedding):
            logger.warning("search_similar 收到零向量，返回空结果")
            return []

        # pgvector 期望向量以 PostgreSQL 数组字面量格式传入
        vector_str: str = "[" + ",".join(str(v) for v in embedding) + "]"

        sql: str = text(
            """
            SELECT *
            FROM jobs
            WHERE is_active = true
            ORDER BY embedding <=> :embedding
            LIMIT :limit
            """
        )

        try:
            result = await db.execute(
                sql,
                {"embedding": vector_str, "limit": limit},
            )
            rows = result.fetchall()

            logger.debug(
                "pgvector 相似度搜索完成",
                result_count=len(rows),
                limit=limit,
            )

            # 将 ORM 行转换为 Job 领域实体
            jobs: list[Job] = []
            for row in rows:
                row_dict: dict[str, Any] = dict(row._mapping)
                jobs.append(Job.model_validate(row_dict))

            return jobs

        except Exception as exc:
            logger.error(
                "pgvector 相似度搜索失败",
                error=str(exc),
                error_type=type(exc).__name__,
            )
            raise VectorizerError(
                f"pgvector 相似度搜索失败: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # 批量向量化
    # ------------------------------------------------------------------

    async def batch_vectorize(
        self,
        db: AsyncSession,
        job_ids: list[UUID],
    ) -> int:
        """
        批量为尚缺嵌入向量的岗位生成并更新嵌入。

        流程：
        1. 查询 ``jobs`` 表中 ``embedding IS NULL`` 且在 ``job_ids`` 中的记录
        2. 逐条生成嵌入向量
        3. 逐条 UPDATE 写回数据库

        Args:
            db: SQLAlchemy 异步数据库会话。
            job_ids: 待处理的岗位 ID 列表。

        Returns:
            成功向量化的岗位数量。

        Raises:
            VectorizerError: 批量处理过程中发生严重错误。
        """
        if not job_ids:
            logger.info("batch_vectorize 收到空 ID 列表，跳过")
            return 0

        # 查询缺少嵌入的岗位
        try:
            result = await db.execute(
                text(
                    """
                    SELECT id, title, company, description_clean,
                           responsibilities, requirements, tags
                    FROM jobs
                    WHERE id = ANY(:ids)
                      AND embedding IS NULL
                    """
                ),
                {"ids": [str(jid) for jid in job_ids]},
            )
            rows = result.fetchall()
        except Exception as exc:
            logger.error(
                "batch_vectorize 查询岗位失败",
                error=str(exc),
            )
            raise VectorizerError(f"批量查询岗位失败: {exc}") from exc

        if not rows:
            logger.info("batch_vectorize 没有需要向量化的岗位", total=len(job_ids))
            return 0

        logger.info(
            "batch_vectorize 开始处理",
            total_requested=len(job_ids),
            need_embedding=len(rows),
        )

        success_count: int = 0

        for row in rows:
            row_dict: dict[str, Any] = dict(row._mapping)
            job_id: UUID = row_dict["id"]

            try:
                embedding: list[float] = await self.embed_job(row_dict)

                if not embedding or all(v == 0.0 for v in embedding):
                    logger.warning(
                        "batch_vectorize 生成零向量，跳过",
                        job_id=str(job_id),
                    )
                    continue

                vector_str: str = "[" + ",".join(str(v) for v in embedding) + "]"

                await db.execute(
                    text(
                        """
                        UPDATE jobs
                        SET embedding = :embedding,
                            updated_at = NOW()
                        WHERE id = :id
                        """
                    ),
                    {"embedding": vector_str, "id": str(job_id)},
                )

                success_count += 1
                logger.debug(
                    "batch_vectorize 岗位向量化完成",
                    job_id=str(job_id),
                    progress=f"{success_count}/{len(rows)}",
                )

            except Exception as exc:
                logger.error(
                    "batch_vectorize 单条向量化失败",
                    job_id=str(job_id),
                    error=str(exc),
                )
                # 单条失败不中断整体流程，继续处理下一条

        # 提交事务
        try:
            await db.commit()
        except Exception as exc:
            logger.error(
                "batch_vectorize 提交事务失败",
                error=str(exc),
            )
            await db.rollback()
            raise VectorizerError(f"批量向量化提交失败: {exc}") from exc

        logger.info(
            "batch_vectorize 完成",
            success_count=success_count,
            failed_count=len(rows) - success_count,
        )

        return success_count


# ---------------------------------------------------------------------------
# VectorSearchService
# ---------------------------------------------------------------------------

class VectorSearchService:
    """
    高层向量搜索服务。

    封装了从文本到岗位匹配的完整流程，适用于：
    - **简历匹配**：根据简历文本搜索适合的岗位
    - **自然语言搜索**：用日常语言描述搜索意图

    支持按城市、薪资范围等条件进行二次过滤。

    Attributes:
        db: SQLAlchemy 异步数据库会话。
        vectorizer: JobVectorizer 实例，负责文本到向量的转换。

    用法::

        async for db in get_db():
            service = VectorSearchService(db)
            results = await service.search_by_resume(
                "3 年 Python 后端开发经验，熟悉 Django、FastAPI...",
                filters={"city": "深圳"},
                limit=10,
            )
    """

    def __init__(self, db: AsyncSession) -> None:
        """
        初始化向量搜索服务。

        Args:
            db: SQLAlchemy 异步数据库会话（通常由 FastAPI 依赖注入提供）。
        """
        self.db: AsyncSession = db
        self.vectorizer: JobVectorizer = JobVectorizer()
        logger.debug("VectorSearchService 初始化完成")

    # ------------------------------------------------------------------
    # 简历匹配搜索
    # ------------------------------------------------------------------

    async def search_by_resume(
        self,
        resume_text: str,
        filters: dict[str, Any] | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """
        根据简历文本搜索匹配的岗位。

        流程：
        1. 将简历文本向量化（调用 ``JobVectorizer.embed_text``）
        2. 使用 pgvector 余弦距离搜索相似岗位
        3. 应用可选过滤器（如城市、薪资范围等）
        4. 计算并附加相似度评分（1 - 余弦距离，值域 [0, 1]）

        Args:
            resume_text: 简历文本内容（Markdown 或纯文本均可）。
            filters: 可选的过滤条件字典，支持的键：
                - city (str): 城市名称（模糊匹配）
                - salary_min (int): 最低薪资下限
                - salary_max (int): 最高薪资上限
                - job_type (str): 工作类型
                - education_required (str): 学历要求
            limit: 返回的最大结果数，默认 20。

        Returns:
            按相似度降序排列的结果列表，每条结果包含：
            - 所有岗位字段
            - ``_similarity`` (float)：相似度评分，1.0 表示完全匹配
        """
        if not resume_text or not resume_text.strip():
            logger.warning("search_by_resume 收到空简历文本")
            return []

        logger.info(
            "开始简历匹配搜索",
            resume_len=len(resume_text),
            filters=filters,
            limit=limit,
        )

        # 1. 向量化简历文本
        embedding: list[float] = await self.vectorizer.embed_text(resume_text)

        # 2. 构建带过滤条件的 SQL
        results: list[dict[str, Any]] = await self._search_with_filters(
            embedding=embedding,
            filters=filters,
            limit=limit,
        )

        logger.info(
            "简历匹配搜索完成",
            result_count=len(results),
        )

        return results

    # ------------------------------------------------------------------
    # 自然语言搜索
    # ------------------------------------------------------------------

    async def search_by_text(
        self,
        query: str,
        filters: dict[str, Any] | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """
        通过自然语言查询搜索岗位（语义搜索）。

        与 ``search_by_resume`` 共享同一底层逻辑，区别在于输入是
        自由格式的自然语言查询而非完整简历。

        Args:
            query: 自然语言查询文本（如 "深圳 Python 后端 双休 五险一金"）。
            filters: 可选的过滤条件字典，支持的键同 ``search_by_resume``。
            limit: 返回的最大结果数，默认 20。

        Returns:
            按相似度降序排列的结果列表，每条包含 ``_similarity`` 字段。

        Example:
            >>> results = await service.search_by_text(
            ...     "深圳 Python 后端 双休 五险一金",
            ...     filters={"salary_min": 15000},
            ...     limit=10,
            ... )
        """
        if not query or not query.strip():
            logger.warning("search_by_text 收到空查询文本")
            return []

        logger.info(
            "开始自然语言搜索",
            query=query[:200],
            filters=filters,
            limit=limit,
        )

        embedding: list[float] = await self.vectorizer.embed_text(query)

        results: list[dict[str, Any]] = await self._search_with_filters(
            embedding=embedding,
            filters=filters,
            limit=limit,
        )

        logger.info(
            "自然语言搜索完成",
            result_count=len(results),
        )

        return results

    # ------------------------------------------------------------------
    # 内部搜索实现
    # ------------------------------------------------------------------

    async def _search_with_filters(
        self,
        embedding: list[float],
        filters: dict[str, Any] | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """
        执行带可选过滤条件的 pgvector 相似度搜索（内部方法）。

        构建动态 SQL：基础查询 + pgvector 余弦距离排序 + WHERE 条件拼接。

        Args:
            embedding: 查询嵌入向量。
            filters: 可选过滤条件。
            limit: 返回的最大结果数。

        Returns:
            带 ``_similarity`` 评分的结果列表。
        """
        vector_str: str = "[" + ",".join(str(v) for v in embedding) + "]"

        # 构建动态 WHERE 条件
        conditions: list[str] = ["j.is_active = true"]
        params: dict[str, Any] = {
            "embedding": vector_str,
            "limit": limit,
        }

        if filters:
            for key, value in filters.items():
                if value is None:
                    continue
                param_name: str = f"filter_{key}"
                if key == "city":
                    conditions.append(f"j.city ILIKE '%' || :{param_name} || '%'")
                    params[param_name] = str(value)
                elif key == "salary_min":
                    conditions.append(f"j.salary_min >= :{param_name}")
                    params[param_name] = int(value)
                elif key == "salary_max":
                    conditions.append(f"j.salary_max >= :{param_name}")
                    params[param_name] = int(value)
                elif key == "job_type":
                    conditions.append(f"j.job_type = :{param_name}")
                    params[param_name] = str(value)
                elif key == "education_required":
                    conditions.append(f"j.education_required = :{param_name}")
                    params[param_name] = str(value)
                else:
                    logger.warning(
                        "未知的过滤条件，已忽略",
                        filter_key=key,
                    )

        where_clause: str = " AND ".join(conditions)

        sql: str = text(
            f"""
            SELECT
                j.*,
                1 - (j.embedding <=> :embedding) AS _similarity
            FROM jobs j
            WHERE {where_clause}
            ORDER BY j.embedding <=> :embedding
            LIMIT :limit
            """
        )

        try:
            result = await self.db.execute(sql, params)
            rows = result.fetchall()

            results: list[dict[str, Any]] = []
            for row in rows:
                row_dict: dict[str, Any] = dict(row._mapping)
                # 确保相似度是 Python float（而非 Decimal）
                if "_similarity" in row_dict:
                    row_dict["_similarity"] = float(row_dict["_similarity"])
                results.append(row_dict)

            logger.debug(
                "带过滤条件的向量搜索完成",
                result_count=len(results),
                conditions=conditions,
            )

            return results

        except Exception as exc:
            logger.error(
                "带过滤条件的向量搜索失败",
                error=str(exc),
                error_type=type(exc).__name__,
            )
            raise VectorizerError(f"向量搜索失败: {exc}") from exc

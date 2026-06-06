"""
数据管道包。

提供从原始抓取数据到结构化岗位模型的完整数据处理流水线，涵盖：

- **数据清洗**：JobDataCleaner（单条清洗）、DataCleaningPipeline（批量流水线）
- **去重**：JobDeduplicator（基于关键字段 + 相似度的跨平台去重）
- **向量化**：JobVectorizer（DeepSeek Embeddings + TF-IDF 回退）、
  VectorSearchService（简历匹配 / 自然语言语义搜索）
"""

from src.infrastructure.pipeline.cleaner import DataCleaningPipeline, JobDataCleaner  # noqa: F401
from src.infrastructure.pipeline.dedup import JobDeduplicator  # noqa: F401
from src.infrastructure.pipeline.vectorizer import JobVectorizer, VectorSearchService  # noqa: F401, E402

__all__ = [
    "JobDataCleaner",
    "DataCleaningPipeline",
    "JobDeduplicator",
    "JobVectorizer",
    "VectorSearchService",
]

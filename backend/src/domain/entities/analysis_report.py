"""
分析报告 (AnalysisReport) 领域实体

用于记录候选人与目标职位的匹配分析结果，包括匹配得分、竞争力分析、
改进建议、学习路径等核心业务数据。
"""

from datetime import datetime, timezone
from uuid import UUID, uuid4
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class AnalysisReport(BaseModel):
    """匹配分析报告

    存储 AI 对候选人简历与目标职位进行匹配分析的完整结果。
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(
        default_factory=uuid4,
        description="报告唯一标识",
    )
    """报告 UUID，自动生成"""

    user_id: UUID = Field(
        ...,
        description="用户唯一标识",
    )
    """所属用户 ID"""

    job_id: UUID = Field(
        ...,
        description="目标职位唯一标识",
    )
    """被匹配的目标职位 ID"""

    resume_id: UUID = Field(
        ...,
        description="简历唯一标识",
    )
    """用于匹配分析的简历 ID"""

    match_score: float = Field(
        ...,
        ge=0,
        le=100,
        description="匹配得分，范围 0-100",
    )
    """综合匹配得分，精确到小数"""

    competitive_advantages: list[str] = Field(
        default_factory=list,
        description="竞争力优势列表",
    )
    """候选人相对于职位要求的竞争优势"""

    disadvantages: list[str] = Field(
        default_factory=list,
        description="劣势分析列表",
    )
    """候选人与职位要求之间的差距"""

    improvement_suggestions: list[dict] = Field(
        default_factory=list,
        description="改进建议列表，每条包含 aspect/current_status/suggested_action/priority",
    )
    """改进建议，每项结构:
    - aspect: str       # 改进方面
    - current_status: str  # 当前状态
    - suggested_action: str # 建议行动
    - priority: str     # 优先级
    """

    learning_path: list[dict] = Field(
        default_factory=list,
        description="学习路径列表，每条包含 topic/resources/estimated_time/reason",
    )
    """推荐学习路径，每项结构:
    - topic: str          # 学习主题
    - resources: str      # 学习资源
    - estimated_time: str # 预估耗时
    - reason: str         # 推荐理由
    """

    raw_ai_response: Optional[str] = Field(
        default=None,
        description="AI 原始返回内容，用于调试排查",
    )
    """AI 接口原始响应文本，仅用于问题排查"""

    is_cached: bool = Field(
        default=False,
        description="是否为缓存命中结果",
    )
    """标识本报告是否来自缓存命中"""

    cache_hit_at: Optional[datetime] = Field(
        default=None,
        description="缓存命中时间",
    )
    """若为缓存命中，记录命中时的时间戳"""

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="报告创建时间",
    )
    """报告初次生成时间"""

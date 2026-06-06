"""
岗位领域实体

定义招聘岗位的核心数据结构，涵盖跨平台（Boss直聘、智联招聘、前程无忧、
拉勾、实习僧、牛客网、学校就业网等）统一的岗位信息模型。
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class Job(BaseModel):
    """岗位信息实体，用于各招聘平台抓取数据的统一表示"""

    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(
        default_factory=uuid4,
        description="岗位唯一标识符（UUID v4）",
    )

    platform: str = Field(
        description=(
            "招聘平台来源："
            "boss（Boss直聘）、zhilian（智联招聘）、qiancheng（前程无忧）、"
            "lagou（拉勾）、shixiseng（实习僧）、niuke（牛客网）、"
            "school（学校就业网）、other（其他）"
        ),
    )

    platform_id: str = Field(
        description="岗位在原始平台上的唯一 ID，用于去重与溯源",
    )

    title: str = Field(
        description="岗位名称/标题",
    )

    company: str = Field(
        description="公司/用人单位名称",
    )

    salary_min: Optional[int] = Field(
        default=None,
        description="薪资下限（若无则为 None）",
    )

    salary_max: Optional[int] = Field(
        default=None,
        description="薪资上限（若无则为 None）",
    )

    salary_unit: str = Field(
        default="monthly",
        description="薪资周期单位：monthly（月薪）、yearly（年薪）、daily（日薪）、hourly（时薪）",
    )

    location: str = Field(
        description="工作地点（城市/区域文本描述）",
    )

    city: Optional[str] = Field(
        default=None,
        description="城市名称（从 location 中解析）",
    )

    district: Optional[str] = Field(
        default=None,
        description="区/县名称（从 location 中解析）",
    )

    experience_required: Optional[str] = Field(
        default=None,
        description="经验要求（如 1-3年、不限），若无则为 None",
    )

    education_required: Optional[str] = Field(
        default=None,
        description="学历要求（如 本科、硕士），若无则为 None",
    )

    job_type: str = Field(
        default="fulltime",
        description="工作类型：fulltime（全职）、intern（实习）、parttime（兼职）",
    )

    tags: list[str] = Field(
        default_factory=list,
        description="岗位标签列表（如 [五险一金, 双休, 远程]）",
    )

    description_raw: str = Field(
        description="岗位描述原始文本（抓取后未经清洗的原文）",
    )

    description_clean: Optional[str] = Field(
        default=None,
        description="岗位描述清洗后文本（去除 HTML 标签、转义字符等）",
    )

    responsibilities: Optional[str] = Field(
        default=None,
        description="岗位职责（从描述中结构化提取）",
    )

    requirements: Optional[str] = Field(
        default=None,
        description="任职要求（从描述中结构化提取）",
    )

    is_active: bool = Field(
        default=True,
        description="岗位是否处于有效/在招状态",
    )

    is_verified: bool = Field(
        default=False,
        description="岗位信息是否经过人工或自动核验",
    )

    posted_at: Optional[datetime] = Field(
        default=None,
        description="岗位发布时间（平台标注的原始发布时间）",
    )

    fetched_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="岗位数据抓取入库时间",
    )

    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="岗位数据最后更新时间",
    )

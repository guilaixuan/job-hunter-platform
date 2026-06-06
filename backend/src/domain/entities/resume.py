"""简历（Resume）领域实体。

该模块定义了简历的核心数据结构，使用 Pydantic v2 进行数据校验与序列化。
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Resume(BaseModel):
    """简历实体。

    用于表示用户的求职简历，包含教育经历、实习经历、项目经历、
    技能标签、获奖记录等结构化信息，同时支持 AI 生成的 Markdown 版本。

    Attributes:
        id: 简历唯一标识，UUID 格式。
        user_id: 所属用户的唯一标识。
        version: 简历版本号，默认为 1，每次更新自增。
        name: 用户姓名。
        phone: 联系电话。
        email: 电子邮箱地址，需符合 RFC 5322 格式。
        education: 教育经历列表，每条包含学校、学位、专业、起止时间、GPA。
        internships: 实习经历列表，每条包含公司、职位、起止时间、工作描述。
        projects: 项目经历列表，每条包含项目名称、角色、描述、技术栈、链接。
        skills: 技能标签列表。
        awards: 获奖记录列表，每条包含奖项名称、获奖日期、描述。
        raw_markdown: AI 生成的简历 Markdown 版本，未生成时为 None。
        is_current: 是否为当前正在使用的简历版本。
        created_at: 记录创建时间。
        updated_at: 记录最后更新时间。
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4, description="简历唯一标识")
    user_id: UUID = Field(..., description="所属用户标识")
    version: int = Field(default=1, ge=1, description="简历版本号")
    name: str = Field(..., min_length=1, max_length=64, description="用户姓名")
    phone: str = Field(
        ..., min_length=1, max_length=32, description="联系电话"
    )
    email: EmailStr = Field(..., description="电子邮箱地址")
    education: list[dict] = Field(
        default_factory=list,
        description=(
            "教育经历列表，每项结构："
            "{school, degree, major, start_date, end_date, gpa}"
        ),
    )
    internships: list[dict] = Field(
        default_factory=list,
        description=(
            "实习经历列表，每项结构："
            "{company, position, start_date, end_date, description}"
        ),
    )
    projects: list[dict] = Field(
        default_factory=list,
        description=(
            "项目经历列表，每项结构："
            "{name, role, description, technologies, url}"
        ),
    )
    skills: list[str] = Field(
        default_factory=list, description="技能标签列表"
    )
    awards: list[dict] = Field(
        default_factory=list,
        description=("获奖记录列表，每项结构：{name, date, description}"),
    )
    raw_markdown: Optional[str] = Field(
        default=None, description="AI 生成的简历 Markdown 版本"
    )
    is_current: bool = Field(
        default=False, description="是否为当前使用的简历版本"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc), description="记录创建时间"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc), description="记录最后更新时间"
    )

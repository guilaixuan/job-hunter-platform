"""
岗位（Job）SQLAlchemy 2.0 异步 ORM 模型。

映射到 PostgreSQL "jobs" 表，存储从各招聘平台抓取的岗位信息，
涵盖 Boss 直聘、智联招聘、前程无忧、拉勾、实习僧、牛客网、
学校就业网等渠道的统一岗位数据模型。

支持 pgvector 向量嵌入（embedding），用于基于岗位描述语义的
相似度搜索与智能匹配。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from src.infrastructure.database.base import Base, Vector


class Job(Base):
    """
    岗位表 ORM 模型。

    存储从各招聘平台抓取后的统一岗位数据，包括基本信息、薪资、
    地点、经验学历要求、岗位描述原始/清洗文本、AI 结构化提取字段、
    以及用于语义搜索的向量嵌入。

    通过 (platform, platform_id) 唯一复合索引实现跨平台去重，
    通过 embedding ivfflat 索引支持向量相似度搜索。

    Attributes:
        id: 岗位唯一标识符（UUID v4 主键）。
        platform: 招聘平台来源（boss/zhilian/qiancheng/lagou/shixiseng/niuke/school/other）。
        platform_id: 岗位在原始平台上的唯一 ID。
        title: 岗位名称/标题。
        company: 公司/用人单位名称。
        salary_min: 薪资下限（可为空）。
        salary_max: 薪资上限（可为空）。
        salary_unit: 薪资周期单位（monthly/yearly/daily/hourly），默认 monthly。
        location: 工作地点文本描述。
        city: 城市名称（从 location 中解析）。
        district: 区/县名称（从 location 中解析）。
        experience_required: 经验要求文本（如 1-3年、不限）。
        education_required: 学历要求文本（如 本科、硕士）。
        job_type: 工作类型（fulltime/intern/parttime），默认 fulltime。
        tags: 岗位标签列表（JSON）。
        description_raw: 岗位描述原始文本（未经清洗）。
        description_clean: 岗位描述清洗后文本（AI 处理）。
        responsibilities: 岗位职责（AI 结构化提取）。
        requirements: 任职要求（AI 结构化提取）。
        benefits: 福利待遇列表（JSON）。
        company_size: 公司规模。
        company_industry: 公司所属行业。
        url: 原始岗位 URL。
        embedding: 岗位描述向量（1536 维，用于相似度搜索）。
        is_active: 岗位是否处于有效/在招状态。
        is_verified: 岗位信息是否经过核验。
        posted_at: 岗位发布时间（平台标注的原始发布时间）。
        fetched_at: 岗位数据抓取入库时间。
        created_at: 记录创建时间（UTC）。
        updated_at: 记录最近更新时间（UTC，自动更新）。
    """

    __tablename__ = "jobs"

    # ---- 主键 ----
    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        comment="岗位唯一标识符（UUID v4）",
    )

    # ---- 平台来源 ----
    platform: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="招聘平台来源：boss/zhilian/qiancheng/lagou/shixiseng/niuke/school/other",
    )
    platform_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="岗位在原始平台上的唯一 ID",
    )

    # ---- 基本信息 ----
    title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        comment="岗位名称/标题",
    )
    company: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        comment="公司/用人单位名称",
    )

    # ---- 薪资 ----
    salary_min: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="薪资下限",
    )
    salary_max: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="薪资上限",
    )
    salary_unit: Mapped[str] = mapped_column(
        String(20),
        default="monthly",
        comment="薪资周期单位：monthly（月薪）、yearly（年薪）、daily（日薪）、hourly（时薪）",
    )

    # ---- 地点 ----
    location: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="工作地点（城市/区域文本描述）",
    )
    city: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="城市名称（从 location 中解析）",
    )
    district: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="区/县名称（从 location 中解析）",
    )

    # ---- 要求 ----
    experience_required: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="经验要求（如 1-3年、不限）",
    )
    education_required: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="学历要求（如 本科、硕士）",
    )
    job_type: Mapped[str] = mapped_column(
        String(50),
        default="fulltime",
        comment="工作类型：fulltime（全职）、intern（实习）、parttime（兼职）",
    )

    # ---- 标签 ----
    tags: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="岗位标签列表（JSON），如 [\"五险一金\", \"双休\", \"远程\"]",
    )

    # ---- 描述文本 ----
    description_raw: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="岗位描述原始文本（抓取后未经清洗的原文）",
    )
    description_clean: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="岗位描述清洗后文本（去除 HTML 标签、转义字符等）",
    )
    responsibilities: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="岗位职责（从描述中 AI 结构化提取）",
    )
    requirements: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="任职要求（从描述中 AI 结构化提取）",
    )

    # ---- 福利 ----
    benefits: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="福利待遇列表（JSON），如 [\"五险一金\", \"带薪年假\", \"餐补\"]",
    )

    # ---- 公司信息 ----
    company_size: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="公司规模（如 500-999人、1000人以上）",
    )
    company_industry: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        comment="公司所属行业（如 互联网、金融）",
    )

    # ---- 原始链接 ----
    url: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="原始岗位 URL",
    )

    # ---- 向量嵌入（pgvector） ----
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(1536),
        nullable=True,
        comment="岗位描述向量（1536 维，用于语义相似度搜索）",
    )

    # ---- 状态标记 ----
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        comment="岗位是否处于有效/在招状态",
    )
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="岗位信息是否经过人工或自动核验",
    )

    # ---- 时间戳 ----
    posted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="岗位发布时间（平台标注的原始发布时间）",
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="岗位数据抓取入库时间",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="记录创建时间（UTC）",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="记录最近更新时间（UTC，自动更新）",
    )

    # ---- 表级约束与索引 ----
    # 注意：embedding 的 ivfflat 索引不在模型中定义，
    # 而是通过 Alembic 迁移中的原始 SQL 创建（CREATE INDEX CONCURRENTLY）。
    __table_args__ = (
        # 唯一索引：同一平台下 platform_id 唯一，用于跨平台去重
        Index("idx_jobs_platform_platform_id", "platform", "platform_id", unique=True),
        # 普通索引：按平台筛选
        Index("idx_jobs_platform", "platform"),
        # 普通索引：按城市筛选
        Index("idx_jobs_city", "city"),
        # 普通索引：按活跃状态筛选
        Index("idx_jobs_is_active", "is_active"),
        # 普通索引：按发布时间排序（最新岗位）
        Index("idx_jobs_posted_at", "posted_at"),
        # 复合索引：按标题+公司搜索
        Index("idx_jobs_title_company", "title", "company"),
    )

    # ---- 关联关系 ----
    analysis_reports: Mapped[list["AnalysisReport"]] = relationship(
        "AnalysisReport",
        back_populates="job",
        lazy="selectin",
        doc="关联的分析报告列表",
    )

    applications: Mapped[list["Application"]] = relationship(
        "Application",
        back_populates="job",
        lazy="selectin",
        doc="关联的投递记录列表",
    )

    def __repr__(self) -> str:
        """开发者友好的字符串表示。"""
        return (
            f"<Job(id={self.id!r}, platform={self.platform!r}, "
            f"platform_id={self.platform_id!r}, title={self.title!r}, "
            f"company={self.company!r}, is_active={self.is_active!r})>"
        )

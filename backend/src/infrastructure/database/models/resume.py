"""
履历（Resume）SQLAlchemy 2.0 异步 ORM 模型。

映射到 PostgreSQL "resumes" 表，存储用户的简历信息，
包括基本信息、教育经历、实习经历、项目经验、技能、获奖等。
支持 AI 优化后的 Markdown 文本存储，以及版本管理与当前版本标记。

每份简历绑定一个用户（user_id 外键），一个用户可拥有多份简历。
"""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infrastructure.database.base import Base


class Resume(Base):
    """
    履历 ORM 模型。

    存储用户的简历数据，涵盖基本信息（姓名、电话、邮箱）、
    教育经历、实习经历、项目经验、技能列表、获奖情况，
    以及 AI 优化后的 Markdown 原始文本。

    每条履历记录绑定一个用户，通过 user_id 外键关联。
    一个用户可拥有多份履历（版本号递增），
    is_current 标记区分当前生效版本。

    Attributes:
        id: 履历唯一标识符（UUID v4 主键）。
        user_id: 所属用户的 UUID 外键（级联删除）。
        version: 简历版本号，同一用户下递增，默认 1。
        name: 用户姓名，最长 200 字符。
        phone: 联系电话，最长 20 字符。
        email: 电子邮箱，最长 320 字符。
        education: 教育经历列表（JSON），每条包含学校、专业、学位、起止时间等。
        internships: 实习经历列表（JSON），每条包含公司、职位、工作内容、起止时间等。
        projects: 项目经验列表（JSON），每条包含项目名称、描述、技术栈、链接等。
        skills: 技能列表（JSON），每条包含技能名称、熟练度等。
        awards: 获奖列表（JSON），每条包含奖项名称、颁发机构、日期等。
        raw_markdown: AI 优化后的简历 Markdown 全文，供前端渲染或导出使用。
        is_current: 是否为当前生效版本，True 表示当前使用中。
        created_at: 记录创建时间（UTC），默认当前时间。
        updated_at: 记录最近更新时间（UTC），自动更新。

    Relationships:
        user: 所属用户（多对一，lazy="selectin"）。
    """

    __tablename__ = "resumes"

    # ---- 主键 ----
    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        comment="履历唯一标识符（UUID v4）",
    )

    # ---- 外键关联 ----
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="所属用户的 UUID 外键（级联删除）",
    )

    # ---- 版本 ----
    version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        comment="简历版本号，同一用户下递增",
    )

    # ---- 基本信息 ----
    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="用户姓名",
    )

    phone: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="联系电话",
    )

    email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
        comment="电子邮箱",
    )

    # ---- 结构化数据（JSON） ----
    education: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="教育经历列表（JSON）",
    )

    internships: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="实习经历列表（JSON）",
    )

    projects: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="项目经验列表（JSON）",
    )

    skills: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="技能列表（JSON）",
    )

    awards: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        default=list,
        comment="获奖列表（JSON）",
    )

    # ---- AI 优化 Markdown ----
    raw_markdown: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="AI 优化后的简历 Markdown 全文",
    )

    # ---- 状态标记 ----
    is_current: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="是否为当前生效版本",
    )

    # ---- 时间戳 ----
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="记录创建时间（UTC）",
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="记录最近更新时间（UTC）",
    )

    # ---- 表级索引 ----
    __table_args__ = (
        Index("idx_resumes_user_id", "user_id"),
        Index("idx_resumes_is_current", "is_current"),
        {"comment": "用户履历表"},
    )

    # ---- 关联关系 ----
    user: Mapped["User"] = relationship(
        "User",
        back_populates="resumes",
        lazy="selectin",
        doc="所属用户（多对一）",
    )

    analysis_reports: Mapped[list["AnalysisReport"]] = relationship(
        "AnalysisReport",
        back_populates="resume",
        lazy="selectin",
        doc="关联的分析报告列表",
    )

    applications: Mapped[list["Application"]] = relationship(
        "Application",
        back_populates="resume",
        lazy="selectin",
        doc="关联的投递记录列表",
    )

    def __repr__(self) -> str:
        """开发者友好的字符串表示。"""
        return (
            f"<Resume(id={self.id!r}, user_id={self.user_id!r}, "
            f"version={self.version}, name={self.name!r}, "
            f"is_current={self.is_current})>"
        )

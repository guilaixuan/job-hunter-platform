"""
创建岗位表（jobs）。

revision: 002
down_revision: 001（初始迁移：users + resumes）
create_date: 2026-06-06

表说明：
- jobs: 招聘岗位表，存储从各平台抓取后的统一岗位数据
- 包含基本信息、薪资、地点、经验学历要求、岗位描述（原始/清洗）、
  AI 结构化提取字段、福利、公司信息、原始链接
- 支持 pgvector 向量嵌入（embedding），用于基于岗位描述语义的
  相似度搜索与智能匹配

索引说明：
- idx_jobs_platform_platform_id: 唯一复合索引，同一平台下 platform_id 唯一（去重）
- idx_jobs_platform: 按平台筛选
- idx_jobs_city: 按城市筛选
- idx_jobs_is_active: 按活跃状态筛选
- idx_jobs_posted_at: 按发布时间排序（最新岗位）
- idx_jobs_title_company: 按标题+公司搜索
- idx_jobs_embedding: ivfflat 向量索引（余弦相似度），用于语义搜索
  此索引通过原始 SQL 创建，因为 ivfflat 需要 USING 子句和 WITH 参数
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

# ---------------------------------------------------------------------------
# Alembic 版本标识符
# ---------------------------------------------------------------------------
revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建 jobs 表、所有常规索引及 ivfflat 向量索引。"""

    # ========================================================================
    # 1. 创建 jobs（岗位表）
    # ========================================================================
    op.create_table(
        "jobs",
        # 主键
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            comment="岗位唯一标识符（UUID v4）",
        ),
        # 平台来源
        sa.Column(
            "platform",
            sa.String(50),
            nullable=False,
            comment="招聘平台来源：boss/zhilian/qiancheng/lagou/shixiseng/niuke/school/other",
        ),
        sa.Column(
            "platform_id",
            sa.String(100),
            nullable=False,
            comment="岗位在原始平台上的唯一 ID",
        ),
        # 基本信息
        sa.Column(
            "title",
            sa.String(300),
            nullable=False,
            comment="岗位名称/标题",
        ),
        sa.Column(
            "company",
            sa.String(300),
            nullable=False,
            comment="公司/用人单位名称",
        ),
        # 薪资
        sa.Column(
            "salary_min",
            sa.Integer(),
            nullable=True,
            comment="薪资下限",
        ),
        sa.Column(
            "salary_max",
            sa.Integer(),
            nullable=True,
            comment="薪资上限",
        ),
        sa.Column(
            "salary_unit",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'monthly'"),
            comment="薪资周期单位：monthly（月薪）、yearly（年薪）、daily（日薪）、hourly（时薪）",
        ),
        # 地点
        sa.Column(
            "location",
            sa.String(200),
            nullable=False,
            comment="工作地点（城市/区域文本描述）",
        ),
        sa.Column(
            "city",
            sa.String(100),
            nullable=True,
            comment="城市名称（从 location 中解析）",
        ),
        sa.Column(
            "district",
            sa.String(100),
            nullable=True,
            comment="区/县名称（从 location 中解析）",
        ),
        # 要求
        sa.Column(
            "experience_required",
            sa.String(50),
            nullable=True,
            comment="经验要求（如 1-3年、不限）",
        ),
        sa.Column(
            "education_required",
            sa.String(50),
            nullable=True,
            comment="学历要求（如 本科、硕士）",
        ),
        sa.Column(
            "job_type",
            sa.String(50),
            nullable=False,
            server_default=sa.text("'fulltime'"),
            comment="工作类型：fulltime（全职）、intern（实习）、parttime（兼职）",
        ),
        # 标签（JSON）
        sa.Column(
            "tags",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="岗位标签列表（JSON），如 [\"五险一金\", \"双休\", \"远程\"]",
        ),
        # 描述文本
        sa.Column(
            "description_raw",
            sa.Text(),
            nullable=False,
            comment="岗位描述原始文本（抓取后未经清洗的原文）",
        ),
        sa.Column(
            "description_clean",
            sa.Text(),
            nullable=True,
            comment="岗位描述清洗后文本（去除 HTML 标签、转义字符等）",
        ),
        sa.Column(
            "responsibilities",
            sa.Text(),
            nullable=True,
            comment="岗位职责（从描述中 AI 结构化提取）",
        ),
        sa.Column(
            "requirements",
            sa.Text(),
            nullable=True,
            comment="任职要求（从描述中 AI 结构化提取）",
        ),
        # 福利（JSON）
        sa.Column(
            "benefits",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="福利待遇列表（JSON），如 [\"五险一金\", \"带薪年假\", \"餐补\"]",
        ),
        # 公司信息
        sa.Column(
            "company_size",
            sa.String(100),
            nullable=True,
            comment="公司规模（如 500-999人、1000人以上）",
        ),
        sa.Column(
            "company_industry",
            sa.String(200),
            nullable=True,
            comment="公司所属行业（如 互联网、金融）",
        ),
        # 原始链接
        sa.Column(
            "url",
            sa.String(1000),
            nullable=True,
            comment="原始岗位 URL",
        ),
        # 向量嵌入（pgvector）
        sa.Column(
            "embedding",
            Vector(1536),
            nullable=True,
            comment="岗位描述向量（1536 维，用于语义相似度搜索）",
        ),
        # 状态标记
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
            comment="岗位是否处于有效/在招状态",
        ),
        sa.Column(
            "is_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="岗位信息是否经过人工或自动核验",
        ),
        # 时间戳
        sa.Column(
            "posted_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="岗位发布时间（平台标注的原始发布时间）",
        ),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="岗位数据抓取入库时间",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="记录创建时间（UTC）",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            comment="记录最近更新时间（UTC，自动更新）",
        ),
    )

    # ========================================================================
    # 2. 创建常规索引
    # ========================================================================

    # 唯一索引：同一平台下 platform_id 唯一，用于跨平台去重
    op.create_index(
        "idx_jobs_platform_platform_id",
        "jobs",
        ["platform", "platform_id"],
        unique=True,
    )

    # 普通索引：按平台筛选
    op.create_index("idx_jobs_platform", "jobs", ["platform"])

    # 普通索引：按城市筛选
    op.create_index("idx_jobs_city", "jobs", ["city"])

    # 普通索引：按活跃状态筛选
    op.create_index("idx_jobs_is_active", "jobs", ["is_active"])

    # 普通索引：按发布时间排序（最新岗位）
    op.create_index("idx_jobs_posted_at", "jobs", ["posted_at"])

    # 复合索引：按标题+公司搜索
    op.create_index("idx_jobs_title_company", "jobs", ["title", "company"])

    # ========================================================================
    # 3. 创建 ivfflat 向量索引（原始 SQL）
    # 用于基于余弦相似度的岗位描述语义搜索
    # lists=100 适用于 10万~100万 数据量，可根据实际数据量调整
    # ========================================================================
    op.execute(
        "CREATE INDEX idx_jobs_embedding "
        "ON jobs "
        "USING ivfflat (embedding vector_cosine_ops) "
        "WITH (lists = 100)"
    )


def downgrade() -> None:
    """删除 jobs 表及所有关联对象（索引 + 表）。"""

    # 删除表时会自动删除该表上的所有索引，
    # 包括 ivfflat 向量索引和所有常规 B-tree 索引
    op.drop_table("jobs")

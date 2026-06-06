"""
创建分析报告表（analysis_reports）。

revision: 003
down_revision: 002（jobs 表）
create_date: 2026-06-06

表说明：
- analysis_reports: AI 分析报告表，存储 DeepSeek 对用户简历与岗位的匹配度分析
- 包括匹配分数（0-100）、竞争优势、劣势、改进建议、学习路径
- 保存原始 AI 响应文本供调试
- 支持缓存机制（is_cached + cache_hit_at），避免重复调用 AI API
- 简历外键使用 ON DELETE SET NULL，删除简历时保留分析记录

索引说明：
- idx_ar_user_id:   按用户查询分析报告
- idx_ar_job_id:    按岗位查询分析报告
- idx_ar_user_job:  唯一复合索引，同一用户+岗位+简历组合只保留一份报告（去重）
- idx_ar_created_at: 按创建时间排序
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# ---------------------------------------------------------------------------
# Alembic 版本标识符
# ---------------------------------------------------------------------------
revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建 analysis_reports 表及所有索引。"""

    # ========================================================================
    # 1. 创建 analysis_reports（AI 分析报告表）
    # ========================================================================
    op.create_table(
        "analysis_reports",
        # 主键
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            comment="分析报告唯一标识（UUID v4）",
        ),
        # 外键：所属用户（级联删除）
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="所属用户 UUID 外键（级联删除）",
        ),
        # 外键：目标岗位（级联删除）
        sa.Column(
            "job_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
            comment="目标岗位 UUID 外键（级联删除）",
        ),
        # 外键：关联简历（删除时置空）
        sa.Column(
            "resume_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resumes.id", ondelete="SET NULL"),
            nullable=True,
            comment="关联简历 UUID 外键（删除时置空）",
        ),
        # 匹配度分数（0-100）
        sa.Column(
            "match_score",
            sa.Float(),
            nullable=True,
            comment="匹配度分数（0-100）",
        ),
        # AI 分析结果（JSON）
        sa.Column(
            "competitive_advantages",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="竞争优势列表（JSON），如 [\"精通 Python\", \"3年后端经验\"]",
        ),
        sa.Column(
            "disadvantages",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="劣势列表（JSON），如 [\"缺乏分布式系统经验\"]",
        ),
        sa.Column(
            "improvement_suggestions",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment=(
                "改进建议列表（JSON），每条包含 "
                "aspect/current_status/suggested_action/priority"
            ),
        ),
        sa.Column(
            "learning_path",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment=(
                "学习路径列表（JSON），每条包含 "
                "topic/resources/estimated_time/reason"
            ),
        ),
        # 原始 AI 响应（调试用）
        sa.Column(
            "raw_ai_response",
            sa.Text(),
            nullable=True,
            comment="DeepSeek 原始响应文本（调试及问题排查用）",
        ),
        # 缓存标记
        sa.Column(
            "is_cached",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="是否从缓存命中",
        ),
        sa.Column(
            "cache_hit_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="缓存命中时间（UTC）",
        ),
        # 时间戳
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="记录创建时间（UTC）",
        ),
    )

    # ========================================================================
    # 2. 创建索引
    # ========================================================================

    # 按用户查询
    op.create_index("idx_ar_user_id", "analysis_reports", ["user_id"])

    # 按岗位查询
    op.create_index("idx_ar_job_id", "analysis_reports", ["job_id"])

    # 唯一复合索引：同一用户+岗位+简历组合去重
    op.create_index(
        "idx_ar_user_job",
        "analysis_reports",
        ["user_id", "job_id", "resume_id"],
        unique=True,
    )

    # 按创建时间排序（最新报告）
    op.create_index("idx_ar_created_at", "analysis_reports", ["created_at"])


def downgrade() -> None:
    """删除 analysis_reports 表及所有关联对象。"""

    # drop_table 会自动清理该表上的所有索引
    op.drop_table("analysis_reports")

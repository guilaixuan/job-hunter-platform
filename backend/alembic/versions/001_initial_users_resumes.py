"""
初始迁移：创建用户表与简历表。

revision: 001
down_revision: None（首次迁移）
create_date: 2026-06-06

表说明：
- users: 系统用户，存储登录凭据、个人信息、偏好设置与权限标识
- resumes: 用户简历，存储基本信息、教育/实习/项目经历（JSON）、
  技能/获奖（JSON）、AI 优化 Markdown 文本、版本管理
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# ---------------------------------------------------------------------------
# Alembic 版本标识符
# ---------------------------------------------------------------------------
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建 users 表、resumes 表及相关索引与外键。"""

    # ========================================================================
    # 1. 创建 users（用户表）
    # ========================================================================
    op.create_table(
        "users",
        # 主键
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            default=sa.text("gen_random_uuid()"),
            comment="用户唯一标识",
        ),
        # 认证
        sa.Column(
            "email",
            sa.String(320),
            nullable=False,
            unique=True,
            comment="电子邮箱",
        ),
        sa.Column(
            "hashed_password",
            sa.String(128),
            nullable=False,
            comment="加密后的密码",
        ),
        # 个人资料
        sa.Column(
            "full_name",
            sa.String(100),
            nullable=False,
            comment="用户全名",
        ),
        sa.Column(
            "phone",
            sa.String(20),
            nullable=True,
            comment="手机号码",
        ),
        sa.Column(
            "avatar_url",
            sa.String(500),
            nullable=True,
            comment="头像 URL",
        ),
        # 偏好与状态
        sa.Column(
            "preferences",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'{}'::json"),
            comment="用户偏好设置（JSON）",
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
            comment="是否激活",
        ),
        sa.Column(
            "is_superuser",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="是否超级管理员",
        ),
        # 时间戳
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="创建时间",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            comment="更新时间",
        ),
    )

    # ========================================================================
    # 2. 创建 resumes（简历表）
    # ========================================================================
    op.create_table(
        "resumes",
        # 主键
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            default=sa.text("gen_random_uuid()"),
            comment="履历唯一标识符（UUID v4）",
        ),
        # 外键关联
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="所属用户的 UUID 外键（级联删除）",
        ),
        # 版本
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
            comment="简历版本号，同一用户下递增",
        ),
        # 基本信息
        sa.Column(
            "name",
            sa.String(200),
            nullable=False,
            comment="用户姓名",
        ),
        sa.Column(
            "phone",
            sa.String(20),
            nullable=False,
            comment="联系电话",
        ),
        sa.Column(
            "email",
            sa.String(320),
            nullable=False,
            comment="电子邮箱",
        ),
        # 结构化数据（JSON）
        sa.Column(
            "education",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="教育经历列表（JSON）",
        ),
        sa.Column(
            "internships",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="实习经历列表（JSON）",
        ),
        sa.Column(
            "projects",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="项目经验列表（JSON）",
        ),
        sa.Column(
            "skills",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="技能列表（JSON）",
        ),
        sa.Column(
            "awards",
            postgresql.JSON(),
            nullable=True,
            server_default=sa.text("'[]'::json"),
            comment="获奖列表（JSON）",
        ),
        # AI 优化 Markdown
        sa.Column(
            "raw_markdown",
            sa.Text(),
            nullable=True,
            comment="AI 优化后的简历 Markdown 全文",
        ),
        # 状态标记
        sa.Column(
            "is_current",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="是否为当前生效版本",
        ),
        # 时间戳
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
            comment="记录最近更新时间（UTC）",
        ),
    )

    # ========================================================================
    # 3. 创建索引
    # ========================================================================
    # users 表索引
    op.create_index("idx_users_email", "users", ["email"], unique=True)
    op.create_index("idx_users_is_active", "users", ["is_active"])

    # resumes 表索引
    op.create_index("idx_resumes_user_id", "resumes", ["user_id"])
    op.create_index("idx_resumes_is_current", "resumes", ["is_current"])

    # ========================================================================
    # 4. 创建外键约束
    # ========================================================================
    op.create_foreign_key(
        "fk_resumes_user_id_users",
        "resumes",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """删除 resumes 表、users 表及所有关联对象。"""

    # 先删除子表（resumes），再删除父表（users）
    op.drop_table("resumes")
    op.drop_table("users")

"""
创建平台账号表（platform_accounts）。

revision: 005
down_revision: 004（applications、messages、interviews 表）
create_date: 2026-06-06

platform_accounts 表的所有列、类型、默认值、外键约束及索引
均与 ORM 模型对齐：
- platform_accounts → src.infrastructure.database.models.platform_account.PlatformAccount
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# ---------------------------------------------------------------------------
# Alembic 版本标识符
# ---------------------------------------------------------------------------
revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建 platform_accounts 表及索引。"""

    # ========================================================================
    # 创建 platform_accounts（平台账号表）
    #    对齐: PlatformAccount ORM 模型
    # ========================================================================
    op.create_table(
        "platform_accounts",
        # ---- 主键 ----
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            comment="平台账号唯一标识",
        ),
        # ---- 外键关联 ----
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="用户 UUID 外键（级联删除）",
        ),
        # ---- 平台信息 ----
        sa.Column(
            "platform",
            sa.String(50),
            nullable=False,
            comment="平台名称：boss/zhilian/51job/lagou/shixiseng",
        ),
        sa.Column(
            "encrypted_credentials",
            postgresql.JSON(),
            nullable=True,
            comment="加密后的账号密码（JSON）",
        ),
        sa.Column(
            "cookies",
            postgresql.JSON(),
            nullable=True,
            comment="平台 Cookie（JSON）",
        ),
        # ---- 状态 ----
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
            comment="是否激活",
        ),
        # ---- 时间戳 ----
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="创建时间（UTC）",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="更新时间（UTC，自动更新）",
        ),
    )

    # ========================================================================
    # 创建索引 —— platform_accounts（对齐 PlatformAccount.__table_args__）
    # ========================================================================
    op.create_index(
        "idx_platform_account_user_platform",
        "platform_accounts",
        ["user_id", "platform"],
        unique=True,
    )


def downgrade() -> None:
    """删除 platform_accounts 表。"""
    op.drop_table("platform_accounts")

"""
创建投递记录表（applications）、消息表（messages）与面试记录表（interviews）。

revision: 004
down_revision: 003（analysis_reports 表）
create_date: 2026-06-06

三张表的所有列、类型、默认值、外键约束及索引均与 ORM 模型严格对齐：
- applications → src.infrastructure.database.models.application.Application
- messages     → src.infrastructure.database.models.message.Message
- interviews   → src.infrastructure.database.models.interview.Interview
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# ---------------------------------------------------------------------------
# Alembic 版本标识符
# ---------------------------------------------------------------------------
revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建 applications、messages、interviews 三张表及所有索引与外键。"""

    # ========================================================================
    # 1. 创建 applications（投递记录表）
    #    对齐: Application ORM 模型
    # ========================================================================
    op.create_table(
        "applications",
        # ---- 主键 ----
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            comment="投递记录唯一标识符（UUID v4）",
        ),
        # ---- 外键关联 ----
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="投递用户的 UUID 外键（级联删除）",
        ),
        sa.Column(
            "job_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
            comment="目标岗位的 UUID 外键（级联删除）",
        ),
        sa.Column(
            "resume_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("resumes.id", ondelete="SET NULL"),
            nullable=True,
            comment="使用的简历 UUID 外键（删除时置空）",
        ),
        # ---- 状态 ----
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'pending'"),
            comment="投递状态：pending（待处理）、queued（已入队）、running（执行中）、success（成功）、failed（失败）、blocked（被阻塞）、cancelled（已取消）",
        ),
        # ---- 执行模式 ----
        sa.Column(
            "mode",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'semi_auto'"),
            comment="投递执行模式：auto（全自动）、semi_auto（半自动）、manual（手动）",
        ),
        # ---- 平台响应与错误 ----
        sa.Column(
            "platform_response",
            sa.Text(),
            nullable=True,
            comment="招聘平台原始响应内容（JSON/HTML 文本）",
        ),
        sa.Column(
            "error_message",
            sa.Text(),
            nullable=True,
            comment="投递失败时的错误信息",
        ),
        # ---- 重试机制 ----
        sa.Column(
            "retry_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
            comment="当前已重试次数",
        ),
        sa.Column(
            "max_retries",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("3"),
            comment="最大允许重试次数",
        ),
        # ---- 时间戳 ----
        sa.Column(
            "applied_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="实际投递成功时间（平台确认时间）",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="记录创建时间（UTC）",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="记录最近更新时间（UTC，自动更新）",
        ),
    )

    # ========================================================================
    # 2. 创建 messages（消息表）
    #    对齐: Message ORM 模型
    # ========================================================================
    op.create_table(
        "messages",
        # ---- 主键 ----
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            comment="消息唯一标识（UUID v4）",
        ),
        # ---- 外键关联 ----
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="所属用户 UUID 外键（级联删除）",
        ),
        # ---- 平台信息 ----
        sa.Column(
            "platform",
            sa.String(50),
            nullable=False,
            comment="消息来源平台（boss/zhilian 等）",
        ),
        sa.Column(
            "peer_id",
            sa.String(200),
            nullable=False,
            comment="对方在平台上的唯一 ID",
        ),
        sa.Column(
            "peer_name",
            sa.String(200),
            nullable=True,
            comment="对方名称",
        ),
        # ---- 消息属性 ----
        sa.Column(
            "direction",
            sa.String(10),
            nullable=False,
            comment="消息方向：incoming（接收）/ outgoing（发送）",
        ),
        sa.Column(
            "content",
            sa.Text(),
            nullable=False,
            comment="消息正文",
        ),
        sa.Column(
            "content_type",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'text'"),
            comment="消息内容类型，默认 text",
        ),
        # ---- 自动化标记 ----
        sa.Column(
            "is_auto_reply",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="是否为自动回复",
        ),
        sa.Column(
            "ai_generated",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="是否为 AI 生成",
        ),
        sa.Column(
            "rule_matched",
            sa.String(100),
            nullable=True,
            comment="触发自动回复的规则名称",
        ),
        # ---- 面试提取 ----
        sa.Column(
            "extracted_interview",
            postgresql.JSON(),
            nullable=True,
            comment="从消息中提取的面试信息（JSON）",
        ),
        # ---- 状态 ----
        sa.Column(
            "is_read",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="是否已读",
        ),
        # ---- 时间戳 ----
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="消息时间戳（带时区）",
        ),
    )

    # ========================================================================
    # 3. 创建 interviews（面试记录表）
    #    对齐: Interview ORM 模型
    # ========================================================================
    op.create_table(
        "interviews",
        # ---- 主键 ----
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            comment="面试记录唯一标识（UUID v4）",
        ),
        # ---- 外键关联 ----
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="所属用户 UUID 外键（级联删除）",
        ),
        sa.Column(
            "application_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("applications.id", ondelete="SET NULL"),
            nullable=True,
            comment="关联投递记录 UUID 外键（删除时置空）",
        ),
        # ---- 基本信息 ----
        sa.Column(
            "job_title",
            sa.String(300),
            nullable=False,
            comment="面试岗位名称",
        ),
        sa.Column(
            "company",
            sa.String(300),
            nullable=False,
            comment="面试公司名称",
        ),
        # ---- 面试安排 ----
        sa.Column(
            "interview_time",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="面试时间（带时区）",
        ),
        sa.Column(
            "format",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'offline'"),
            comment="面试形式：online（线上）/ offline（线下）/ phone（电话）",
        ),
        sa.Column(
            "link_or_address",
            sa.Text(),
            nullable=True,
            comment="线上面试链接或线下面试地址",
        ),
        sa.Column(
            "contact_person",
            sa.String(100),
            nullable=True,
            comment="联系人姓名",
        ),
        sa.Column(
            "contact_phone",
            sa.String(50),
            nullable=True,
            comment="联系人电话",
        ),
        sa.Column(
            "notes",
            sa.Text(),
            nullable=True,
            comment="备注信息",
        ),
        # ---- 状态 ----
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'pending'"),
            comment="面试状态：pending（待确认）/ confirmed（已确认）/ arranged（已安排）/ completed（已完成）/ cancelled（已取消）/ rescheduled（已改期）",
        ),
        # ---- 数据来源 ----
        sa.Column(
            "source",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'manual'"),
            comment="数据来源：manual（手动录入）/ auto_extracted（自动提取）",
        ),
        sa.Column(
            "source_message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL"),
            nullable=True,
            comment="来源消息 UUID 外键（自动提取时关联）",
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
    # 4. 创建索引 —— applications（对齐 Application.__table_args__）
    # ========================================================================
    op.create_index("idx_app_user_id", "applications", ["user_id"])
    op.create_index("idx_app_job_id", "applications", ["job_id"])
    op.create_index("idx_app_status", "applications", ["status"])
    op.create_index("idx_app_created_at", "applications", ["created_at"])

    # ========================================================================
    # 5. 创建索引 —— messages（对齐 Message.__table_args__）
    # ========================================================================
    op.create_index("idx_msg_user_platform", "messages", ["user_id", "platform"])
    op.create_index("idx_msg_peer", "messages", ["peer_id"])
    op.create_index("idx_msg_timestamp", "messages", ["timestamp"])
    op.create_index("idx_msg_direction", "messages", ["direction"])

    # ========================================================================
    # 6. 创建索引 —— interviews（对齐 Interview.__table_args__）
    # ========================================================================
    op.create_index("idx_int_user_id", "interviews", ["user_id"])
    op.create_index("idx_int_status", "interviews", ["status"])
    op.create_index("idx_int_interview_time", "interviews", ["interview_time"])


def downgrade() -> None:
    """删除 interviews、messages、applications 三张表（按依赖顺序反向删除）。"""

    # 按依赖关系反向删除：
    # interviews 依赖 applications + messages，
    # messages 只依赖 users（users 不在此迁移中删除），
    # applications 依赖 users/jobs/resumes（父表不在此迁移中删除）。
    op.drop_table("interviews")
    op.drop_table("messages")
    op.drop_table("applications")

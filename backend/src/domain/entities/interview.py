"""面试记录（Interview）领域实体。

表示一条面试邀请或安排，记录面试岗位、公司、时间、形式、
地点、联系人及状态跟踪信息。
"""

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Interview(BaseModel):
    """面试记录领域实体。

    存储面试邀请信息，支持手动录入和从消息中自动提取两种数据来源。
    提供完整的面试状态生命周期跟踪。

    Attributes:
        id: 面试记录唯一标识。
        user_id: 所属用户 ID。
        application_id: 关联投递记录 ID（可选）。
        job_title: 面试岗位名称。
        company: 面试公司名称。
        interview_time: 面试时间（可选）。
        format: 面试形式（online/offline/phone）。
        link_or_address: 线上面试链接或线下面试地址。
        contact_person: 联系人姓名。
        contact_phone: 联系人电话。
        notes: 备注信息。
        status: 面试状态（pending/confirmed/arranged/completed/cancelled/rescheduled）。
        source: 数据来源（manual/auto_extracted）。
        source_message_id: 来源消息 ID（自动提取时关联，可选）。
        created_at: 创建时间。
        updated_at: 更新时间。
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    """面试记录唯一标识。"""

    user_id: UUID
    """所属用户 ID。"""

    application_id: Optional[UUID] = None
    """关联投递记录 ID。"""

    job_title: str
    """面试岗位名称。"""

    company: str
    """面试公司名称。"""

    interview_time: Optional[datetime] = None
    """面试时间。"""

    format: Literal["online", "offline", "phone"] = "offline"
    """面试形式。"""

    link_or_address: Optional[str] = None
    """线上面试链接或线下面试地址。"""

    contact_person: Optional[str] = None
    """联系人姓名。"""

    contact_phone: Optional[str] = None
    """联系人电话。"""

    notes: Optional[str] = None
    """备注信息。"""

    status: Literal[
        "pending", "confirmed", "arranged", "completed", "cancelled", "rescheduled"
    ] = "pending"
    """面试状态。"""

    source: Literal["manual", "auto_extracted"] = "manual"
    """数据来源。"""

    source_message_id: Optional[UUID] = None
    """来源消息 ID。"""

    created_at: datetime
    """创建时间。"""

    updated_at: datetime
    """更新时间。"""

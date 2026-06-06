"""投递记录（Application）领域实体。

表示用户针对某个岗位的一次投递行为，记录投递状态、模式及平台响应等信息。
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class Application(BaseModel):
    """投递记录领域实体。

    记录用户将简历投递到目标岗位的完整生命周期，包括投递状态、
    投递模式（自动/半自动/手动）以及平台返回的原始响应。

    Attributes:
        id: 投递记录唯一标识。
        user_id: 投递用户 ID。
        job_id: 目标岗位 ID。
        resume_id: 使用的简历 ID。
        status: 投递状态。
            - pending: 待处理
            - queued: 已入队
            - running: 执行中
            - success: 投递成功
            - failed: 投递失败
            - blocked: 被平台拦截
            - cancelled: 已取消
        mode: 投递模式。
            - auto: 全自动投递
            - semi_auto: 半自动投递（默认）
            - manual: 手动投递
        platform_response: 招聘平台返回的原始响应内容，成功或失败时记录。
        error_message: 投递失败时的错误信息。
        applied_at: 实际投递成功的时间。
        created_at: 记录创建时间。
        updated_at: 记录最后更新时间。
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    """投递记录唯一标识。"""

    user_id: UUID
    """投递用户 ID。"""

    job_id: UUID
    """目标岗位 ID。"""

    resume_id: UUID
    """使用的简历 ID。"""

    status: Literal[
        "pending", "queued", "running", "success", "failed", "blocked", "cancelled"
    ] = "pending"
    """投递状态，默认为待处理。"""

    mode: Literal["auto", "semi_auto", "manual"] = "semi_auto"
    """投递模式，默认为半自动。"""

    platform_response: str | None = None
    """招聘平台返回的原始响应内容。"""

    error_message: str | None = None
    """投递失败时的错误信息。"""

    applied_at: datetime | None = None
    """实际投递成功的时间。"""

    created_at: datetime
    """记录创建时间。"""

    updated_at: datetime
    """记录最后更新时间。"""

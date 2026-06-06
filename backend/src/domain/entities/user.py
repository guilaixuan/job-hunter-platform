"""用户领域实体模块。

定义系统用户的核心领域实体，包含用户身份、认证、个人资料与偏好等信息。
该实体是用户域的核心数据模型，贯穿认证、授权、用户管理等业务场景。
"""

from datetime import datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class User(BaseModel):
    """用户领域实体。

    表示系统中的一名用户，聚合了用户的身份标识、登录凭证、个人资料、
    偏好设置及状态相关字段。可用于认证校验、权限判断与用户信息管理。

    Attributes:
        id: 用户唯一标识符（UUID v4）。
        email: 用户邮箱地址，同时作为登录账号使用。
        hashed_password: 经 bcrypt 加密后的密码哈希值。
        full_name: 用户全名或昵称，用于界面展示。
        phone: 用户手机号码，可选字段。
        avatar_url: 用户头像资源地址，可选字段。
        preferences: 用户偏好设置（JSON 对象），默认空字典。
        is_active: 账号是否激活，`False` 表示已停用。
        is_superuser: 是否为超级管理员，`True` 时拥有全部权限。
        created_at: 账号创建时间（UTC）。
        updated_at: 账号最近一次更新时间（UTC）。
    """

    model_config = ConfigDict(from_attributes=True)

    # 身份字段
    id: UUID = Field(default_factory=uuid4, description="用户唯一标识符（UUID v4）")
    email: EmailStr = Field(description="用户邮箱地址，同时作为登录账号使用")

    # 认证字段
    hashed_password: str = Field(description="经 bcrypt 加密后的密码哈希值")

    # 资料字段
    full_name: str = Field(description="用户全名或昵称，用于界面展示")
    phone: str | None = Field(default=None, description="用户手机号码")
    avatar_url: str | None = Field(default=None, description="用户头像资源地址")

    # 偏好与状态字段
    preferences: dict | None = Field(
        default_factory=dict, description="用户偏好设置（JSON 对象）"
    )
    is_active: bool = Field(default=True, description="账号是否激活")
    is_superuser: bool = Field(default=False, description="是否为超级管理员")

    # 时间戳字段
    created_at: datetime = Field(description="账号创建时间（UTC）")
    updated_at: datetime = Field(description="账号最近一次更新时间（UTC）")

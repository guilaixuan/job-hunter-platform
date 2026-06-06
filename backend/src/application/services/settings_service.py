"""
设置业务服务层。

提供用户偏好设置、平台账号绑定、自动投递配置
及自动回复规则的完整 CRUD 操作。

所有数据库操作均通过传入的 AsyncSession 执行，
并在涉及多用户数据时强制校验 user_id 以保证数据隔离。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.database.models.platform_account import PlatformAccount
from src.infrastructure.database.models.user import User

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


class SettingsService:
    """
    设置业务服务。

    封装用户偏好设置读写、平台账号绑定管理、自动投递配置
    以及自动回复规则的操作逻辑。

    Attributes:
        db: SQLAlchemy 异步会话，由调用方注入。
    """

    def __init__(self, db: AsyncSession) -> None:
        """初始化设置服务。

        Args:
            db: SQLAlchemy 异步会话，通常来自 FastAPI 依赖注入。
        """
        self.db = db

    # ------------------------------------------------------------------
    # 偏好设置
    # ------------------------------------------------------------------

    async def get_preferences(self, user_id: UUID) -> dict:
        """获取用户偏好设置。

        从 users.preferences JSON 列读取当前偏好。

        Args:
            user_id: 用户唯一标识。

        Returns:
            偏好设置字典，不存在时返回空字典。
        """
        result = await self.db.execute(
            select(User.preferences).where(User.id == user_id)
        )
        row = result.scalars().first()
        preferences: dict = row if row else {}
        logger.debug("偏好设置查询完成", user_id=str(user_id))
        return preferences

    async def update_preferences(self, user_id: UUID, preferences: dict) -> dict:
        """更新用户偏好设置。

        将新的偏好字典写入 users.preferences JSON 列，
        同时更新 updated_at 时间戳。

        Args:
            user_id: 用户唯一标识。
            preferences: 新的偏好设置字典。

        Returns:
            更新后的偏好设置字典。
        """
        await self.db.execute(
            update(User)
            .where(User.id == user_id)
            .values(
                preferences=preferences,
                updated_at=datetime.now(timezone.utc),
            )
        )
        await self.db.commit()
        logger.info("偏好设置已更新", user_id=str(user_id))
        return preferences

    # ------------------------------------------------------------------
    # 平台账号绑定
    # ------------------------------------------------------------------

    async def list_accounts(self, user_id: UUID) -> list[PlatformAccount]:
        """获取用户绑定的平台账号列表。

        按创建时间倒序排列。

        Args:
            user_id: 用户唯一标识。

        Returns:
            PlatformAccount ORM 对象列表，无数据时返回空列表。
        """
        stmt = (
            select(PlatformAccount)
            .where(PlatformAccount.user_id == user_id)
            .order_by(PlatformAccount.created_at.desc())
        )
        result = await self.db.execute(stmt)
        accounts: list[PlatformAccount] = list(result.scalars().all())
        logger.debug(
            "平台账号列表查询完成",
            user_id=str(user_id),
            count=len(accounts),
        )
        return accounts

    async def add_account(
        self,
        user_id: UUID,
        platform: str,
        credentials: Optional[dict] = None,
        cookies: Optional[dict] = None,
    ) -> PlatformAccount:
        """绑定新平台账号。

        Args:
            user_id: 用户唯一标识。
            platform: 平台名称（boss/zhilian/51job/lagou/shixiseng）。
            credentials: 加密后的账号密码（可选）。
            cookies: 平台 Cookie（可选）。

        Returns:
            创建成功的 PlatformAccount ORM 对象（已 refresh）。
        """
        now = datetime.now(timezone.utc)
        account = PlatformAccount(
            user_id=user_id,
            platform=platform,
            encrypted_credentials=credentials,
            cookies=cookies,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self.db.add(account)
        await self.db.commit()
        await self.db.refresh(account)
        logger.info(
            "平台账号绑定成功",
            account_id=str(account.id),
            user_id=str(user_id),
            platform=platform,
        )
        return account

    async def delete_account(self, account_id: UUID, user_id: UUID) -> bool:
        """删除平台账号绑定。

        删除前校验账号是否属于当前用户。

        Args:
            account_id: 平台账号唯一标识。
            user_id: 用户唯一标识（用于归属校验）。

        Returns:
            True 表示删除成功，False 表示未找到匹配记录。
        """
        stmt = delete(PlatformAccount).where(
            PlatformAccount.id == account_id,
            PlatformAccount.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        await self.db.commit()

        deleted_count: int = result.rowcount if result.rowcount else 0
        logger.info(
            "平台账号解绑操作完成",
            account_id=str(account_id),
            user_id=str(user_id),
            rows_deleted=deleted_count,
        )
        return deleted_count > 0

    # ------------------------------------------------------------------
    # 自动投递配置
    # ------------------------------------------------------------------

    async def get_auto_apply_config(self, user_id: UUID) -> dict:
        """获取自动投递配置。

        从 users.preferences.auto_apply 读取。

        Args:
            user_id: 用户唯一标识。

        Returns:
            自动投递配置字典，不存在时返回空字典。
        """
        prefs = await self.get_preferences(user_id)
        config: dict = prefs.get("auto_apply", {})
        logger.debug("自动投递配置查询完成", user_id=str(user_id))
        return config

    async def update_auto_apply_config(self, user_id: UUID, config: dict) -> dict:
        """更新自动投递配置。

        将配置写入 users.preferences.auto_apply。

        Args:
            user_id: 用户唯一标识。
            config: 自动投递配置字典。

        Returns:
            更新后的配置字典。
        """
        prefs = await self.get_preferences(user_id)
        prefs["auto_apply"] = config
        await self.update_preferences(user_id, prefs)
        logger.info("自动投递配置已更新", user_id=str(user_id))
        return config

    # ------------------------------------------------------------------
    # 自动回复规则
    # ------------------------------------------------------------------

    async def get_reply_rules(self, user_id: UUID) -> list:
        """获取自动回复规则列表。

        从 users.preferences.reply_rules 读取。

        Args:
            user_id: 用户唯一标识。

        Returns:
            回复规则列表，不存在时返回空列表。
        """
        prefs = await self.get_preferences(user_id)
        rules: list = prefs.get("reply_rules", [])
        logger.debug("自动回复规则查询完成", user_id=str(user_id))
        return rules

    async def update_reply_rules(self, user_id: UUID, rules: list) -> list:
        """更新自动回复规则列表。

        将规则列表写入 users.preferences.reply_rules。

        Args:
            user_id: 用户唯一标识。
            rules: 回复规则列表。

        Returns:
            更新后的规则列表。
        """
        prefs = await self.get_preferences(user_id)
        prefs["reply_rules"] = rules
        await self.update_preferences(user_id, prefs)
        logger.info("自动回复规则已更新", user_id=str(user_id))
        return rules


def get_settings_service(db: AsyncSession) -> SettingsService:
    """工厂函数：创建 SettingsService 实例。

    通常用于 FastAPI 依赖注入。

    Args:
        db: SQLAlchemy 异步会话。

    Returns:
        SettingsService 实例。

    Example:
        from fastapi import Depends
        from src.infrastructure.database.session import get_db

        @router.get("/preferences")
        async def get_prefs(
            user_id: UUID,
            db: AsyncSession = Depends(get_db),
        ):
            service = get_settings_service(db)
            return await service.get_preferences(user_id)
    """
    return SettingsService(db)

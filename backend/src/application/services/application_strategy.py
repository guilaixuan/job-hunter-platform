"""
智能投递策略引擎

控制自动投递的执行节奏，避免被招聘平台检测封号。
实现每日上限、匹配度阈值、时间段限制、随机间隔等安全策略。

投递模式：
- auto: 全自动，系统自动完成投递（高风险）
- semi_auto: 半自动，扩展弹出确认窗口（推荐）
- manual: 手动模式，仅提醒用户
"""

from __future__ import annotations

import asyncio
import random
from datetime import datetime, time, timezone
from dataclasses import dataclass, field
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# 默认策略配置
# ---------------------------------------------------------------------------

DEFAULT_STRATEGY = {
    "mode": "semi_auto",             # 投递模式: auto | semi_auto | manual
    "daily_limit": 20,               # 每日投递上限
    "min_match_score": 60,           # 最低匹配度阈值 (0-100)
    "time_window_start": "08:00",    # 投递时间段起始
    "time_window_end": "22:00",      # 投递时间段结束
    "min_interval_seconds": 120,     # 最小投递间隔（秒）
    "max_interval_seconds": 600,     # 最大投递间隔（秒）
    "pause_on_error": True,          # 遇错自动暂停
    "max_consecutive_errors": 5,     # 连续错误上限
    "enabled": True,                 # 是否启用自动投递
}

# ---------------------------------------------------------------------------
# 策略数据结构
# ---------------------------------------------------------------------------


@dataclass
class StrategyConfig:
    """投递策略配置"""

    mode: str = "semi_auto"
    daily_limit: int = 20
    min_match_score: int = 60
    time_window_start: str = "08:00"
    time_window_end: str = "22:00"
    min_interval_seconds: int = 120
    max_interval_seconds: int = 600
    pause_on_error: bool = True
    max_consecutive_errors: int = 5
    enabled: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StrategyConfig":
        """从字典创建配置，仅使用已知字段"""
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def to_dict(self) -> dict[str, Any]:
        """转为字典"""
        return {
            "mode": self.mode,
            "daily_limit": self.daily_limit,
            "min_match_score": self.min_match_score,
            "time_window_start": self.time_window_start,
            "time_window_end": self.time_window_end,
            "min_interval_seconds": self.min_interval_seconds,
            "max_interval_seconds": self.max_interval_seconds,
            "pause_on_error": self.pause_on_error,
            "max_consecutive_errors": self.max_consecutive_errors,
            "enabled": self.enabled,
        }


@dataclass
class StrategyCheckResult:
    """策略检查结果"""

    allowed: bool
    reason: str = ""
    next_available_at: datetime | None = None


# ---------------------------------------------------------------------------
# 策略引擎
# ---------------------------------------------------------------------------


class ApplicationStrategyEngine:
    """投递策略引擎

    在每次投递前检查：
    1. 是否启用自动投递
    2. 是否在允许的时间段内
    3. 今日投递数是否超过上限
    4. 匹配度是否达到阈值
    5. 是否触发错误暂停
    """

    def __init__(self, config: StrategyConfig | None = None) -> None:
        self.config = config or StrategyConfig()
        # 运行时状态
        self._today_count: int = 0
        self._last_apply_at: datetime | None = None
        self._consecutive_errors: int = 0
        self._paused_until: datetime | None = None
        self._today_date: str = ""  # 用于跨天重置计数

    def _reset_if_new_day(self) -> None:
        """跨天重置今日计数器"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if today != self._today_date:
            self._today_date = today
            self._today_count = 0
            self._paused_until = None

    def check(self, match_score: float = 0.0) -> StrategyCheckResult:
        """检查当前是否允许投递。

        Args:
            match_score: 岗位匹配度分数 (0-100)

        Returns:
            StrategyCheckResult 包含是否允许及原因
        """
        self._reset_if_new_day()

        # 1. 检查是否启用
        if not self.config.enabled:
            return StrategyCheckResult(False, "自动投递功能已关闭")

        # 2. 检查是否因错误暂停
        if self._paused_until and datetime.now(timezone.utc) < self._paused_until:
            return StrategyCheckResult(
                False,
                f"因连续错误暂停，恢复时间: {self._paused_until.strftime('%H:%M')}",
                self._paused_until,
            )

        # 3. 检查时间段
        now = datetime.now()
        try:
            start_h, start_m = map(int, self.config.time_window_start.split(":"))
            end_h, end_m = map(int, self.config.time_window_end.split(":"))
            current_t = now.time()
            start_t = time(start_h, start_m)
            end_t = time(end_h, end_m)

            if not (start_t <= current_t <= end_t):
                return StrategyCheckResult(
                    False,
                    f"当前不在投递时间段内（{self.config.time_window_start} - {self.config.time_window_end}）",
                )
        except (ValueError, AttributeError):
            pass  # 时间格式错误时跳过时间段检查

        # 4. 检查每日上限
        if self._today_count >= self.config.daily_limit:
            return StrategyCheckResult(
                False,
                f"今日投递已达上限（{self.config.daily_limit}次）",
                datetime.now(timezone.utc).replace(
                    hour=0, minute=0, second=0, microsecond=0
                )
                + __import__("datetime").timedelta(days=1),
            )

        # 5. 检查匹配度阈值
        if match_score < self.config.min_match_score and match_score > 0:
            return StrategyCheckResult(
                False,
                f"匹配度 {match_score:.0f}% 低于阈值 {self.config.min_match_score}%",
            )

        return StrategyCheckResult(True, "允许投递")

    def record_success(self) -> None:
        """记录一次成功的投递"""
        self._today_count += 1
        self._last_apply_at = datetime.now(timezone.utc)
        self._consecutive_errors = 0

    def record_error(self) -> None:
        """记录一次投递错误，连续错误达到上限时暂停"""
        self._consecutive_errors += 1
        if (
            self.config.pause_on_error
            and self._consecutive_errors >= self.config.max_consecutive_errors
        ):
            # 暂停 30 分钟
            self._paused_until = datetime.now(timezone.utc) + __import__(
                "datetime"
            ).timedelta(minutes=30)
            logger.warning(
                "strategy_paused",
                consecutive_errors=self._consecutive_errors,
                paused_until=self._paused_until.isoformat(),
            )

    async def wait_interval(self) -> None:
        """按策略配置的随机间隔等待"""
        seconds = random.randint(
            self.config.min_interval_seconds,
            self.config.max_interval_seconds,
        )
        logger.debug("strategy_wait", seconds=seconds)
        await asyncio.sleep(seconds)

    def get_stats(self) -> dict[str, Any]:
        """获取当前策略运行统计"""
        self._reset_if_new_day()
        return {
            "today_count": self._today_count,
            "daily_limit": self.config.daily_limit,
            "consecutive_errors": self._consecutive_errors,
            "paused": self._paused_until is not None
            and datetime.now(timezone.utc) < self._paused_until,
            "last_apply_at": self._last_apply_at.isoformat()
            if self._last_apply_at
            else None,
            "mode": self.config.mode,
            "enabled": self.config.enabled,
        }

    def update_config(self, new_config: dict[str, Any]) -> StrategyConfig:
        """更新策略配置"""
        self.config = StrategyConfig.from_dict(new_config)
        return self.config

    def reset_errors(self) -> None:
        """手动重置错误计数（管理员操作）"""
        self._consecutive_errors = 0
        self._paused_until = None

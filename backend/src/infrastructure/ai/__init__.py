"""AI 适配器包 — DeepSeek API 客户端。"""

from .cost_control import AICostController, ai_cost_controller
from .deepseek_client import DeepSeekClient, DeepSeekAPIError, deepseek_client
from .prompts import (
    CHAT_REPLY_PROMPT,
    INTERVIEW_EXTRACT_PROMPT,
    JOB_MATCH_PROMPT,
    RESUME_OPTIMIZE_PROMPT,
)

__all__ = [
    "AICostController",
    "ai_cost_controller",
    "CHAT_REPLY_PROMPT",
    "DeepSeekAPIError",
    "DeepSeekClient",
    "deepseek_client",
    "INTERVIEW_EXTRACT_PROMPT",
    "JOB_MATCH_PROMPT",
    "RESUME_OPTIMIZE_PROMPT",
]

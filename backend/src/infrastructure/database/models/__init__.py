"""
ORM 模型包。

导入所有模型以确保它们被注册到 SQLAlchemy Base.metadata，
这是 Alembic 自动生成迁移所必需的。

每个模型文件中的类继承自 Base，导入时会自动触发
DeclarativeBase 的元数据注册机制（通过 __init_subclass__）。
"""

from src.infrastructure.database.models.user import User   # noqa: F401
from src.infrastructure.database.models.resume import Resume  # noqa: F401
from src.infrastructure.database.models.job import Job  # noqa: F401
from src.infrastructure.database.models.analysis_report import AnalysisReport  # noqa: F401
from src.infrastructure.database.models.application import Application  # noqa: F401
from src.infrastructure.database.models.message import Message  # noqa: F401
from src.infrastructure.database.models.interview import Interview  # noqa: F401
from src.infrastructure.database.models.platform_account import PlatformAccount  # noqa: F401

__all__ = [
    "User",
    "Resume",
    "Job",
    "AnalysisReport",
    "Application",
    "Message",
    "Interview",
    "PlatformAccount",
]

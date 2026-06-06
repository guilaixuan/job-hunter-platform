"""
Alembic 异步迁移环境配置。

本模块负责：
1. 从项目 settings 读取数据库连接串（支持环境变量覆盖）
2. 将 SQLAlchemy ORM Base.metadata 注册为目标元数据
3. 以异步引擎（asyncpg）执行在线迁移（Online 模式）
4. 开启 compare_type=True 以便自动检测列类型变更
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

# ---------------------------------------------------------------------------
# 第一步：读取 alembic.ini 中的 [alembic] 节，绑定到 Alembic 内部的日志配置
# ---------------------------------------------------------------------------
config = context.config

# 设置日志格式（复用 alembic.ini 中的 [formatter_generic]）
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ---------------------------------------------------------------------------
# 第二步：从项目 settings 加载 DATABASE_URL
# 优先级：环境变量 > src/config.py 中的默认值
# ---------------------------------------------------------------------------
from src.config import settings

# 使用 settings.database_url 作为数据库连接串
# 默认值已在 config.py 中定义，可通过 .env 文件或系统环境变量覆盖
DATABASE_URL = settings.database_url

# 将连接串写入 Alembic 的运行时配置，方便模板/脚本引用
config.set_main_option("sqlalchemy.url", DATABASE_URL)

# ---------------------------------------------------------------------------
# 第三步：导入 ORM Base，注册 target_metadata
# Base.metadata 包含所有继承自 Base 的表模型的元信息
# ---------------------------------------------------------------------------
from src.infrastructure.database.base import Base  # noqa: E402
from src.infrastructure.database.models import *  # noqa: E402, F401, F403

# target_metadata 告诉 Alembic "要追踪哪些表的 DDL 变更"
target_metadata = Base.metadata

# 可选：排除特定表（如 Alembic 自身版本表）
# target_metadata = Base.metadata
# for table_name in ("spatial_ref_sys",):
#     if table_name in target_metadata.tables:
#         target_metadata.remove(target_metadata.tables[table_name])


# ---------------------------------------------------------------------------
# 离线模式（Offline）—— 生成 SQL 脚本，不连接数据库
# 用法：alembic upgrade head --sql > migration.sql
# ---------------------------------------------------------------------------
def run_migrations_offline() -> None:
    """以离线模式运行迁移，输出纯 SQL 而不实际执行。

    适合需要人工审核 SQL 后再应用到数据库的场景。
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,  # 将参数值直接内联到 SQL 中
        dialect_opts={"paramstyle": "named"},
        compare_type=True,  # 自动检测列类型变更（如 VARCHAR 长度调整）
    )

    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------------
# 同步包装器：在线模式入口
# 因为 Alembic 顶层 API 是同步的，需要手动跑事件循环来驱动异步引擎
# ---------------------------------------------------------------------------
def do_run_migrations(connection) -> None:
    """在给定的同步连接上执行迁移。

    ``connection`` 由 AsyncConnection.run_sync() 回调注入，
    是一个同步的 sqlalchemy.engine.Connection，可直接用于 context.configure()。
    """
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,  # 自动检测列类型变更
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """创建异步引擎并以在线模式运行迁移。

    生产环境中 DATABASE_URL 应来自环境变量，不依赖 alembic.ini 中的硬编码值。
    """
    connectable = create_async_engine(DATABASE_URL, echo=False)

    async with connectable.begin() as connection:
        # 使用 run_sync 将同步 context 在异步连接上执行
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


# ---------------------------------------------------------------------------
# 在线模式（Online）—— 连接数据库并实时执行 DDL
# ---------------------------------------------------------------------------
def run_migrations_online() -> None:
    """以在线模式运行迁移，连接数据库并实时执行 DDL 变更。

    这是 `alembic upgrade head` 的默认执行路径。
    """
    asyncio.run(run_async_migrations())


# ---------------------------------------------------------------------------
# Alembic 入口：根据模式选择离线或在线执行
# ---------------------------------------------------------------------------
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

"""
异步数据库会话管理模块。

提供：
- async_engine：SQLAlchemy 异步引擎，基于 settings.database_url
- async_session_factory：异步会话工厂（async_sessionmaker）
- get_db：FastAPI 依赖注入生成器，自动管理会话生命周期
- init_db：开发环境一键建表工具

数据库驱动要求：
    使用 asyncpg（PostgreSQL 异步驱动），DATABASE_URL 格式：
    postgresql+asyncpg://user:password@host:port/database

若配置中缺少 +asyncpg 驱动标识，模块会自动补全。
"""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.config import settings


def _ensure_asyncpg_driver(url: str) -> str:
    """
    确保 DATABASE_URL 使用 asyncpg 异步驱动。

    如果 URL 以 postgresql:// 开头但没有 +asyncpg，
    则自动插入 +asyncpg 驱动标识。

    Args:
        url: 原始数据库连接字符串

    Returns:
        修正后的连接字符串（保证包含 asyncpg 驱动）

    Example:
        >>> _ensure_asyncpg_driver("postgresql://localhost/db")
        "postgresql+asyncpg://localhost/db"
        >>> _ensure_asyncpg_driver("postgresql+asyncpg://localhost/db")
        "postgresql+asyncpg://localhost/db"  # 不变
    """
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql+") and "+asyncpg" not in url:
        # 处理 postgresql+psycopg:// 等其他同步驱动的情况
        url = url.replace("postgresql+", "postgresql+asyncpg://", 1)
    return url


# 修正并获取最终的数据库连接字符串
_database_url = _ensure_asyncpg_driver(settings.database_url)

# 创建异步引擎
# echo=True 时打印所有 SQL（由 app_debug 控制，仅开发环境）
# pool_size 可根据业务负载调整
async_engine = create_async_engine(
    _database_url,
    echo=settings.app_debug,
    pool_size=20,          # 连接池大小
    max_overflow=10,       # 超出 pool_size 时额外可创建的连接数
    pool_pre_ping=True,    # 使用前先 ping 测试连接有效性
)

# 创建异步会话工厂
# expire_on_commit=False：提交后不过期已加载对象，避免后续访问触发懒加载查询
async_session_factory = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI 依赖注入：获取数据库会话。

    每次请求自动创建会话，请求结束后自动关闭。
    结合 async with 上下文管理器确保异常时也能正确释放连接。

    用法：
        @router.get("/items")
        async def list_items(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Item))
            return result.scalars().all()

    Yields:
        AsyncSession: 异步数据库会话实例
    """
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            # async with 退出时会自动调用 await session.close()
            pass


async def init_db() -> None:
    """
    开发环境工具：根据所有已注册的 ORM 模型自动创建数据库表。

    内部通过 engine.begin() 开启事务，调用 Base.metadata.create_all()。
    表已存在时跳过（不会重复创建或覆盖）。

    注意：
        ⚠️ 仅用于开发环境！生产环境应使用 Alembic 等迁移工具管理表结构。
        ⚠️ 需要先 import 所有模型模块，确保模型类已注册到 Base.metadata。

    用法：
        # 在应用启动事件中调用
        from src.infrastructure.database.session import init_db

        @app.on_event("startup")
        async def startup():
            await init_db()
    """
    from src.infrastructure.database.base import Base  # noqa: F811

    async with async_engine.begin() as conn:
        # run_sync 将同步的 create_all 放到异步连接中执行
        await conn.run_sync(Base.metadata.create_all)

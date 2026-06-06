"""
SQLAlchemy 声明式基类模块。

提供：
- Base：所有 ORM 模型的基类，继承自 DeclarativeBase
- 自动表名生成：将 ClassName（大驼峰）自动转换为 class_name（snake_case）
- pgvector 向量类型：从 pgvector.sqlalchemy 导入 Vector，用于 AI 向量相似度搜索

使用示例：
    from src.infrastructure.database.base import Base, Vector
    from sqlalchemy.orm import Mapped, mapped_column

    class Resume(Base):
        title: Mapped[str] = mapped_column(String(255), comment="简历标题")
        embedding: Mapped[list[float]] = mapped_column(Vector(1536), comment="文本向量")
"""

import re

from sqlalchemy.orm import DeclarativeBase, declared_attr
from pgvector.sqlalchemy import Vector  # noqa: F401  # 导入即导出，供模型使用


def camel_to_snake(name: str) -> str:
    """
    将大驼峰（PascalCase）转换为蛇形（snake_case）。

    转换规则：
    - UserProfile   -> user_profile
    - ResumeVector   -> resume_vector
    - HTTPResponse   -> http_response
    - ABC            -> abc
    - GPT4Model      -> gpt4_model

    Args:
        name: 大驼峰命名的类名字符串

    Returns:
        snake_case 格式的字符串
    """
    # 第一步：在小写/数字后紧跟大写字母的位置插入下划线
    # 例：GPT4Model -> GPT4_Model，UserProfile -> User_Profile
    s1 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    # 第二步：在大写字母后紧跟小写字母的位置插入下划线（处理连续大写前缀）
    # 例：GPT4_Model -> GPT_4_Model，User_Profile 不变
    s2 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s1)
    return s2.lower()


class Base(DeclarativeBase):
    """
    ORM 声明式基类。

    所有数据库表模型必须继承此类。子类无需手动指定 __tablename__，
    框架会自动将类名转换为 snake_case 作为表名。

    手动指定表名（覆盖自动生成）：
        class MyModel(Base):
            __tablename__ = "custom_table_name"
    """

    @declared_attr.directive
    def __tablename__(cls) -> str:
        """自动生成表名：将类名从大驼峰转换为 snake_case。"""
        return camel_to_snake(cls.__name__)

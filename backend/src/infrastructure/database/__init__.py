"""
Database module - SQLAlchemy core exports.

Provides:
- Base: declarative base class for ORM models
- get_db: FastAPI dependency that yields a database session
- init_db: one-shot initializer that creates all tables
- Vector: pgvector extension column type for similarity search
"""

from .base import Base, Vector
from .session import get_db, init_db

__all__ = ["Base", "get_db", "init_db", "Vector"]

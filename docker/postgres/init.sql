-- ============================================================================
-- PostgreSQL 初始化脚本
-- 用途：在 PostgreSQL 容器首次启动时自动执行，创建必要的扩展。
--       所有业务表由 Alembic 迁移管理，不在此文件中创建。
-- 执行时机：docker-compose up 时由 postgres 镜像的 /docker-entrypoint-initdb.d/ 自动加载。
-- ============================================================================

-- pgvector：向量存储与相似度搜索（用于 AI / RAG 场景）
CREATE EXTENSION IF NOT EXISTS vector;

-- uuid-ossp：生成 UUID（v1/v3/v4/v5），用于分布式主键
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

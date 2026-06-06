---
name: generate-db-schema
description: 生成完整的数据库 DDL（表结构、索引、约束、迁移脚本）。触发：设计数据库、生成建表语句、数据库迁移。
---

# 生成数据库表结构 (Generate DB Schema)

利用 postgres MCP Server 根据业务需求生成完整 DDL：表结构、索引、约束、comment 和迁移脚本。

## 触发条件

- "设计数据库表结构"
- "生成 DDL"
- "根据这个 Model 建表"
- "生成迁移脚本"

## 工作流

### 1. 确认业务实体

从需求文档或 PRD 中提取实体定义，确认：
- 表名和用途
- 字段列表及类型
- 关联关系（一对一 / 一对多 / 多对多）
- 索引需求

### 2. 生成 DDL

```sql
-- ============================================
-- 表: sys_user (用户表)
-- 模块: 系统管理
-- ============================================
CREATE TABLE IF NOT EXISTS sys_user (
  id            BIGSERIAL       PRIMARY KEY,
  username      VARCHAR(64)     NOT NULL UNIQUE,
  password_hash VARCHAR(128)    NOT NULL,
  real_name     VARCHAR(64)     NOT NULL DEFAULT '',
  email         VARCHAR(128)    DEFAULT '',
  phone         VARCHAR(20)     DEFAULT '',
  avatar_url    VARCHAR(512)    DEFAULT '',
  status        SMALLINT        NOT NULL DEFAULT 1,  -- 1=正常 2=禁用 3=注销
  last_login_at TIMESTAMPTZ,
  created_at    TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
  updated_at    TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
  deleted_at    TIMESTAMPTZ                              -- 软删除
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_sys_user_status   ON sys_user(status);
CREATE INDEX IF NOT EXISTS idx_sys_user_email    ON sys_user(email) WHERE email <> '';
CREATE INDEX IF NOT EXISTS idx_sys_user_deleted  ON sys_user(deleted_at);

-- 注释
COMMENT ON TABLE  sys_user                IS '用户表';
COMMENT ON COLUMN sys_user.id             IS '主键';
COMMENT ON COLUMN sys_user.username       IS '用户名（登录账号）';
COMMENT ON COLUMN sys_user.password_hash  IS '密码 hash（bcrypt，cost=10）';
COMMENT ON COLUMN sys_user.status         IS '状态：1=正常 2=禁用 3=注销';
COMMENT ON COLUMN sys_user.deleted_at     IS '软删除时间';

-- 关联表: sys_user_role (用户-角色 多对多)
CREATE TABLE IF NOT EXISTS sys_user_role (
  id         BIGSERIAL    PRIMARY KEY,
  user_id    BIGINT       NOT NULL REFERENCES sys_user(id),
  role_id    BIGINT       NOT NULL REFERENCES sys_role(id),
  created_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
  UNIQUE (user_id, role_id)
);

CREATE INDEX IF NOT EXISTS idx_sys_user_role_user ON sys_user_role(user_id);
CREATE INDEX IF NOT EXISTS idx_sys_user_role_role ON sys_user_role(role_id);

COMMENT ON TABLE sys_user_role IS '用户角色关联表';
```

### 3. 生成迁移脚本

```sql
-- 迁移文件: src/db/migrations/0001_create_user_tables.sql
-- Up Migration
BEGIN;

CREATE TABLE IF NOT EXISTS sys_user (
  -- ... (完整 DDL)
);

CREATE TABLE IF NOT EXISTS sys_role (
  -- ... (完整 DDL)
);

CREATE TABLE IF NOT EXISTS sys_user_role (
  -- ... (完整 DDL)
);

COMMIT;

-- Down Migration (回滚）
-- BEGIN;
-- DROP TABLE IF EXISTS sys_user_role;
-- DROP TABLE IF EXISTS sys_role;
-- DROP TABLE IF EXISTS sys_user;
-- COMMIT;
```

### 4. 用 postgres MCP 执行验证

```
pg_query → 执行 DDL
pg_list_tables → 确认表已创建
pg_describe_table "sys_user" → 验证表结构
```

### 5. 生成 ER 图描述

```mermaid
erDiagram
    SYS_USER ||--o{ SYS_USER_ROLE : has
    SYS_ROLE ||--o{ SYS_USER_ROLE : assigned_to
    SYS_ROLE ||--o{ SYS_ROLE_PERMISSION : has
    SYS_PERMISSION ||--o{ SYS_ROLE_PERMISSION : assigned_to

    SYS_USER {
        bigint id PK
        varchar username UK
        varchar password_hash
        varchar real_name
        varchar email
        smallint status
        timestamptz created_at
    }

    SYS_ROLE {
        bigint id PK
        varchar role_name UK
        varchar role_code UK
        smallint status
    }
```

## 设计规范

### 通用字段（所有表必备）

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | BIGSERIAL | PK | 主键自增 |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | 创建时间 |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT NOW() | 更新时间 |
| deleted_at | TIMESTAMPTZ | 可为 NULL | 软删除标记 |

### 命名规范

| 对象 | 命名规则 | 示例 |
|------|---------|------|
| 表名 | `{模块前缀}_{snake_case}` | `sys_user`, `job_application` |
| 主键 | `id` | `id` |
| 外键 | `{ref_table}_id` | `user_id`, `role_id` |
| 唯一索引 | `uk_{table}_{column}` | `uk_sys_user_username` |
| 普通索引 | `idx_{table}_{column}` | `idx_sys_user_status` |

### 字段设计红线

- ❌ 禁止使用 `ENUM` → 用 `SMALLINT` + COMMENT
- ❌ 禁止 `FLOAT/DOUBLE` 存金额 → `DECIMAL(18,2)` 或 `BIGINT`(分)
- ✅ 所有 VARCHAR 指定合理长度
- ✅ 状态字段 COMMENT 列出所有枚举值
- ✅ ORM 层声明关系，DB 不建外键约束（项目约定除外）

## 依赖

- postgres MCP Server: `@yawlabs/postgres-mcp`

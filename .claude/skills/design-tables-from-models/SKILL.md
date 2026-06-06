---
name: design-tables-from-models
description: 从数据模型/实体定义自动生成数据库 DDL 建表语句。触发：设计表结构、从 Model 生成 SQL、DDL 生成。
---

# 从模型设计表结构 (Design Tables From Models)

通过 postgres MCP Server 将数据模型定义转换为标准 DDL 建表语句。

## 触发条件

- 用户提供了数据模型/实体定义（字段名 + 类型 + 约束），要求生成建表 SQL
- 用户说"帮我设计数据库表"、"生成 DDL"、"创建表"

## 工作流

### 1. 理解模型定义

询问用户或从上下文中获取：
- 表名（遵循 `snake_case`、单数形式）
- 字段列表：名称、类型、约束（NOT NULL / DEFAULT / UNIQUE）
- 索引需求
- 是否由现有模型迁移

### 2. 生成 DDL

使用 postgres MCP 的 `pg_query` 工具执行 DDL：

```sql
CREATE TABLE IF NOT EXISTS schema.table_name (
  id BIGSERIAL PRIMARY KEY,
  field_name TYPE CONSTRAINTS,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE schema.table_name IS '表说明';
COMMENT ON COLUMN schema.table_name.field IS '字段说明';

CREATE INDEX IF NOT EXISTS idx_table_field ON schema.table_name(field);
```

### 3. 事后验证

生成 DDL 后使用 `pg_describe_table` 验证结构是否正确。

## 命名规范

| 项 | 规范 | 示例 |
|----|------|------|
| 表名 | `snake_case` 单数 | `user`, `order_item` |
| 字段名 | `snake_case` | `real_name`, `created_at` |
| 主键 | `id BIGSERIAL PRIMARY KEY` | `id` |
| 外键字段 | `{ref_table}_id` | `user_id` |
| 唯一索引 | `uk_{field}` | `uk_email` |
| 普通索引 | `idx_{table}_{field}` | `idx_user_status` |

## 字段类型映射

| 业务含义 | PostgreSQL 类型 |
|---------|----------------|
| 主键自增 | `BIGSERIAL` |
| 短文本 | `VARCHAR(N)` |
| 长文本 | `TEXT` |
| 整数 | `INTEGER` / `BIGINT` |
| 布尔 | `BOOLEAN` |
| 金额 | `DECIMAL(18,2)` 或 `BIGINT`（分） |
| JSON | `JSONB` |
| 时间戳 | `TIMESTAMPTZ` |
| 枚举/状态 | `SMALLINT` + COMMENT |
| 软删除 | `deleted_at TIMESTAMPTZ` |

## 安全要点

- ✅ 先 `pg_list_tables` 检查表是否已存在
- ✅ 生产环境加 `IF NOT EXISTS`
- ❌ 禁止 `DROP TABLE` 后重建
- ❌ 禁止在 DDL 中硬编码环境相关的 schema

## 示例对话

用户："帮我设计一个 user 表，有 username、email、password_hash、status 字段"

→ 先确认：字段类型、约束、索引需求
→ 生成完整 DDL + 注释 + 索引
→ 执行并验证

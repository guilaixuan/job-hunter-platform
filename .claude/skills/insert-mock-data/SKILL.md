---
name: insert-mock-data
description: 向数据库表批量插入模拟/测试数据。触发：造测试数据、Mock 数据填充、数据种子。
---

# 插入模拟数据 (Insert Mock Data)

通过 postgres MCP Server 向指定表批量插入模拟数据用于开发测试。

## 触发条件

- 用户说"造点测试数据"、"插入 Mock 数据"、"填充种子数据"、"生成模拟数据"

## 工作流

### 1. 了解目标表结构

先用 `pg_describe_table` 获取表的所有列、类型、约束：

```
请先帮我看看 {table_name} 表有哪些字段
```

### 2. 确认数据规则

向用户确认或从上下文推断：
- 插入多少条？默认 10 条
- 哪些字段需要真实值（如关联 ID 从已有表取）
- 哪些字段随机生成
- 是否允许覆盖已有数据（默认 INSERT 新行，冲突跳过）

### 3. 生成 INSERT 语句

使用 postgres MCP 的 `pg_query` 执行批量插入：

```sql
INSERT INTO schema.table_name (col1, col2, col3)
VALUES
  (val1, val2, val3),
  (val4, val5, val6)
ON CONFLICT DO NOTHING
RETURNING id;
```

### 4. 数据生成策略

| 字段类型 | Mock 策略 |
|---------|----------|
| 用户名 | `user_{000-999}` |
| 邮箱 | `user{N}@example.com` |
| 手机号 | `138{00000000-99999999}` |
| 名称 | 随机中文姓名（从常见姓+名组合） |
| 金额 | `ROUND(RANDOM() * 10000, 2)` |
| 状态 | 从枚举值随机取 |
| 时间 | `NOW() - INTERVAL '{N} days'` |
| UUID | `gen_random_uuid()` |
| 外键 | 从关联表 `SELECT id FROM ref_table ORDER BY RANDOM() LIMIT 1` |

### 5. 事后验证

```sql
SELECT COUNT(*) FROM table_name;
SELECT * FROM table_name ORDER BY id DESC LIMIT 5;
```

## 安全要点

- ✅ 始终在事务中执行，出错回滚
- ✅ 使用 `ON CONFLICT DO NOTHING` 避免重复
- ❌ 禁止在生产环境执行
- ❌ 禁止超过 10000 条的大批量插入（用 pg_dump/COPY 代替）
- ❌ 不要给密码字段生成弱口令

## 示例对话

用户："给 user 表造 20 条测试数据"

→ 先 `pg_describe_table` 看字段
→ 确认规则：密码用 bcrypt hash、邮箱格式、状态分布
→ 生成 20 条 INSERT
→ 执行并确认结果

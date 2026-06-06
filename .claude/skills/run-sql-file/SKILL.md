---
name: run-sql-file
description: 读取并执行 SQL 文件（迁移脚本、种子数据等）。触发：执行 SQL 文件、运行迁移脚本、导入数据库备份。
---

# 执行 SQL 文件 (Run SQL File)

读取本地 SQL 文件并逐条或批量执行，支持迁移脚本、种子数据、DDL 文件。

## 触发条件

- 用户说"执行这个 SQL 文件"、"运行迁移"、"导入 SQL"、"跑一下 xxx.sql"

## 工作流

### 1. 读取 SQL 文件

使用 Read 工具读取目标 `.sql` 文件。

### 2. 审查 SQL 内容

执行前检查：
- 是否包含 `DROP` / `TRUNCATE` 等危险操作
- 是否有 `CREATE EXTENSION`（需要超级用户权限）
- 语句是否按正确顺序排列（先建表 → 再建索引 → 再插入数据）
- 是否符合项目命名规范

### 3. 选择执行策略

| SQL 文件特征 | 策略 |
|-------------|------|
| 纯 DDL（CREATE/ALTER） | 逐语句执行，出错立即停止 |
| 纯 DML（INSERT/UPDATE） | 事务包裹批量执行 |
| 混合 | 先跑 DDL 验证无误，再跑 DML |
| 含函数/触发器 | 特别注意 `$$` 分隔符 |

### 4. 执行

使用 postgres MCP 的 `pg_query` 逐条执行：

```sql
-- 单条执行
SELECT pg_query('CREATE TABLE ...');
```

对于大文件（>50 行），拆分为多个 `pg_query` 调用，每条 SQL 独立执行。

### 5. 验证结果

- `pg_list_tables` 确认新表已创建
- `pg_describe_table` 验证表结构
- `SELECT COUNT(*)` 确认数据已导入

## 安全要点

- ✅ 执行前完整预览 SQL 内容
- ✅ 在开发/测试库先验证
- ✅ 包含 `DROP TABLE` 时必须用户二次确认
- ❌ 禁止跳过审查直接执行
- ❌ 生产环境需用户显式授权
- ❌ 超大文件（>1000 行）建议用 psql CLI 代替

## 示例对话

用户："帮我执行 src/db/migrations/001_init.sql"

→ 读取文件内容
→ 审查：3 个 CREATE TABLE、5 个 CREATE INDEX、无危险操作
→ 逐条执行 DDL
→ 验证所有表已创建

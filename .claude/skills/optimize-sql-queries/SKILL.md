---
name: optimize-sql-queries
description: 优化岗位搜索、匹配度查询、投递记录统计等 SQL 语句的性能。触发：SQL 优化、慢查询分析、查询性能调优。
---

# SQL 查询优化 (Optimize SQL Queries)

利用 postgres MCP 的 `pg_explain`、`pg_top_queries`、`pg_unused_indexes` 等工具分析和优化 SQL 查询。

## 触发条件

- "优化这个 SQL"
- "SQL 执行太慢"
- "分析慢查询"
- "查询性能调优"

## 工作流

### 1. 识别慢查询

```sql
-- 使用 postgres MCP 查找慢查询
pg_top_queries → 获取 Top 10 耗时查询
pg_explain "SELECT ..." → 查看执行计划
pg_unused_indexes → 找出未使用的索引（可删除）
pg_table_bloat → 检查表膨胀
```

### 2. 分析执行计划

```sql
-- 获取详细执行计划
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT
  j.id,
  j.title,
  j.company_name,
  j.salary_min,
  j.salary_max,
  j.location,
  COUNT(ja.id) AS apply_count
FROM job j
LEFT JOIN job_application ja ON ja.job_id = j.id
WHERE j.status = 1
  AND j.location LIKE '%北京%'
  AND j.salary_max >= 15000
GROUP BY j.id
ORDER BY j.updated_at DESC
LIMIT 20;
```

### 3. 常见性能问题速查

```typescript
interface QueryIssue {
  pattern: string;       // 问题模式
  detection: string;     // 检测方法
  fix: string;           // 修复建议
  impact: string;        // 性能影响
}

const COMMON_ISSUES: QueryIssue[] = [
  {
    pattern: 'SELECT *',
    detection: '执行计划中出现 Seq Scan + 大量列',
    fix: '仅 SELECT 需要的字段，减少 I/O',
    impact: '🟡 中等 — 浪费带宽和内存',
  },
  {
    pattern: '缺少索引',
    detection: 'EXPLAIN 中出现 Seq Scan + Filter',
    fix: '为 WHERE / JOIN / ORDER BY 列建索引',
    impact: '🔴 高 — 全表扫描',
  },
  {
    pattern: 'LIKE "%xxx" 前缀通配',
    detection: 'EXPLAIN 中 Index Cond 变为 Filter',
    fix: '使用全文搜索 (tsvector) 或 pg_trgm 索引',
    impact: '🔴 高 — 索引失效',
  },
  {
    pattern: 'N+1 查询',
    detection: '代码中循环调用单条查询',
    fix: '合并为 JOIN 或 IN (...)',
    impact: '🔴 高 — N 倍查询开销',
  },
  {
    pattern: '函数包裹索引列',
    detection: 'WHERE DATE(created_at) = "2026-01-01"',
    fix: 'WHERE created_at >= "2026-01-01" AND created_at < "2026-01-02"',
    impact: '🔴 高 — 索引失效',
  },
  {
    pattern: 'JOIN 顺序不佳',
    detection: '多表 JOIN 时未用小表驱动大表',
    fix: '重排 JOIN 顺序，先过滤小表',
    impact: '🟡 中等',
  },
  {
    pattern: '隐式类型转换',
    detection: 'WHERE varchar_col = 123',
    fix: 'WHERE varchar_col = "123"',
    impact: '🟡 中等 — 索引可能失效',
  },
  {
    pattern: '大数据量 OFFSET',
    detection: 'LIMIT 20 OFFSET 100000',
    fix: '使用游标分页 WHERE id > :last_id',
    impact: '🟡 中等 — OFFSET 需扫描跳过行',
  },
  {
    pattern: '缺少连接池',
    detection: '每次请求新建连接',
    fix: '配置 pg-pool / pgbouncer',
    impact: '🔴 高 — 连接开销大',
  },
];
```

### 4. 优化示例：岗位搜索查询

#### 优化前（慢查询）
```sql
-- 执行时间: 3.2s
SELECT *
FROM job
WHERE status = 1
  AND (title LIKE '%前端%' OR company_name LIKE '%前端%' OR description LIKE '%前端%')
  AND location LIKE '%北京%'
ORDER BY created_at DESC
LIMIT 20 OFFSET 0;
```

**问题分析：**
1. `SELECT *` — 返回 50+ 列
2. 多列 OR `LIKE '%xxx%'` — 无法使用索引
3. `LIKE '%北京%'` — 前缀通配，索引失效

#### 优化后
```sql
-- 执行时间: 45ms
-- Step 1: 添加全文搜索向量
ALTER TABLE job ADD COLUMN search_vector tsvector
  GENERATED ALWAYS AS (
    setweight(to_tsvector('simple', coalesce(title, '')), 'A') ||
    setweight(to_tsvector('simple', coalesce(company_name, '')), 'B')
  ) STORED;

CREATE INDEX idx_job_search ON job USING GIN(search_vector);

-- Step 2: 改写查询
SELECT
  id, title, company_name, salary_min, salary_max, location, updated_at
FROM job
WHERE status = 1
  AND search_vector @@ to_tsquery('simple', '前端')
  AND location = '北京'  -- 精确匹配 + 索引
ORDER BY updated_at DESC
LIMIT 20;
```

### 5. 岗位搜索场景索引建议

```sql
-- 岗位表核心索引
CREATE INDEX idx_job_status        ON job(status) WHERE status = 1;
CREATE INDEX idx_job_location      ON job(location);
CREATE INDEX idx_job_salary        ON job(salary_max);
CREATE INDEX idx_job_updated       ON job(updated_at DESC);
CREATE INDEX idx_job_search        ON job USING GIN(search_vector);  -- 全文搜索
CREATE INDEX idx_job_tags          ON job USING GIN(tags);           -- 标签数组

-- 复合索引（覆盖常用组合查询）
CREATE INDEX idx_job_location_salary ON job(location, salary_max)
  WHERE status = 1;

-- 投递记录索引
CREATE INDEX idx_application_job   ON job_application(job_id);
CREATE INDEX idx_application_user  ON job_application(user_id);
CREATE UNIQUE INDEX uk_application ON job_application(user_id, job_id);  -- 防重复投递
```

### 6. 优化检查清单

| # | 检查项 | 工具 |
|---|--------|------|
| 1 | 识别慢查询 | `pg_top_queries` |
| 2 | 查看执行计划 | `EXPLAIN (ANALYZE, BUFFERS)` |
| 3 | 检查索引使用 | `pg_unused_indexes` / `pg_missing_indexes` |
| 4 | 检查表膨胀 | `pg_table_bloat` |
| 5 | 检查连接数 | `SELECT count(*) FROM pg_stat_activity` |
| 6 | 检查锁等待 | `SELECT * FROM pg_locks WHERE NOT granted` |
| 7 | 验证优化效果 | 对比优化前后 `EXPLAIN ANALYZE` |

## 依赖

- postgres MCP Server: `@yawlabs/postgres-mcp`

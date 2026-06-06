---
name: inspect-celery-queue
description: 通过 Redis 查看 Celery 任务队列的待处理任务数、失败任务数、执行状态。触发：队列监控、任务状态查询、Celery 诊断。
---

# 检查任务队列 (Inspect Celery Queue)

利用 Redis MCP 查看 Celery 任务队列的状态和健康度。

## 触发条件

- "查看任务队列状态"
- "Celery 有多少待处理任务"
- "查看失败任务"
- "队列堆积情况"

## 工作流

### 1. 查看队列概览

Celery 默认使用 Redis Key 存储任务：

```
celery           → 任务队列 List（待执行任务）
unacked          → 已取走但未确认的任务
celery:conf      → 配置信息
```

```bash
# 使用 Redis MCP 查询队列长度
LLEN celery              → 主队列待处理数
LLEN unacked             → 未确认任务数
KEYS celery:*            → 查看所有 Celery 相关 Key
```

### 2. 检查失败/重试任务

```bash
# 查看失败任务索引
ZCARD celery:task:failures                 → 失败任务总数
ZREVRANGE celery:task:failures 0 9         → 最近 10 个失败任务
ZREVRANGE celery:task:retries 0 9          → 最近 10 个重试任务
```

### 3. 任务状态分析脚本

```typescript
// Celery 队列监控
import { createClient, type RedisClientType } from 'redis';

interface QueueHealth {
  queueName: string;
  pending: number;      // 等待执行
  active: number;       // 执行中
  failed: number;       // 失败
  retrying: number;     // 重试中
  scheduled: number;    // 定时任务
  status: 'healthy' | 'warning' | 'critical';
}

class CeleryQueueInspector {
  private client: RedisClientType;

  async getHealth(): Promise<QueueHealth[]> {
    const queues = await this.getQueueNames();
    const results: QueueHealth[] = [];

    for (const queue of queues) {
      const [
        pending,
        active,
        failed,
        retrying,
        scheduled,
      ] = await Promise.all([
        this.client.lLen(`celery:${queue}`),
        this.client.lLen(`celery:${queue}:active`),
        this.client.zCard(`celery:${queue}:failures`),
        this.client.zCard(`celery:${queue}:retries`),
        this.client.zCard(`celery:${queue}:scheduled`),
      ]);

      // 评估健康状态
      let status: QueueHealth['status'] = 'healthy';
      if (failed > 10 || pending > 1000) status = 'warning';
      if (failed > 50 || pending > 10000) status = 'critical';

      results.push({
        queueName: queue,
        pending,
        active,
        failed,
        retrying,
        scheduled,
        status,
      });
    }

    return results;
  }

  /** 获取最近的失败任务详情 */
  async getRecentFailures(queue: string, limit = 10) {
    const ids = await this.client.zRange(`celery:${queue}:failures`, 0, limit - 1, { REV: true });
    const tasks: Array<Record<string, unknown>> = [];

    for (const id of ids) {
      const taskData = await this.client.get(`celery:task:${id}`);
      if (taskData) {
        tasks.push(JSON.parse(taskData));
      }
    }

    return tasks;
  }

  /** 清空指定队列 */
  async purgeQueue(queue: string): Promise<number> {
    const deleted = await this.client.lLen(`celery:${queue}`);
    await this.client.del(`celery:${queue}`);
    return deleted;
  }

  private async getQueueNames(): Promise<string[]> {
    const keys = await this.client.keys('celery:*');
    const queues = new Set<string>();
    for (const key of keys) {
      const match = key.match(/^celery:(\w+)/);
      if (match && !['task', 'conf'].includes(match[1])) {
        queues.add(match[1]);
      }
    }
    return Array.from(queues);
  }
}
```

### 4. 输出健康报告

```markdown
## Celery 队列健康报告

**检查时间：** 2026-06-06 15:30

| 队列 | 待处理 | 执行中 | 失败 | 重试中 | 状态 |
|------|--------|--------|------|--------|------|
| default | 23 | 3 | 0 | 0 | ✅ healthy |
| job_crawl | 156 | 5 | 2 | 1 | ✅ healthy |
| job_apply | 8 | 1 | 0 | 0 | ✅ healthy |
| ai_generate | 0 | 0 | 0 | 0 | ✅ healthy |
| email | 452 | 10 | 3 | 2 | ⚠️ warning |

### 异常任务
| 队列 | 任务ID | 失败时间 | 错误信息 |
|------|--------|---------|---------|
| job_crawl | abc-123 | 15:28 | Connection timeout to zhipin.com |
| job_crawl | abc-124 | 15:25 | Rate limit exceeded |

### 建议
1. `email` 队列堆积 452 条，建议增加 worker 或暂停非关键邮件
2. `job_crawl` 的 2 个失败任务为网络超时，自动重试中
```

## 关键 Redis Key 映射

| Celery 概念 | Redis Key | 类型 |
|------------|-----------|------|
| 待执行任务 | `celery:{queue}` | List |
| 活跃任务 | `celery:{queue}:active` | List |
| 失败任务 | `celery:{queue}:failures` | ZSet（按时间排序）|
| 重试任务 | `celery:{queue}:retries` | ZSet |
| 定时任务 | `celery:{queue}:scheduled` | ZSet |
| 任务详情 | `celery:task:{task_id}` | String（JSON）|
| 结果后端 | `celery:result:{task_id}` | String |

## 应急操作

```bash
# 清空堆积队列
DEL celery:email

# 删除单个失败任务
ZREM celery:default:failures <task_id>

# 重新投递失败任务到队列
LPUSH celery:default <task_data_json>
```

## 依赖

- Redis MCP Server: `@gongrzhe/server-redis-mcp`

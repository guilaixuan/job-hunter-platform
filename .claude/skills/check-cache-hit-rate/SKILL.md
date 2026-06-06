---
name: check-cache-hit-rate
description: 检查 Redis 中岗位数据缓存、AI 响应缓存的命中率，优化缓存策略。触发：缓存命中率分析、缓存性能优化。
---

# 检查缓存命中率 (Check Cache Hit Rate)

利用 Redis MCP 分析岗位数据缓存和 AI 响应缓存的命中率，提供优化建议。

## 触发条件

- "查看缓存命中率"
- "Redis 缓存效率分析"
- "缓存优化建议"
- "岗位缓存命中率怎么样"

## 工作流

### 1. 收集 Redis INFO 指标

使用 Redis MCP 的 `INFO stats` 获取全局缓存命中/未命中数据：

```
keyspace_hits: 缓存命中次数
keyspace_misses: 缓存未命中次数
hit_rate = keyspace_hits / (keyspace_hits + keyspace_misses) × 100%
```

### 2. 分析热点 Key

使用 `--bigkeys` 和 `OBJECT FREQ` 分析高频访问的 Key：

```
redis-cli --bigkeys          → 找出体积最大的 Key
redis-cli --hotkeys          → 找出访问最频繁的 Key
```

### 3. 按业务模块分析

```typescript
// 缓存命中率分析脚本
import { createClient, type RedisClientType } from 'redis';

interface CacheStats {
  module: string;
  keyPattern: string;
  keysCount: number;
  totalMemory: string;
  avgTTL: number;
  estimatedHitRate: string;
  recommendation: string;
}

class CacheHitRateAnalyzer {
  private client: RedisClientType;

  async analyze(): Promise<CacheStats[]> {
    const info = await this.client.info('stats');
    const keyspaceHits = parseInt(info.match(/keyspace_hits:(\d+)/)?.[1] || '0');
    const keyspaceMisses = parseInt(info.match(/keyspace_misses:(\d+)/)?.[1] || '0');
    const totalOps = keyspaceHits + keyspaceMisses;
    const overallHitRate = totalOps > 0 ? ((keyspaceHits / totalOps) * 100).toFixed(1) : '0';

    console.log(`📊 全局缓存命中率: ${overallHitRate}%`);
    console.log(`   命中: ${keyspaceHits}, 未命中: ${keyspaceMisses}`);

    // 按模块分析
    const modules = [
      { module: '岗位缓存', pattern: 'job:*' },
      { module: 'AI响应缓存', pattern: 'ai:res:*' },
      { module: 'Session', pattern: 'session:*' },
      { module: '限流计数', pattern: 'ratelimit:*' },
    ];

    const stats: CacheStats[] = [];
    for (const { module, pattern } of modules) {
      const keys = await this.client.keys(pattern);
      let totalTTL = 0;
      let withTTL = 0;

      for (const key of keys.slice(0, 100)) { // 采样 100 个
        const ttl = await this.client.ttl(key);
        if (ttl > 0) {
          totalTTL += ttl;
          withTTL++;
        }
      }

      const memory = await this.client.memoryUsage?.(pattern) || 'N/A';
      
      stats.push({
        module,
        keyPattern: pattern,
        keysCount: keys.length,
        totalMemory: typeof memory === 'string' ? memory : `${(memory / 1024).toFixed(1)}KB`,
        avgTTL: withTTL > 0 ? Math.round(totalTTL / withTTL) : -1,
        estimatedHitRate: '-',
        recommendation: this.getRecommendation(module, keys.length, withTTL > 0 ? Math.round(totalTTL / withTTL) : -1),
      });
    }

    return stats;
  }

  private getRecommendation(module: string, keyCount: number, avgTTL: number): string {
    if (keyCount === 0) return '⚠️ 无缓存数据，建议预热';
    if (avgTTL === -1) return '⚠️ 未设置过期时间，建议添加 TTL 避免内存溢出';
    if (avgTTL < 300) return '💡 TTL 较短，高并发下可能频繁回源';
    if (avgTTL > 86400) return '💡 TTL 过长，数据更新可能不及时';
    if (keyCount > 10000) return '⚠️ Key 数量过多，建议使用 Hash 聚合存储';
    return '✅ 配置合理';
  }
}
```

### 4. 缓存优化建议

| 问题 | 建议 | Redis 命令 |
|------|------|-----------|
| 命中率 < 50% | 延长 TTL，增加预热 | `EXPIRE key 3600` |
| 命中率 > 95% | 当前策略良好，可适当降低内存 | - |
| 内存超限 | 启用 LRU 淘汰 | `CONFIG SET maxmemory-policy allkeys-lru` |
| Key 数量爆炸 | 用 Hash 聚合同模块 Key | `HSET job:cache id1 val1` |
| 无 TTL 的 Key | 设置合理过期时间 | `EXPIRE key 1800` |

### 5. 输出报告

```markdown
## 缓存命中率分析报告

**分析时间：** 2026-06-06 15:00
**全局命中率：** 87.3%

| 模块 | Key 数量 | 内存 | 平均 TTL | 预估命中率 | 建议 |
|------|---------|------|----------|-----------|------|
| 岗位缓存 | 1,250 | 45.2MB | 1800s | ~92% | ✅ 配置良好 |
| AI响应缓存 | 340 | 12.1MB | 3600s | ~78% | 💡 可增加预热 |
| Session | 156 | 3.2MB | 7200s | ~99% | ✅ 配置良好 |
| 限流计数 | 2,300 | 8.5MB | 60s | - | ⚠️ 建议用 Hash 聚合 |

### 优化行动项
1. AI 响应缓存：启动时预加载 Top 50 高频问题回复
2. 限流计数：改用 `HSET ratelimit:{uid}` 聚合，减少 Key 数量
```

## 依赖

- Redis MCP Server: `@gongrzhe/server-redis-mcp`

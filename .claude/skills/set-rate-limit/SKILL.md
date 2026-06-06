---
name: set-rate-limit
description: 为岗位抓取、自动投递、API 调用设置动态限流规则。触发：限流配置、频率限制、API 调用管控。
---

# 设置限流规则 (Set Rate Limit)

利用 Redis MCP 为招聘平台抓取、投递、API 调用设置动态限流规则，防止被封禁。

## 触发条件

- "给抓取接口加限流"
- "设置投递频率限制"
- "配置 API 调用频率"
- "动态限流规则"

## 工作流

### 1. 选择限流算法

| 算法 | Redis 实现 | 适用场景 |
|------|-----------|---------|
| **固定窗口** | `INCR` + `EXPIRE` | 简单场景 |
| **滑动窗口** | `ZADD` + `ZREMRANGEBYSCORE` | 精确控制 |
| **令牌桶** | Lua 脚本 + Hash | 允许突发流量 |
| **漏桶** | List + 定时消费 | 恒定速率输出 |

### 2. 实现限流脚本

```typescript
import { createClient, type RedisClientType } from 'redis';

interface RateLimitRule {
  key: string;
  maxRequests: number;
  windowSeconds: number;
  algorithm: 'fixed' | 'sliding' | 'token_bucket';
}

interface RateLimitResult {
  allowed: boolean;
  remaining: number;
  resetAt: number;
  retryAfter?: number;
}

class RateLimiter {
  private client: RedisClientType;

  /** 固定窗口限流 */
  async fixedWindow(rule: RateLimitRule): Promise<RateLimitResult> {
    const key = `ratelimit:${rule.key}:${Math.floor(Date.now() / 1000 / rule.windowSeconds)}`;
    const current = await this.client.incr(key);

    if (current === 1) {
      await this.client.expire(key, rule.windowSeconds);
    }

    const ttl = await this.client.ttl(key);
    return {
      allowed: current <= rule.maxRequests,
      remaining: Math.max(0, rule.maxRequests - current),
      resetAt: Date.now() + ttl * 1000,
      retryAfter: current > rule.maxRequests ? ttl : undefined,
    };
  }

  /** 滑动窗口限流（更精确） */
  async slidingWindow(rule: RateLimitRule): Promise<RateLimitResult> {
    const now = Date.now();
    const windowStart = now - rule.windowSeconds * 1000;
    const key = `ratelimit:${rule.key}:sliding`;
    const member = `${now}:${Math.random()}`;

    // 使用 Lua 脚本保证原子性
    const script = `
      local key = KEYS[1]
      local now = tonumber(ARGV[1])
      local window = tonumber(ARGV[2])
      local member = ARGV[3]
      local max = tonumber(ARGV[4])

      -- 清理过期记录
      redis.call('ZREMRANGEBYSCORE', key, 0, now - window * 1000)

      -- 统计当前窗口内请求数
      local count = redis.call('ZCARD', key)

      if count < max then
        redis.call('ZADD', key, now, member)
        redis.call('EXPIRE', key, window)
        return {1, max - count - 1}
      else
        return {0, 0}
      end
    `;

    const [allowed, remaining] = await this.client.eval(script, {
      keys: [key],
      arguments: [String(now), String(rule.windowSeconds), member, String(rule.maxRequests)],
    }) as [number, number];

    return {
      allowed: allowed === 1,
      remaining,
      resetAt: now + rule.windowSeconds * 1000,
    };
  }

  /** 令牌桶限流 */
  async tokenBucket(rule: RateLimitRule): Promise<RateLimitResult> {
    const key = `ratelimit:${rule.key}:bucket`;
    const now = Date.now();

    const script = `
      local key = KEYS[1]
      local now = tonumber(ARGV[1])
      local max = tonumber(ARGV[2])
      local window = tonumber(ARGV[3])

      local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
      local tokens = tonumber(bucket[1]) or max
      local lastRefill = tonumber(bucket[2]) or now

      -- 计算需要补充的令牌
      local elapsed = (now - lastRefill) / 1000
      local refillRate = max / window
      local newTokens = math.min(max, tokens + elapsed * refillRate)

      if newTokens >= 1 then
        redis.call('HMSET', key, 'tokens', newTokens - 1, 'last_refill', now)
        redis.call('EXPIRE', key, window)
        return {1, math.floor(newTokens - 1)}
      else
        redis.call('HMSET', key, 'tokens', newTokens, 'last_refill', now)
        return {0, 0}
      end
    `;

    const [allowed, remaining] = await this.client.eval(script, {
      keys: [key],
      arguments: [String(now), String(rule.maxRequests), String(rule.windowSeconds)],
    }) as [number, number];

    return {
      allowed: allowed === 1,
      remaining,
      resetAt: now + rule.windowSeconds * 1000,
    };
  }
}
```

### 3. 招聘平台限流配置

```typescript
// 按场景预设限流规则
const RECRUITMENT_RATE_LIMITS: Record<string, RateLimitRule> = {
  // 岗位搜索抓取：每分钟 10 次
  jobSearch: {
    key: 'job:search',
    maxRequests: 10,
    windowSeconds: 60,
    algorithm: 'sliding',
  },
  // 简历投递：每小时 5 次
  jobApply: {
    key: 'job:apply',
    maxRequests: 5,
    windowSeconds: 3600,
    algorithm: 'token_bucket',
  },
  // 消息发送：每分钟 3 次
  message: {
    key: 'message:send',
    maxRequests: 3,
    windowSeconds: 60,
    algorithm: 'fixed',
  },
  // AI 简历生成：每小时 10 次
  aiResume: {
    key: 'ai:resume:generate',
    maxRequests: 10,
    windowSeconds: 3600,
    algorithm: 'sliding',
  },
  // 登录接口：每分钟 5 次
  login: {
    key: 'auth:login',
    maxRequests: 5,
    windowSeconds: 60,
    algorithm: 'fixed',
  },
  // 全局 API：每秒 100 次
  global: {
    key: 'api:global',
    maxRequests: 100,
    windowSeconds: 1,
    algorithm: 'sliding',
  },
};
```

### 4. 中间件集成（Express/NestJS）

```typescript
// NestJS 限流 Guard
import { Injectable, CanActivate, ExecutionContext } from '@nestjs/common';
import { RateLimiter } from './rate-limiter';

@Injectable()
export class RateLimitGuard implements CanActivate {
  constructor(private readonly limiter: RateLimiter) {}

  async canActivate(context: ExecutionContext): Promise<boolean> {
    const request = context.switchToHttp().getRequest();
    const userId = request.user?.id || request.ip;

    // 动态选择限流规则
    const rule = this.getRuleForRoute(request.path);

    const result = await this.limiter.slidingWindow({
      key: `${rule.key}:${userId}`,
      maxRequests: rule.maxRequests,
      windowSeconds: rule.windowSeconds,
      algorithm: rule.algorithm,
    });

    if (!result.allowed) {
      throw new HttpException({
        code: 429,
        message: `请求过于频繁，请在 ${result.retryAfter} 秒后重试`,
        retryAfter: result.retryAfter,
      }, HttpStatus.TOO_MANY_REQUESTS);
    }

    return true;
  }

  private getRuleForRoute(path: string): RateLimitRule {
    if (path.includes('/job/search')) return RECRUITMENT_RATE_LIMITS.jobSearch;
    if (path.includes('/job/apply')) return RECRUITMENT_RATE_LIMITS.jobApply;
    if (path.includes('/ai/resume')) return RECRUITMENT_RATE_LIMITS.aiResume;
    return RECRUITMENT_RATE_LIMITS.global;
  }
}
```

### 5. 动态调整限流规则

```bash
# 使用 Redis MCP 实时调整限流参数
SET ratelimit:config:job:search:max 5          # 收紧抓取限制
SET ratelimit:config:job:apply:window 7200     # 投递窗口改为 2 小时
EXPIRE ratelimit:blocked:ip:123 3600           # 封禁 IP 1 小时
```

## 限流最佳实践

| 场景 | 算法 | 窗口 | 说明 |
|------|------|------|------|
| 岗位搜索 | 滑动窗口 | 60s / 10次 | 避免触发反爬 |
| 自动投递 | 令牌桶 | 3600s / 5次 | 模拟人类频率 |
| API 调用 | 滑动窗口 | 1s / 100次 | 保护后端服务 |
| 登录接口 | 固定窗口 | 60s / 5次 | 防暴力破解 |

## 依赖

- Redis MCP Server: `@gongrzhe/server-redis-mcp`

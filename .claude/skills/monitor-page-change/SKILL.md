---
name: monitor-page-change
description: 实时监控招聘平台消息页面的新消息、岗位列表的更新。触发：监控网页变化、新消息提醒、岗位更新检测。
---

# 监控页面变更

利用 Playwright MCP 定时抓取招聘平台页面，对比快照检测新消息、岗位更新。

## 触发条件

- "监控 Boss 直聘新消息"
- "岗位列表有变化通知我"
- "实时监控招聘平台更新"

## 工作流

### 1. 建立监控基线

```
browser_navigate → 目标页面（消息页/岗位列表）
browser_snapshot → 保存基线快照
```

提取监控指标：
- 未读消息数
- 最新消息时间戳
- 岗位列表项数和最新 ID
- 在线简历查看数

### 2. 定时对比

```typescript
import { chromium, type Page } from 'playwright';

interface PageSnapshot {
  url: string;
  timestamp: number;
  selectors: Record<string, string | null>;
}

interface ChangeReport {
  url: string;
  checkedAt: string;
  changes: Array<{
    selector: string;
    type: 'text' | 'count' | 'added' | 'removed' | 'attribute';
    oldValue: string;
    newValue: string;
    severity: 'low' | 'medium' | 'high';
  }>;
}

class PageMonitor {
  private baseline: Map<string, PageSnapshot> = new Map();
  private page: Page | null = null;

  async init() {
    const browser = await chromium.launch({ headless: true });
    this.page = await browser.newPage();
  }

  /** 拍摄基线快照 */
  async takeBaseline(name: string, url: string, selectors: string[]) {
    await this.page!.goto(url, { waitUntil: 'networkidle' });
    const snapshot: Record<string, string | null> = {};

    for (const sel of selectors) {
      try {
        snapshot[sel] = await this.page!.textContent(sel);
      } catch {
        snapshot[sel] = null;
      }
    }

    this.baseline.set(name, {
      url,
      timestamp: Date.now(),
      selectors: snapshot,
    });

    console.log(`基线已建立: ${name} (${selectors.length} 个监控点)`);
  }

  /** 对比快照，返回变化 */
  async check(name: string): Promise<ChangeReport> {
    const baseline = this.baseline.get(name);
    if (!baseline) throw new Error(`未找到基线: ${name}`);

    await this.page!.goto(baseline.url, { waitUntil: 'networkidle' });
    const changes: ChangeReport['changes'] = [];

    for (const [selector, oldValue] of Object.entries(baseline.selectors)) {
      let newValue: string | null = null;
      try {
        newValue = await this.page!.textContent(selector);
      } catch { /* 元素不存在 */ }

      if (oldValue !== newValue) {
        changes.push({
          selector,
          type: newValue === null ? 'removed' : oldValue === null ? 'added' : 'text',
          oldValue: oldValue ?? '(不存在)',
          newValue: newValue ?? '(不存在)',
          severity: this.assessSeverity(selector, oldValue, newValue),
        });
      }
    }

    // 更新基线
    await this.takeBaseline(name, baseline.url, Object.keys(baseline.selectors));

    return {
      url: baseline.url,
      checkedAt: new Date().toISOString(),
      changes,
    };
  }

  private assessSeverity(selector: string, _old: string | null, _new: string | null): ChangeReport['changes'][0]['severity'] {
    if (selector.includes('unread')) return 'high';    // 新消息
    if (selector.includes('count') || selector.includes('total')) return 'medium';
    if (selector.includes('status')) return 'high';
    return 'low';
  }
}

// 使用示例：每 5 分钟检查一次 Boss 直聘消息页
export async function monitorBossMessages() {
  const monitor = new PageMonitor();
  await monitor.init();

  await monitor.takeBaseline('boss-chat', 'https://www.zhipin.com/web/geek/chat', [
    '.unread-count',
    '.latest-message-time',
    '.chat-list-item:first-child .last-message',
    '.new-contact-request',
  ]);

  setInterval(async () => {
    const report = await monitor.check('boss-chat');
    const highChanges = report.changes.filter((c) => c.severity === 'high');
    if (highChanges.length > 0) {
      console.log('🔔 重要变更:', JSON.stringify(highChanges, null, 2));
    }
  }, 5 * 60 * 1000);
}
```

## 监控典型配置

### Boss 直聘消息页

| 选择器 | 用途 | 严重度 |
|--------|------|--------|
| `.unread-count` | 未读消息数 | 🔴 高 |
| `.latest-message-time` | 最新消息时间 | 🔴 高 |
| `.chat-item:first-child .last-msg` | 最新消息内容 | 🟡 中 |
| `.new-contact-request` | 新打招呼请求 | 🔴 高 |

### 岗位列表页

| 选择器 | 用途 | 严重度 |
|--------|------|--------|
| `.job-list .job-card:first-child` | 最新岗位 | 🟡 中 |
| `.job-count-total` | 岗位总数 | 🟢 低 |

## 安全与合规

- ✅ 检查间隔 ≥ 5 分钟
- ✅ 仅监控自己有权限访问的页面
- ❌ 禁止高频轮询（< 1 分钟）

---
name: generate-crawler-code
description: 根据目标网站 URL 生成 Playwright 爬虫脚本。触发：写爬虫、网页抓取、数据采集脚本。
---

# 生成爬虫脚本 (Generate Crawler Code)

利用 Playwright MCP Server 分析目标网页结构，自动生成可复用的爬虫脚本。

## 触发条件

- 用户说"写个爬虫"、"帮我爬取 xx 网站"、"抓取页面数据"、"采集 XX 信息"

## 工作流

### 1. 打开目标页面

使用 Playwright MCP 的 `browser_navigate` 打开目标 URL：

```
打开 https://example.com/products 页面
```

### 2. 分析页面结构

使用 `browser_snapshot` 获取页面无障碍树结构，识别：
- 列表/表格容器（重复的 DOM 模式）
- 目标数据字段（标题、价格、链接、图片等）
- 分页控件（下一页按钮、页码）

### 3. 处理反爬措施

检查是否需要：
- User-Agent 伪装
- Cookie / Session 持久化
- 验证码绕过（人工介入或打码服务）
- 请求频率控制（随机延迟）

### 4. 生成脚本

输出完整的 Playwright 脚本，遵循项目语言（TypeScript）：

```typescript
import { chromium, type Browser, type Page } from 'playwright';

interface CrawlResult {
  title: string;
  url: string;
  price?: string;
  // ...根据实际页面定义字段
}

async function crawlProducts(url: string): Promise<CrawlResult[]> {
  const browser: Browser = await chromium.launch({ headless: true });
  const page: Page = await browser.newPage();

  // 伪装
  await page.setExtraHTTPHeaders({
    'User-Agent': 'Mozilla/5.0 ...',
  });

  await page.goto(url, { waitUntil: 'networkidle' });

  // 等待目标元素
  await page.waitForSelector('.product-list');

  // 提取数据
  const results = await page.$$eval('.product-item', (items) =>
    items.map((el) => ({
      title: el.querySelector('.title')?.textContent?.trim() || '',
      url: (el.querySelector('a') as HTMLAnchorElement)?.href || '',
      price: el.querySelector('.price')?.textContent?.trim(),
    }))
  );

  await browser.close();
  return results;
}

// 执行
crawlProducts('https://example.com/products').then(console.log);
```

### 5. 验证脚本

使用 Playwright MCP 实际运行爬虫逻辑，确认能正确提取数据。

## 反爬策略（按需启用）

| 策略 | 用途 |
|------|------|
| User-Agent 轮换 | 每次请求换不同 UA |
| 随机延迟 | `page.waitForTimeout(1000 + Math.random() * 3000)` |
| Session 持久化 | 保存/恢复 `storageState` |
| Stealth 插件 | 隐藏自动化特征（见 `run-stealth-login` skill） |
| 代理 IP | 通过 `--proxy-server` 参数 |

## 安全 & 合规

- ✅ 遵守 `robots.txt`
- ✅ 请求频率控制，不压垮目标服务器
- ❌ 禁止爬取需要登录才能访问的内容（除非明确授权）
- ❌ 禁止爬取个人隐私数据

## 示例对话

用户："写个爬虫爬掘金首页文章列表"

→ `browser_navigate` 打开掘金首页
→ `browser_snapshot` 分析文章列表结构
→ 识别：标题、作者、链接、点赞数
→ 生成 TypeScript 爬虫脚本
→ 验证提取结果

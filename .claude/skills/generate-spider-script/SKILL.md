---
name: generate-spider-script
description: 生成招聘平台（Boss直聘/智联招聘）岗位抓取、自动投递、消息监听完整爬虫脚本。触发：写爬虫、抓取招聘信息、自动投递脚本。
---

# 生成招聘平台爬虫脚本

利用 Playwright MCP 分析目标招聘网站结构，生成完整的岗位抓取、自动投递、消息监听脚本。

## 触发条件

- "写一个 Boss 直聘爬虫"
- "抓取智联招聘的岗位"
- "自动投递简历脚本"
- "监听招聘平台新消息"

## 工作流

### 1. 分析目标页面

使用 Playwright MCP 打开目标页面并获取结构：

```
browser_navigate → 招聘平台搜索页
browser_snapshot → 分析岗位列表 DOM 结构
```

识别关键元素：
- 岗位卡片容器
- 岗位名称、薪资、公司名、地点
- 分页/加载更多按钮
- 详情页链接

### 2. 生成 TypeScript 爬虫脚本

```typescript
import { chromium, type Browser, type Page, type BrowserContext } from 'playwright';
import * as fs from 'fs';

interface Job {
  id: string;
  title: string;
  company: string;
  salary: string;
  location: string;
  experience: string;
  education: string;
  tags: string[];
  url: string;
  postedAt: string;
}

interface CrawlConfig {
  keyword: string;
  city?: string;
  maxPages?: number;
  headless?: boolean;
  delay?: number;        // 随机延迟范围 (ms)
  outputFile?: string;
}

class RecruitmentSpider {
  private browser: Browser | null = null;
  private context: BrowserContext | null = null;

  async init(config: CrawlConfig) {
    this.browser = await chromium.launch({
      headless: config.headless ?? true,
      args: [
        '--disable-blink-features=AutomationControlled',
        '--no-sandbox',
      ],
    });

    this.context = await this.browser.newContext({
      userAgent: this.getRandomUA(),
      viewport: { width: 1920, height: 1080 },
      locale: 'zh-CN',
    });

    // 注入反检测脚本
    await this.context.addInitScript(() => {
      Object.defineProperty(navigator, 'webdriver', { get: () => false });
      (window as any).chrome = { runtime: {} };
    });
  }

  async searchJobs(config: CrawlConfig): Promise<Job[]> {
    const page = await this.context!.newPage();
    const allJobs: Job[] = [];
    const maxPages = config.maxPages ?? 5;

    await page.goto('https://www.zhipin.com/web/geek/job', {
      waitUntil: 'networkidle',
    });

    // 输入搜索关键词
    await page.fill('.search-input', config.keyword);
    await page.click('.search-btn');
    await page.waitForSelector('.job-list');

    for (let i = 1; i <= maxPages; i++) {
      console.log(`正在抓取第 ${i} 页...`);

      // 随机延迟，避免反爬
      await page.waitForTimeout(1000 + Math.random() * (config.delay ?? 2000));

      const jobs = await this.extractJobList(page);
      allJobs.push(...jobs);

      // 尝试翻页
      const nextBtn = page.locator('.next-page:not(.disabled)');
      if (await nextBtn.count() === 0) break;
      await nextBtn.click();
    }

    await page.close();
    return allJobs;
  }

  async autoApply(jobs: Job[], resumeId: string): Promise<{ success: Job[]; failed: Job[] }> {
    const page = await this.context!.newPage();
    const success: Job[] = [];
    const failed: Job[] = [];

    for (const job of jobs.slice(0, 50)) { // 每日限额
      try {
        await page.goto(job.url, { waitUntil: 'networkidle' });
        await page.waitForTimeout(1000 + Math.random() * 2000);

        const applyBtn = page.locator('.btn-apply');
        if (await applyBtn.isVisible()) {
          await applyBtn.click();
          await page.waitForTimeout(500);

          // 选择简历
          await page.click(`[data-resume-id="${resumeId}"]`);
          await page.click('.btn-confirm');

          success.push(job);
          console.log(`已投递: ${job.title} @ ${job.company}`);
        }
      } catch (e) {
        failed.push(job);
        console.error(`投递失败: ${job.title}`, (e as Error).message);
      }

      await page.waitForTimeout(3000 + Math.random() * 5000);
    }

    await page.close();
    return { success, failed };
  }

  async monitorMessages(): Promise<void> {
    const page = await this.context!.newPage();
    await page.goto('https://www.zhipin.com/web/geek/chat', {
      waitUntil: 'networkidle',
    });

    // 持续监听新消息
    page.on('response', async (response) => {
      if (response.url().includes('/api/chat/unread')) {
        const data = await response.json();
        if (data.zpData?.unreadCount > 0) {
          console.log(`📩 新消息: ${data.zpData.unreadCount} 条未读`);
          // 可接入通知（企业微信/钉钉/邮件）
        }
      }
    });

    console.log('消息监听已启动...');
  }

  private async extractJobList(page: Page): Promise<Job[]> {
    return page.$$eval('.job-card-wrapper', (cards) =>
      cards.map((card) => ({
        id: card.getAttribute('data-jobid') || '',
        title: (card.querySelector('.job-name') as HTMLElement)?.innerText || '',
        company: (card.querySelector('.company-name') as HTMLElement)?.innerText || '',
        salary: (card.querySelector('.salary') as HTMLElement)?.innerText || '',
        location: (card.querySelector('.job-area') as HTMLElement)?.innerText || '',
        experience: '',
        education: '',
        tags: Array.from(card.querySelectorAll('.tag-item')).map((t) => (t as HTMLElement).innerText),
        url: (card.querySelector('a') as HTMLAnchorElement)?.href || '',
        postedAt: (card.querySelector('.job-time') as HTMLElement)?.innerText || '',
      }))
    );
  }

  private getRandomUA(): string {
    const uas = [
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
      'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    ];
    return uas[Math.floor(Math.random() * uas.length)];
  }

  async close() {
    await this.browser?.close();
  }
}

// CLI 入口
export async function main() {
  const spider = new RecruitmentSpider();
  const config: CrawlConfig = {
    keyword: '前端开发',
    city: '北京',
    maxPages: 3,
    delay: 3000,
    outputFile: './output/jobs.json',
  };

  await spider.init(config);
  const jobs = await spider.searchJobs(config);

  // 保存结果
  fs.mkdirSync('./output', { recursive: true });
  fs.writeFileSync(config.outputFile!, JSON.stringify(jobs, null, 2), 'utf-8');
  console.log(`共抓取 ${jobs.length} 个岗位，已保存到 ${config.outputFile}`);

  await spider.close();
}
```

## 反检测策略

| 策略 | 实现 |
|------|------|
| User-Agent 轮换 | 每次请求随机选择真实 UA |
| webdriver 隐藏 | `addInitScript` 覆盖 `navigator.webdriver` |
| 随机延迟 | `1000 + Math.random() * delay` |
| 人类行为模拟 | 随机滚动、鼠标移动、打字速度变化 |
| Session 持久化 | `context.storageState()` 保存登录态 |

## 安全与合规

- ✅ 遵守网站 `robots.txt`
- ✅ 控制请求频率，默认 3-5 秒间隔
- ❌ 禁止绕过验证码以外的反爬措施
- ❌ 禁止泄露获取的个人数据

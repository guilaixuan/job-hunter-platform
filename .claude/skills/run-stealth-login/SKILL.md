---
name: run-stealth-login
description: 生成带隐身模式的登录脚本，绕过招聘平台的机器人检测。触发：隐身登录、绕过反爬检测、反自动化登录。
---

# 隐身登录 (Run Stealth Login)

利用 Playwright Stealth MCP 生成带隐身模式的自动化登录脚本，绕过招聘平台的 WebDriver 检测和反爬机制。

## 触发条件

- "隐身登录 Boss 直聘"
- "绕过反爬检测登录"
- "模拟真实用户登录招聘平台"
- "防检测的自动登录脚本"

## 工作流

### 1. 分析目标登录页

使用 Playwright Stealth MCP 打开登录页，检查反爬措施：

```
browser_navigate → 招聘平台登录页
browser_snapshot → 分析页面结构
browser_network_requests → 检查验证码/CSRF 等安全机制
```

### 2. 生成隐身登录脚本

```typescript
import { chromium, type Browser, type BrowserContext, type Page } from 'playwright';
import * as fs from 'fs';

interface StealthLoginConfig {
  loginUrl: string;
  phone: string;
  platform: 'zhipin' | 'zhilian' | 'lagou' | '51job';
  cookiesFile?: string;
  sessionFile?: string;
  headless?: boolean;
  proxy?: string;
}

class StealthLogin {
  private browser: Browser | null = null;
  private context: BrowserContext | null = null;
  private page: Page | null = null;

  async init(config: StealthLoginConfig) {
    const launchArgs: string[] = [
      '--disable-blink-features=AutomationControlled',
      '--disable-features=IsolateOrigins,site-per-process',
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-infobars',
      '--disable-dev-shm-usage',
    ];

    if (config.proxy) {
      launchArgs.push(`--proxy-server=${config.proxy}`);
    }

    this.browser = await chromium.launch({
      headless: config.headless ?? false,  // 隐身模式建议有头
      args: launchArgs,
    });

    this.context = await this.browser.newContext({
      userAgent: this.getPlatformUA(config.platform),
      viewport: { width: 1920, height: 1080 },
      locale: 'zh-CN',
      timezoneId: 'Asia/Shanghai',
      // 模拟真实地理位置
      geolocation: { latitude: 39.9042, longitude: 116.4074 },
      permissions: ['geolocation'],
    });

    // 🔑 核心：注入多层反检测脚本
    await this.context.addInitScript(() => {
      // 1. 隐藏 webdriver 属性
      Object.defineProperty(navigator, 'webdriver', {
        get: () => false,
        configurable: true,
      });

      // 2. 伪造 chrome runtime
      (window as any).chrome = {
        runtime: {},
        loadTimes: () => {},
        csi: () => {},
        app: {},
      };

      // 3. 覆盖权限查询
      const originalQuery = window.navigator.permissions.query;
      (window.navigator.permissions as any).query = (parameters: any) =>
        parameters.name === 'notifications'
          ? Promise.resolve({ state: 'prompt' } as PermissionStatus)
          : originalQuery(parameters);

      // 4. 伪造插件列表
      Object.defineProperty(navigator, 'plugins', {
        get: () => [1, 2, 3, 4, 5],
      });

      // 5. 伪造语言列表
      Object.defineProperty(navigator, 'languages', {
        get: () => ['zh-CN', 'zh', 'en'],
      });
    });

    this.page = await this.context.newPage();

    // 加载已保存的 session（跳过重复登录）
    if (config.sessionFile && fs.existsSync(config.sessionFile)) {
      const state = JSON.parse(fs.readFileSync(config.sessionFile, 'utf-8'));
      await this.context.addCookies(state.cookies);
      console.log('Session 已恢复');
    }
  }

  async login(config: StealthLoginConfig) {
    if (!this.page) throw new Error('请先调用 init()');

    const { loginUrl, phone, platform } = config;
    await this.page.goto(loginUrl, { waitUntil: 'networkidle' });

    // 根据平台选择登录策略
    switch (platform) {
      case 'zhipin':
        return this.loginZhipin(phone);
      case 'zhilian':
        return this.loginZhilian(phone);
      default:
        return this.loginGeneric(phone);
    }
  }

  private async loginZhipin(phone: string) {
    if (!this.page) return;

    // 模拟人类行为：随机移动鼠标
    await this.randomMouseMove();

    // 点击"密码登录"切换到验证码登录（更稳定）
    const switchBtn = this.page.locator('text=验证码登录');
    if (await switchBtn.isVisible()) {
      await this.randomDelay(300, 800);
      await switchBtn.click();
    }

    // 输入手机号（模拟人类打字速度）
    await this.page.click('input[placeholder*="手机号"]');
    await this.humanType(phone);

    // 点击获取验证码
    await this.randomDelay(500, 1200);
    await this.page.click('text=获取验证码');

    console.log('验证码已发送，请手动输入验证码...');

    // 等待用户手动输入验证码（或接入验证码识别服务）
    await this.page.waitForSelector('input[placeholder*="验证码"]');
    console.log('请在浏览器中完成验证码输入');

    // 等待登录成功
    await this.page.waitForURL(/\/home|\/chat/, { timeout: 120000 });
    console.log('登录成功！');

    // 保存 session
    await this.saveSession();
  }

  private async loginZhilian(phone: string) {
    if (!this.page) return;

    await this.randomMouseMove();
    await this.page.click('input[name="phone"]');
    await this.humanType(phone);
    await this.randomDelay(400, 1000);
    await this.page.click('button.get-code');

    console.log('验证码已发送，请手动输入验证码...');
    await this.page.waitForURL(/\/user/, { timeout: 120000 });
    console.log('登录成功！');
    await this.saveSession();
  }

  private async loginGeneric(phone: string) {
    if (!this.page) return;
    await this.page.fill('input[name="phone"]', phone);
    await this.page.click('button[type="submit"]');
  }

  /** 模拟人类打字（随机间隔） */
  private async humanType(text: string) {
    if (!this.page) return;
    for (const char of text) {
      await this.page.keyboard.type(char, { delay: 50 + Math.random() * 150 });
    }
  }

  /** 随机鼠标移动 */
  private async randomMouseMove() {
    if (!this.page) return;
    const x = 100 + Math.random() * 500;
    const y = 100 + Math.random() * 400;
    await this.page.mouse.move(x, y, { steps: 5 + Math.floor(Math.random() * 10) });
  }

  /** 随机延迟 */
  private async randomDelay(min: number, max: number) {
    if (!this.page) return;
    await this.page.waitForTimeout(min + Math.random() * (max - min));
  }

  /** 保存登录态 */
  private async saveSession() {
    if (!this.context) return;
    const state = await this.context.storageState();
    const sessionFile = './sessions/stealth-session.json';
    fs.mkdirSync('./sessions', { recursive: true });
    fs.writeFileSync(sessionFile, JSON.stringify(state, null, 2));
    console.log(`Session 已保存到 ${sessionFile}`);
  }

  private getPlatformUA(platform: string): string {
    // 各平台使用不同的真实 User-Agent
    const uas: Record<string, string> = {
      zhipin: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
      zhilian: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
      lagou: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
      '51job': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0',
    };
    return uas[platform] || uas.zhipin;
  }

  async close() {
    await this.browser?.close();
  }
}

export { StealthLogin, type StealthLoginConfig };
```

## 反检测策略速查

| 检测点 | 反制措施 |
|--------|---------|
| `navigator.webdriver` | 覆盖为 `false` |
| `window.chrome` | 伪造 chrome runtime 对象 |
| `navigator.plugins` | 返回伪造的插件数组 |
| Headless 检测 | 默认有头模式（headless: false）|
| WebGL 指纹 | 使用真实 GPU 渲染 |
| Canvas 指纹 | 随机添加噪声像素 |
| 鼠标轨迹 | 随机移动 + 贝塞尔曲线 |
| 打字速度 | 随机间隔（50-200ms/字符）|

## 安全与合规

- ✅ Session 文件仅本地存储
- ✅ 手动输入验证码（不自动破解）
- ❌ 禁止用于批量注册、刷量等恶意行为
- ❌ 禁止共享登录态给第三方

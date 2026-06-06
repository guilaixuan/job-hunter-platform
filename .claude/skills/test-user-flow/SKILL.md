---
name: test-user-flow
description: 测试用户登录、简历生成、岗位搜索、自动投递全流程端到端测试。触发：测试招聘平台用户流程、E2E 测试。
---

# 用户流程端到端测试

利用 Playwright MCP 编写和执行招聘平台关键用户流程的自动化测试。

## 触发条件

- "测试登录流程"
- "测试简历生成功能"
- "测试岗位搜索"
- "跑一遍自动投递全流程"

## 测试流程

### 流程 1：用户登录

```
登录页 → 输入手机号 → 获取验证码 → 输入验证码 → 验证登录成功
```

```typescript
import { test, expect } from '@playwright/test';

test.describe('用户登录流程', () => {
  test('手机验证码登录', async ({ page }) => {
    await page.goto('/login');
    
    // 输入手机号
    await page.fill('input[name="phone"]', '13800000000');
    
    // 点击获取验证码
    await page.click('button.get-code');
    
    // 验证倒计时
    await expect(page.locator('button.get-code')).toBeDisabled();
    await expect(page.locator('button.get-code')).toContainText('s');
    
    // 输入验证码（测试环境用固定码）
    await page.fill('input[name="code"]', '123456');
    
    // 点击登录
    await page.click('button[type="submit"]');
    
    // 验证登录成功
    await expect(page).toHaveURL(/\/home/);
    await expect(page.locator('.user-avatar')).toBeVisible();
  });
});
```

### 流程 2：简历生成

```
首页 → 进入简历中心 → 填写基本信息 → AI 生成简历 → 预览确认
```

```typescript
test.describe('AI 简历生成', () => {
  test('从基本信息生成简历', async ({ page }) => {
    // 导航到简历中心
    await page.click('a[href="/resume"]');
    await expect(page.locator('h2')).toContainText('我的简历');
    
    // 填写基本信息
    await page.fill('input[name="name"]', '张三');
    await page.fill('input[name="phone"]', '13800001111');
    await page.fill('input[name="email"]', 'zhangsan@example.com');
    await page.fill('textarea[name="skills"]', 'React, TypeScript, Node.js');
    await page.fill('textarea[name="experience"]', '3年前端开发经验...');
    
    // 点击 AI 生成
    await page.click('button.ai-generate');
    
    // 等待生成完成
    await expect(page.locator('.generating-indicator')).toBeVisible();
    await expect(page.locator('.generating-indicator')).not.toBeVisible({ timeout: 30000 });
    
    // 验证简历内容
    await expect(page.locator('.resume-preview')).toBeVisible();
    await expect(page.locator('.resume-name')).toContainText('张三');
    
    // 确认保存
    await page.click('button.save-resume');
    await expect(page.locator('.toast-success')).toContainText('保存成功');
  });
});
```

### 流程 3：岗位搜索

```
首页 → 搜索框输入关键词 → 点击搜索 → 验证结果列表 → 筛选条件 → 验证精确匹配
```

```typescript
test.describe('岗位搜索', () => {
  test('关键词搜索 + 条件筛选', async ({ page }) => {
    await page.goto('/jobs');
    
    // 搜索
    await page.fill('.search-input', '前端开发');
    await page.fill('.city-selector input', '北京');
    await page.click('.search-btn');
    
    // 验证搜索结果
    await expect(page.locator('.job-card')).not.toHaveCount(0);
    await expect(page.locator('.result-count')).toContainText(/共\s*\d+\s*个职位/);
    
    // 添加筛选条件
    await page.click('text=经验要求');
    await page.click('text=1-3年');
    
    await page.click('text=学历要求');
    await page.click('text=本科');
    
    await page.click('text=薪资范围');
    await page.click('text=15-25K');
    
    // 验证筛选后结果
    const cards = page.locator('.job-card');
    await expect(cards.first()).toBeVisible();
  });
});
```

### 流程 4：自动投递全流程

```
登录 → 搜索岗位 → 逐个浏览 → 投递简历 → 确认投递 → 检查投递记录
```

```typescript
test.describe('自动投递全流程', () => {
  test('搜索 + 浏览 + 投递', async ({ page }) => {
    // Step 1: 登录（已有 session 则跳过）
    test.setTimeout(120000);
    
    // Step 2: 搜索目标岗位
    await page.goto('/jobs?keyword=React开发&city=北京');
    await page.waitForSelector('.job-card');
    
    // Step 3: 获取前 5 个岗位
    const jobCards = page.locator('.job-card');
    const count = Math.min(await jobCards.count(), 5);
    
    let applied = 0;
    for (let i = 0; i < count; i++) {
      const card = jobCards.nth(i);
      await card.click();
      await page.waitForSelector('.job-detail');
      
      // Step 4: 检查是否已投递
      const appliedBadge = page.locator('.applied-badge');
      if (await appliedBadge.isVisible()) {
        console.log(`跳过已投递: 岗位 ${i + 1}`);
        await page.goBack();
        continue;
      }
      
      // Step 5: 点击投递
      const applyBtn = page.locator('button.apply-now');
      if (await applyBtn.isEnabled()) {
        await applyBtn.click();
        await page.waitForTimeout(500);
        
        // 确认投递弹窗
        const confirmBtn = page.locator('.dialog-confirm');
        if (await confirmBtn.isVisible()) {
          await confirmBtn.click();
        }
        
        // 验证结果
        await expect(page.locator('.toast')).toContainText(/投递成功|已投递/);
        applied++;
      }
      
      await page.goBack();
      await page.waitForTimeout(2000);
    }
    
    // Step 6: 验证投递记录
    await page.goto('/my/deliveries');
    await expect(page.locator('.delivery-record')).toHaveCount(applied);
    console.log(`本轮投递完成: ${applied} 个岗位`);
  });
});
```

## 测试检查清单

| # | 流程 | 检查点 |
|---|------|--------|
| 1 | 登录 | 验证码发送、倒计时、成功跳转、Token 存储 |
| 2 | 简历生成 | 字段校验、AI 生成耗时、预览正确、保存成功 |
| 3 | 岗位搜索 | 关键词匹配、分页、筛选联动、排序 |
| 4 | 投递 | 防重复投递、简历选择、确认弹窗、投递记录 |
| 5 | 消息 | 未读数、消息列表加载、发送消息、表情/附件 |

## 注意

- 测试环境的验证码使用固定值 `123456`
- 投递测试使用测试岗位，不产生真实投递
- 全流程测试超时设为 120s

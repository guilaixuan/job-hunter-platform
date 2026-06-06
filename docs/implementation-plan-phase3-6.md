# 项目核心功能实施计划

## 目标
实现岗位爬取、PDF简历导入、AI分析、智能投递、自动回复等核心功能。

---

## 阶段一：岗位数据管道打通（最优先）

### 任务 1.1：安装 Playwright 浏览器依赖
- 安装 playwright Python 包
- 安装 Chromium 浏览器 (`playwright install chromium`)
- 验证 SpiderRunner 能正常启动浏览器

### 任务 1.2：修复 Celery 爬虫任务
- 修改 `backend/src/infrastructure/celery/tasks.py`
- `jobs.refresh_platform` → 真正调用 `SpiderRunner.run_search()`
- 添加任务状态追踪和结果汇报

### 任务 1.3：创建模拟岗位数据生成器
- 新建 `backend/src/infrastructure/data/fixtures.py`
- 生成 50+ 条真实感岗位数据（覆盖5个平台）
- 包含职位、公司、薪资、要求、描述等完整字段
- 支持命令行运行：`python -m src.infrastructure.data.fixtures`
- 这一步确保即使不登录真实平台也有数据可用

---

## 阶段二：PDF简历导入

### 任务 2.1：安装PDF解析库
- 添加 `PyPDF2` 或 `pdfplumber` 到 requirements.txt
- 安装依赖

### 任务 2.2：实现PDF上传与解析接口
- 在 `resumes.py` 路由中添加 `POST /resumes/upload`
- 接收 PDF 文件，解析文本内容
- 调用 DeepSeek 从文本中提取结构化字段（姓名、电话、邮箱、教育、实习、项目、技能）
- 返回解析结果供前端确认

### 任务 2.3：前端PDF上传组件
- 在简历创建页面添加拖拽上传区域
- 显示解析进度和结果预览
- 用户确认后保存为简历

---

## 阶段三：AI分析打通

### 任务 3.1：AICostController集成
- 修改 `ResumeService.optimize_resume()` 走 `AICostController.get_or_compute()`
- 确保简历优化、岗位匹配分析都经过三级缓存

### 任务 3.2：规则库降级实现
- 在 `cost_control.py` 中扩展规则匹配逻辑
- 对简单问题（打招呼、要简历、到岗时间）返回预制回复
- 减少90%以上的AI调用

---

## 阶段四：智能投递闭环

### 任务 4.1：投递策略引擎
- 新建 `backend/src/application/services/application_strategy.py`
- 实现：每日上限检查、匹配度阈值过滤、时间段控制、随机间隔

### 任务 4.2：Celery 投递任务实现
- 修改 `applications.execute` 任务
- 创建投递记录 → 检查策略 → 通过WebSocket发送指令给扩展
- 处理投递结果回调

### 任务 4.3：自动投递设置页打通
- 修复前端设置页"自动投递"标签页
- 连接 `PUT /applications/auto-config` API
- 保存用户投递策略配置

---

## 阶段五：自动回复闭环

### 任务 5.1：后端消息处理联动
- 修改 WebSocket 端点，收到新消息后：
  1. 保存消息到数据库
  2. 走规则库检查 → 匹配则返回预制回复
  3. 走 AICostController → 生成AI回复
  4. 通过WebSocket推送回复给扩展

### 任务 5.2：自动回复规则管理
- 修复前端设置页"回复规则"标签页
- 实现规则CRUD API（如有缺失）
- 连接编辑/添加功能

---

## 执行顺序
阶段一 → 阶段二 → 阶段三 → 阶段四 → 阶段五

每个阶段完成后进行验证，确认功能可用再进入下一阶段。

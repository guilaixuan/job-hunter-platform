# 应届生专属求职自动化平台 (Job Hunter Platform)

> 一站式求职助手 —— 多平台岗位抓取、AI 简历优化、智能匹配分析、自动投递、AI 自动聊天与面试管理，专为应届生打造。

![Python](https://img.shields.io/badge/Python-3.12+-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi)
![Next.js](https://img.shields.io/badge/Next.js-14-black?logo=next.js)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker)

---

## 核心功能

| | 功能 | 说明 |
|---|------|------|
| 🕷️ | **多平台岗位抓取** | 支持 Boss 直聘、智联招聘、前程无忧、实习僧、拉勾、牛客网等平台，统一抓取、清洗、去重、向量化存储 |
| 📄 | **AI 简历生成与优化** | 根据目标岗位 JD 自动优化简历，流式输出 Markdown，支持导出 PDF/Word |
| 🎯 | **智能岗位匹配分析** | pgvector 初筛 + DeepSeek 精排，输出匹配分数、优劣势、改进建议和学习路线 |
| 🚀 | **半自动 / 全自动投递** | 三种投递模式可切换，策略引擎控制频率与阈值，模拟真人行为防封号 |
| 💬 | **AI 自动聊天与面试提取** | 实时监听招聘平台消息，AI 生成自然回复，自动提取面试邀约信息 |
| 📅 | **面试与日程管理** | 自动从聊天提取面试安排，日历视图展示，状态流转跟踪 |

---

## 技术栈

### 后端

| 技术 | 说明 |
|------|------|
| Python 3.12+ | 运行时 |
| FastAPI | 异步 Web 框架，自动 OpenAPI 文档 |
| Pydantic v2 | 数据校验与配置管理 |
| SQLAlchemy 2.0 (async) | ORM |
| Alembic | 数据库迁移 |
| Celery + Redis | 异步任务队列 |
| PostgreSQL 16 + pgvector | 主数据库 + 向量检索 |
| DeepSeek API | AI 推理（简历优化、匹配分析、自动回复） |
| structlog | 结构化日志 |
| pytest + pytest-asyncio | 测试框架 |

### 前端

| 技术 | 说明 |
|------|------|
| Next.js 14 (App Router) | React 全栈框架 |
| TypeScript (strict) | 类型安全 |
| Tailwind CSS | 原子化样式 |
| Shadcn/ui (Radix) | UI 组件库 |
| Zustand | 轻量状态管理 |
| TanStack Query v5 | 服务端数据缓存与同步 |

### 浏览器扩展

| 技术 | 说明 |
|------|------|
| WXT Framework | 现代扩展开发框架 |
| TypeScript + Vite | 类型安全 + 极速构建 |

### 基础设施

| 技术 | 用途 |
|------|------|
| Docker Compose | 本地一键启动 |
| PostgreSQL 16 + pgvector | 主数据库 |
| Redis 7 | 缓存 + 消息队列 |
| MinIO | 文件存储（简历导出） |
| Traefik | 反向代理（可选） |

---

## 快速开始

### 前置要求

- **Docker** (Docker Desktop 或 Docker Engine)
- **Python 3.12+** + **uv** (Python 包管理器)
- **Node.js 20+** + **pnpm** (Node 包管理器)

### 1. 克隆项目

```bash
git clone <repo-url> job-hunter-platform
cd job-hunter-platform
```

### 2. 启动基础设施

```bash
docker compose -f docker/docker-compose.yml up -d
```

启动后验证：

```bash
docker ps --filter "name=job-hunter"
# 应看到 postgres、redis、minio 三个容器运行中
```

### 3. 后端设置

```bash
cd backend

# 安装依赖
uv pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入 DeepSeek API Key 等配置

# 数据库迁移
alembic upgrade head

# 启动开发服务器
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. 前端设置

```bash
cd frontend

# 安装依赖
pnpm install

# 配置环境变量
cp .env.example .env.local

# 启动开发服务器
pnpm dev
```

### 5. 浏览器扩展设置

```bash
cd extension

# 安装依赖
pnpm install

# 启动开发模式
pnpm dev
```

在 Chrome 中加载：`chrome://extensions/` → 开发者模式 → 加载已解压的扩展 → 选择 `extension/.output/chrome-mv3` 目录。

### 6. 访问地址

| 服务 | 地址 |
|------|------|
| 前端 Web | http://localhost:3000 |
| 后端 API | http://localhost:8000 |
| Swagger 文档 | http://localhost:8000/docs |
| ReDoc 文档 | http://localhost:8000/redoc |
| MinIO 控制台 | http://localhost:9001 |
| 健康检查 | http://localhost:8000/api/v1/health |

---

## 项目结构

```
job-hunter-platform/
├── backend/                        # FastAPI 后端
│   ├── src/
│   │   ├── domain/                 # 领域层：实体、值对象、仓储接口
│   │   │   ├── entities/           # User, Resume, Job, Application, Message, AnalysisReport
│   │   │   ├── value_objects/      # 值对象
│   │   │   └── repositories/       # 仓储抽象接口
│   │   ├── application/            # 应用层：业务服务、DTO
│   │   │   ├── services/           # 用例服务
│   │   │   └── dto/                # 数据传输对象
│   │   ├── infrastructure/         # 基础设施层
│   │   │   ├── database/           # SQLAlchemy 模型、会话管理
│   │   │   ├── ai/                 # DeepSeek 客户端适配器
│   │   │   ├── celery/             # Celery 任务定义
│   │   │   ├── spiders/            # 爬虫适配器
│   │   │   └── storage/            # MinIO 文件存储
│   │   ├── api/                    # API 层：路由、依赖注入、中间件
│   │   │   ├── routes/             # 各模块路由
│   │   │   ├── deps/               # 依赖注入
│   │   │   └── middleware/          # 中间件
│   │   └── main.py                 # 应用入口
│   ├── alembic/                    # 数据库迁移
│   ├── tests/                      # 测试
│   ├── requirements.txt
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/                       # Next.js 14 前端
│   ├── app/                        # App Router 页面
│   ├── components/                 # UI 组件
│   │   └── ui/                     # Shadcn/ui 基础组件
│   ├── lib/                        # API 客户端、工具函数
│   ├── hooks/                      # 自定义 Hooks
│   ├── stores/                     # Zustand 状态管理
│   ├── public/                     # 静态资源
│   ├── package.json
│   ├── tailwind.config.ts
│   ├── next.config.ts
│   └── tsconfig.json
├── extension/                      # WXT 浏览器扩展
│   ├── entrypoints/                # background, content, popup
│   ├── components/
│   ├── lib/
│   ├── wxt.config.ts
│   └── package.json
├── docker/                         # Docker 编排
│   ├── docker-compose.yml
│   └── postgres/
│       └── init.sql                # 初始化 SQL（扩展创建）
├── docs/                           # 项目文档
│   ├── job-hunter-platform-architecture-v3.txt
│   └── development-guide.md
├── CLAUDE.md                       # Claude Code 项目配置
└── README.md
```

---

## API 文档

启动后端后访问：

- **Swagger UI** (交互式): http://localhost:8000/docs
- **ReDoc** (阅读友好): http://localhost:8000/redoc

所有接口统一前缀 `/api/v1`，统一响应格式：

```json
{
  "code": 200,
  "data": {},
  "message": ""
}
```

### 主要接口模块

| 模块 | 说明 |
|------|------|
| `/api/v1/auth/*` | 用户注册与登录 (JWT) |
| `/api/v1/user/*` | 个人信息与偏好管理 |
| `/api/v1/jobs/*` | 岗位搜索、详情、推荐 |
| `/api/v1/resumes/*` | 简历 CRUD、AI 生成与导出 |
| `/api/v1/applications/*` | 投递任务与统计 |
| `/api/v1/messages/*` | 聊天消息与自动回复 |
| `/api/v1/analysis/*` | AI 匹配分析与简历优化 |
| `/api/v1/interviews/*` | 面试日程管理 |
| `WS /ws` | WebSocket 双向通信 |

---

## 架构设计

本项目采用 **整洁架构 (Clean Architecture)** + **CQRS** + **事件驱动**：

```
┌────────────────────────────────────────────┐
│  用户界面层                                  │
│  Next.js Web App + WXT 浏览器扩展            │
├────────────────────────────────────────────┤
│  API 网关层                                  │
│  FastAPI + WebSocket + JWT 认证              │
├────────────────────────────────────────────┤
│  应用层 (Use Cases)                          │
│  命令、查询、事件处理器                       │
├────────────────────────────────────────────┤
│  领域层                                      │
│  实体、值对象、领域服务、仓储接口              │
├────────────────────────────────────────────┤
│  基础设施层                                   │
│  PostgreSQL+pgvector | Redis | Celery        │
│  DeepSeek API | MinIO | Playwright           │
└────────────────────────────────────────────┘
```

### 关键设计原则

- **依赖倒置**：业务逻辑不依赖框架细节，领域层为核心
- **CQRS**：读写分离，查询走可缓存的读模型
- **事件驱动**：投递、抓取、分析等异步任务通过 Redis Streams 流转
- **AI 成本控制**：三级缓存（内存 → Redis → PostgreSQL）+ 规则降级 + 向量粗筛

---

## 开发路线图

### Phase 1：项目骨架与环境搭建

- [ ] 初始化 Monorepo，Docker Compose（PostgreSQL+pgvector, Redis, MinIO）
- [ ] FastAPI 基础应用，集成 JWT 认证
- [ ] Next.js 项目，集成 Tailwind + Shadcn/ui
- [ ] 领域层核心实体：User, Resume, Job, Application, Message, AnalysisReport

### Phase 2：AI 基础能力与简历

- [ ] DeepSeekClient 适配器（普通 + 流式调用）
- [ ] 简历 CRUD 和 AI 优化接口（流式 SSE）
- [ ] 前端简历编辑器

### Phase 3：岗位抓取

- [ ] BaseSpider 基类 + Boss 直聘适配器（Playwright）
- [ ] 智联招聘适配器
- [ ] 数据清洗管道 + 向量化存储
- [ ] 前端岗位搜索与详情页

### Phase 4：匹配分析

- [ ] `/analysis/match` 接口（含提示词模板与 JSON 解析）
- [ ] 前端竞争力分析面板（雷达图、学习路径）

### Phase 5：自动化闭环

- [ ] WXT 扩展：消息监听、投递触发、WebSocket 通信
- [ ] 自动投递任务编排与策略引擎
- [ ] AI 自动回复（含规则库降级）
- [ ] 面试邀约提取与日程管理

### Phase 6：打磨与扩展

- [ ] 统计看板、消息中心优化
- [ ] 错误监控接入 Sentry（可选）
- [ ] 项目文档完善，GitHub 发布

---

## 贡献指南

### 提交规范

本项目遵循 [Conventional Commits](https://www.conventionalcommits.org/) 规范：

```
<type>(<scope>): <description>

[optional body]
```

**类型 (type)**：

| 类型 | 说明 |
|------|------|
| `feat` | 新功能 |
| `fix` | Bug 修复 |
| `docs` | 文档更新 |
| `style` | 代码格式（不影响功能） |
| `refactor` | 代码重构 |
| `perf` | 性能优化 |
| `test` | 测试相关 |
| `chore` | 构建/工具/依赖 |
| `ci` | CI/CD 配置 |

**示例**：

```bash
feat(backend): add job search API with pgvector filtering
fix(frontend): resolve hydration mismatch on dashboard page
docs: update README with quick start instructions
```

### 代码审查

所有 PR 需通过 GitHub Actions 的 lint + test 检查后方可合并。

---

## License

MIT License

Copyright (c) 2026 Job Hunter Platform

---

> 如果你是应届生，正在找工作，希望这个工具能帮你节省时间、提高命中率。祝你好运 🍀

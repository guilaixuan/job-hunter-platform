# AIProject - 项目配置

## 0. 核心规则（最高优先级）

### 称呼规则
**每次回复我的最前面加上"大哥"两个字。**

### 方案审批机制
**在执行任何具体项目方案之前，必须先将完整方案提交给我，我明确允许后才能执行。**

### 方案实施机制
**执行方案前，先创建多个子 agent 分工协作，其中必须有一个子 agent 负责方案功能检查审核（验证功能及对应接口/方法是否被正确调用以及功能里面的方案接口有无被正确调用），然后进行全局项目功能检查审核，并调用相关子 agent 进行修复。**

适用范围：
- ✅ 新建模块、功能开发、重构、架构变更
- ✅ 代码修改涉及多个文件（3+ 文件）
- ✅ 数据库表结构变更
- ✅ 生产环境配置变更
- ✅ 任何可能影响现有功能的行为

不适用范围（可直接执行）：
- ❌ 工具类调用：读文件、搜索代码、查看目录结构、git status/diff/blame
- ❌ 信息查询类：查找函数引用、查看依赖版本、理解已有逻辑
- ❌ 单文件小修改：修复 typo、调整注释、修改单行配置

违反处理：若未提交方案就执行，立即停止并回滚。

---

## 1. 项目信息

- **项目名称**：应届生专属求职自动化平台 (Job Hunter Platform)
- **项目路径**：`e:\AIProject`
- **创建日期**：2026-06-06
- **架构文档**：`docs/job-hunter-platform-architecture-v3.txt`

## 2. 技术栈

### 后端
| 技术 | 说明 |
|------|------|
| 运行时 | Python 3.12+ |
| 框架 | FastAPI |
| 语言 | Python (type hints + Pydantic v2) |
| ORM | SQLAlchemy 2.0 (async) + Alembic |
| 数据库 | PostgreSQL 16 + pgvector |
| 缓存/队列 | Redis (cache + Celery broker + Streams) |
| 任务队列 | Celery |
| 配置管理 | pydantic-settings |
| 日志 | structlog (结构化日志) |
| API 文档 | FastAPI 自动 OpenAPI (Swagger + ReDoc) |
| 测试 | pytest + pytest-asyncio |
| 向量检索 | pgvector (PostgreSQL 扩展) |

### 前端
| 技术 | 说明 |
|------|------|
| 框架 | Next.js 14 (App Router) |
| 语言 | TypeScript (strict) |
| UI 库 | Shadcn/ui (Radix + Tailwind) |
| 样式 | Tailwind CSS |
| 构建 | Turbopack (dev) / SWC (build) |
| 状态管理 | Zustand |
| 数据请求 | TanStack Query v5 |
| 测试 | Vitest |

### 浏览器扩展
| 技术 | 说明 |
|------|------|
| 框架 | WXT Framework |
| 语言 | TypeScript |
| 构建 | Vite |

### 基础设施
| 技术 | 用途 |
|------|------|
| Docker Compose | 本地开发环境 |
| PostgreSQL 16 + pgvector | 主数据库 + 向量检索 |
| Redis 7 | 缓存 + 消息队列 |
| MinIO | 文件存储（简历导出） |
| Traefik | 反向代理（可选） |

---

## 3. 架构约定

### 目录结构 (Monorepo)
```
backend/
├── src/
│   ├── domain/              # 领域实体、值对象、仓储接口
│   │   ├── entities/        # User, Resume, Job, Application, Message, AnalysisReport
│   │   ├── value_objects/   # 值对象
│   │   └── repositories/    # 仓储抽象接口
│   ├── application/         # 用例/服务层
│   │   ├── services/        # 业务服务
│   │   └── dto/             # 数据传输对象
│   ├── infrastructure/      # 基础设施实现
│   │   ├── database/        # SQLAlchemy 模型、会话管理
│   │   ├── ai/              # DeepSeek 客户端适配器
│   │   ├── celery/          # Celery 任务定义
│   │   ├── spiders/         # 爬虫适配器
│   │   └── storage/         # MinIO 文件存储
│   ├── api/                 # FastAPI 路由、依赖项
│   │   ├── routes/          # 各模块路由
│   │   ├── deps/            # 依赖注入
│   │   └── middleware/      # 中间件
│   └── main.py              # 应用入口
├── alembic/                 # 数据库迁移
├── tests/                   # 测试
├── requirements.txt
├── pyproject.toml
└── Dockerfile

frontend/
├── app/                     # Next.js App Router 页面
├── components/              # UI 组件
│   └── ui/                  # Shadcn/ui 组件
├── lib/                     # API 客户端、工具函数
├── hooks/                   # 自定义 Hooks
├── stores/                  # Zustand stores
├── public/
├── package.json
├── tailwind.config.ts
├── next.config.ts
└── tsconfig.json

extension/
├── entrypoints/             # background, content, popup
├── components/
├── lib/
├── wxt.config.ts
└── package.json

docker/
├── docker-compose.yml
├── postgres/
│   └── init.sql             # 初始化 SQL
└── .env.example
```

### 分层架构
```
API 路由层 → 应用服务层 → 领域层 → 基础设施层
   ↑            ↑           ↑           ↑
  请求/响应    用例/业务    实体/规则    DB/AI/队列
```

### 统一规范
- 表名：`snake_case`（如 `users`, `analysis_reports`）
- 字段/索引：统一 snake_case，索引命名 `idx_表名_字段名`
- Python 变量/函数：`snake_case`
- Python 类：`PascalCase`
- 文件名：`snake_case`
- 路由前缀：`/api/v1`
- 统一响应格式：`{ code: 200, data: {}, message: "" }`
- 密码存储：bcrypt hash（cost=10）
- API 文档自动生成（FastAPI 原生 OpenAPI）

---

## 4. 开发工作流

### Python 环境

- **Python 3.12 路径**：`C:\Users\Yxh\AppData\Local\Programs\Python\Python312\python.exe`
- `backend/.python-version` 已设为 `3.12`，`uv venv` 会自动读取
- 若 uv 找不到 3.12，手动指定：`uv venv --python "C:\Users\Yxh\AppData\Local\Programs\Python\Python312\python.exe"`
- 系统 `python` 命令指向 Anaconda Python 3.9，**不能直接使用**

### 包管理器

- Python：**uv** (或 pip)
- Node.js：**pnpm**

### 常用脚本

**后端 (pyproject.toml)**
```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[project.scripts]
dev = "uvicorn src.main:app --reload --host 0.0.0.0 --port 8000"
```

**前端 (package.json)**
```json
{
  "scripts": {
    "dev": "next dev --turbo",
    "build": "next build",
    "start": "next start",
    "lint": "next lint",
    "format": "prettier --write .",
    "test": "vitest run",
    "test:watch": "vitest"
  }
}
```

### Docker 启动
```bash
docker compose -f docker/docker-compose.yml up -d
```

### 代码质量
- 后端：ruff (lint) + black (format) + mypy (type check)
- 前端：ESLint + Prettier
- 提交信息遵循 `conventional commits`

### 测试要求
- Service 层单元测试覆盖率 > 80%
- 关键 API 编写集成测试

### 健康检查
- 提供 `/api/v1/health` 端点，返回数据库、Redis、MinIO 等关键服务状态

---

## 5. Skills 清单（位于 .claude/skills/）

| Skill | 用途 |
|-------|------|
| `backend-nestjs-development` | NestJS 后端开发规范（本项��已弃用，保留备用）|
| `frontend-vue-development` | Vue 3 前端开发规范（本项目已弃用，保留备用）|
| `orm-drizzle` | Drizzle ORM 开发规范（本项目已弃用，保留备用）|
| `product-design` | 产品设计与 PRD 输出 |
| `brainstorming` | 需求分析与方案设计 |
| `code-reviewer` | 代码审查 |
| `code-review` | PR/变更审查 |
| `frontend-design` | 前端 UI 设计 |
| `review` | PR 审查与评论 |
| `generate-crawler-code` | 爬虫脚本生成 |
| `generate-db-schema` | 数据库 DDL 生成 |
| `generate-spider-script` | 招聘平台爬虫生成 |
| `insert-mock-data` | Mock 数据填充 |
| `optimize-sql-queries` | SQL 性能优化 |
| `deep-research` | 深度调研 |

---

## 6. VPN 代理配置

- **代理地址**：`http://127.0.0.1:7897`
- **使用原则**：
  - 仅在访问 GitHub、npm、PyPI 等外网资源时临时启用
  - 使用后立即移除代理环境变量
  - 不影响本地开发服务器及内网请求

环境变量设置 (临时)：
```bash
export HTTP_PROXY=http://127.0.0.1:7897
export HTTPS_PROXY=http://127.0.0.1:7897
export ALL_PROXY=http://127.0.0.1:7897
```

---

## 7. 修改记录

| 日期 | 修改内容 |
|------|---------|
| 2026-06-06 | 初始创建 |
| 2026-06-06 | 优化：补充工程化约定、开发工作流、细化目录结构、去除版本号 |
| 2026-06-06 | 重大变更：技术栈从 NestJS+Vue3+MySQL 切换为 FastAPI+Next.js+PostgreSQL |

# Job Hunter Platform - 配置清单与启动指南

> 从零到运行，按顺序逐项完成即可。每项有 ✅ 复选框供你勾选。
>
> **最后更新：** 2026-06-06

---

## 目录

1. [环境要求](#1-环境要求)
2. [Docker 基础设施](#2-docker-基础设施)
3. [后端配置](#3-后端配置)
4. [前端配置](#4-前端配置)
5. [浏览器扩展配置（可选）](#5-浏览器扩展配置可选)
6. [验证清单](#6-验证清单)
7. [人工可修改配置速查](#7-人工可修改配置速查)
8. [数据存储速查](#8-数据存储速查)
9. [常见问题](#9-常见问题)

---

## 1. 环境要求

| 依赖 | 最低版本 | 验证命令 | 状态 |
|------|----------|----------|------|
| Docker Desktop | 24+ | `docker --version` | ☐ |
| Python | 3.12+ | `python --version` | ☐ |
| Node.js | 20+ | `node --version` | ☐ |
| pnpm | 9+ | `pnpm --version` | ☐ |
| uv（推荐） | 0.3+ | `uv --version` | ☐ |

> Windows 用户：建议使用 Git Bash 或 WSL2 作为终端，PowerShell 亦可。

---

## 2. Docker 基础设施

### 2.1 启动三个核心服务

```bash
cd E:\AIProject
docker compose -f docker/docker-compose.yml up -d
```

### 2.2 验证容器运行状态

```bash
docker ps --filter "name=job-hunter"
```

期望输出 3 个容器：

| 容器名 | 端口 | 服务 | 状态 |
|--------|------|------|------|
| `job-hunter-postgres` | 5432 | PostgreSQL 16 + pgvector | ☐ |
| `job-hunter-redis` | 6379 | Redis 7 | ☐ |
| `job-hunter-minio` | 9000, 9001 | MinIO 对象存储 | ☐ |

### 2.3 默认凭据

| 服务 | 用户名 | 密码 | 数据库/控制台 |
|------|--------|------|--------------|
| PostgreSQL | `hunter` | `hunter123` | `job_hunter` |
| MinIO | `minioadmin` | `minioadmin123` | http://localhost:9001 |

> 🔧 **人工可改**：`docker/docker-compose.yml` 中的 `POSTGRES_USER`、`POSTGRES_PASSWORD`、`MINIO_ROOT_USER`、`MINIO_ROOT_PASSWORD`。改后需重建容器：`docker compose -f docker/docker-compose.yml down -v && docker compose -f docker/docker-compose.yml up -d`

### 2.4 数据存储位置（Docker 命名卷）

| 卷名 | 内容 | 持久化 |
|------|------|--------|
| `job-hunter-pgdata` | 所有业务数据（用户/简历/职位/投递/消息/面试/AI分析/向量嵌入） | ✅ 即使容器删除也不丢 |
| `job-hunter-redis-data` | 会话缓存、任务队列、热点数据 | ✅ 内存为主，磁盘为辅 |
| `job-hunter-minio-data` | 简历文件、附件、截图、导出文件 | ✅ 对象存储 |

> ⚠️ 彻底清空数据：`docker compose -f docker/docker-compose.yml down -v`（谨慎使用！）
>
> 📍 物理路径：Docker 管理的数据目录，Windows 通常在 `\\wsl$\docker-desktop-data\...`，无需手动操作。

---

## 3. 后端配置

### 3.1 创建虚拟环境

```bash
cd E:\AIProject\backend
uv venv
source .venv/Scripts/activate   # Windows Git Bash
# 或者: .venv\Scripts\activate   # Windows PowerShell/CMD
```

### 3.2 安装依赖

```bash
uv pip install -r requirements.txt
```

> 如遇网络问题，可临时启用代理：
> ```bash
> export HTTP_PROXY=http://127.0.0.1:7897
> export HTTPS_PROXY=http://127.0.0.1:7897
> ```

### 3.3 创建环境变量文件

```bash
cp .env.example .env
```

### 3.4 编辑 `.env` 文件

用任意编辑器打开 `E:\AIProject\backend\.env`：

```bash
# ========== 必填项 ==========

# 🔴 DeepSeek API Key（AI 核心功能依赖）
# 前往 https://platform.deepseek.com 注册获取
DEEPSEEK_API_KEY=sk-your-key-here                    # ☐ 必须修改

# 🟡 JWT 签名密钥（生产环境必须换成随机字符串）
# 生成方式：python -c "import secrets; print(secrets.token_urlsafe(32))"
JWT_SECRET_KEY=change-me-to-a-random-secret           # ☐ 建议修改

# ========== 可选项（与 Docker 配置一致则无需修改）==========

# 数据库
DATABASE_URL=postgresql+asyncpg://hunter:hunter123@localhost:5432/job_hunter   # ☐
DATABASE_URL_SYNC=postgresql://hunter:hunter123@localhost:5432/job_hunter       # ☐

# Redis
REDIS_URL=redis://localhost:6379/0                    # ☐

# JWT
JWT_ALGORITHM=HS256                                   # ☐
JWT_EXPIRE_MINUTES=1440                               # ☐（默认24小时）

# DeepSeek
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1         # ☐

# MinIO
MINIO_ENDPOINT=localhost:9000                         # ☐
MINIO_ACCESS_KEY=minioadmin                           # ☐
MINIO_SECRET_KEY=minioadmin123                        # ☐
MINIO_BUCKET=resumes                                  # ☐

# 应用
APP_ENV=development                                   # ☐（生产环境改 production）
APP_DEBUG=true                                        # ☐（生产环境改 false）
APP_PORT=8000                                         # ☐

# CORS
CORS_ORIGINS=["http://localhost:3000"]                # ☐（生产环境改真实域名）
```

### 3.5 配置速查表

| 变量 | 作用 | 你必改吗 | 默认值 |
|------|------|----------|--------|
| `DEEPSEEK_API_KEY` | AI 简历分析/职位匹配 | **🔴 必改** | `sk-your-key-here` |
| `JWT_SECRET_KEY` | 用户登录 Token 签名 | **🟡 建议改** | `change-me-to-a-random-secret` |
| `DATABASE_URL` | 数据库连接地址 | 不改 | `hunter:hunter123@localhost:5432/job_hunter` |
| `REDIS_URL` | Redis 连接地址 | 不改 | `localhost:6379/0` |
| `MINIO_*` | 文件存储凭据 | 不改 | `minioadmin/minioadmin123` |
| `APP_PORT` | 后端监听端口 | 不改 | `8000` |
| `JWT_EXPIRE_MINUTES` | 登录有效期 | 按需改 | `1440`（24h） |
| `CORS_ORIGINS` | 允许的前端域名 | 部署时改 | `localhost:3000` |

### 3.6 运行数据库迁移

```bash
alembic upgrade head
```

当前有 5 个迁移文件：
- `001` — 初始表结构（users, resumes, jobs, analysis_reports）
- `002` — 消息表（messages）
- `003` — 面试表（interviews）
- `004` — 投递记录表（applications）
- `005` — 平台账号表（platform_accounts）

### 3.7 启动后端开发服务器

```bash
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

验证：浏览器打开 **http://localhost:8000/docs** → 看到 Swagger API 文档页面 ☐

### 3.8 健康检查端点

```bash
curl http://localhost:8000/api/v1/health
# 或直接浏览器打开 http://localhost:8000/api/v1/health
```

---

## 4. 前端配置

### 4.1 安装依赖

```bash
cd E:\AIProject\frontend
pnpm install
```

### 4.2 创建前端环境变量

```bash
echo 'NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1' > .env.local
echo 'NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws' >> .env.local
```

### 4.3 前端配置速查

| 变量 | 作用 | 默认值 | 何时改 |
|------|------|--------|--------|
| `NEXT_PUBLIC_API_BASE_URL` | 后端 API 地址 | `http://localhost:8000/api/v1` | 部署到服务器时改 |
| `NEXT_PUBLIC_WS_URL` | WebSocket 地址 | `ws://localhost:8000/ws` | 部署时改 |

### 4.4 启动前端开发服务器

```bash
pnpm dev
```

验证：浏览器打开 **http://localhost:3000** → 看到仪表盘页面 ☐

---

## 5. 浏览器扩展配置（可选）

### 5.1 安装依赖

```bash
cd E:\AIProject\extension
pnpm install
```

### 5.2 构建

```bash
pnpm dev     # 开发模式（HMR）
pnpm build   # 生产构建
```

### 5.3 在 Chrome 中加载

1. 打开 `chrome://extensions/` ☐
2. 开启「开发者模式」☐
3. 点击「加载已解压的扩展程序」☐
4. 选择 `extension/.output/chrome-mv3` 目录 ☐

### 5.4 扩展配置要点

| 配置项 | 位置 | 说明 |
|--------|------|------|
| WebSocket 地址 | 代码中硬编码 | 指向 `ws://localhost:8000/ws` |
| 支持的平台 | `content.ts` | boss / zhilian / 51job / lagou / shixiseng |
| 平台域名映射 | `background.ts` | 自动识别当前页面平台 |

---

## 6. 验证清单

完成以上步骤后，逐项验证：

### 6.1 基础设施

| # | 检查项 | 方式 | 状态 |
|---|--------|------|------|
| 1 | PostgreSQL 可连接 | `docker exec job-hunter-postgres pg_isready -U hunter -d job_hunter` | ☐ |
| 2 | Redis 可连接 | `docker exec job-hunter-redis redis-cli ping` → 返回 `PONG` | ☐ |
| 3 | MinIO 可访问 | 浏览器打开 http://localhost:9001 | ☐ |

### 6.2 后端

| # | 检查项 | 方式 | 状态 |
|---|--------|------|------|
| 4 | API 文档可访问 | http://localhost:8000/docs | ☐ |
| 5 | 健康检查通过 | http://localhost:8000/api/v1/health | ☐ |
| 6 | 用户注册可用 | POST `/api/v1/auth/register` | ☐ |
| 7 | 用户登录可用 | POST `/api/v1/auth/login` | ☐ |

### 6.3 前端

| # | 检查项 | 方式 | 状态 |
|---|--------|------|------|
| 8 | 仪表盘页面 | http://localhost:3000/dashboard | ☐ |
| 9 | 职位搜索页面 | http://localhost:3000/jobs | ☐ |
| 10 | 设置页面 | http://localhost:3000/settings | ☐ |

### 6.4 全部 10 个后端路由

| 路由前缀 | 模块 | 功能 | 状态 |
|----------|------|------|------|
| `/api/v1/health` | 健康检查 | 数据库/Redis/MinIO 状态 | ☐ |
| `/api/v1/auth` | 认证 | 注册/登录/Token 刷新 | ☐ |
| `/api/v1/resumes` | 简历 | 上传/解析/管理 | ☐ |
| `/api/v1/jobs` | 职位 | 搜索/匹配/详情 | ☐ |
| `/api/v1/analysis` | AI 分析 | 简历分析/匹配报告 | ☐ |
| `/api/v1/messages` | 消息 | 收发消息/标记已读 | ☐ |
| `/api/v1/interviews` | 面试 | 面试安排/管理 | ☐ |
| `/api/v1/applications` | 投递 | 投递记录/状态管理 | ☐ |
| `/api/v1/dashboard` | 仪表盘 | 统计数据 | ☐ |
| `/api/v1/settings` | 设置 | 偏好/账号/自动投递 | ☐ |
| `/ws` | WebSocket | 扩展实时通信 | ☐ |

---

## 7. 人工可修改配置速查

### 7.1 你一定会改的

| 文件 | 配置项 | 说明 |
|------|--------|------|
| `backend/.env` | `DEEPSEEK_API_KEY` | 去 platform.deepseek.com 注册获取 |
| `backend/.env` | `JWT_SECRET_KEY` | 用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 生成 |
| `frontend/.env.local` | `NEXT_PUBLIC_API_BASE_URL` | 部署时改为服务器地址 |

### 7.2 你可能想改的

| 文件 | 配置项 | 说明 |
|------|--------|------|
| `docker/docker-compose.yml` | 数据库密码、端口 | 安全加固 |
| `backend/.env` | `JWT_EXPIRE_MINUTES` | Token 过期时间 |
| `backend/.env` | `CORS_ORIGINS` | 允许跨域的前端域名 |
| `backend/.env` | `APP_ENV` | `development` / `production` |
| `frontend/tailwind.config.ts` | 主题色、字体 | 视觉定制 |
| `frontend/app/layout.tsx` | 导航菜单结构 | 菜单项调整 |

### 7.3 你不应该手动改的

| 文件 | 原因 |
|------|------|
| `backend/alembic/versions/*.py` | 由 Alembic 自动管理，手动改会导致迁移链断裂 |
| `backend/src/infrastructure/database/models/*.py` | ORM 模型与迁移文件对应，需同步修改 |
| `backend/src/config.py` | 配置类定义，改 schema 需同时改 `.env.example` |

---

## 8. 数据存储速查

```
┌──────────────────────────────────────────────────────────┐
│                    数据存储全景图                          │
├─────────────┬──────────────────┬─────────────────────────┤
│   存储层     │   存什么           │   如何查看               │
├─────────────┼──────────────────┼─────────────────────────┤
│ PostgreSQL  │ 用户、简历、职位   │ DBeaver/Navicat 连接     │
│  (5432)     │ 投递记录、消息     │ localhost:5432           │
│             │ 面试安排、AI报告   │ 库名: job_hunter         │
│             │ 向量嵌入(pgvector)│ 用户: hunter / hunter123 │
├─────────────┼──────────────────┼─────────────────────────┤
│ Redis       │ 会话缓存          │ redis-cli 或 RedisInsight │
│  (6379)     │ Celery 任务队列   │ docker exec -it           │
│             │ 热点数据          │ job-hunter-redis          │
│             │ 限流计数器        │ redis-cli                 │
├─────────────┼──────────────────┼─────────────────────────┤
│ MinIO       │ 简历文件(PDF/DOC) │ Web 控制台:               │
│  (9000/9001)│ 附件、截图        │ http://localhost:9001     │
│             │ 导出文件          │ minioadmin/minioadmin123  │
├─────────────┼──────────────────┼─────────────────────────┤
│ Docker 卷   │ 上述全部          │ Docker Desktop → Volumes  │
│             │                  │ 或 docker volume ls       │
├─────────────┼──────────────────┼─────────────────────────┤
│ 本地文件     │ 日志文件          │ E:\AIProject\logs\        │
│             │ 本项目源代码      │ E:\AIProject\             │
└─────────────┴──────────────────┴─────────────────────────┘
```

### 数据库表清单（8 张核心表）

| 表名 | 说明 | 关键字段 |
|------|------|----------|
| `users` | 用户账号 | id(UUID), email, hashed_password, nickname |
| `resumes` | 简历 | id(UUID), user_id(FK), file_path, parsed_content, vector(pgvector) |
| `jobs` | 招聘职位 | id(UUID), title, company, platform, job_url, vector(pgvector) |
| `applications` | 投递记录 | id(UUID), user_id(FK), job_id(FK), status, platform_response |
| `messages` | 聊天消息 | id(UUID), sender_id(FK), receiver_id(FK), content, is_read |
| `interviews` | 面试安排 | id(UUID), user_id(FK), application_id(FK), scheduled_at, status |
| `analysis_reports` | AI 分析报告 | id(UUID), user_id(FK), resume_id(FK), scores(JSON), suggestions |
| `platform_accounts` | 平台账号 | id(UUID), user_id(FK), platform, encrypted_credentials(JSON) |

---

## 9. 常见问题

### Q1: Docker 启动失败
```bash
# 检查 Docker Desktop 是否在运行
docker info

# 端口被占用（5432/6379/9000）
netstat -ano | findstr "5432"

# 彻底重建
docker compose -f docker/docker-compose.yml down -v
docker compose -f docker/docker-compose.yml up -d
```

### Q2: `alembic upgrade head` 失败
```bash
# 确认 PostgreSQL 容器在运行
docker ps --filter "name=postgres"

# 确认 DATABASE_URL 正确
# 如果改了密码，需同步修改 .env 中的 DATABASE_URL
```

### Q3: 后端启动后 API 文档 404
- 确认访问的是 `/docs` 而非 `/api/v1/docs`
- 确认 `uvicorn` 没有报错

### Q4: 前端页面没有数据
- 当前前端使用**模拟数据（mock data）**展示
- 连接真实后端需要：启动 Docker → 启动后端 → 注册/登录 → 在有数据的页面填入真实数据

### Q5: DeepSeek API 报错
```bash
# 检查 API Key 是否正确设置
echo $DEEPSEEK_API_KEY

# 检查是否能访问 DeepSeek（可能需要代理）
curl -H "Authorization: Bearer $DEEPSEEK_API_KEY" https://api.deepseek.com/v1/models
```

### Q6: 如何查看数据库里的数据？
```bash
# 方式一：psql 命令行
docker exec -it job-hunter-postgres psql -U hunter -d job_hunter

# 方式二：任意 GUI 工具连接 localhost:5432
# DBeaver (免费): https://dbeaver.io/
# Navicat (付费)
```

### Q7: 数据会丢吗？
- Docker 使用命名卷存储，`docker compose down`（不带 `-v`）**不会丢数据**
- 只有 `docker compose down -v` 才会清空所有数据
- 生产环境建议额外配置数据库定时备份

---

> 📅 最后更新：2026-06-06
>
> 📖 相关文档：
> - [架构文档](job-hunter-platform-architecture-v3.txt)
> - [开发指南](development-guide.md)
> - [GitHub 仓库](https://github.com/guilaixuan/job-hunter-platform)

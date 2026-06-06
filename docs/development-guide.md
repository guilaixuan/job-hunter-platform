# Job Hunter Platform - 开发指南

> 本文档面向开发者，涵盖环境搭建、目录结构、编码规范、数据库迁移、新模块开发流程及常用命令。

---

## 目录

1. [开发环境搭建](#1-开发环境搭建)
2. [目录结构说明](#2-目录结构说明)
3. [编码规范](#3-编码规范)
4. [数据库 Migration](#4-数据库-migration)
5. [添加新模块步骤](#5-添加新模块步骤)
6. [常用命令速查](#6-常用命令速查)
7. [调试技巧](#7-调试技巧)

---

## 1. 开发环境搭建

### 1.1 系统要求

| 依赖 | 最低版本 | 验证命令 |
|------|----------|----------|
| Docker | 24+ | `docker --version` |
| Python | 3.12+ | `python --version` |
| Node.js | 20+ | `node --version` |
| pnpm | 9+ | `pnpm --version` |
| uv (推荐) | 0.3+ | `uv --version` |

### 1.2 克隆项目

```bash
git clone <repo-url> job-hunter-platform
cd job-hunter-platform
```

### 1.3 启动基础服务 (Docker)

```bash
# 拉取镜像并启动（首次较慢）
docker compose -f docker/docker-compose.yml up -d

# 验证三个服务运行正常
docker ps --filter "name=job-hunter"
```

三个容器说明：

| 容器 | 端口 | 说明 |
|------|------|------|
| `job-hunter-postgres` | 5432 | PostgreSQL 16 + pgvector |
| `job-hunter-redis` | 6379 | Redis 7 |
| `job-hunter-minio` | 9000, 9001 | MinIO (S3 API + 控制台) |

默认凭据：

| 服务 | 用户名 | 密码 | 数据库 |
|------|--------|------|--------|
| PostgreSQL | `hunter` | `hunter123` | `job_hunter` |
| MinIO | `minioadmin` | `minioadmin123` | — |

### 1.4 后端开发环境

> ⚠️ **Windows 注意**：如果系统同时装了 Anaconda 导致 `python` 指向 3.9，`uv` 会读取项目根目录的 `.python-version` 文件（内容：`3.12`）自动查找 Python 3.12。若 `uv` 找不到，可用完整路径：
> ```bash
> uv venv --python "C:\Users\Yxh\AppData\Local\Programs\Python\Python312\python.exe"
> ```

```bash
cd backend

# 1. 创建 Python 虚拟环境 (推荐 uv，自动读取 .python-version)
uv venv
source .venv/Scripts/activate   # Windows Git Bash
# source .venv/bin/activate     # macOS / Linux

# 1-alt. 备选：用 pip + venv（指定 Python 3.12 路径）
# /c/Users/Yxh/AppData/Local/Programs/Python/Python312/python.exe -m venv .venv

# 2. 安装依赖
uv pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
```

编辑 `.env` 文件，至少配置以下变量：

```bash
# 数据库
DATABASE_URL=postgresql+asyncpg://hunter:hunter123@localhost:5432/job_hunter
DATABASE_URL_SYNC=postgresql://hunter:hunter123@localhost:5432/job_hunter

# Redis
REDIS_URL=redis://localhost:6379/0

# DeepSeek API (必填，AI 功能依赖)
DEEPSEEK_API_KEY=sk-your-api-key-here
DEEPSEEK_BASE_URL=https://api.deepseek.com

# JWT
JWT_SECRET_KEY=change-me-to-a-random-string
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

# MinIO
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin123
MINIO_BUCKET=job-hunter
```

```bash
# 4. 运行数据库迁移
alembic upgrade head

# 5. 启动开发服务器
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

验证：访问 http://localhost:8000/docs 应看到 Swagger 文档页面。

### 1.5 前端开发环境

```bash
cd frontend

# 1. 安装依赖
pnpm install

# 2. 配置环境变量
cp .env.example .env.local
```

编辑 `.env.local`：

```bash
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
```

```bash
# 3. 启动开发服务器
pnpm dev
```

验证：访问 http://localhost:3000 应看到仪表盘页面。

### 1.6 浏览器扩展开发环境

```bash
cd extension

# 1. 安装依赖
pnpm install

# 2. 启动开发模式（HMR 支持）
pnpm dev
```

在 Chrome 中加载扩展：

1. 打开 `chrome://extensions/`
2. 开启「开发者模式」
3. 点击「加载已解压的扩展程序」
4. 选择 `extension/.output/chrome-mv3` 目录

### 1.7 VPN 代理配置（仅访问外网时使用）

```bash
# 临时设置（用后即删）
export HTTP_PROXY=http://127.0.0.1:7897
export HTTPS_PROXY=http://127.0.0.1:7897
export ALL_PROXY=http://127.0.0.1:7897

# 注意：安装依赖、访问 API 后可移除
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY
```

---

## 2. 目录结构说明

### 2.1 后端 (`backend/`)

```
backend/
├── src/
│   ├── domain/                        # 领域层（核心业务规则）
│   │   ├── entities/                  # 实体类
│   │   │   ├── user.py                #   User 实体
│   │   │   ├── resume.py              #   Resume 实体
│   │   │   ├── job.py                 #   Job 实体
│   │   │   ├── application.py         #   Application 实体
│   │   │   ├── message.py             #   Message 实体
│   │   │   ├── analysis_report.py     #   AnalysisReport 实体
│   │   │   └── interview.py           #   Interview 实体
│   │   ├── value_objects/             # 值对象（不可变、无 ID）
│   │   │   ├── email.py
│   │   │   ├── money.py
│   │   │   └── match_score.py
│   │   └── repositories/              # 仓储抽象接口（协议）
│   │       ├── user_repository.py
│   │       ├── job_repository.py
│   │       └── ...
│   │
│   ├── application/                   # 应用层（用例编排）
│   │   ├── services/                  # 业务服务
│   │   │   ├── auth_service.py        #   认证逻辑
│   │   │   ├── job_service.py         #   岗位搜索与匹配
│   │   │   ├── resume_service.py      #   简历管理与优化
│   │   │   ├── application_service.py #   投递任务编排
│   │   │   ├── message_service.py     #   消息处理与自动回复
│   │   │   └── analysis_service.py    #   AI 分析
│   │   └── dto/                       # 数据传输对象
│   │       ├── requests/              #   请求模型
│   │       └── responses/             #   响应模型
│   │
│   ├── infrastructure/                # 基础设施层（外部依赖实现）
│   │   ├── database/                  # 数据库
│   │   │   ├── models/                #   SQLAlchemy ORM 模型
│   │   │   │   ├── user_model.py
│   │   │   │   ├── job_model.py
│   │   │   │   └── ...
│   │   │   ├── session.py             #   异步会话工厂
│   │   │   └── repositories/          #   仓储实现
│   │   ├── ai/                        # DeepSeek 客户端
│   │   │   ├── client.py              #   DeepSeek API 适配器
│   │   │   ├── prompts/               #   提示词模板
│   │   │   └── cache.py               #   AI 调用缓存
│   │   ├── celery/                    # Celery 任务
│   │   │   ├── app.py                 #   Celery 实例配置
│   │   │   └── tasks/                 #   任务定义
│   │   ├── spiders/                   # 爬虫适配器
│   │   │   ├── base.py                #   BaseSpider 基类
│   │   │   ├── boss_spider.py         #   Boss 直聘
│   │   │   └── zhilian_spider.py      #   智联招聘
│   │   └── storage/                   # 文件存储
│   │       └── minio_client.py        #   MinIO 适配器
│   │
│   ├── api/                           # API 层
│   │   ├── routes/                    # 路由模块
│   │   │   ├── auth.py
│   │   │   ├── users.py
│   │   │   ├── jobs.py
│   │   │   ├── resumes.py
│   │   │   ├── applications.py
│   │   │   ├── messages.py
│   │   │   ├── analysis.py
│   │   │   └── interviews.py
│   │   ├── deps/                      # FastAPI 依赖注入
│   │   │   ├── auth_deps.py           #   获取当前用户
│   │   │   ├── db_deps.py             #   数据库会话
│   │   │   └── service_deps.py        #   服务实例
│   │   └── middleware/                # 中间件
│   │       ├── cors.py
│   │       └── error_handler.py
│   │
│   └── main.py                        # FastAPI 应用入口
│
├── alembic/                           # Alembic 迁移
│   ├── versions/                      # 迁移版本文件
│   ├── env.py                         # 迁移环境配置
│   └── alembic.ini
├── tests/                             # 测试
│   ├── unit/                          # 单元测试
│   ├── integration/                   # 集成测试
│   └── conftest.py                    # 测试 fixtures
├── requirements.txt
├── pyproject.toml
└── Dockerfile
```

### 2.2 前端 (`frontend/`)

```
frontend/
├── app/                               # Next.js App Router
│   ├── layout.tsx                     # 根布局
│   ├── page.tsx                       # 首页（仪表盘）
│   ├── (auth)/                        # 认证相关页面
│   │   ├── login/page.tsx
│   │   └── register/page.tsx
│   ├── dashboard/page.tsx             # 仪表盘
│   ├── jobs/                          # 岗位相关
│   │   ├── page.tsx                   #   岗位搜索列表
│   │   └── [id]/page.tsx              #   岗位详情 + 分析
│   ├── resumes/page.tsx               # 简历管理
│   ├── messages/page.tsx              # 消息中心
│   ├── applications/page.tsx          # 投递管理
│   ├── interviews/page.tsx            # 面试日程
│   └── settings/page.tsx              # 设置
├── components/                        # 组件
│   ├── ui/                            # Shadcn/ui 基础组件
│   ├── jobs/                          # 岗位相关组件
│   │   ├── JobCard.tsx
│   │   └── JobSearchFilters.tsx
│   ├── analysis/                      # 分析相关组件
│   │   ├── MatchScoreRadar.tsx
│   │   └── LearningPath.tsx
│   └── layout/                        # 布局组件
│       ├── Sidebar.tsx
│       └── Header.tsx
├── lib/                               # 工具与 API 客户端
│   ├── api/                           # API 调用函数
│   │   ├── client.ts                  #   axios/fetch 实例
│   │   ├── auth.ts
│   │   ├── jobs.ts
│   │   └── resumes.ts
│   └── utils.ts                       # 通用工具
├── hooks/                             # 自定义 Hooks
│   ├── useAuth.ts
│   ├── useJobs.ts
│   └── useWebSocket.ts
├── stores/                            # Zustand 状态
│   ├── authStore.ts
│   └── appStore.ts
├── public/                            # 静态资源
├── package.json
├── tailwind.config.ts
├── next.config.ts
└── tsconfig.json
```

### 2.3 扩展 (`extension/`)

```
extension/
├── entrypoints/
│   ├── background.ts                  # Service Worker
│   ├── content.ts                     # 内容脚本（页面注入）
│   └── popup/                         # 弹出窗口
│       ├── index.html
│       └── App.tsx
├── components/
├── lib/
│   ├── websocket.ts                   # WebSocket 客户端
│   └── platform-adapters/             # 各平台 DOM 适配器
├── wxt.config.ts
└── package.json
```

---

## 3. 编码规范

### 3.1 命名规范

| 范围 | 规范 | 示例 |
|------|------|------|
| Python 变量/函数 | `snake_case` | `get_user_by_email()` |
| Python 类 | `PascalCase` | `UserRepository` |
| Python 文件名 | `snake_case` | `user_service.py` |
| TypeScript 变量/函数 | `camelCase` | `fetchJobs()` |
| TypeScript 组件 | `PascalCase` | `JobCard.tsx` |
| TypeScript 文件名 | `PascalCase` (组件) / `camelCase` (工具) | `JobCard.tsx` / `apiClient.ts` |
| 数据库表名 | `snake_case` | `analysis_reports` |
| 数据库字段名 | `snake_case` | `created_at` |
| 数据库索引名 | `idx_表名_字段名` | `idx_jobs_platform_id` |
| API 路由 | `kebab-case` | `/api/v1/job-matches` |

### 3.2 Python 类型注解

**强制要求**：所有公开函数必须包含完整的类型注解。

```python
# ✅ 正确
async def get_job_by_id(job_id: int) -> Job | None:
    ...

# ✅ 正确（Pydantic 模型）
class CreateResumeRequest(BaseModel):
    name: str
    phone: str
    email: EmailStr
    education: list[EducationEntry]

# ❌ 错误（缺少类型注解）
def get_job_by_id(job_id):
    ...
```

### 3.3 TypeScript 类型

项目启用 `strict` 模式，**禁止使用 `any`**（除非有明确注释说明原因）。

```typescript
// ✅ 正确
interface JobSearchParams {
  keyword: string;
  city?: string;
  salaryMin?: number;
  salaryMax?: number;
  page: number;
  pageSize: number;
}

async function searchJobs(params: JobSearchParams): Promise<PaginatedResponse<Job>> {
  // ...
}

// ❌ 错误
function searchJobs(params: any): any {
  // ...
}
```

### 3.4 注释规范

- 公开函数必须有 docstring（Python）或 JSDoc（TypeScript）
- 复杂业务逻辑需行内注释说明意图，而非复述代码
- 模块级别注释：文件头部简洁说明该模块职责

```python
# Python docstring
async def match_job_with_resume(job_id: int, resume_id: int) -> AnalysisReport:
    """
    Analyze the match between a job and a resume using AI.

    Strategy:
    1. Perform pgvector cosine similarity pre-check
    2. If similarity in [0.5, 0.9], call DeepSeek for detailed analysis
    3. Cache result for 72 hours

    Args:
        job_id: Target job ID
        resume_id: User's resume ID

    Returns:
        AnalysisReport with match score, advantages, disadvantages,
        and learning path.

    Raises:
        JobNotFoundError: If job_id does not exist
        ResumeNotFoundError: If resume_id does not exist
    """
```

```typescript
// TypeScript JSDoc
/**
 * Fetch paginated job search results with filters.
 *
 * Uses TanStack Query's infinite query for cursor-based pagination.
 * Results are cached for 5 minutes.
 */
function useJobSearch(filters: JobSearchFilters) {
  // ...
}
```

### 3.5 API 响应格式

所有 API 统一使用以下格式：

```json
{
  "code": 200,
  "data": {},
  "message": ""
}
```

- `code`：HTTP 状态码（200 成功，4xx 客户端错误，5xx 服务端错误）
- `data`：响应数据（成功时填充，失败时为 `null`）
- `message`：提示信息（失败时描述原因）

### 3.6 提交信息规范

遵循 Conventional Commits：

```bash
feat(backend): add job recommendation API with pgvector
fix(frontend): resolve race condition in job search filters
docs: add API documentation for analysis module
refactor(backend): extract AI prompt templates to separate module
test(backend): add integration tests for resume service
chore: update Python dependencies
```

---

## 4. 数据库 Migration (Alembic)

### 4.1 Alembic 配置

配置文件：`backend/alembic.ini` 和 `backend/alembic/env.py`

`alembic.ini` 中设置数据库连接：

```ini
[alembic]
script_location = alembic
sqlalchemy.url = postgresql://hunter:hunter123@localhost:5432/job_hunter
```

`env.py` 必须导入所有 ORM 模型，确保 `target_metadata` 包含所有表：

```python
# alembic/env.py
from src.infrastructure.database.models import Base  # 所有模型的基类
target_metadata = Base.metadata
```

### 4.2 常用 Alembic 命令

```bash
cd backend

# 生成新迁移（自动检测模型变更）
alembic revision --autogenerate -m "add interviews table"

# 手动创建空迁移
alembic revision -m "add index on jobs.platform_id"

# 升级到最新版本
alembic upgrade head

# 升级到指定版本
alembic upgrade a1b2c3d4e5f6

# 回滚一个版本
alembic downgrade -1

# 回滚到指定版本
alembic downgrade a1b2c3d4e5f6

# 查看当前版本
alembic current

# 查看迁移历史
alembic history

# 生成 SQL 而不执行（审查用）
alembic upgrade head --sql > migration.sql
```

### 4.3 迁移文件编写规范

自动生成的迁移文件位于 `alembic/versions/`，每个文件包含 `upgrade()` 和 `downgrade()` 函数：

```python
# alembic/versions/xxxx_add_interviews_table.py

revision = 'a1b2c3d4e5f6'
down_revision = 'previous_revision_id'

def upgrade() -> None:
    op.create_table(
        'interviews',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('company', sa.String(255), nullable=False),
        sa.Column('position', sa.String(255), nullable=False),
        sa.Column('interview_time', sa.DateTime(), nullable=False),
        sa.Column('format', sa.String(50)),          # online / offline
        sa.Column('location_or_link', sa.Text()),
        sa.Column('status', sa.String(50), default='pending'),
        sa.Column('notes', sa.Text()),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index('idx_interviews_user_id', 'interviews', ['user_id'])
    op.create_index('idx_interviews_time', 'interviews', ['interview_time'])

def downgrade() -> None:
    op.drop_index('idx_interviews_time')
    op.drop_index('idx_interviews_user_id')
    op.drop_table('interviews')
```

### 4.4 最佳实践

1. **生成迁移后必须人工审查**：`--autogenerate` 可能遗漏或误判，务必检查生成的代码
2. **确保 `downgrade()` 可逆**：每步操作都应有对应的回滚
3. **不要修改已合并的迁移文件**：始终创建新的迁移
4. **索引单独命名**：使用 `idx_表名_字段名` 格式
5. **首次迁移前**：确保 Docker PostgreSQL 已运行且 `pgvector` 扩展已创建

---

## 5. 添加新模块步骤

以添加「面试管理」模块为例，完整流程：

### Step 1：定义领域实体

```python
# backend/src/domain/entities/interview.py

from dataclasses import dataclass
from datetime import datetime

@dataclass
class Interview:
    id: int | None
    user_id: int
    company: str
    position: str
    interview_time: datetime
    format: str  # "online" | "offline"
    location_or_link: str | None
    status: str  # "pending" | "confirmed" | "completed" | "cancelled"
    notes: str | None
    created_at: datetime | None
    updated_at: datetime | None
```

### Step 2：创建 ORM 模型

```python
# backend/src/infrastructure/database/models/interview_model.py

from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from src.infrastructure.database.models.base import Base

class InterviewModel(Base):
    __tablename__ = "interviews"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    company = Column(String(255), nullable=False)
    position = Column(String(255), nullable=False)
    interview_time = Column(DateTime, nullable=False, index=True)
    format = Column(String(50), default="offline")
    location_or_link = Column(Text, nullable=True)
    status = Column(String(50), default="pending")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("UserModel", back_populates="interviews")
```

### Step 3：生成并执行迁移

```bash
cd backend
alembic revision --autogenerate -m "add interviews table"
# 审查 alembic/versions/xxxx_add_interviews_table.py
alembic upgrade head
```

### Step 4：编写应用服务

```python
# backend/src/application/services/interview_service.py

from src.domain.entities.interview import Interview
from src.domain.repositories.interview_repository import InterviewRepository

class InterviewService:
    def __init__(self, repository: InterviewRepository):
        self.repository = repository

    async def create_interview(self, user_id: int, data: CreateInterviewDTO) -> Interview:
        interview = Interview(
            id=None,
            user_id=user_id,
            company=data.company,
            position=data.position,
            interview_time=data.interview_time,
            format=data.format,
            location_or_link=data.location_or_link,
            status="pending",
            notes=None,
            created_at=None,
            updated_at=None,
        )
        return await self.repository.save(interview)

    async def get_user_interviews(
        self, user_id: int, status: str | None = None, page: int = 1, size: int = 20
    ) -> tuple[list[Interview], int]:
        return await self.repository.find_by_user(user_id, status, page, size)

    async def update_status(self, interview_id: int, status: str) -> Interview:
        interview = await self.repository.get_by_id(interview_id)
        interview.status = status
        return await self.repository.save(interview)
```

### Step 5：编写 API 路由

```python
# backend/src/api/routes/interviews.py

from fastapi import APIRouter, Depends
from src.api.deps.auth_deps import get_current_user
from src.api.deps.service_deps import get_interview_service
from src.application.services.interview_service import InterviewService
from src.domain.entities.user import User

router = APIRouter(prefix="/interviews", tags=["interviews"])

@router.get("/")
async def list_interviews(
    status: str | None = None,
    page: int = 1,
    size: int = 20,
    user: User = Depends(get_current_user),
    service: InterviewService = Depends(get_interview_service),
):
    interviews, total = await service.get_user_interviews(user.id, status, page, size)
    return {"code": 200, "data": {"items": interviews, "total": total}, "message": ""}

@router.post("/")
async def create_interview(
    data: CreateInterviewRequest,
    user: User = Depends(get_current_user),
    service: InterviewService = Depends(get_interview_service),
):
    interview = await service.create_interview(user.id, data)
    return {"code": 200, "data": interview, "message": "面试创建成功"}

@router.patch("/{interview_id}/status")
async def update_interview_status(
    interview_id: int,
    data: UpdateStatusRequest,
    user: User = Depends(get_current_user),
    service: InterviewService = Depends(get_interview_service),
):
    interview = await service.update_status(interview_id, data.status)
    return {"code": 200, "data": interview, "message": "状态更新成功"}
```

### Step 6：注册路由

```python
# backend/src/main.py

from src.api.routes import interviews

app.include_router(interviews.router, prefix="/api/v1")
```

### Step 7：创建前端页面

```bash
cd frontend
```

1. 在 `app/interviews/` 下创建 `page.tsx`（列表页）
2. 在 `components/interviews/` 下创建业务组件
3. 在 `lib/api/interviews.ts` 下创建 API 调用函数
4. 使用 TanStack Query 封装数据获取逻辑

### Step 8：编写测试

```python
# backend/tests/unit/test_interview_service.py

import pytest
from src.application.services.interview_service import InterviewService

@pytest.mark.asyncio
async def test_create_interview(mock_interview_repository):
    service = InterviewService(repository=mock_interview_repository)
    interview = await service.create_interview(user_id=1, data=...)  # DTO
    assert interview.status == "pending"
    assert interview.company == "测试公司"
```

---

## 6. 常用命令速查

### Docker

```bash
# 启动所有服务
docker compose -f docker/docker-compose.yml up -d

# 停止所有服务
docker compose -f docker/docker-compose.yml down

# 停止并删除数据卷（重置数据库）
docker compose -f docker/docker-compose.yml down -v

# 查看日志
docker logs job-hunter-postgres
docker logs job-hunter-redis

# 进入 PostgreSQL
docker exec -it job-hunter-postgres psql -U hunter -d job_hunter

# 进入 Redis
docker exec -it job-hunter-redis redis-cli
```

### 后端 (Python)

```bash
cd backend

# 安装依赖
uv pip install -r requirements.txt

# 锁定依赖
uv pip freeze > requirements.txt

# 开发服务器
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# 生产服务器
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4

# 运行测试
pytest                           # 全部测试
pytest tests/unit/               # 仅单元测试
pytest -k "test_auth"            # 按名称过滤
pytest --cov=src --cov-report=html  # 覆盖率报告

# Lint & Format
ruff check src/                  # Lint 检查
ruff check --fix src/            # Lint 自动修复
black src/                       # 代码格式化
mypy src/                        # 类型检查

# Alembic
alembic revision --autogenerate -m "描述"
alembic upgrade head
alembic downgrade -1
alembic history
alembic current

# Celery Worker
celery -A src.infrastructure.celery.app worker --loglevel=info
celery -A src.infrastructure.celery.app worker --loglevel=info --concurrency=4
```

### 前端 (Node.js)

```bash
cd frontend

# 安装依赖
pnpm install

# 开发服务器
pnpm dev

# 构建
pnpm build

# 运行测试
pnpm test
pnpm test:watch           # 监听模式

# Lint & Format
pnpm lint
pnpm format

# 类型检查
npx tsc --noEmit
```

### 扩展 (WXT)

```bash
cd extension

# 开发模式
pnpm dev

# 构建
pnpm build

# 构建并打包为 zip
pnpm zip
```

---

## 7. 调试技巧

### 7.1 后端调试

**VS Code 调试配置** (`.vscode/launch.json`)：

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "FastAPI Debug",
      "type": "debugpy",
      "request": "launch",
      "module": "uvicorn",
      "args": ["src.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000"],
      "jinja": true,
      "cwd": "${workspaceFolder}/backend",
      "env": {
        "PYTHONPATH": "${workspaceFolder}/backend"
      }
    }
  ]
}
```

**结构化日志** (structlog)：

```python
import structlog

logger = structlog.get_logger()

# 使用方式
logger.info("job.search.begin", keyword="Python", city="北京")
logger.error("ai.call.failed", model="deepseek-chat", error=str(e))
```

查看日志时按字段过滤：

```bash
# 开发环境日志带颜色
uvicorn src.main:app --reload --log-level debug 2>&1 | grep "ai.call"
```

**Swagger 调试**：访问 http://localhost:8000/docs ，直接在页面上调用 API 并查看请求/响应。

### 7.2 前端调试

**Next.js DevTools**：

- 浏览器中按 `Ctrl+Shift+O` 搜索页面路由
- React DevTools 查看组件树和状态
- TanStack Query DevTools 查看缓存状态

**网络请求调试**：

```typescript
// lib/api/client.ts 中可添加拦截器
client.interceptors.request.use((config) => {
  console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`, config.data);
  return config;
});
```

### 7.3 数据库调试

```bash
# 进入 PostgreSQL 检查数据
docker exec -it job-hunter-postgres psql -U hunter -d job_hunter

# 在 psql 中
\d users                    # 查看表结构
SELECT * FROM jobs LIMIT 10;
SELECT * FROM alembic_version;  # 查看当前迁移版本
```

**打印 SQL 执行日志**（开发环境）：

```python
# backend/src/main.py
import logging
logging.basicConfig()
logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)
```

### 7.4 Redis 调试

```bash
# 进入 Redis CLI
docker exec -it job-hunter-redis redis-cli

# 常用命令
KEYS *                       # 查看所有 key
GET key_name                 # 获取值
TTL key_name                 # 查看过期时间
MONITOR                      # 实时监控所有命令
FLUSHALL                     # 清空所有数据（仅开发环境）
```

### 7.5 AI 调用调试

在 DeepSeekClient 中启用日志：

```python
# backend/src/infrastructure/ai/client.py
logger.info(
    "deepseek.request",
    model=self.model,
    prompt_tokens=len(prompt),
    temperature=self.temperature,
)
logger.info("deepseek.response", tokens_used=response.usage.total_tokens)
```

查看不同阶段的缓存命中情况：

```python
# 日志示例
# [L1 内存缓存命中] job_id=123, cached_at=2026-06-06T10:00:00
# [L2 Redis 缓存命中] job_id=456, ttl=36000s
# [L3 实际调用] job_id=789, tokens=1500
```

### 7.6 扩展调试

Chrome 扩展调试入口：

1. 扩展页面 (`chrome://extensions/`) → 点击「Service Worker」查看 background 日志
2. 右键扩展图标 →「审查弹出内容」查看 popup 日志
3. 在目标网页按 F12 → Console 查看 content script 日志

---

> 本文档同步维护。如有新增工具、流程变更，请及时更新。

export const meta = {
  name: 'phase-2-ai-and-resume',
  description: 'Phase 2: DeepSeek AI客户端、成本控制、SQLAlchemy模型、简历CRUD+AI优化、前端编辑器',
  phases: [
    { title: 'AI Infra', detail: 'DeepSeekClient 适配器 + 成本控制层 + Redis客户端' },
    { title: 'DB Models', detail: 'SQLAlchemy ORM 模型 (User, Resume) + Alembic 迁移' },
    { title: 'Resume API', detail: '简历 CRUD 路由 + AI优化流式接口' },
    { title: 'Frontend UI', detail: 'Shadcn/ui 组件 + 简历编辑器 + 列表页 + AI流式' },
    { title: 'Code Review', detail: '全项目代码审查 + 修复' },
  ],
}

// ============================================================
// Phase 1: AI Infrastructure
// ============================================================
phase('AI Infra')

const aiResults = await parallel([
  // Agent 1: DeepSeekClient
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/ai/deepseek_client.py

An OpenAI-compatible DeepSeek API client using httpx. This is the core AI adapter.

Requirements:
- Class DeepSeekClient with async chat() and chat_stream() methods
- Uses httpx.AsyncClient with base_url and api_key from settings
- chat(): POST to /chat/completions, return parsed JSON dict
- chat_stream(): POST with stream=True, iterate SSE lines, yield each content delta
- Default model: "deepseek-chat", temperature=0.7, max_tokens=4096
- Error handling: network errors -> retry once with exponential backoff, API errors -> raise with message
- Global singleton instance: deepseek_client = DeepSeekClient()
- close() method to cleanup httpx client
- Use structlog for logging
- Chinese docstrings and full type hints

The module structure should be:
1. Module docstring explaining the adapter
2. DeepSeekClient class with __init__, chat, chat_stream, close
3. Global deepseek_client instance
4. Proper imports: httpx, json, asyncio, structlog, settings
`, { label: 'deepseek-client', phase: 'AI Infra' }),

  // Agent 2: AI Cost Control
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/ai/cost_control.py

AI cost control layer implementing three-level caching/degradation strategy.

Requirements:
- Class AICostController with methods:
  - _cache_key(messages, model): SHA256 hash of sorted messages JSON + model name
  - get_or_compute(messages, model, compute_fn): check memory cache -> check Redis -> compute -> save
  - is_simple_question(text): pattern matching for common Chinese greetings ("你好","在吗","什么时候到岗","发个简历","期望薪资" etc)
  - clear_memory_cache(), get_cache_stats() -> dict
- Memory cache: dict with LRU eviction, max 1000 entries
- Redis cache: connect to settings.redis_url, TTL 72h (259200 seconds)
- Graceful degradation: if Redis unavailable, skip Redis cache and log warning
- Track stats: memory_hits, redis_hits, ai_calls, rules_matched
- Use structlog for logging cache hits/misses
- Chinese docstrings and type hints
- Import redis from src.infrastructure.cache.redis_client

Important: use try/except around Redis operations so the app works without Redis.
`, { label: 'cost-control', phase: 'AI Infra' }),

  // Agent 3: Redis Client + AI init
  () => agent(`
Write THREE files:

File 1: e:/AIProject/backend/src/infrastructure/cache/redis_client.py
Redis async client wrapper:
- Class RedisClient using redis.asyncio (aioredis)
- Methods: connect(), disconnect(), get(key), set(key, value, ex=259200), delete(key), ping() -> bool
- Lazy connection: connect reads from settings.redis_url
- Client property that raises RuntimeError if not connected
- Global singleton: redis_client = RedisClient()
- Chinese docstrings, type hints, structlog logging

File 2: e:/AIProject/backend/src/infrastructure/cache/__init__.py
Export RedisClient and redis_client

File 3: e:/AIProject/backend/src/infrastructure/ai/__init__.py
Export DeepSeekClient, deepseek_client, AICostController
`, { label: 'ai-infra-extras', phase: 'AI Infra' }),

  // Agent 4: AI Prompt Templates
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/ai/prompts.py

AI prompt template library. All prompts are in Chinese.

Requirements - Create 4 prompt template constants:

1. RESUME_OPTIMIZE_PROMPT - Resume optimization prompt
   - System role: professional resume optimizer for fresh graduates
   - Takes: {resume_json}, {job_title}, {company}, {responsibilities}, {requirements}
   - Output format: JSON with optimized_resume (summary, education, internships, projects, skills, awards), improvement_notes, match_keywords
   - Rules: highlight relevant skills, use quantified achievements, don't fabricate, incorporate ATS keywords

2. JOB_MATCH_PROMPT - Job match analysis prompt
   - System role: senior HR and technical interviewer
   - Takes: {job_title}, {responsibilities}, {requirements}, {resume}
   - Output strict JSON: match_score (0-100), competitive_advantages (list), disadvantages (list), improvement_suggestions (list of objects with aspect/current_status/suggested_action/priority), learning_path (list of objects with topic/resources/estimated_time/reason)

3. CHAT_REPLY_PROMPT - Auto chat reply prompt
   - Persona: professional, polite fresh graduate job seeker
   - Takes: {chat_history}, {new_message}, {resume_summary}, {job_info}
   - Output JSON: reply_text (natural conversational Chinese), extracted_info (interview time/format/link if detected)
   - Rules: protect privacy, don't over-promise, be natural not robotic

4. INTERVIEW_EXTRACT_PROMPT - Interview info extraction
   - Takes: {message_text}
   - Output JSON: has_interview (bool), interview_time, format (online/offline/phone), link_or_address, position, company, contact_person, notes

Add Chinese docstring to each template explaining when to use it.
Export all 4 constants.
Use .format() style placeholders with named curly braces like {variable_name}.
`, { label: 'prompt-templates', phase: 'AI Infra' }),
])

log('AI Infra done: ' + aiResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 2: Database Models
// ============================================================
phase('DB Models')

const dbResults = await parallel([
  // Agent 5: User ORM model
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/database/models/user.py

SQLAlchemy 2.0 async ORM model for the "users" table.

Requirements:
- Table name: "users"
- Columns:
  - id: UUID primary key, default uuid4, uses postgresql.UUID type
  - email: String(320), unique, not null, indexed
  - hashed_password: String(128), not null
  - full_name: String(100), not null
  - phone: String(20), nullable
  - avatar_url: String(500), nullable
  - preferences: JSON type, nullable, default=dict
  - is_active: Boolean, default=True
  - is_superuser: Boolean, default=False
  - created_at: DateTime(timezone=True), default=utcnow
  - updated_at: DateTime(timezone=True), default=utcnow, onupdate=utcnow
- Indexes: idx_users_email, idx_users_is_active
- Use SQLAlchemy 2.0 Mapped + mapped_column syntax
- Add __repr__ method
- Chinese docstring
- Import Base from src.infrastructure.database.base
- Use lambda for datetime defaults: lambda: datetime.now(timezone.utc)
`, { label: 'user-model', phase: 'DB Models' }),

  // Agent 6: Resume ORM model
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/database/models/resume.py

SQLAlchemy 2.0 async ORM model for the "resumes" table.

Requirements:
- Table name: "resumes"
- Columns:
  - id: UUID primary key, default uuid4
  - user_id: UUID, ForeignKey("users.id", ondelete="CASCADE"), not null, indexed
  - version: Integer, default=1
  - name: String(200), not null
  - phone: String(20), not null
  - email: String(320), not null
  - education: JSON type, nullable, default=list
  - internships: JSON type, nullable, default=list
  - projects: JSON type, nullable, default=list
  - skills: JSON type, nullable, default=list
  - awards: JSON type, nullable, default=list
  - raw_markdown: Text, nullable (stores AI-optimized markdown)
  - is_current: Boolean, default=False
  - created_at: DateTime(timezone=True), default=utcnow
  - updated_at: DateTime(timezone=True), default=utcnow, onupdate=utcnow
- Indexes: idx_resumes_user_id, idx_resumes_is_current
- Relationship: user -> UserModel (use string forward reference "UserModel", lazy="selectin")
- Use Mapped + mapped_column syntax
- Chinese docstring and __repr__
- Import JSON from sqlalchemy
`, { label: 'resume-model', phase: 'DB Models' }),

  // Agent 7: Models __init__ + Migration
  () => agent(`
Write THREE files:

File 1: e:/AIProject/backend/src/infrastructure/database/models/__init__.py
- Import and export UserModel and ResumeModel
- The imports ensure models are registered on Base.metadata

File 2: e:/AIProject/backend/alembic/versions/001_initial_users_resumes.py
Alembic migration for initial tables:
- revision="001", down_revision=None
- upgrade(): create users table, create resumes table, add indexes
- downgrade(): drop resumes, drop users
- Use op.create_table with sa.Column definitions
- Match column types exactly with ORM models
- Use sa.dialects.postgresql.UUID for UUID columns
- Use sa.dialects.postgresql.JSON for JSON columns
- Add Chinese comments

File 3: UPDATE e:/AIProject/backend/alembic/env.py
- Read the file first
- Add import for all models: from src.infrastructure.database.models import *  # noqa
- This ensures Base.metadata includes all tables when running migrations
- Make the edit using Edit tool (targeted change)

IMPORTANT: Read the existing alembic/env.py first before editing!
`, { label: 'db-models-extras', phase: 'DB Models' }),
])

log('DB Models done: ' + dbResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 3: Resume API
// ============================================================
phase('Resume API')

const resumeResults = await parallel([
  // Agent 8: Resume Service
  () => agent(`
Write the file e:/AIProject/backend/src/application/services/resume_service.py

Resume business service with full CRUD and AI optimization orchestration.

Class ResumeService:
- Constructor takes AsyncSession (db)
- Has AICostController instance
- Methods:
  1. list_resumes(user_id: UUID) -> list[ResumeModel]
     SELECT * FROM resumes WHERE user_id = ? ORDER BY updated_at DESC

  2. get_resume(resume_id: UUID, user_id: UUID) -> ResumeModel | None
     SELECT by id AND user_id (security: users can only access own resumes)

  3. create_resume(user_id: UUID, data: dict) -> ResumeModel
     Create new ResumeModel, if data["is_current"] is True, unset other current resumes first
     Return the created model

  4. update_resume(resume_id: UUID, user_id: UUID, data: dict) -> ResumeModel
     Update only provided fields, verify ownership, handle is_current toggle
     Return updated model

  5. delete_resume(resume_id: UUID, user_id: UUID) -> bool
     Delete by id AND user_id, return True if deleted

  6. optimize_resume(resume_id, user_id, job_context) -> AsyncGenerator[str, None]
     Get resume, build prompt using RESUME_OPTIMIZE_PROMPT.format(...),
     stream via deepseek_client.chat_stream(), yield each text chunk

  7. save_optimized(resume_id, user_id, optimized_markdown) -> None
     Update raw_markdown field on resume

- Factory function: get_resume_service(db: AsyncSession) -> ResumeService
- Use select/update/delete from sqlalchemy
- Chinese error messages for ValueError("简历不存在"), etc.
- Full type hints
- Import jwt settings from config as needed
- Use structlog logger

IMPORTANT:
- All queries must filter by user_id for security
- Use await self.db.execute(select(...)) pattern
- Use await self.db.commit() after writes
- Use await self.db.refresh(model) after insert
`, { label: 'resume-service', phase: 'Resume API' }),

  // Agent 9: Resume Routes
  () => agent(`
Write the file e:/AIProject/backend/src/api/routes/resumes.py

FastAPI router for resume management with CRUD + AI optimization streaming.

Router prefix="/resumes" (no leading /api/v1, that will be added by main.py)

Pydantic schemas (define as nested classes):
- EducationItem: school, degree, major, start_date, end_date, gpa (all optional except school/degree/major)
- InternshipItem: company, position, start_date, end_date, description
- ProjectItem: name, role, description, technologies (list[str])
- CreateResumeRequest: name, phone, email, education, internships, projects, skills, awards, is_current
- UpdateResumeRequest: all fields optional (for partial update)
- OptimizeRequest: job_context (optional dict with title, company, responsibilities, requirements)

Helper function: _ok(data, message) -> dict with code:200

Routes:
1. GET "/" — list current user's resumes
   - Auth: get_current_user dependency
   - Returns list of resume dicts

2. GET "/{resume_id}" — get single resume
   - Auth + ownership check (404 if not found or not owned)

3. POST "/" — create resume
   - Request body: CreateResumeRequest
   - Returns created resume

4. PUT "/{resume_id}" — update resume
   - Request body: UpdateResumeRequest
   - Only updates provided (non-None) fields

5. DELETE "/{resume_id}" — delete resume
   - Returns success message

6. POST "/{resume_id}/optimize" — AI optimize (SSE streaming)
   - Optional body: OptimizeRequest
   - Returns StreamingResponse with text/event-stream
   - event_stream() async generator that:
     - Calls service.optimize_resume()
     - Yields SSE format: data: {"content": "chunk_text"}\n\n
     - Yields data: [DONE]\n\n at end
     - On error: data: {"error": "message"}\n\n
   - Headers: Cache-Control: no-cache, Connection: keep-alive, X-Accel-Buffering: no

7. POST "/{resume_id}/save-optimized" — save AI result
   - Body: {"markdown": "..."}
   - Calls service.save_optimized()

IMPORTANT:
- All routes use Depends(get_current_user) for auth
- user_id comes from current_user["user_id"] (UUID from JWT)
- Import AsyncSession, get_db from infrastructure
- Router already has prefix="/resumes" so routes are "" and "/{resume_id}" etc.
`, { label: 'resume-routes', phase: 'Resume API' }),

  // Agent 10: Update main.py
  () => agent(`
CRITICAL: Update e:/AIProject/backend/src/main.py to integrate Phase 2 components.

STEP 1: Read the current file first
STEP 2: Make these targeted changes using Edit:

1. Add imports (near other src imports):
   from src.api.routes.resumes import router as resume_router
   from src.infrastructure.cache.redis_client import redis_client
   from src.infrastructure.ai.deepseek_client import deepseek_client

2. Add resume router include (after auth router line):
   app.include_router(resume_router, prefix="/api/v1")

3. Update startup event to connect Redis:
   await redis_client.connect()

4. Update shutdown event to disconnect Redis and close AI client:
   await redis_client.disconnect()
   await deepseek_client.close()

5. Make sure the startup event has try/except for Redis connection (graceful if Redis unavailable).

The final file should have:
- All imports organized
- CORS middleware
- 3 routers: health (/api/v1/health), auth (/api/v1/auth), resumes (/api/v1)
- startup: log, connect redis (try/except)
- shutdown: log, disconnect redis (try/except), close deepseek (try/except)

IMPORTANT: Use Edit tool for targeted changes. Do NOT rewrite the entire file.
`, { label: 'update-main', phase: 'Resume API' }),
])

log('Resume API done: ' + resumeResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 4: Frontend
// ============================================================
phase('Frontend UI')

const frontendResults = await parallel([
  // Agent 11: Shadcn/ui base components
  () => agent(`
Write Shadcn/ui base components for the frontend. These are essential UI primitives.

Files to create (all under e:/AIProject/frontend/components/ui/):

1. button.tsx — Button with variants
- Variants: default, destructive, outline, secondary, ghost, link
- Sizes: default, sm, lg, icon
- Uses class-variance-authority (cva) for variant/size
- Uses cn() from @/lib/utils for className merging
- ForwardRef, ButtonHTMLAttributes
- "use client" directive NOT needed for this component (no hooks/state)

2. input.tsx — Standard input
- ForwardRef, InputHTMLAttributes
- Tailwind: flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50

3. textarea.tsx — Textarea
- ForwardRef, TextareaHTMLAttributes
- Same Tailwind styling as input but with min-h-[80px]

4. card.tsx — Card components
- Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter
- Card: rounded-lg border bg-card text-card-foreground shadow-sm
- Use forwardRef and HTMLDivAttributes

5. badge.tsx — Badge
- Variants: default, secondary, destructive, outline
- cva: inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-colors

6. skeleton.tsx — Loading skeleton
- div with animate-pulse rounded-md bg-muted

7. label.tsx — Form label
- Uses @radix-ui/react-label (import * as LabelPrimitive)
- peer-disabled:cursor-not-allowed peer-disabled:opacity-70

8. dialog.tsx — Modal dialog
- Uses @radix-ui/react-dialog
- Dialog, DialogTrigger, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter
- DialogContent: fixed inset with overlay, animate-in

Each component file:
- Import { cn } from "@/lib/utils"
- Import React, forwardRef where needed
- Export as default or named (consistent with Shadcn patterns)
- Standard Shadcn/ui look and feel
- Professional TypeScript with proper types

Write ALL 8 files. Each should be production-quality Shadcn/ui code.
`, { label: 'shadcn-components', phase: 'Frontend UI' }),

  // Agent 12: Resume list page
  () => agent(`
Write the file e:/AIProject/frontend/app/resumes/page.tsx

Resume list page at /resumes route.

Requirements:
- "use client" component
- Page header with gradient: "我的简历" with subtitle "管理你的所有简历版本"
- "创建简历" button linking to /resumes/new — styled like the landing page CTA
- Use TanStack Query (useQuery) to fetch resumes from api.get("/resumes")
- Display resumes in a grid: 2 columns on desktop (lg:grid-cols-2), 1 on mobile
- Each resume card:
  - Version badge (colored, e.g. "v1", "v2")
  - Resume name (bold, large)
  - Phone, email (with icons from lucide-react: Phone, Mail)
  - Education summary (first school name)
  - Skills as colored Badge components
  - Updated time with relative format ("3天前更新")
  - If is_current: show "当前使用" badge (green)
  - Action buttons: 编辑 (outline), 删除 (ghost destructive)
  - Hover: subtle lift with shadow

- Empty state (when no resumes):
  - Large illustration area with gradient background
  - "还没有简历" heading
  - "创建你的第一份简历，开启求职之旅" subtext
  - "创建简历" CTA button

- Loading state: 4 skeleton cards with animate-pulse
- Error state: Card with error message and "重试" button
- Delete: window.confirm("确定删除这份简历吗？") then api.delete

- State management:
  - Use useAuthStore() to get current user token
  - Use TanStack Query useQuery with queryKey ["resumes"]
  - useMutation for delete with onSuccess invalidation

- Styling: match the landing page aesthetic — gradients, subtle shadows, rounded corners, hover effects
- Container: max-w-5xl mx-auto px-4 py-8

Import from:
- @/lib/api-client (api)
- @/stores/auth-store (useAuthStore)
- @/components/ui/card, button, badge, skeleton
- lucide-react for icons
- @tanstack/react-query for useQuery, useMutation, useQueryClient
- next/link for navigation
`, { label: 'resume-list', phase: 'Frontend UI' }),

  // Agent 13: Resume editor pages (create + edit)
  () => agent(`
Write TWO files for resume creation and editing:

File 1: e:/AIProject/frontend/app/resumes/new/page.tsx — Create resume
File 2: e:/AIProject/frontend/app/resumes/[id]/edit/page.tsx — Edit resume with AI optimization

=== CREATE PAGE (resumes/new/page.tsx) ===

"use client" component with multi-section form:

1. Header: "创建简历" with back link to /resumes (ArrowLeft icon)

2. Form sections using Card components:

   Section A - 基本信息:
   - name input (简历名称)
   - phone input
   - email input

   Section B - 教育经历 (Dynamic list):
   - Each entry: school, degree, major, date range, GPA
   - "+ 添加教育经历" button
   - Each entry has a "删除" button
   - state: EducationItem[]

   Section C - 实习经历 (Dynamic list):
   - Each: company, position, date range, description (textarea)
   - Same dynamic add/remove pattern

   Section D - 项目经历 (Dynamic list):
   - Each: name, role, description, technologies (comma-separated -> array)
   - Same dynamic add/remove pattern

   Section E - 技能标签:
   - Input + Enter to add skill tag
   - Tags shown as Badge with X button
   - state: string[]

   Section F - 奖项证书:
   - Each: name, date, description
   - Same dynamic add/remove pattern

3. Sticky bottom bar:
   - "保存" primary button (saves with is_current=False)
   - "保存并设为当前简历" secondary button (is_current=True)
   - Submit creates POST /api/v1/resumes
   - On success: redirect to /resumes
   - On error: show error alert

4. Form validation:
   - name, phone, email required
   - Show validation errors inline (red text below field)
   - Prevent submit if validation fails

=== EDIT PAGE (resumes/[id]/edit/page.tsx) ===

Similar layout to create page PLUS AI optimization feature.

1. Fetch existing resume: useQuery with queryKey ["resume", id]
2. Pre-fill all form fields from fetched data
3. Loading state: skeleton form
4. Submit: PUT /api/v1/resumes/{id}

5. AI OPTIMIZATION FEATURE (key feature):
   - "✨ AI 优化此简历" button in the header area (prominent, gradient)
   - Opens Dialog/Modal with:
     a. Optional context fields:
        - 目标岗位 (job title)
        - 公司名称 (company)
        - 岗位要求 (requirements textarea)
     b. "开始优化" button
     c. Streaming result area:
        - Shows streamed text in real-time (scrollable, monospace-ish)
        - Uses EventSource or fetch with ReadableStream to consume SSE
        - POST /api/v1/resumes/{id}/optimize with job_context body
        - Parse SSE data: lines starting with "data: "
        - Show skeleton animation while loading
        - Handle [DONE] marker
        - Handle error events
     d. After streaming completes:
        - "应用优化" button: POST /api/v1/resumes/{id}/save-optimized
        - "重新优化" button: restart streaming
        - "关闭" button: close dialog

   SSE Implementation:
   - Use fetch() with response.body.getReader()
   - Read chunks, split by newline, parse "data: {...}" lines
   - Append content to display state
   - Use AbortController for cleanup on unmount/close
   - Show streaming cursor effect during streaming

=== STYLING (both pages) ===
- Container: max-w-3xl mx-auto px-4 py-8
- Cards for each section with consistent spacing
- Form inputs use the custom Input/Textarea components
- Labels use the Label component from Shadcn/ui
- Responsive, clean, professional
- Gradient accent on the AI button
- Consistent with landing page aesthetic

=== IMPORTS ===
Both pages import from:
- @/components/ui/* (card, button, input, textarea, badge, label, dialog, skeleton)
- @/lib/api-client (api)
- @/stores/auth-store
- lucide-react for icons
- @tanstack/react-query
- next/navigation (useRouter)
- next/link
`, { label: 'resume-editor', phase: 'Frontend UI' }),

  // Agent 14: Update layout navigation + resume layout
  () => agent(`
Make TWO changes:

1. UPDATE e:/AIProject/frontend/app/layout.tsx:
   Read the file first. Then use Edit to add navigation links in the header:
   - After the "应届生求职助手" text, add a nav section with:
     - "📄 简历" link -> /resumes
     - "🔍 岗位" link -> /jobs (placeholder for Phase 3)
   - Use Next.js Link component
   - Style: text-sm, text-slate-600, hover:text-slate-900, transition-colors
   - Use flex with gap-4

2. CREATE e:/AIProject/frontend/app/resumes/layout.tsx:
   A simple layout wrapper for resume pages:
   - Add breadcrumb: 首页 > 简历管理
   - Use Link components for breadcrumbs
   - Pass children through
   - Clean, minimal styling matching the main layout

IMPORTANT: Read the current layout.tsx before editing. Use Edit tool for targeted changes.
`, { label: 'frontend-nav', phase: 'Frontend UI' }),
])

log('Frontend UI done: ' + frontendResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 5: Code Review
// ============================================================
phase('Code Review')

const reviewResult = await agent(`
你是一位资深全栈代码审查专家。请对 Phase 2 所有产出 + Phase 1 集成点进行最严格的代码审查。

## 审查清单（逐项检查）

### 后端 AI 层
- [ ] deepseek_client.py: httpx async 使用正确？流式解析健壮？错误重试？单例模式正确？
- [ ] cost_control.py: 缓存键唯一？Redis 降级？规则匹配覆盖？统计计数？
- [ ] redis_client.py: 连接管理？get/set/delete 正确？异常处理？
- [ ] prompts.py: 4个模板都定义完整？占位符命名清晰？中文提示词质量？

### 数据库层
- [ ] user.py + resume.py: 字段类型与 Pydantic entity 一致？索引合理？JSON 字段？
- [ ] 001 migration: upgrade/downgrade 完整？列类型匹配 ORM？索引都创建了？
- [ ] models/__init__.py: 导入了所有模型？注册到 Base.metadata？
- [ ] alembic/env.py: 导入了 models？

### Resume API
- [ ] resume_service.py: 所有查询包含 user_id 过滤？事务正确？错误处理？
- [ ] resume_routes.py: Pydantic schemas 完整？SSE 格式正确？认证有效？
- [ ] main.py: 正确挂载 resume_router？Redis 连接优雅降级？

### 前端
- [ ] Shadcn 8个组件: 实现正确？forwardRef？cva variants？样式完整？
- [ ] resumes/page.tsx: TanStack Query 使用正确？空状态/加载/错误都覆盖？
- [ ] resumes/new/page.tsx: 表单验证？动态列表添加/删除？提交流程？
- [ ] resumes/[id]/edit/page.tsx: 数据预填？SSE 流式消费？AI 优化对话框完整？
- [ ] resumes/layout.tsx: 面包屑导航？

### 关键交叉验证
1. 前端 POST /api/v1/resumes 与后端 POST /resumes (挂载在 /api/v1) — 路径一致？
2. frontend api-client baseURL 是 http://localhost:8000/api/v1 还是 http://localhost:8000？
3. auth-store 登录后存储的 token 字段名与后端 /auth/login 响应匹配？
4. SSE 端点：前端 EventSource/fetch URL 与后端 StreamingResponse 端点匹配？
5. ResumeService 的 import 路径是否都可解析？
6. main.py 的 router 前缀是否正确？（health 是 /api/v1/health，auth 是 /api/v1/auth，resumes 是 /api/v1）

### 端到端流程
模拟以下链路并检查是否有断点：
1. 注册 → 登录 → 获取 token
2. 创建简历 (POST /api/v1/resumes)
3. 查看简历列表 (GET /api/v1/resumes)
4. 编辑简历 (PUT /api/v1/resumes/{id})
5. AI 优化 (POST /api/v1/resumes/{id}/optimize) → SSE 流
6. 保存优化结果 (POST /api/v1/resumes/{id}/save-optimized)

## 输出格式

### ✅ 整体评价
简短总结代码质量

### ❌ 严重 Bug（必须修复）
每个 Bug: 文件路径、问题描述、修复方案、严重程度

### ⚠️ 需要改进
按严重程度排序: critical / major / minor

### 🔧 端到端验证
每条路径的验证结果: 通过 / 有断点(具体说明)

### 📋 Phase 2 完成度
百分比 + 说明

## 修复规则
- 严重 Bug: 立即使用 Edit 工具修复
- Critical 问题: 立即修复
- Major 问题: 如果可以快速修复，直接改
- Minor: 列出建议

CRITICAL: 必须先 Read 所有新增/修改的文件，逐个审查，不要跳过任何文件！
`, { label: 'phase2-review', phase: 'Code Review' })

log('=== Phase 2 审查完成 ===')
log(reviewResult)

return {
  aiInfra: aiResults.filter(Boolean).length,
  dbModels: dbResults.filter(Boolean).length,
  resumeApi: resumeResults.filter(Boolean).length,
  frontend: frontendResults.filter(Boolean).length,
  review: reviewResult ? 'completed' : 'skipped',
}

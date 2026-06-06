export const meta = {
  name: 'phase-4-match-analysis',
  description: 'Phase 4: AI岗位匹配分析 + 竞争力雷达图 + 学习路径',
  phases: [
    { title: 'Analysis Backend', detail: 'AnalysisReport模型 + AnalysisService + 分析API(流式)' },
    { title: 'Analysis Frontend', detail: '雷达图组件 + 学习路径 + 详情页集成' },
    { title: 'Integration', detail: 'main.py更新 + models导出 + migration' },
    { title: 'Global Review', detail: '全局代码审查 + 端到端跑通验证 + 修复' },
  ],
}

// ============================================================
// Phase 1: Analysis Backend
// ============================================================
phase('Analysis Backend')

const backendResults = await parallel([
  // Agent 1: AnalysisReport ORM model + Migration
  () => agent(`
Write TWO files:

File 1: e:/AIProject/backend/src/infrastructure/database/models/analysis_report.py

SQLAlchemy 2.0 async ORM model for the "analysis_reports" table.

Requirements:
- Table name: "analysis_reports"
- Columns:
  - id: UUID primary key, default uuid4
  - user_id: UUID, ForeignKey("users.id", ondelete="CASCADE"), not null, indexed
  - job_id: UUID, ForeignKey("jobs.id", ondelete="CASCADE"), not null, indexed
  - resume_id: UUID, ForeignKey("resumes.id", ondelete="SET NULL"), nullable
  - match_score: Float, nullable (0-100)
  - competitive_advantages: JSON, nullable, default=list (list[str])
  - disadvantages: JSON, nullable, default=list (list[str])
  - improvement_suggestions: JSON, nullable, default=list
    (list of {aspect, current_status, suggested_action, priority})
  - learning_path: JSON, nullable, default=list
    (list of {topic, resources: list[str], estimated_time, reason})
  - raw_ai_response: Text, nullable (raw DeepSeek response for debugging)
  - is_cached: Boolean, default=False (was this served from cache?)
  - cache_hit_at: DateTime(timezone=True), nullable
  - created_at: DateTime(timezone=True), default=utcnow

- Indexes:
  - idx_ar_user_id: on user_id
  - idx_ar_job_id: on job_id
  - idx_ar_user_job: unique composite on (user_id, job_id, resume_id) — one analysis per user+job+resume combo
  - idx_ar_created_at: on created_at

- Relationships:
  - user: relationship("User", back_populates="analysis_reports", lazy="selectin")
  - job: relationship("Job", back_populates="analysis_reports", lazy="selectin")
  - resume: relationship("Resume", back_populates="analysis_reports", lazy="selectin")

- Use SQLAlchemy 2.0 Mapped + mapped_column syntax
- Chinese docstring and __repr__
- Import from .base import Base
- Use lambda for datetime defaults

File 2: e:/AIProject/backend/alembic/versions/003_add_analysis_reports.py
- revision="003", down_revision="002"
- upgrade(): create analysis_reports table with all columns + indexes
- downgrade(): drop analysis_reports table
- Chinese comments
`, { label: 'ar-model', phase: 'Analysis Backend' }),

  // Agent 2: Analysis Service
  () => agent(`
Write the file e:/AIProject/backend/src/application/services/analysis_service.py

AI job-resume match analysis service with caching and streaming.

Class AnalysisService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = deepseek_client
        # Reuse existing cost controller for caching
        from src.infrastructure.ai.cost_control import AICostController
        self.cost_control = AICostController()

    async def analyze_match(
        self,
        user_id: UUID,
        job_id: UUID,
        resume_id: UUID | None = None
    ) -> dict:
        """
        Full match analysis.

        Steps:
        1. Check if analysis already exists in DB (cache hit)
           - If exists and is_cached=True and less than 72h old, return cached
        2. Fetch job detail from jobs table
        3. Fetch resume (use resume_id if provided, else find user's current resume)
           - If no resume found, raise ValueError("请先创建简历")
        4. Build prompt using JOB_MATCH_PROMPT from prompts.py
        5. Call DeepSeek chat() with the prompt
        6. Parse JSON response (handle malformed JSON gracefully)
        7. Save to analysis_reports table
        8. Return structured result dict

        Returns:
        {
            "match_score": 85,
            "competitive_advantages": ["..."],
            "disadvantages": ["..."],
            "improvement_suggestions": [{aspect, current_status, suggested_action, priority}],
            "learning_path": [{topic, resources: [...], estimated_time, reason}],
            "is_cached": false,
            "report_id": "uuid"
        }
        """

    async def analyze_match_stream(
        self,
        user_id: UUID,
        job_id: UUID,
        resume_id: UUID | None = None
    ) -> AsyncGenerator[str, None]:
        """
        Streaming version of analyze_match.

        Yields progress messages as SSE text chunks:
        - "正在获取岗位信息..."
        - "正在分析简历匹配度..."
        - "正在生成优化建议..."
        - Then the actual AI response chunks
        - Finally: [DONE] marker

        This gives the user real-time feedback during analysis.
        """

    async def get_report(self, report_id: UUID, user_id: UUID) -> dict | None:
        """Get a saved analysis report by ID. Verify ownership."""

    async def get_reports_for_job(self, user_id: UUID, job_id: UUID) -> list[dict]:
        """Get all analysis reports for a specific job by a user."""

    async def get_trends(self, user_id: UUID) -> dict:
        """
        Get analysis trends over time.

        Returns:
        - avg_score_over_time: [{date, avg_score}]
        - improving_skills: [skill names that are improving]
        - weak_areas: [consistent disadvantage themes]
        - total_analyses: count
        - latest_score: most recent match_score
        """

    async def delete_report(self, report_id: UUID, user_id: UUID) -> bool:
        """Delete a report. Returns True if deleted."""

    # Private helpers
    async def _parse_ai_response(self, raw_response: str) -> dict:
        """
        Parse the AI JSON response.
        Handle common issues:
        - JSON wrapped in markdown code blocks
        - Trailing commas
        - Single quotes instead of double
        - Missing fields (fill with defaults)
        Returns clean dict with all expected fields.
        """

    def _build_analysis_prompt(self, job: JobModel, resume: dict) -> str:
        """Build the analysis prompt using JOB_MATCH_PROMPT template."""

Factory: get_analysis_service(db: AsyncSession) -> AnalysisService

IMPORTANT:
- Full type hints
- Chinese error messages
- structlog logging
- Handle case where DeepSeek API is unavailable gracefully
- Cache TTL: 72 hours (259200 seconds)
- The streaming version should provide meaningful progress updates
- Import JobModel from models.job (use class name "Job" from the file)
- Import ResumeModel from models.resume (use class name "Resume" from the file)
- Import JOB_MATCH_PROMPT from infrastructure.ai.prompts
- Import deepseek_client from infrastructure.ai.deepseek_client
`, { label: 'analysis-service', phase: 'Analysis Backend' }),

  // Agent 3: Analysis Routes
  () => agent(`
Write the file e:/AIProject/backend/src/api/routes/analysis.py

FastAPI router for AI match analysis.

Router prefix="/analysis"

Pydantic schemas:
- AnalyzeRequest: job_id (UUID), resume_id (UUID | None = None)
- ReportOut: match_score, competitive_advantages, disadvantages, improvement_suggestions, learning_path, is_cached, report_id, created_at
- TrendsOut: avg_score_over_time, improving_skills, weak_areas, total_analyses, latest_score

Routes:

1. POST "/match" — Run match analysis (non-streaming)
   - Auth: get_current_user
   - Body: AnalyzeRequest
   - Returns full analysis result
   - If analysis exists and is fresh (<72h), returns cached version

2. POST "/match/stream" — Run match analysis (SSE streaming)
   - Auth: get_current_user
   - Body: AnalyzeRequest
   - Returns StreamingResponse with text/event-stream
   - SSE events:
     data: {"stage": "fetching", "message": "正在获取岗位信息..."}
     data: {"stage": "analyzing", "message": "正在分析匹配度..."}
     data: {"stage": "content", "content": "AI response chunk..."}
     data: {"stage": "result", "data": {...full result...}}
     data: [DONE]

3. GET "/reports" — List user's analysis reports
   - Auth: get_current_user
   - Query params: job_id (optional filter), page, page_size
   - Returns paginated list

4. GET "/reports/{report_id}" — Get single report
   - Auth + ownership check

5. DELETE "/reports/{report_id}" — Delete report
   - Auth + ownership check

6. GET "/trends" — Get analysis trends
   - Auth: get_current_user
   - Returns TrendsOut

7. POST "/resume-optimize" — Quick resume optimization for a job
   - Auth: get_current_user
   - Body: {job_id: UUID, resume_id: UUID}
   - Returns StreamingResponse (delegates to resume_service.optimize_resume)
   - This is a convenience endpoint that bridges analysis and resume optimization

Helper: _ok(data, message="操作成功") -> dict

IMPORTANT:
- Router already has prefix="/analysis"
- All routes require authentication
- Use Depends(get_db) for DB sessions
- Import services with correct paths (src.application.services.analysis_service)
- The /match/stream endpoint must set proper SSE headers
`, { label: 'analysis-routes', phase: 'Analysis Backend' }),

  // Agent 4: Update models __init__ + main.py + add relationships
  () => agent(`
Make THREE changes:

1. UPDATE e:/AIProject/backend/src/infrastructure/database/models/__init__.py
   Read the file first.
   Add import and export for AnalysisReport (the class name from analysis_report.py).
   Make sure all models are properly exported.

2. UPDATE e:/AIProject/backend/src/main.py
   Read the file first.
   Add import: from src.api.routes.analysis import router as analysis_router
   Add router: app.include_router(analysis_router, prefix="/api/v1")
   Ensure all routers are properly organized.

3. UPDATE e:/AIProject/backend/src/infrastructure/database/models/user.py
   Read the file first.
   Add relationship to AnalysisReport if not present:
   analysis_reports = relationship("AnalysisReport", back_populates="user", lazy="selectin")

4. UPDATE e:/AIProject/backend/src/infrastructure/database/models/resume.py
   Read the file first.
   Add relationship to AnalysisReport if not present.

5. UPDATE e:/AIProject/backend/src/infrastructure/database/models/job.py
   Read the file first.
   Add relationship to AnalysisReport if not present.

IMPORTANT: Read each file first, then use Edit for targeted changes. Do NOT rewrite entire files.
`, { label: 'integration-updates', phase: 'Analysis Backend' }),
])

log('Analysis Backend done: ' + backendResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 2: Analysis Frontend
// ============================================================
phase('Analysis Frontend')

const frontendResults = await parallel([
  // Agent 5: Radar Chart Component
  () => agent(`
Write the file e:/AIProject/frontend/components/analysis/match-radar.tsx

A pure SVG radar/spider chart component for displaying match analysis dimensions.

Requirements:
- "use client" component
- Props:
  - dimensions: Array of {name: string, score: number, maxScore: number}
    Example: [{name: "技能匹配", score: 85, maxScore: 100}, ...]
  - size?: number (default 300)
  - color?: string (default "#6366f1" indigo-500)

- Visual design:
  - Pentagon/hexagon shape based on number of dimensions (3-6 supported)
  - Background: light gray polygon grid (3 levels: 33%, 66%, 100%)
  - Data polygon: filled with semi-transparent color
  - Data points: small circles at vertices
  - Labels: dimension names around the outside
  - Score text: at each vertex showing the score number
  - Smooth gradient fill with opacity

- Implementation:
  - Calculate polygon vertices using trigonometry
  - Center point calculations for each dimension
  - SVG paths for grid levels and data
  - Responsive: scales with container
  - Animate: data polygon draws with CSS transition on score change

- Styling:
  - Clean, modern look
  - White/light background
  - Text: gray-600, 12px
  - Works in both light and dark mode (use CSS vars)

- Export as default component
- Full TypeScript with proper types

NOTE: This is a pure math/SVG implementation. No external chart library needed.
`, { label: 'radar-chart', phase: 'Analysis Frontend' }),

  // Agent 6: Learning Path Component
  () => agent(`
Write the file e:/AIProject/frontend/components/analysis/learning-path.tsx

An interactive learning path display component.

Requirements:
- "use client" component
- Props:
  - items: Array of {topic: string, resources: string[], estimated_time: string, reason: string, priority?: "high" | "medium" | "low"}
  - title?: string (default "学习路径")
  - emptyMessage?: string

- Visual design:
  - Vertical timeline with connecting line
  - Each item as a card with:
    - Priority badge (colored: high=red, medium=amber, low=green)
    - Step number (1, 2, 3...)
    - Topic title (bold)
    - Reason (italic, muted)
    - Expandable section: "查看学习资源" toggle
      - Lists resources as clickable items with link icon
      - Each resource: name + external link icon
    - Estimated time badge (clock icon + time)
  - Timeline line: gradient colored (indigo to violet)
  - Timeline dots: colored circles matching priority

- Interactivity:
  - Click to expand/collapse resource list
  - Smooth expand animation (max-height transition)
  - Track completion: checkbox to mark as completed (local state)
  - Completed items: strikethrough + green checkmark + opacity reduction

- States:
  - Empty: show emptyMessage or "暂无学习路径建议"
  - With items: render timeline

- Styling:
  - Card-like items with subtle border and shadow
  - Responsive
  - Dark mode compatible
  - Clean, professional look

- Export as default component
- Full TypeScript

IMPORTANT: Use lucide-react icons (ChevronDown, ChevronUp, Clock, ExternalLink, CheckCircle2, Circle).
`, { label: 'learning-path', phase: 'Analysis Frontend' }),

  // Agent 7: Analysis Panel Component + Update Job Detail
  () => agent(`
Write TWO items:

File 1: e:/AIProject/frontend/components/analysis/analysis-panel.tsx

The main analysis panel that orchestrates radar chart + advantages/disadvantages + learning path.

Requirements:
- "use client" component
- Props:
  - jobId: string
  - jobTitle: string
  - onClose?: () => void (optional close handler)

- Features:
  1. "开始分析" button (prominent, gradient) to trigger analysis
  2. While loading:
     - SSE streaming status messages
     - Progress indicator with current stage text
     - Animated dots
  3. When complete, display:
     a. Match score: Large circular gauge (0-100)
        - SVG ring with animated fill
        - Color: red(<40) -> amber(40-70) -> green(>70)
        - Score number in center
     b. Competitive advantages: Green checkmark list
     c. Disadvantages: Amber warning list
     d. MatchRadar component:
        - Transform advantages/disadvantages into dimension scores
        - Dimensions: 技能匹配, 经验匹配, 学历匹配, 综合素质, 发展潜力
        - Estimate scores from analysis text
     e. Improvement suggestions: Cards with priority badges
     f. LearningPath component with items from analysis

  4. Error state: friendly error message with retry button
  5. "重新分析" button to re-run
  6. Cached indicator: if result was cached, show "来自缓存 · {time}"

- SSE Implementation:
  - Use fetch() with ReadableStream to POST /api/v1/analysis/match/stream
  - Body: {job_id: jobId}
  - Parse SSE events: stage=content -> append to display buffer
  - stage=result -> parse JSON and set analysis state
  - AbortController for cleanup

- Styling:
  - Card container with rounded-xl border
  - Clean spacing between sections
  - Responsive
  - Professional analytics aesthetic

File 2: UPDATE e:/AIProject/frontend/app/jobs/[id]/page.tsx
Read the file first. Then use Edit to:
1. Import the AnalysisPanel component
2. Replace the "即将上线" placeholder in the right column with the real AnalysisPanel
3. Pass jobId (from useParams) and jobTitle to AnalysisPanel
4. Keep the similar jobs section below the analysis panel
5. Make sure the layout still works (two columns on desktop)

IMPORTANT: Read the job detail page first, then make targeted edits. Do not rewrite the entire file.
`, { label: 'analysis-panel', phase: 'Analysis Frontend' }),

  // Agent 8: Components __init__ + utils
  () => agent(`
Write TWO items:

File 1: e:/AIProject/frontend/components/analysis/index.ts
Barrel export file:
export { default as MatchRadar } from "./match-radar"
export { default as LearningPath } from "./learning-path"
export { default as AnalysisPanel } from "./analysis-panel"

File 2: e:/AIProject/frontend/lib/analysis-utils.ts
Utility functions for analysis data processing:

export function estimateDimensionScores(analysis: {
  competitive_advantages: string[],
  disadvantages: string[],
  match_score: number,
  improvement_suggestions: Array<{aspect: string, priority: string}>
}): Array<{name: string, score: number, maxScore: number}>

Logic: Generate estimated dimension scores from the analysis data.
Dimensions to estimate:
1. "技能匹配" — based on match_score and keyword analysis of advantages
2. "经验匹配" — based on disadvantages mentioning experience
3. "学历匹配" — based on improvement suggestions related to education
4. "综合素质" — based on overall match_score adjusted by advantages count
5. "发展潜力" — based on learning_path items and improvement_suggestions count

Default: distribute match_score across dimensions with slight variations (+-10 points),
ensuring the average is close to the overall match_score.

export function formatRelativeTime(dateStr: string): string
Returns Chinese relative time: "刚刚", "3分钟前", "2小时前", "3天前", "1周前"

export function getScoreColor(score: number): string
Returns Tailwind color class: score<40 "text-red-500", <70 "text-amber-500", >=70 "text-green-500"

export function getScoreBgColor(score: number): string
Returns Tailwind bg color for the gauge ring

Full TypeScript with proper types.
`, { label: 'analysis-utils', phase: 'Analysis Frontend' }),
])

log('Analysis Frontend done: ' + frontendResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 3: Global Review — Full project audit + end-to-end validation
// ============================================================
phase('Global Review')

const reviewResult = await agent(`
你是一位资深全栈代码审查专家。请对 Phase 4 产出 + 整个项目的跨 Phase 集成进行最严格的审查。

## 审查策略

### 第一步：Phase 4 新增代码审查
逐个读取所有 Phase 4 新增/修改的文件，检查：
- [ ] analysis_report.py ORM 模型正确性（字段、索引、关系）
- [ ] 003 migration 与 ORM 模型一致性
- [ ] analysis_service.py 逻辑完整性（缓存、JSON解析、流式）
- [ ] analysis.py routes SSE 格式、认证、错误处理
- [ ] match-radar.tsx SVG 计算正确性
- [ ] learning-path.tsx 交互逻辑
- [ ] analysis-panel.tsx SSE 消费 + 状态管理
- [ ] analysis-utils.ts 维度估算逻辑
- [ ] models/__init__.py 正确导出 AnalysisReport
- [ ] main.py 正确挂载 analysis_router

### 第二步：跨 Phase 集成验证
验证以下跨模块集成点：

1. **路由冲突检查**：
   - /api/v1/health (health_router)
   - /api/v1/auth (auth_router)
   - /api/v1/resumes (resume_router prefix in main.py)
   - /api/v1/jobs (job_router prefix in main.py)
   - /api/v1/analysis (analysis_router prefix in main.py)
   - 是否有路径重叠或冲突？

2. **Import 链完整性**：
   - main.py -> routes -> services -> models -> base
   - 每条 import 路径是否可解析？
   - 类名是否与文件名匹配？
   - 特别注意：models/job.py 的类名是 Job 还是 JobModel？
   - models/analysis_report.py 的类名是什么？

3. **数据库关系完整性**：
   - User -> Resume (1:N)
   - User -> AnalysisReport (1:N)
   - Job -> AnalysisReport (1:N)
   - Resume -> AnalysisReport (1:N)
   - relationship back_populates 是否双向匹配？

4. **前端路由完整性**：
   - / -> landing page
   - /resumes -> list
   - /resumes/new -> create
   - /resumes/[id]/edit -> edit
   - /jobs -> search
   - /jobs/[id] -> detail (now with AnalysisPanel)

5. **API 路径一致性**：
   - 前端 api-client baseURL: http://localhost:8000/api/v1
   - 前端调用 api.post("/analysis/match", ...) -> POST /api/v1/analysis/match
   - 后端 analysis router prefix="/analysis" + main.py prefix="/api/v1"
   - 确认所有前端API调用路径与后端路由一致

### 第三步：端到端流程跑通验证
模拟完整用户流程，检查每个环节的数据流：

流程 A — 注册到分析：
1. POST /api/v1/auth/register -> 获取 token
2. POST /api/v1/resumes -> 创建简历
3. GET /api/v1/jobs -> 搜索岗位
4. POST /api/v1/analysis/match/stream -> SSE分析
5. GET /api/v1/analysis/reports -> 查看历史报告

流程 B — 前端页面跳转：
1. / -> 首页（可访问）
2. /resumes -> 简历列表（需登录）
3. /resumes/new -> 创建简历
4. /jobs -> 岗位搜索
5. /jobs/{id} -> 岗位详情 + 分析面板

对每个流程，检查：请求路径、请求体字段、响应体字段、认证token传递、错误状态处理。

### 第四步：项目全局健康检查
- [ ] 所有 __init__.py 是否有正确的导出？
- [ ] 所有 alembic 版本号是否连续（001, 002, 003）？
- [ ] 是否有未使用的 import？
- [ ] 是否有循环 import 风险？
- [ ] .env.example 是否包含所有需要的环境变量？
- [ ] requirements.txt 是否包含所有依赖？
- [ ] frontend/package.json 是否有所有需要的依赖（包括新图表相关）？

## 输出格式

### ✅ 整体评价
简短总结代码质量和集成状态

### ❌ 严重 Bug（每个必须包含：文件路径、行号、问题描述、修复方案、严重程度）
立即使用 Edit 修复所有严重 Bug

### ⚠️ 集成问题（跨模块断裂点）
列出所有发现的跨模块问题

### 🔧 端到端验证报告
每个流程的验证结果表格：步骤 | 状态 | 说明

### 📋 Phase 4 完成度 & 项目总体完成度
Phase 4 百分比 + 项目总体百分比

## 修复规则（严格执行）
1. 严重 Bug（会导致崩溃/不可用）→ 立即 Edit 修复
2. 集成断裂（import路径错/字段不匹配）→ 立即 Edit 修复
3. Major 问题 → 如果可以快速修复，直接 Edit；否则列出建议
4. Minor 问题 → 列出建议

CRITICAL: 先 Read 所有相关文件，不要跳过任何文件！审查完成后必须确保项目可以启动运行！
`, { label: 'global-review', phase: 'Global Review' })

log('=== Phase 4 全局审查完成 ===')
log(reviewResult)

return {
  analysisBackend: backendResults.filter(Boolean).length,
  analysisFrontend: frontendResults.filter(Boolean).length,
  review: reviewResult ? 'completed' : 'skipped',
}

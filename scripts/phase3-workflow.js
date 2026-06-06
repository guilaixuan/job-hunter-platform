export const meta = {
  name: 'phase-3-job-spiders',
  description: 'Phase 3: 爬虫基类+Boss/智联适配器 + 数据清洗管道 + pgvector向量化 + 岗位搜索前端',
  phases: [
    { title: 'Spider Infra', detail: 'BaseSpider + Boss直聘 + 智联招聘 Playwright 适配器' },
    { title: 'Data Pipeline', detail: 'Job ORM模型 + 数据清洗 + 去重 + pgvector向量化' },
    { title: 'Job API', detail: '岗位搜索/详情路由 + JobService' },
    { title: 'Frontend Jobs', detail: '岗位搜索页 + 详情页 + 匹配度展示' },
    { title: 'Code Review', detail: '全项目代码审查 + 修复' },
  ],
}

// ============================================================
// Phase 1: Spider Infrastructure
// ============================================================
phase('Spider Infra')

const spiderResults = await parallel([
  // Agent 1: BaseSpider abstract class
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/spiders/base.py

Abstract base class for all recruitment platform spiders. This defines the interface that every platform adapter must implement.

Requirements:

Class BaseSpider (ABC):
- Constructor takes optional config dict (cookies, proxy, headless, timeout)
- Abstract async methods:
  1. login() -> bool: Authenticate with platform. Return True if successful.
     Should try to reuse cookies from config first, then fall back to browser login.
  2. search_jobs(keywords: list[str], filters: dict) -> list[dict]:
     Search for jobs. filters can have: city, salary_min, salary_max, experience, education, page, page_size.
     Returns list of raw job dicts from the platform.
  3. get_job_detail(job_id: str) -> dict:
     Get full job details including description, company info, requirements.
  4. apply(job_id: str, resume_id: str) -> dict:
     Submit application. Returns platform response dict.

- Concrete async methods:
  1. _init_browser() -> Browser:
     Launch Playwright browser (chromium). Support headless mode.
     Use stealth settings: random viewport, common user agent, disable webdriver detection.
     Return browser instance.

  2. _new_page(browser) -> Page:
     Create a new page with stealth settings.
     Add init scripts to hide automation traces (navigator.webdriver = false, etc.).

  3. _random_delay(min_ms=500, max_ms=2000):
     asyncio.sleep with random delay to simulate human behavior.

  4. _save_cookies(page, platform: str):
     Save browser cookies to a file for reuse: cookies/{platform}.json

  5. _load_cookies(platform: str) -> list[dict] | None:
     Load saved cookies if they exist and are not expired.

  6. close():
     Close browser and cleanup resources.

- Class attributes:
  - platform_name: str (set by subclass, e.g. "boss", "zhilian")
  - base_url: str (set by subclass)
  - login_url: str (set by subclass)

- Use structlog for logging
- Full Chinese docstrings
- Import: asyncio, random, json, pathlib, abc, playwright.async_api

IMPORTANT: This is production code for a real scraping system. Handle errors gracefully, log everything, and include retry logic for network failures.
`, { label: 'base-spider', phase: 'Spider Infra' }),

  // Agent 2: Boss直聘 Spider
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/spiders/boss.py

Boss直聘 (zhipin.com) spider implementation extending BaseSpider.

Requirements:

Class BossSpider(BaseSpider):
- platform_name = "boss"
- base_url = "https://www.zhipin.com"
- login_url = "https://www.zhipin.com/web/user/?ka=header-login"

Methods:

1. login() -> bool:
   - Navigate to login_url
   - Wait for user to scan QR code (Boss uses WeChat/App scan)
   - Wait up to 120 seconds for login to complete (check for cookie change or URL change)
   - Save cookies after successful login
   - Log progress with structlog
   - Return True on success, False on timeout

2. search_jobs(keywords, filters) -> list[dict]:
   - Navigate to search URL: /web/geek/job?query={keyword}&city={city_code}
   - Wait for job list to load (.job-list-box or similar selector)
   - Scroll down to load more jobs (lazy loading, scroll 3-5 times)
   - Extract job cards:
     - job_id: from data-id or link href
     - title: .job-name text
     - company: .company-name text
     - salary: .salary text (parse "15K-25K" format)
     - location: .job-area text
     - experience: extract from .job-limit or tags
     - education: extract from tags
     - tags: .tag-list text split
     - posted_at: relative time text
     - url: full detail URL
     - platform: "boss"
   - Return list of dicts (max 50 per search)
   - Handle empty results, rate limiting, captcha pages

3. get_job_detail(job_id) -> dict:
   - Navigate to job detail page: /job_detail/{job_id}.html
   - Extract:
     - description_raw: full job description HTML/text
     - responsibilities: from description (section with "岗位职责")
     - requirements: from description (section with "任职要求")
     - company_info: company size, industry, homepage
     - work_address: specific address
     - benefits: welfare tags
   - Return complete dict

4. apply(job_id, resume_id) -> dict:
   - Navigate to job detail
   - Click "立即沟通" or "申请职位" button
   - If dialog appears, select the resume or confirm
   - Handle platform-specific dialogs
   - Return {success: bool, message: str, platform_response: dict}

5. _get_city_code(city_name: str) -> str:
   - Map common Chinese city names to Boss city codes
   - Return "100010000" (default: nationwide) if unknown

- Helper: _parse_salary(salary_str: str) -> tuple[int|None, int|None]
  Parse "15K-25K" or "8千-1.2万" or "面议" to (min, max) integers in yuan

- Import settings for proxy config
- Use await self._random_delay() between actions
- Handle common anti-bot patterns (captcha, rate limiting, forced login)
- Chinese error messages in logs
- Full type hints

NOTE: Boss直聘 has strong anti-bot detection. The spider should:
- Use realistic viewport sizes (1920x1080 or 1440x900)
- Set common Chinese browser user agents
- Navigate slowly like a human
- Handle the "请完成安全验证" slider captcha (log and skip, can't auto-solve)
`, { label: 'boss-spider', phase: 'Spider Infra' }),

  // Agent 3: 智联招聘 Spider + Spider __init__
  () => agent(`
Write TWO files:

File 1: e:/AIProject/backend/src/infrastructure/spiders/zhilian.py

智联招聘 (zhaopin.com) spider extending BaseSpider.

Class ZhilianSpider(BaseSpider):
- platform_name = "zhilian"
- base_url = "https://www.zhaopin.com"
- login_url = "https://passport.zhaopin.com/login"

Similar structure to BossSpider but adapted for Zhilian's HTML structure:

1. login(): SMS verification code login flow.
   - Navigate to login page
   - Click "短信登录" tab
   - Input phone number from config
   - Wait for verification code input (up to 60s for user to enter)
   - Save cookies after login

2. search_jobs(keywords, filters) -> list[dict]:
   - Navigate to search: /sou/?kw={keyword}&city={city_code}
   - Parse job list from .joblist-box__item or similar selectors
   - Extract standardized job fields (same format as BossSpider output)
   - Handle pagination (up to 5 pages)
   - Max 50 results per search

3. get_job_detail(job_id) -> dict:
   - Navigate to detail page
   - Extract full description, company info, requirements
   - Same output format as BossSpider

4. apply(job_id, resume_id) -> dict:
   - Zhilian apply flow: click "立即投递" button
   - Handle online resume selection
   - Same return format

- _get_city_code(city_name): Zhilian city code mapping
- _parse_salary(salary_str): handle Zhilian salary format ("8千-1.2万/月")
- Anti-bot: Zhilian uses verification codes more aggressively, handle gracefully

File 2: e:/AIProject/backend/src/infrastructure/spiders/__init__.py
- Export BaseSpider, BossSpider, ZhilianSpider
- Define a SPIDER_REGISTRY dict: {"boss": BossSpider, "zhilian": ZhilianSpider}
- Export helper: get_spider(platform: str) -> BaseSpider
- Chinese docstring
`, { label: 'zhilian-spider', phase: 'Spider Infra' }),
])

log('Spider Infra done: ' + spiderResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 2: Data Pipeline
// ============================================================
phase('Data Pipeline')

const pipelineResults = await parallel([
  // Agent 4: Job ORM model
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/database/models/job.py

SQLAlchemy 2.0 async ORM model for the "jobs" table with pgvector support.

Requirements:
- Table name: "jobs"
- Columns:
  - id: UUID primary key, default uuid4
  - platform: String(50), not null (boss/zhilian/qiancheng/lagou/shixiseng/niuke/school/other)
  - platform_id: String(100), not null (original ID from the platform)
  - title: String(300), not null
  - company: String(300), not null
  - salary_min: Integer, nullable
  - salary_max: Integer, nullable
  - salary_unit: String(20), default="monthly"
  - location: String(200), not null
  - city: String(100), nullable
  - district: String(100), nullable
  - experience_required: String(50), nullable
  - education_required: String(50), nullable
  - job_type: String(50), default="fulltime"
  - tags: JSON type, nullable, default=list
  - description_raw: Text, not null
  - description_clean: Text, nullable (AI-cleaned version)
  - responsibilities: Text, nullable (AI-extracted)
  - requirements: Text, nullable (AI-extracted)
  - benefits: JSON type, nullable (list of welfare items)
  - company_size: String(100), nullable
  - company_industry: String(200), nullable
  - url: String(1000), nullable (original job URL)
  - embedding: pgvector Vector(1536), nullable (job description vector for similarity search)
  - is_active: Boolean, default=True
  - is_verified: Boolean, default=False
  - posted_at: DateTime(timezone=True), nullable
  - fetched_at: DateTime(timezone=True), default=utcnow
  - created_at: DateTime(timezone=True), default=utcnow
  - updated_at: DateTime(timezone=True), default=utcnow, onupdate=utcnow

- Indexes:
  - idx_jobs_platform_platform_id: unique composite on (platform, platform_id) for dedup
  - idx_jobs_platform: on platform
  - idx_jobs_city: on city
  - idx_jobs_is_active: on is_active
  - idx_jobs_posted_at: on posted_at (for sorting by freshness)
  - idx_jobs_title_company: composite on (title, company)
  - idx_jobs_embedding: ivfflat index on embedding vector_cosine_ops (for similarity search)
    Use: CREATE INDEX CONCURRENTLY (via raw SQL in migration, not in model)

- Use SQLAlchemy 2.0 Mapped + mapped_column syntax
- Import Vector from pgvector.sqlalchemy
- Chinese docstring and __repr__
- Use lambda for defaults: lambda: datetime.now(timezone.utc)

Also write e:/AIProject/backend/alembic/versions/002_add_jobs_table.py:
- revision="002", down_revision="001"
- upgrade(): create jobs table with all columns + all regular indexes
- upgrade(): execute raw SQL for ivfflat index: CREATE INDEX idx_jobs_embedding ON jobs USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)
- downgrade(): drop jobs table
- Match ORM model exactly
- Add Chinese comments
`, { label: 'job-model', phase: 'Data Pipeline' }),

  // Agent 5: Data cleaner + dedup
  () => agent(`
Write TWO files:

File 1: e:/AIProject/backend/src/infrastructure/pipeline/cleaner.py

Data cleaning pipeline that uses DeepSeek AI to extract structured fields from raw job descriptions.

Requirements:

class JobDataCleaner:
    def __init__(self):
        self.client = deepseek_client

    async def clean_job(self, raw_job: dict) -> dict:
        """
        Take a raw job dict from a spider and return a cleaned, structured dict.

        Steps:
        1. Basic field mapping (platform fields -> standardized fields)
        2. Parse salary string to (min, max) integers
        3. Use DeepSeek to extract: responsibilities, requirements, benefits, tags
           from the raw description text
        4. Generate a clean description_clean from description_raw (strip HTML, normalize)

        Returns dict ready for JobModel creation.
        """

    async def _extract_structured_fields(self, description: str, title: str) -> dict:
        """
        Call DeepSeek with a prompt to extract structured fields from job description.

        Prompt template (Chinese):
        "你是一个数据提取助手。请从以下招聘岗位描述中提取结构化信息。
        岗位名称：{title}
        岗位描述：{description}

        请提取以下字段并返回严格JSON：
        {{
          "responsibilities": "岗位职责（简洁概括，200字以内）",
          "requirements": "任职要求（简洁概括，200字以内）",
          "benefits": ["福利1", "福利2"],
          "tags": ["标签1", "标签2", "标签3"],
          "experience_level": "初级/中级/高级/不限",
          "education_level": "大专/本科/硕士/博士/不限"
        }}
        """
        Use deepseek_client.chat() with the prompt.
        Parse JSON response, handle errors gracefully.
        """

    def _parse_salary(self, salary_str: str) -> tuple[int | None, int | None]:
        """
        Parse various Chinese salary formats:
        - "15K-25K" -> (15000, 25000)
        - "8千-1.2万/月" -> (8000, 12000)
        - "面议" -> (None, None)
        - "200-300元/天" -> (4400, 6600) converted to monthly
        - "15薪" -> multiply accordingly
        Returns (min_monthly_yuan, max_monthly_yuan)
        """

    def _map_fields(self, raw: dict, platform: str) -> dict:
        """
        Map platform-specific field names to standardized field names.
        Each platform spider returns slightly different field names,
        this normalizes them to the JobModel schema.
        """

class DataCleaningPipeline:
    """
    Orchestrates the full cleaning pipeline for batch job processing.
    """
    def __init__(self, db: AsyncSession):
        self.db = db
        self.cleaner = JobDataCleaner()

    async def process_batch(self, raw_jobs: list[dict], platform: str) -> dict:
        """
        Process a batch of raw jobs:
        - For each job: clean + dedup + store
        - Track stats: total, new, updated, skipped, errors
        - Return stats dict

        This is the main entry point called by spider runners.
        """

File 2: e:/AIProject/backend/src/infrastructure/pipeline/dedup.py

Job deduplication logic.

Requirements:

class JobDeduplicator:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def is_duplicate(self, platform: str, platform_id: str) -> bool:
        """Check if job already exists by platform + platform_id."""

    async def find_similar(self, title: str, company: str, threshold: float = 0.85) -> list[JobModel]:
        """
        Find potentially similar jobs by title + company fuzzy match.
        Uses pgvector cosine similarity if embedding exists, falls back to LIKE query.
        Returns list of similar jobs above threshold.
        """

    async def deduplicate_batch(self, jobs: list[dict], platform: str) -> list[dict]:
        """
        Filter a batch of jobs, removing duplicates.
        Returns only new/unique jobs.
        """

Both files: Chinese docstrings, structlog logging, full type hints, proper error handling.
`, { label: 'cleaner-dedup', phase: 'Data Pipeline' }),

  // Agent 6: Vectorizer + Pipeline __init__
  () => agent(`
Write TWO files:

File 1: e:/AIProject/backend/src/infrastructure/pipeline/vectorizer.py

Job embedding/vectorization module using pgvector.

Requirements:

class JobVectorizer:
    def __init__(self):
        # Use DeepSeek embedding API or fallback method
        self.embedding_dim = 1536

    async def embed_text(self, text: str) -> list[float]:
        """
        Generate embedding vector for job description text.

        Strategy:
        1. Try DeepSeek embeddings API: POST /embeddings with model "deepseek-embedding"
        2. If API unavailable, use a local fallback:
           - Use a simple TF-IDF + hash method for development
           - Log warning about using fallback

        Returns list of floats (length = self.embedding_dim).
        """

    async def embed_job(self, job: dict) -> list[float]:
        """
        Generate embedding for a job.
        Combines: title + company + description_clean + responsibilities + requirements + tags
        into a single text, then calls embed_text().
        """

    async def search_similar(
        self,
        db: AsyncSession,
        embedding: list[float],
        limit: int = 20
    ) -> list[JobModel]:
        """
        Search for similar jobs using pgvector cosine distance.

        SQL: SELECT * FROM jobs
             WHERE is_active = true
             ORDER BY embedding <=> :embedding
             LIMIT :limit

        Uses pgvector's cosine distance operator <=>.
        Returns list of JobModel ordered by similarity (most similar first).
        """

    async def batch_vectorize(
        self,
        db: AsyncSession,
        job_ids: list[UUID]
    ) -> int:
        """
        Batch vectorize jobs that don't have embeddings yet.
        SELECT jobs WHERE embedding IS NULL, generate embeddings, UPDATE.
        Returns count of vectorized jobs.
        """

class VectorSearchService:
    """
    Higher-level vector search for job recommendations.
    """
    def __init__(self, db: AsyncSession):
        self.db = db
        self.vectorizer = JobVectorizer()

    async def search_by_resume(
        self,
        resume_text: str,
        filters: dict | None = None,
        limit: int = 20
    ) -> list[dict]:
        """
        Search jobs matching a resume.
        1. Generate embedding from resume text
        2. Search similar jobs via pgvector
        3. Apply optional filters (city, salary, etc.)
        4. Return ranked results with similarity scores
        """

    async def search_by_text(
        self,
        query: str,
        filters: dict | None = None,
        limit: int = 20
    ) -> list[dict]:
        """Search jobs by natural language query using vector similarity."""

File 2: e:/AIProject/backend/src/infrastructure/pipeline/__init__.py
- Export: JobDataCleaner, DataCleaningPipeline, JobDeduplicator, JobVectorizer, VectorSearchService
- Chinese docstring

Both: Full type hints, structlog, Chinese docstrings, proper error handling.
`, { label: 'vectorizer', phase: 'Data Pipeline' }),

  // Agent 7: Update models __init__ + Add spider runner utility
  () => agent(`
Make TWO changes:

1. UPDATE e:/AIProject/backend/src/infrastructure/database/models/__init__.py
   Read the file first, then use Edit to add:
   - from .job import JobModel
   - Export JobModel alongside UserModel and ResumeModel

2. Write e:/AIProject/backend/src/infrastructure/spiders/runner.py
   A spider runner utility that orchestrates spider execution.

   Class SpiderRunner:
       def __init__(self, db: AsyncSession):
           self.db = db
           self.pipeline = DataCleaningPipeline(db)

       async def run_search(
           self,
           platform: str,
           keywords: list[str],
           filters: dict | None = None
       ) -> dict:
           """
           Execute a full search-and-store cycle:
           1. Get spider from SPIDER_REGISTRY
           2. Initialize browser
           3. Login (reuse cookies if available)
           4. Search jobs
           5. Process through DataCleaningPipeline
           6. Close browser
           7. Return stats: {total_found, new_added, updated, errors}
           """

       async def run_batch(
           self,
           platforms: list[str],
           keywords: list[str],
           filters: dict | None = None
       ) -> dict:
           """Run searches across multiple platforms in sequence."""

       async def refresh_job_detail(self, job_id: UUID) -> dict:
           """Re-fetch a specific job's details."""

   Chinese docstrings, structlog, full type hints.
`, { label: 'pipeline-extras', phase: 'Data Pipeline' }),
])

log('Data Pipeline done: ' + pipelineResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 3: Job API
// ============================================================
phase('Job API')

const jobApiResults = await parallel([
  // Agent 8: Job Service
  () => agent(`
Write the file e:/AIProject/backend/src/application/services/job_service.py

Job business service with search, filter, and analysis features.

Class JobService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.vector_search = VectorSearchService(db)

    async def search_jobs(
        self,
        keywords: str | None = None,
        platform: str | None = None,
        city: str | None = None,
        salary_min: int | None = None,
        salary_max: int | None = None,
        experience: str | None = None,
        education: str | None = None,
        job_type: str | None = None,
        is_active: bool = True,
        sort_by: str = "posted_at",  # posted_at, salary_max, relevance
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[JobModel], int]:
        """
        Multi-condition job search with pagination.

        Build dynamic WHERE clauses based on provided filters.
        Use SQLAlchemy select() with .where() conditions.
        Return (list of jobs, total count).
        """

    async def get_job_detail(self, job_id: UUID) -> JobModel | None:
        """Get single job by ID. Return None if not found."""

    async def get_similar_jobs(self, job_id: UUID, limit: int = 10) -> list[JobModel]:
        """Find similar jobs using vector similarity."""

    async def get_jobs_by_ids(self, ids: list[UUID]) -> list[JobModel]:
        """Batch fetch jobs by list of IDs."""

    async def get_recommendations(
        self,
        user_id: UUID,
        limit: int = 20
    ) -> list[dict]:
        """
        Get personalized job recommendations.
        1. Get user's current resume
        2. If resume has skills/experience, use VectorSearchService.search_by_resume()
        3. If no resume, return latest active jobs
        4. Include similarity score in result
        """

    async def get_job_stats(self) -> dict:
        """
        Aggregate statistics:
        - total_jobs
        - jobs_by_platform: {platform: count}
        - jobs_by_city: {city: count}
        - avg_salary_by_city: {city: avg_min, avg_max}
        - recent_jobs_24h: count
        """

    async def refresh_jobs(
        self,
        platform: str,
        keywords: list[str],
        filters: dict | None = None
    ) -> dict:
        """Trigger spider runner to refresh jobs. Returns run stats."""

    async def deactivate_stale_jobs(self, days: int = 30) -> int:
        """Deactivate jobs older than N days. Returns count of deactivated."""

Factory function: get_job_service(db: AsyncSession) -> JobService

Important:
- All queries use async SQLAlchemy
- sort_by validates against allowed columns (prevent SQL injection)
- page/page_size validated (min 1, max 100)
- Chinese docstrings, type hints, structlog
- Import VectorSearchService from pipeline.vectorizer (lazy import to avoid circular)
`, { label: 'job-service', phase: 'Job API' }),

  // Agent 9: Job Routes
  () => agent(`
Write the file e:/AIProject/backend/src/api/routes/jobs.py

FastAPI router for job search and management.

Router prefix="/jobs"

Pydantic schemas:
- JobSearchParams: all optional filter fields (keywords, platform, city, salary_min, salary_max, experience, education, job_type, sort_by, sort_order, page, page_size)
- JobOut: serialized job dict (exclude embedding vector, limit description length for list view)
- JobDetailOut: full job info including all fields
- JobStatsOut: dict with statistics
- RefreshRequest: platform (str), keywords (list[str]), filters (dict | None)

Routes:

1. GET "/" — Search/filter jobs
   - Query params: JobSearchParams
   - Returns: {items: [JobOut], total: int, page: int, page_size: int}
   - CORS-friendly, no auth required for search

2. GET "/stats" — Job statistics
   - Returns aggregated stats from JobService.get_job_stats()

3. GET "/recommendations" — Personalized recommendations
   - Auth: get_current_user
   - Returns ranked job list with match scores

4. GET "/{job_id}" — Job detail
   - Returns full JobDetailOut
   - Include similar jobs list

5. GET "/{job_id}/similar" — Similar jobs
   - Returns list of similar jobs based on vector similarity

6. POST "/refresh" — Manual refresh trigger
   - Auth required
   - Body: RefreshRequest
   - Triggers spider runner for the specified platform+keywords
   - Returns run stats

7. GET "/platforms" — List available platforms
   - Returns list of platform info dicts: [{name, label, is_active, job_count}]

Helper: _ok(data, message) -> dict with code:200

IMPORTANT:
- Router already has prefix="/jobs"
- Search endpoint does NOT require auth (public search)
- Refresh endpoint DOES require auth
- Import the correct service and session modules
- Use Depends(get_db) for database sessions
- All paths must match actual src module paths (src.infrastructure.database.session)
`, { label: 'job-routes', phase: 'Job API' }),

  // Agent 10: Update main.py for job router
  () => agent(`
CRITICAL: Update e:/AIProject/backend/src/main.py to add the job router.

STEP 1: Read the current main.py
STEP 2: Use Edit to:
1. Add import: from src.api.routes.jobs import router as job_router
2. Add router: app.include_router(job_router, prefix="/api/v1")
3. Ensure the startup event also imports models so db tables are registered:
   from src.infrastructure.database.models import *  # noqa

IMPORTANT: Read the file first, then use Edit for targeted changes. Do NOT rewrite the entire file.
`, { label: 'update-main-jobs', phase: 'Job API' }),
])

log('Job API done: ' + jobApiResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 4: Frontend Jobs
// ============================================================
phase('Frontend Jobs')

const frontendResults = await parallel([
  // Agent 11: Job search page
  () => agent(`
Write the file e:/AIProject/frontend/app/jobs/page.tsx

Job search/discovery page at /jobs route.

Requirements:
- "use client" component
- Header: "🔍 岗位搜索" with subtitle

FILTERS SIDEBAR (left, 280px, collapsible on mobile):
- 关键词: Input with search icon
- 平台: Checkboxes (Boss直聘, 智联招聘, 前程无忧, 实习僧, 拉勾, 牛客网)
- 城市: Input with autocomplete (placeholder: "输入城市名称")
- 薪资范围: Two number inputs (最低/最高, unit: K/月)
- 经验要求: Select (不限, 应届生, 1-3年, 3-5年, 5-10年)
- 学历要求: Select (不限, 大专, 本科, 硕士, 博士)
- 排序: Select (最新发布, 薪资最高, 最相关)
- "搜索" button (primary)
- "重置" button (ghost)

JOB LIST (right, flexible):
- Results count: "找到 XXX 个岗位"
- Job cards in vertical list:
  Each card:
  - Company logo placeholder (colored circle with first char)
  - Title (bold, large, clickable -> /jobs/{id})
  - Company name + platform badge (small colored badge)
  - Salary range (green text, "15K-25K")
  - Location + experience + education (gray text with separator dots)
  - Tags: colored Badge components
  - Posted time (relative, "3天前")
  - "查看详情" button (outline, right-aligned)
  - Hover: subtle shadow lift

- Pagination at bottom (Previous/Next + page numbers)

STATES:
- Loading: 5 skeleton cards with animate-pulse
- Empty: "没找到匹配的岗位" with illustration and suggestion to change filters
- Error: error message with "重试" button

DATA:
- Use TanStack Query useQuery with queryKey ["jobs", filters]
- Debounce keyword input (300ms) before triggering search
- Fetch from api.get("/jobs", params)
- Track filters state with useState or useReducer

STYLING:
- Two-column layout: sidebar (w-72) + main content
- Match landing page aesthetic
- Responsive: sidebar becomes top filter bar on mobile
- Subtle shadows, rounded corners, smooth transitions

IMPORTANT: Import from existing UI components (Card, Button, Input, Badge, Skeleton)
and lucide-react icons (Search, MapPin, Briefcase, GraduationCap, Clock, Filter).
`, { label: 'job-search-page', phase: 'Frontend Jobs' }),

  // Agent 12: Job detail page
  () => agent(`
Write the file e:/AIProject/frontend/app/jobs/[id]/page.tsx

Job detail page with AI match analysis (when logged in).

Requirements:
- "use client" component
- Fetch job detail: useQuery with queryKey ["job", id]
- Params from Next.js: useParams() to get id

LAYOUT: Two columns (3:1 ratio on desktop, stacked on mobile)

LEFT COLUMN - Job Details:
1. Header section:
   - Job title (large, bold)
   - Company name (with building icon)
   - Platform badge
   - Salary (prominent, green, "¥15,000 - ¥25,000 /月")
   - Location + Experience + Education (with icons)
   - Tags row

2. Quick actions bar (sticky):
   - "❤️ 收藏" button (outline)
   - "🚀 立即投递" button (primary, gradient) — redirects or opens apply flow
   - Posted time

3. Job Description section:
   - Tab-like sections or cards:
     a. "📋 岗位职责" — responsibilities text (formatted)
     b. "📝 任职要求" — requirements text (formatted)
     c. "🎁 福利待遇" — benefits as badges
   - Clean, readable typography with proper line-height

4. Company Info card:
   - Company size, industry
   - Original job link (external link)

RIGHT COLUMN - AI Analysis (only if user is authenticated):
1. If logged in AND has resume:
   - "🎯 AI 竞争力分析" card
   - Button: "分析我的匹配度"
   - On click: call POST /api/v1/analysis/match (Phase 4 endpoint — for now show "即将上线" placeholder)
   - Show placeholder: radar chart icon + "AI分析即将上线"

2. Similar Jobs card:
   - Fetch from GET /api/v1/jobs/{id}/similar
   - Show 3-5 similar job titles with company + salary
   - Link to their detail pages

3. If not logged in:
   - "登录后查看匹配度" card with login CTA

STATES:
- Loading: Skeleton for job detail layout
- Error: "岗位不存在或已下架" with back button
- 404: graceful handling

STYLING:
- Professional job board aesthetic
- Clean typography
- Responsive (stacks on mobile)
- Gradient accents for action buttons
- Package version badge styling

IMPORTANT:
- Import from UI components and lucide-react
- Use api.get() for data fetching
- Handle optional auth state (page works for both logged-in and anonymous users)
- If user is logged in, show auth-dependent features
- Breadcrumb: 首页 > 岗位搜索 > {job title}
`, { label: 'job-detail-page', phase: 'Frontend Jobs' }),

  // Agent 13: Update layout nav
  () => agent(`
UPDATE e:/AIProject/frontend/app/layout.tsx:

Read the current file first. Then use Edit to:
1. Verify the "🔍 岗位" link -> /jobs exists in the nav
2. If not, add it alongside the existing "📄 简历" link
3. If it exists but has wrong href, fix it

Also CREATE e:/AIProject/frontend/app/jobs/layout.tsx:
- Simple layout with breadcrumb: 首页 > 岗位搜索
- Use Link components
- Pass children through

IMPORTANT: Read layout.tsx first before editing!
`, { label: 'frontend-jobs-nav', phase: 'Frontend Jobs' }),
])

log('Frontend Jobs done: ' + frontendResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 5: Code Review
// ============================================================
phase('Code Review')

const reviewResult = await agent(`
你是一位资深全栈代码审查专家。请对 Phase 3 所有产出进行最严格的代码审查。

## 审查范围

### Spider 层
- [ ] base.py: ABC 设计合理？方法签名完整？stealth 设置充分？
- [ ] boss.py: Boss直聘选择器准确？反爬措施充分？字段解析正确？
- [ ] zhilian.py: 智联选择器合理？登录流程可行？输出格式统一？
- [ ] runner.py: 编排逻辑正确？错误恢复机制？资源清理？

### 数据管道
- [ ] cleaner.py: AI 提取 prompt 设计？字段映射完整？salary 解析覆盖各种格式？
- [ ] dedup.py: platform+platform_id 唯一性？向量相似度阈值合理？
- [ ] vectorizer.py: embedding API 调用正确？pgvector cosine distance 使用？fallback 机制？
- [ ] job.py (ORM): 所有字段类型正确？Vector(1536) 配置？索引合理？

### API 层
- [ ] job_service.py: 动态过滤条件安全（防 SQL 注入）？分页逻辑？推荐算法？
- [ ] job_routes.py: 路由设计 RESTful？公共/认证端点分离？Pydantic schema 完整？
- [ ] main.py: job_router 正确挂载？models import 注册？

### 前端
- [ ] jobs/page.tsx: 搜索过滤器完整？debounce 实现？TanStack Query 正确？三态覆盖？
- [ ] jobs/[id]/page.tsx: 详情展示完整？认证状态处理？相似岗位？loading/error/404？

### 关键交叉验证
1. Spider 输出格式 → Cleaner 输入格式 → JobModel 字段 是否一路对齐？
2. JobModel.embedding Vector(1536) ← → vectorizer 输出维度 1536 一致？
3. 前端搜索参数名 ← → 后端 JobSearchParams 字段名 匹配？
4. 前端 api.get("/jobs", params) → baseURL /api/v1 → 后端 /api/v1/jobs 正确？
5. main.py 中所有 router prefix 正确 (health/auth/jobs/resumes)？
6. models/__init__.py 是否导出了 JobModel？

### 端到端流程
1. 触发抓取 (POST /api/v1/jobs/refresh) → Spider → Cleaner → Vectorizer → Store
2. 前端搜索 (GET /api/v1/jobs?keyword=...) → 后端查询 → 返回列表
3. 点击岗位 → GET /api/v1/jobs/{id} → 详情页展示
4. 相似岗位 → GET /api/v1/jobs/{id}/similar → 展示

## 输出格式
### ✅ 整体评价
### ❌ 严重 Bug（每个附文件路径+描述+修复方案+严重程度）
### ⚠️ 需要改进（critical/major/minor 分类）
### 🔧 端到端验证结果
### 📋 Phase 3 完成度 (百分比 + 说明)

## 修复规则
- 严重 Bug: 立即 Edit 修复
- Critical: 立即 Edit 修复
- Major: 如果可以快速修复，直接 Edit
- Minor: 列出建议

CRITICAL: 先 Read 所有新增文件，再审查。不要跳过任何文件！
`, { label: 'phase3-review', phase: 'Code Review' })

log('=== Phase 3 审查完成 ===')
log(reviewResult)

return {
  spiders: spiderResults.filter(Boolean).length,
  pipeline: pipelineResults.filter(Boolean).length,
  jobApi: jobApiResults.filter(Boolean).length,
  frontend: frontendResults.filter(Boolean).length,
  review: reviewResult ? 'completed' : 'skipped',
}

export const meta = {
  name: 'phase-5-automation',
  description: 'Phase 5: WXT扩展 + WebSocket + 自动投递策略 + AI自动回复 + 面试管理',
  phases: [
    { title: 'DB Models', detail: 'Application/Message/Interview ORM + Migration 004' },
    { title: 'Backend Services', detail: 'ApplicationService + AutoReplyService + InterviewService + Strategy' },
    { title: 'Backend Routes', detail: 'Messages/Interviews路由 + WebSocket端点' },
    { title: 'WXT Extension', detail: 'WXT框架 + content/background/popup + WebSocket' },
    { title: 'Frontend Pages', detail: '消息中心 + 面试日历 + 投递记录' },
    { title: 'Global Review', detail: '全局审查 + 端到端验证 + 修复' },
  ],
}

// ============================================================
// Phase 1: DB Models
// ============================================================
phase('DB Models')

const dbResults = await parallel([
  // Agent 1: Application ORM model
  () => agent(`
Write the file e:/AIProject/backend/src/infrastructure/database/models/application.py

SQLAlchemy 2.0 async ORM for "applications" table (job application records).

Table: applications
Columns:
- id: UUID PK, default uuid4
- user_id: UUID, FK users.id CASCADE, not null, indexed
- job_id: UUID, FK jobs.id CASCADE, not null, indexed
- resume_id: UUID, FK resumes.id SET NULL, nullable
- status: String(20), default="pending"
  Enum values: pending, queued, running, success, failed, blocked, cancelled
- mode: String(20), default="semi_auto"
  Enum values: auto, semi_auto, manual
- platform_response: Text, nullable (raw response from platform)
- error_message: Text, nullable
- retry_count: Integer, default=0
- max_retries: Integer, default=3
- applied_at: DateTime(tz=True), nullable
- created_at: DateTime(tz=True), default=utcnow
- updated_at: DateTime(tz=True), default=utcnow, onupdate=utcnow

Indexes: idx_app_user_id, idx_app_job_id, idx_app_status, idx_app_created_at
Relationships: user -> User, job -> Job, resume -> Resume
Chinese docstring, Mapped+mapped_column, lambda defaults
`, { label: 'app-model', phase: 'DB Models' }),

  // Agent 2: Message + Interview ORM models
  () => agent(`
Write TWO files:

File 1: e:/AIProject/backend/src/infrastructure/database/models/message.py

Table: messages
Columns:
- id: UUID PK
- user_id: UUID, FK users.id CASCADE, not null, indexed
- platform: String(50), not null (boss/zhilian/etc)
- peer_id: String(200), not null (platform's ID for the other person)
- peer_name: String(200), nullable
- direction: String(10), not null ("incoming" or "outgoing")
- content: Text, not null
- content_type: String(20), default="text"
- is_auto_reply: Boolean, default=False
- ai_generated: Boolean, default=False
- rule_matched: String(100), nullable (which rule triggered auto-reply)
- extracted_interview: JSON, nullable (extracted interview info)
- is_read: Boolean, default=False
- timestamp: DateTime(tz=True), not null

Indexes: idx_msg_user_platform, idx_msg_peer, idx_msg_timestamp, idx_msg_direction
Relationship: user -> User

File 2: e:/AIProject/backend/src/infrastructure/database/models/interview.py

Table: interviews
Columns:
- id: UUID PK
- user_id: UUID, FK users.id CASCADE, not null, indexed
- application_id: UUID, FK applications.id SET NULL, nullable
- job_title: String(300), not null
- company: String(300), not null
- interview_time: DateTime(tz=True), nullable
- format: String(20), default="offline" (online/offline/phone)
- link_or_address: Text, nullable
- contact_person: String(100), nullable
- contact_phone: String(50), nullable
- notes: Text, nullable
- status: String(20), default="pending"
  Enum: pending, confirmed, arranged, completed, cancelled, rescheduled
- source: String(20), default="manual" (manual/auto_extracted)
- source_message_id: UUID, nullable (FK to messages.id)
- created_at: DateTime(tz=True), default=utcnow
- updated_at: DateTime(tz=True), default=utcnow, onupdate=utcnow

Indexes: idx_int_user_id, idx_int_status, idx_int_interview_time
Relationships: user -> User, application -> Application
Chinese docstrings, Mapped+mapped_column
`, { label: 'msg-int-models', phase: 'DB Models' }),

  // Agent 3: Update models __init__ + Migration + Update relationships
  () => agent(`
Make FOUR changes:

1. Write e:/AIProject/backend/alembic/versions/004_add_applications_messages_interviews.py
   - revision="004", down_revision="003"
   - upgrade(): create applications, messages, interviews tables with all columns+indexes
   - downgrade(): drop interviews, messages, applications
   - Chinese comments

2. UPDATE e:/AIProject/backend/src/infrastructure/database/models/__init__.py
   Read first, then Edit to add imports/exports for Application, Message, Interview (the class names used in those files)

3. UPDATE e:/AIProject/backend/src/infrastructure/database/models/user.py
   Read first, add relationships: applications, messages, interviews (back_populates to each model)

4. Write e:/AIProject/backend/src/infrastructure/celery/__init__.py
   Empty with docstring "Celery task definitions"

IMPORTANT: Read existing files before editing. Use Edit for targeted changes.
`, { label: 'db-extras', phase: 'DB Models' }),
])

log('DB Models done: ' + dbResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 2: Backend Services
// ============================================================
phase('Backend Services')

const serviceResults = await parallel([
  // Agent 4: Application Service + Strategy Engine
  () => agent(`
Write the file e:/AIProject/backend/src/application/services/application_service.py

Application (auto-apply) service with strategy engine.

Class ApplyStrategy:
    """Auto-apply strategy configuration."""
    def __init__(self, config: dict):
        self.daily_limit = config.get("daily_limit", 20)
        self.match_threshold = config.get("match_threshold", 70)  # min match score
        self.time_window_start = config.get("time_window_start", 8)  # 8am
        self.time_window_end = config.get("time_window_end", 22)  # 10pm
        self.platform_delay_min = config.get("platform_delay_min", 30)  # seconds between apps
        self.platform_delay_max = config.get("platform_delay_max", 120)
        self.enabled_platforms = config.get("enabled_platforms", [])
        self.mode = config.get("mode", "semi_auto")  # auto/semi_auto/manual

    def is_within_time_window(self) -> bool:
        """Check if current hour is within allowed window."""

    def should_apply(self, match_score: float) -> bool:
        """Check if match score meets threshold."""

    def get_random_delay(self) -> float:
        """Get random delay between platform_delay_min and max."""


Class ApplicationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_application(self, user_id, job_id, resume_id, mode="semi_auto") -> Application:
        """Create a new application record."""

    async def batch_create(self, user_id, job_ids: list[UUID], resume_id, mode="semi_auto") -> dict:
        """
        Batch create applications.
        Validate against strategy: daily limit, match threshold.
        Returns {created: int, skipped: int, reasons: [...]}
        """

    async def get_user_applications(self, user_id, status=None, page=1, page_size=20) -> tuple[list, int]:
        """Get applications with optional status filter, paginated."""

    async def update_status(self, app_id, user_id, status, error_message=None) -> Application:
        """Update application status. Verify ownership."""

    async def get_stats(self, user_id) -> dict:
        """
        Application statistics:
        - total, by_status, by_platform
        - today_count, this_week_count
        - success_rate, avg_response_time
        - daily_trend: [{date, count}]
        """

    async def get_next_applications(self, user_id, limit=5) -> list:
        """
        Get next pending applications to process.
        Used by the background task runner.
        Sorted by: match_score DESC (if available), created_at ASC
        """

    async def can_apply_today(self, user_id) -> bool:
        """Check if user hasn't exceeded daily limit."""

    async def get_strategy_config(self, user_id) -> dict:
        """Get user's apply strategy config. Default if not set."""

    async def update_strategy_config(self, user_id, config: dict) -> dict:
        """Update apply strategy. Store in user preferences."""

Factory: get_application_service(db) -> ApplicationService

Chinese docstrings, structlog, full type hints.
Use random for delay calculation.
`, { label: 'app-service', phase: 'Backend Services' }),

  // Agent 5: Auto Reply Service
  () => agent(`
Write the file e:/AIProject/backend/src/application/services/auto_reply_service.py

AI auto-reply service with rule-based degradation.

Class ReplyRuleEngine:
    """Rule-based auto-reply engine for simple/common questions."""

    def __init__(self):
        self.rules = [
            # (pattern, reply_template, requires_resume)
            (r"你好|您好|hello|hi", "您好！感谢您的关注，我是应届毕业生，很高兴收到您的消息。", False),
            (r"在吗|在不在", "在的，请问有什么可以帮您的？", False),
            (r"什么时候.*到岗|入职时间|到岗时间", "我可以在毕业后尽快到岗，具体时间可以进一步沟通。", False),
            (r"期望薪资|薪资要求|期望.*工资", "我对薪资持开放态度，更看重岗位的发展空间和学习机会，期待进一步沟通。", False),
            (r"发.*简历|看看.*简历|提供.*简历", "好的，我马上发给您我的最新简历！", True),
            (r"面试|面聊|沟通一下", "好的，请问您方便什么时间？我可以配合您的时间安排。", False),
            (r"实习|做过.*项目|有没有.*经验", "有的，我在大学期间参与过相关项目和实习，可以详细介绍一下。", False),
            (r"谢谢|感谢|好的", "不客气！期待进一步沟通。", False),
        ]

    def match(self, message: str) -> dict | None:
        """
        Try to match message against rules.
        Returns {reply_text, rule_name, needs_resume} or None if no match.
        Uses regex case-insensitive matching.
        """

    def add_rule(self, pattern: str, reply: str, needs_resume: bool = False):
        """Add a custom rule."""

    def remove_rule(self, index: int):
        """Remove a rule by index."""


Class AutoReplyService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.rule_engine = ReplyRuleEngine()

    async def process_incoming_message(self, user_id, platform, peer_id, message_text, peer_name=None) -> dict:
        """
        Process an incoming message and generate auto-reply.

        Steps:
        1. Save incoming message to DB
        2. Try rule engine first:
           - If rule matched: generate reply, save outgoing message, return
        3. If no rule match, try AI:
           - Get user's current resume summary
           - Get recent chat history (last 10 messages)
           - Build prompt using CHAT_REPLY_PROMPT
           - Call DeepSeek chat() with cost_control
           - Parse JSON response: {reply_text, extracted_info}
           - Save outgoing message
        4. If extracted_info contains interview data, auto-create Interview record
        5. Return {reply_text, matched_rule, ai_generated, interview_extracted}

        Returns:
        {
            "reply_text": "...",
            "matched_rule": "greeting" or None,
            "ai_generated": bool,
            "interview_extracted": {...} or None,
            "message_id": "uuid"
        }
        """

    async def get_chat_history(self, user_id, platform, peer_id, limit=50) -> list[dict]:
        """Get chat history with a specific peer."""

    async def get_conversation_list(self, user_id, platform=None) -> list[dict]:
        """
        Get list of conversations.
        Group by platform+peer_id, get latest message + unread count for each.
        """

    async def mark_as_read(self, user_id, message_ids: list[UUID]):
        """Mark messages as read."""

    async def get_unread_count(self, user_id) -> dict:
        """Get unread count by platform."""

    async def send_manual_reply(self, user_id, platform, peer_id, content) -> dict:
        """Send a manual (user-typed) reply. Save to messages."""

    async def update_auto_reply_rules(self, user_id, rules: list[dict]):
        """Update custom auto-reply rules for a user."""

Factory: get_auto_reply_service(db) -> AutoReplyService

Chinese docstrings, structlog, full type hints.
Import from prompts: CHAT_REPLY_PROMPT, INTERVIEW_EXTRACT_PROMPT
Import deepseek_client and AICostController from infrastructure.ai
`, { label: 'auto-reply-service', phase: 'Backend Services' }),

  // Agent 6: Interview Service + Celery Tasks
  () => agent(`
Write TWO files:

File 1: e:/AIProject/backend/src/application/services/interview_service.py

Interview management service.

Class InterviewService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_interview(self, user_id, data: dict) -> Interview:
        """Create interview record. data: job_title, company, interview_time, format, etc."""

    async def extract_from_message(self, user_id, message_id) -> dict | None:
        """
        Extract interview info from a message using AI.
        1. Get message content
        2. Call DeepSeek with INTERVIEW_EXTRACT_PROMPT
        3. Parse JSON response
        4. If has_interview=True, auto-create Interview record
        5. Update message.extracted_interview field
        Returns extracted info dict or None.
        """

    async def get_user_interviews(self, user_id, status=None, from_date=None, to_date=None) -> list[Interview]:
        """Get interviews with filters."""

    async def get_upcoming(self, user_id, days=7) -> list[Interview]:
        """Get upcoming interviews in next N days."""

    async def update_status(self, interview_id, user_id, status, notes=None) -> Interview:
        """Update interview status. Verify ownership."""

    async def delete_interview(self, interview_id, user_id) -> bool:
        """Delete interview. Verify ownership."""

    async def get_calendar_view(self, user_id, year, month) -> dict:
        """
        Get calendar view data for a month.
        Returns {days: [{date, interviews: [...]}]}
        """

    async def get_stats(self, user_id) -> dict:
        """Interview stats: total, by_status, upcoming_count, completed_count, success_rate"""

Factory: get_interview_service(db) -> InterviewService

Chinese docstrings, structlog, full type hints.

File 2: e:/AIProject/backend/src/infrastructure/celery/tasks.py

Celery async task definitions for Phase 5.


"""
Celery 异步任务定义

Phase 5 MVP: 定义任务签名，实际执行逻辑在 Service 层。
Celery worker 通过 Redis 接收任务，调用对应 Service。
"""
from celery import Celery
from src.config import settings

celery_app = Celery(
    "job_hunter",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

# Task: execute a single application (called by strategy engine)
@celery_app.task(name="applications.execute")
def execute_application(application_id: str, user_id: str):
    """Execute a single job application via spider."""
    pass  # Phase 5 creates the task definition, actual logic connects to SpiderRunner

# Task: batch process pending applications
@celery_app.task(name="applications.process_batch")
def process_application_batch(user_id: str, limit: int = 10):
    """Process a batch of pending applications for a user."""
    pass

# Task: refresh job listings for a platform
@celery_app.task(name="jobs.refresh_platform")
def refresh_job_listings(platform: str, keywords: list[str]):
    """Trigger spider to refresh jobs for a platform."""
    pass

Chinese docstrings. Keep it as a skeleton — full Celery integration comes when Docker services are running.
`, { label: 'interview-celery', phase: 'Backend Services' }),
])

log('Backend Services done: ' + serviceResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 3: Backend Routes
// ============================================================
phase('Backend Routes')

const routeResults = await parallel([
  // Agent 7: Messages Routes
  () => agent(`
Write the file e:/AIProject/backend/src/api/routes/messages.py

FastAPI router for chat messages. prefix="/messages"

Pydantic schemas:
- IncomingMessageRequest: platform, peer_id, peer_name?, content, timestamp
- SendMessageRequest: platform, peer_id, content
- AutoReplyRulesUpdate: rules (list[dict])

Routes:

1. GET "/" — Get conversation list
   Auth: get_current_user
   Query: platform (optional filter)
   Returns list of conversations with latest message + unread count

2. GET "/{platform}/{peer_id}" — Get chat history with specific peer
   Auth: get_current_user
   Query: limit (default 50)
   Returns list of messages ordered by timestamp

3. POST "/incoming" — Extension reports incoming message, gets auto-reply
   Auth: get_current_user
   Body: IncomingMessageRequest
   Calls AutoReplyService.process_incoming_message()
   Returns {reply_text, matched_rule, ai_generated, interview_extracted}
   If no auto-reply needed, returns {reply_text: null}

4. POST "/send" — User sends manual reply
   Auth: get_current_user
   Body: SendMessageRequest
   Calls AutoReplyService.send_manual_reply()

5. GET "/unread-count" — Get unread message count
   Auth: get_current_user
   Returns {total, by_platform: {platform: count}}

6. POST "/mark-read" — Mark messages as read
   Auth: get_current_user
   Body: {message_ids: [UUID]}

7. PUT "/auto-reply-rules" — Update auto-reply rules
   Auth: get_current_user
   Body: AutoReplyRulesUpdate

8. GET "/auto-reply-rules" — Get current rules
   Auth: get_current_user

Helper: _ok(data, message) -> dict

IMPORTANT:
- Router prefix="/messages", main.py adds /api/v1
- All routes authenticated
- Use correct import paths (src.application.services.auto_reply_service)
`, { label: 'msg-routes', phase: 'Backend Routes' }),

  // Agent 8: Interviews Routes + Applications Routes
  () => agent(`
Write TWO files:

File 1: e:/AIProject/backend/src/api/routes/interviews.py

Router prefix="/interviews"

Pydantic schemas:
- CreateInterviewRequest: job_title, company, interview_time?, format?, link_or_address?, contact_person?, contact_phone?, notes?, application_id?
- UpdateInterviewRequest: all fields optional + status

Routes:
1. GET "/" — List interviews (query: status, from_date, to_date)
2. GET "/upcoming" — Upcoming interviews (query: days, default 7)
3. GET "/calendar" — Calendar view (query: year, month)
4. GET "/stats" — Interview stats
5. POST "/" — Create interview manually
6. GET "/{interview_id}" — Get single interview
7. PATCH "/{interview_id}" — Update interview
8. DELETE "/{interview_id}" — Delete interview
9. POST "/extract/{message_id}" — Extract interview from message

All routes authenticated. Chinese error messages.

File 2: e:/AIProject/backend/src/api/routes/applications.py

Router prefix="/applications"

Pydantic schemas:
- CreateApplicationRequest: job_id, resume_id, mode?
- BatchCreateRequest: job_ids (list[UUID]), resume_id, mode?
- UpdateStrategyRequest: daily_limit?, match_threshold?, time_window_start?, time_window_end?, mode?, enabled_platforms?

Routes:
1. POST "/" — Create single application
2. POST "/batch" — Batch create
3. GET "/" — List applications (query: status, page, page_size)
4. GET "/stats" — Application statistics
5. GET "/strategy" — Get strategy config
6. PUT "/strategy" — Update strategy config
7. PATCH "/{app_id}/status" — Update status (body: status, error_message?)
8. GET "/{app_id}" — Get single application with job+resume details

All routes authenticated.

IMPORTANT: Router prefix="/applications" and "/interviews", main.py will add /api/v1
Use correct import paths for services.
`, { label: 'int-app-routes', phase: 'Backend Routes' }),

  // Agent 9: WebSocket endpoint + Update main.py
  () => agent(`
Write TWO items:

File 1: e:/AIProject/backend/src/api/websocket.py

FastAPI WebSocket endpoint for browser extension communication.

"""
WebSocket 端点 — 浏览器扩展双向通信。

消息协议 (JSON):
{
  "type": "message_type",
  "payload": {...},
  "request_id": "optional-correlation-id"
}

消息类型 (Client -> Server):
- "auth": {token: "jwt_token"} — 认证
- "incoming_message": {platform, peer_id, content, ...} — 新消息通知
- "apply_result": {application_id, status, response} — 投递结果回调
- "heartbeat": {} — 心跳

消息类型 (Server -> Client):
- "auth_ok": {user_id} — 认证成功
- "auto_reply": {platform, peer_id, reply_text} — 自动回复指令
- "apply_command": {application_id, platform, job_url, resume_id} — 投递指令
- "error": {message} — 错误
"""
import json
from fastapi import WebSocket, WebSocketDisconnect

class ConnectionManager:
    def __init__(self):
        self.active: dict[str, WebSocket] = {}  # user_id -> websocket

    async def connect(self, ws: WebSocket, user_id: str): ...

    def disconnect(self, user_id: str): ...

    async def send_to_user(self, user_id: str, data: dict): ...

    async def broadcast(self, data: dict): ...

manager = ConnectionManager()

@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    # Wait for auth message
    # Register connection
    # Message loop: receive, route, respond
    # Handle disconnect

Requirements:
- JWT auth via first message
- Heartbeat every 30s, disconnect after 60s timeout
- Thread-safe connection manager
- Proper error handling and logging
- Chinese comments

File 2: UPDATE e:/AIProject/backend/src/main.py
Read first, then Edit to add:
1. Import and include message_router, interview_router, application_router
2. Import and mount websocket endpoint
3. All with /api/v1 prefix (except ws at /ws)

IMPORTANT: Read main.py first, use Edit for targeted changes.
`, { label: 'ws-main', phase: 'Backend Routes' }),
])

log('Backend Routes done: ' + routeResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 4: WXT Extension
// ============================================================
phase('WXT Extension')

const extResults = await parallel([
  // Agent 10: WXT config + package.json + background script
  () => agent(`
Write THREE files for the WXT browser extension:

File 1: e:/AIProject/extension/package.json
{
  "name": "job-hunter-extension",
  "version": "0.1.0",
  "private": true,
  "scripts": {
    "dev": "wxt",
    "dev:firefox": "wxt -b firefox",
    "build": "wxt build",
    "build:firefox": "wxt build -b firefox"
  },
  "dependencies": {
    "react": "^18.3.0",
    "react-dom": "^18.3.0"
  },
  "devDependencies": {
    "wxt": "^0.19.0",
    "typescript": "^5.5.0",
    "@types/react": "^18.3.0",
    "@types/react-dom": "^18.3.0",
    "@types/chrome": "^0.0.268"
  }
}

File 2: e:/AIProject/extension/wxt.config.ts
import { defineConfig } from "wxt";
export default defineConfig({
  modules: ["@wxt-dev/module-react"],
  manifest: {
    name: "Job Hunter - 应届生求职助手",
    description: "AI驱动的求职自动化助手 — 自动投递、智能回复、面试管理",
    version: "0.1.0",
    permissions: [
      "storage",
      "tabs",
      "webRequest",
      "cookies",
      "scripting",
      "notifications",
      "alarms"
    ],
    host_permissions: [
      "*://*.zhipin.com/*",
      "*://*.zhaopin.com/*",
      "*://*.51job.com/*",
      "*://*.lagou.com/*",
      "*://*.shixiseng.com/*",
      "*://localhost/*"
    ],
    action: {
      default_popup: "entrypoints/popup/index.html",
      default_title: "Job Hunter",
      default_icon: { "16": "icons/16.png", "48": "icons/48.png", "128": "icons/128.png" }
    },
    background: {
      service_worker: "entrypoints/background.ts"
    },
    content_scripts: [
      {
        matches: [
          "*://*.zhipin.com/*",
          "*://*.zhaopin.com/*",
          "*://*.51job.com/*",
          "*://*.lagou.com/*",
          "*://*.shixiseng.com/*"
        ],
        js: ["entrypoints/content.ts"],
        run_at: "document_idle"
      }
    ]
  }
})

File 3: e:/AIProject/extension/entrypoints/background.ts
Background service worker — the extension's brain.

Requirements:
- WebSocket connection to backend (configurable URL, default ws://localhost:8000/ws)
- Auto-reconnect with exponential backoff (1s, 2s, 4s, max 30s)
- Auth: on connect, send {type: "auth", token: stored_jwt}
- Message handler: routes incoming server messages:
  - "auto_reply": forward to content script to fill+send reply
  - "apply_command": open job page, trigger apply flow
  - "error": log and notify
- Listen for content script messages:
  - "new_message": forward to server via WebSocket
  - "apply_result": forward to server
  - "page_loaded": notify server
- Heartbeat: send ping every 25s
- Store JWT token in chrome.storage.local
- Log all activity with timestamps
- Handle WebSocket close/error gracefully
- chrome.alarms for periodic health check

TypeScript, Chinese comments, clean error handling.
`, { label: 'ext-core', phase: 'WXT Extension' }),

  // Agent 11: Content script + Popup
  () => agent(`
Write TWO files:

File 1: e:/AIProject/extension/entrypoints/content.ts

Content script injected into recruitment platform pages.

Requirements:

Message Monitoring:
- Observe DOM for new chat messages on supported platforms
- Platform-specific selectors:
  - Boss直聘: .chat-conversation .chat-message, .msg-item
  - 智联招聘: .message-item, .chat-item
  - 前程无忧: .msg-list .msg-item
  - 拉勾: .message-content
  - 实习僧: .chat-message-item
- Extract: sender name, message text, timestamp
- When new incoming message detected (not sent by user):
  - Send to background: {type: "new_message", platform, peer_id, content, peer_name, timestamp}
  - Wait for auto-reply from background
  - If auto-reply received: fill the chat input and click send
  - Mark message as auto-replied to avoid duplicate processing
- Debounce: don't process the same message twice

Apply Assist:
- Listen for apply commands from background: {type: "apply_command", job_url}
- Navigate to job page if not already there
- Detect apply button (platform-specific selectors)
- For semi_auto mode: highlight the apply button, show a floating confirmation
- For auto mode: click apply automatically
- Fill resume selection if needed
- Report result back to background

Floating UI:
- Small floating indicator on supported pages showing "Job Hunter Active"
- Green dot when WebSocket connected, red when disconnected
- Click to open extension popup

Platform Detection:
- Auto-detect current platform from URL hostname
- Use appropriate selectors for each platform

TypeScript, Chinese comments, robust error handling.

File 2: e:/AIProject/extension/entrypoints/popup/index.html
Simple HTML shell for the React popup:
<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"/><title>Job Hunter</title></head>
<body><div id="app"></div><script src="./main.tsx" type="module"></script></body>
</html>

AND File 3: e:/AIProject/extension/entrypoints/popup/main.tsx
React entry point:
import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
ReactDOM.createRoot(document.getElementById("app")!).render(<App />);

AND File 4: e:/AIProject/extension/entrypoints/popup/App.tsx
React popup component (compact, 360x500):

Features:
1. Connection status indicator (green/red dot + text)
2. Quick stats: today's applications, unread messages, upcoming interviews
3. Quick action buttons:
   - "🔍 搜索岗位" → opens /jobs in new tab
   - "📄 我的简历" → opens /resumes in new tab
   - "💬 消息中心" → opens /messages in new tab
4. Recent activity feed (last 5 events)
5. Auto-reply toggle (on/off switch with status)
6. Settings link → opens settings page

State:
- Fetch stats from backend API on popup open
- Get connection status from background via chrome.runtime.sendMessage
- Update periodically

Styling:
- Compact, clean design
- Tailwind-like inline styles or CSS modules
- Dark background header with brand gradient
- Professional look

TypeScript, React 18, clean code.
`, { label: 'ext-content-popup', phase: 'WXT Extension' }),

  // Agent 12: Extension lib utilities
  () => agent(`
Write TWO files:

File 1: e:/AIProject/extension/lib/messaging.ts

Type-safe messaging between extension components.

Types:
- ExtensionMessage: union type for all message types
- BackgroundMessage: messages TO background
- ContentMessage: messages TO content script
- ServerMessage: messages from WebSocket server

Functions:
- sendToBackground(msg): Promise<response>
- sendToContent(tabId, msg): Promise<response>
- sendToPopup(msg): void
- onMessage(callback): unsubscribe function

File 2: e:/AIProject/extension/lib/platforms.ts

Platform detection and selector configuration.

PlatformConfig interface:
- name: string
- domain: string
- selectors: {chatContainer, messageItem, messageText, senderName, inputBox, sendButton, applyButton, loginIndicator}

Pre-configured for:
- Boss直聘 (zhipin.com)
- 智联招聘 (zhaopin.com)
- 前程无忧 (51job.com)
- 拉勾 (lagou.com)
- 实习僧 (shixiseng.com)

Functions:
- detectPlatform(url: string): PlatformConfig | null
- getSelector(platform, element): string

TypeScript, Chinese comments, clean code.
`, { label: 'ext-lib', phase: 'WXT Extension' }),
])

log('WXT Extension done: ' + extResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 5: Frontend Pages
// ============================================================
phase('Frontend Pages')

const frontendResults = await parallel([
  // Agent 13: Message Center page
  () => agent(`
Write the file e:/AIProject/frontend/app/messages/page.tsx

Message center page at /messages route.

Requirements:
- "use client" component
- Auth required (redirect if not logged in)

LAYOUT (split view, like WeChat/Telegram Web):
- Left panel (320px): Conversation list
  - Each item: avatar circle (first char), peer_name, last message preview, time, unread badge
  - Active conversation highlighted with blue left border
  - Search input at top to filter conversations
  - Loading: skeleton list
  - Empty: "暂无消息"

- Right panel (flex-1): Chat view
  - Header: peer name + platform badge + "auto-reply enabled" indicator
  - Message list (scrollable):
    - Incoming messages: left-aligned, gray bubble
    - Outgoing messages: right-aligned, blue bubble
    - Auto-reply messages: blue bubble with small robot icon
    - Timestamps between message groups
  - Input area (bottom):
    - Text input + send button
    - "AI自动回复已开启" indicator if enabled
  - Empty state: "选择一个会话开始聊天"

DATA:
- Conversations: useQuery(["conversations"]) -> GET /api/v1/messages
- Chat history: useQuery(["messages", platform, peer_id]) -> GET /api/v1/messages/{platform}/{peer_id}
- Send reply: useMutation -> POST /api/v1/messages/send
- Mark read: useMutation -> POST /api/v1/messages/mark-read
- Auto-scroll to bottom on new messages

STYLING:
- Professional chat app look
- Smooth transitions
- Responsive (on mobile: full-width, back button for conversation list)
- Match the app's design system

IMPORTANT: Import from UI components (Card, Button, Input, Badge, Skeleton)
and lucide-react (Send, Bot, User, MessageCircle, Search).
`, { label: 'msg-page', phase: 'Frontend Pages' }),

  // Agent 14: Interview Calendar + Application Tracking pages
  () => agent(`
Write TWO files:

File 1: e:/AIProject/frontend/app/interviews/page.tsx

Interview calendar and list page at /interviews route.

Requirements:
- "use client", auth required

LAYOUT (two sections):

Top: Calendar strip (horizontal scrollable)
- Show current month with left/right arrows
- Each day: date number, small dot if has interviews
- Today highlighted with blue circle
- Selected date has blue background
- Click date to filter interview list below

Bottom: Interview list for selected date (or all upcoming)
- Card for each interview:
  - Time (large, bold)
  - Company + Job Title
  - Format badge: "线上" (green), "线下" (blue), "电话" (amber)
  - Link/Address (clickable if URL)
  - Contact person + phone
  - Status badge: 待确认 / 已安排 / 已完成 / 已取消
  - Action buttons: 确认参加, 重新安排, 取消
  - Notes section (expandable)
  - Source: "自动提取" with robot icon OR "手动添加"
- Empty: illustration + "暂无面试安排"
- "添加面试" button (for manual entry) → opens Dialog with form
- Loading: skeleton cards

Add Interview Dialog:
- Form fields: job_title*, company*, interview_time, format, link_or_address, contact_person, contact_phone, notes
- Submit: POST /api/v1/interviews

DATA:
- Calendar: useQuery(["interviews", "calendar", year, month])
- List: useQuery(["interviews", date])
- Create: useMutation -> POST /api/v1/interviews
- Update: useMutation -> PATCH /api/v1/interviews/{id}
- Delete: useMutation -> DELETE /api/v1/interviews/{id}

File 2: e:/AIProject/frontend/app/applications/page.tsx

Application tracking page at /applications route.

Requirements:
- "use client", auth required

LAYOUT:

Header: "投递记录" with stats cards row:
- 总投递数, 今日投递, 成功数, 通过率 (percentage)

Filter bar: status dropdown, date range

Table/Card list (responsive):
- Desktop: table with columns — 岗位, 公司, 平台, 投递时间, 状态, 操作
- Mobile: cards
- Status badges (colored):
  - pending: gray, queued: blue, running: blue+pulse, success: green, failed: red, blocked: orange, cancelled: gray
- Each row: click to expand details (resume used, platform response, error message)
- Pagination

Stats section (collapsible, below header):
- Daily trend bar chart (simple CSS bars, no library)
- By platform pie breakdown (simple visual)

DATA:
- List: useQuery(["applications", filters])
- Stats: useQuery(["applications", "stats"])
- Update status: useMutation -> PATCH /api/v1/applications/{id}/status

STYLING:
- Data-dense but clean
- Status badges prominent
- Responsive table/cards
- Match app design

IMPORTANT: Import UI components and lucide-react icons.
`, { label: 'int-app-pages', phase: 'Frontend Pages' }),

  // Agent 15: Create layouts + Update nav
  () => agent(`
Make THREE changes:

1. CREATE e:/AIProject/frontend/app/messages/layout.tsx
   Simple breadcrumb layout: 首页 > 消息中心
   Pass children through.

2. CREATE e:/AIProject/frontend/app/interviews/layout.tsx
   Simple breadcrumb layout: 首页 > 面试日程
   Pass children through.

3. CREATE e:/AIProject/frontend/app/applications/layout.tsx
   Simple breadcrumb layout: 首页 > 投递记录
   Pass children through.

4. UPDATE e:/AIProject/frontend/app/layout.tsx
   Read first, then Edit to add nav links:
   - "💬 消息" → /messages
   - "📅 面试" → /interviews
   - "📊 投递" → /applications
   (alongside existing 简历, 岗位 links)

IMPORTANT: Read layout.tsx first before editing. Use Edit for targeted changes.
`, { label: 'frontend-layouts', phase: 'Frontend Pages' }),
])

log('Frontend Pages done: ' + frontendResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 6: Global Review
// ============================================================
phase('Global Review')

const reviewResult = await agent(`
你是一位资深全栈代码审查专家。请对 Phase 5 所有产出 + 整个项目的端到端可运行性进行最严格的审查。

## 审查策略

### 第一步：Phase 5 新增文件逐个审查
逐个 Read 以下所有文件：

ORM Models:
- application.py, message.py, interview.py (3个新模型)
- models/__init__.py (更新)
- user.py (新增relationships)

Backend Services:
- application_service.py
- auto_reply_service.py
- interview_service.py
- celery/tasks.py

Backend Routes:
- messages.py, interviews.py, applications.py (3个新路由)
- websocket.py (WebSocket端点)
- main.py (更新)

Extension:
- package.json, wxt.config.ts (配置)
- background.ts, content.ts (核心逻辑)
- popup/ (App.tsx, main.tsx, index.html)
- lib/messaging.ts, lib/platforms.ts

Frontend:
- messages/page.tsx
- interviews/page.tsx
- applications/page.tsx
- layout.tsx (更新)
- messages/interviews/applications layout.tsx

Migration:
- 004_add_applications_messages_interviews.py

### 第二步：关键交叉验证

1. ORM模型 vs Migration 一致性
   - application.py 字段 == 004 migration 列定义？
   - message.py 字段 == migration 列定义？
   - interview.py 字段 == migration 列定义？
   - 索引是否都匹配？

2. 类名一致性
   - models/__init__.py 导入的类名 == 各模型文件定义的类名？
   - Service 层 import 的模型类名是否正确？

3. 路由挂载验证
   - main.py 是否挂载了 messages/interviews/applications 三个新路由？
   - websocket 端点路径是否正确？
   - 所有路由 prefix 是否与前端api调用路径匹配？

4. 前后端API路径一致性
   - frontend api-client: http://localhost:8000/api/v1
   - messages: GET /api/v1/messages → backend /api/v1/messages
   - interviews: GET /api/v1/interviews → backend /api/v1/interviews
   - applications: GET /api/v1/applications → backend /api/v1/applications

5. 前端页面完整性
   - /messages, /interviews, /applications 页面是否都正确实现了？
   - 数据获取、加载态、空态、错误态、交互是否完整？

### 第三步：全局项目健康检查

1. Import 链完整性：所有 Phase 5 文件的 import 路径是否可解析？
2. 数据库关系：User模型新增的 relationships 是否双向匹配？
3. Alembic版本连续性：001→002→003→004
4. 是否有循环import风险？
5. __init__.py 导出是否完整？

### 第四步：端到端流程验证

流程 C — 扩展消息自动回复：
1. 用户登录 → 获取 JWT
2. 扩展连接 WebSocket → 发送 auth
3. 招聘平台收到新消息 → content script 检测
4. content → background → WebSocket → 后端
5. 后端 AutoReplyService 处理 → 返回回复
6. WebSocket → background → content → 填入并发送
7. 如检测到面试信息 → 自动创建 Interview 记录

流程 D — 投递管理：
1. 用户选择岗位 → POST /api/v1/applications (batch)
2. 查看投递列表 → GET /api/v1/applications
3. 查看投递统计 → GET /api/v1/applications/stats
4. 配置投递策略 → PUT /api/v1/applications/strategy

流程 E — 面试管理：
1. 手动添加面试 → POST /api/v1/interviews
2. 从消息提取面试 → POST /api/v1/interviews/extract/{message_id}
3. 查看面试日历 → GET /api/v1/interviews/calendar
4. 查看即将到来的面试 → GET /api/v1/interviews/upcoming

### 第五步：项目完整性总览

汇总整个项目（Phase 1-5）的:
- 总文件数
- ORM模型数
- API路由数
- 前端页面数
- WebSocket端点
- 扩展文件数
- 已知问题清单

## 输出格式

### ✅ 整体评价
### ❌ 严重Bug（文件+行号+问题+修复+严重程度）
### ⚠️ 集成断裂点（跨模块问题）
### 🔧 端到端验证报告（流程C/D/E表格）
### 📊 项目完整性总览
### 📋 Phase 5 完成度 + 项目总体完成度

## 修复规则
- 严重Bug → 立即Edit修复
- 集成断裂 → 立即Edit修复
- Major → 快速修复则Edit，否则列出
- Minor → 列出建议

CRITICAL: Read 所有新增/修改文件。确保项目可运行！
`, { label: 'global-review', phase: 'Global Review' })

log('=== Phase 5 全局审查完成 ===')
log(reviewResult)

return {
  dbModels: dbResults.filter(Boolean).length,
  services: serviceResults.filter(Boolean).length,
  routes: routeResults.filter(Boolean).length,
  extension: extResults.filter(Boolean).length,
  frontend: frontendResults.filter(Boolean).length,
  review: reviewResult ? 'completed' : 'skipped',
}

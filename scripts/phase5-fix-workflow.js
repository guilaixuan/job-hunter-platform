export const meta = {
  name: 'phase-5-critical-fixes',
  description: '修复Phase5: ORM-Migration对齐 + ApplicationService + WebSocket协议 + 扩展通信 + 全局核验',
  phases: [
    { title: 'Schema Fix', detail: '重写004 Migration对齐ORM + 修复ApplicationService列引用' },
    { title: 'Protocol Fix', detail: '统一WebSocket协议 + 扩展通信格式 + 前端枚举' },
    { title: 'Global Verify', detail: '全局核验: 功能检查 + 端到端验证 + 交叉协调' },
  ],
}

// ============================================================
// Phase 1: Schema & Service Fix — 协调修复数据库层+服务层
// ============================================================
phase('Schema Fix')

const schemaResults = await parallel([
  // Agent 1: 重写 004 Migration 对齐 ORM 模型
  () => agent(`
CRITICAL FIX: 重写 004 migration 使其与 ORM 模型完全一致。

STEP 1: 先读取以下文件了解 ORM 模型的精确定义：
- e:/AIProject/backend/src/infrastructure/database/models/application.py
- e:/AIProject/backend/src/infrastructure/database/models/message.py
- e:/AIProject/backend/src/infrastructure/database/models/interview.py

STEP 2: 重写 e:/AIProject/backend/alembic/versions/004_add_applications_messages_interviews.py

规则：migration 的每一列、每个类型、每个索引必须与 ORM 模型精确匹配。

applications 表 (对齐 application.py):
- id: UUID PK
- user_id: UUID FK users.id CASCADE
- job_id: UUID FK jobs.id CASCADE
- resume_id: UUID FK resumes.id SET NULL
- status: String(20) default 'pending'
- mode: String(20) default 'semi_auto'
- platform_response: Text nullable
- error_message: Text nullable
- retry_count: Integer default 0
- max_retries: Integer default 3
- applied_at: DateTime(tz=True) nullable
- created_at: DateTime(tz=True) not null
- updated_at: DateTime(tz=True) not null

messages 表 (对齐 message.py):
- id: UUID PK
- user_id: UUID FK users.id CASCADE
- platform: String(50) not null
- peer_id: String(200) not null
- peer_name: String(200) nullable
- direction: String(10) not null
- content: Text not null
- content_type: String(20) default 'text'
- is_auto_reply: Boolean default False
- ai_generated: Boolean default False
- rule_matched: String(100) nullable
- extracted_interview: JSON nullable
- is_read: Boolean default False
- timestamp: DateTime(tz=True) not null

interviews 表 (对齐 interview.py):
- id: UUID PK
- user_id: UUID FK users.id CASCADE
- application_id: UUID FK applications.id SET NULL
- job_title: String(300) not null
- company: String(300) not null
- interview_time: DateTime(tz=True) nullable
- format: String(20) default 'offline'
- link_or_address: Text nullable
- contact_person: String(100) nullable
- contact_phone: String(50) nullable
- notes: Text nullable
- status: String(20) default 'pending'
- source: String(20) default 'manual'
- source_message_id: UUID nullable
- created_at: DateTime(tz=True) not null
- updated_at: DateTime(tz=True) not null

索引：严格按照 ORM 模型中定义的每个 Index 创建。
保持 revision="004", down_revision="003"。
downgrade(): 删除 interviews, messages, applications。

Chinese comments。用 Edit 直接重写整个文件。
`, { label: 'fix-migration', phase: 'Schema Fix' }),

  // Agent 2: 修复 ApplicationService + routes 列引用
  () => agent(`
CRITICAL FIX: 修复 ApplicationService 和 applications 路由中对不存在列的引用。

STEP 1: 读取以下文件了解完整上下文：
- e:/AIProject/backend/src/application/services/application_service.py
- e:/AIProject/backend/src/api/routes/applications.py
- e:/AIProject/backend/src/infrastructure/database/models/application.py

STEP 2: 修复 application_service.py

需要修复的问题:
1. from_row 方法中移除对不存在列的引用: platform, match_score, submitted_at
   - 这些列在 ORM Application 模型中不存在
   - 用实际存在的列替代
2. get_strategy_config / update_strategy_config:
   - 不要用不存在的 user_preferences 表
   - 改为从 users 表的 preferences JSON 字段读写
   - UPDATE users SET preferences = ... WHERE id = ...
3. get_stats 中的统计查询:
   - 不要引用不存在的列
   - by_platform: application 表没有 platform 列，去掉这个维度或从 jobs 表 JOIN
   - daily_trend: 使用 created_at 统计
4. 确认所有 SQL 使用表名 "applications" (复数)
5. 移除未使用的常量 STATUS_SUBMITTED 等(如果与模型不一致)

STEP 3: 修复 routes/applications.py
1. _app_to_dict 函数：只引用 Application 模型实际存在的列
2. 注意 Application 没有 match_score 列（需要 JOIN jobs 才能获取，或者去掉这个字段）
3. 确保返回的字段在前端页面中都有使用

两个文件都必须: Chinese docstrings, structlog, 正确的 import 路径。

IMPORTANT: 先 Read 再 Edit，不要重写整个文件。
`, { label: 'fix-app-service', phase: 'Schema Fix' }),

  // Agent 3: 修复 user.py 关系 + models/__init__.py
  () => agent(`
COORDINATION FIX: 修复 User 模型关系 + models 导出，确保与 Agent 1 重写的 migration 一致。

STEP 1: 读取当前文件：
- e:/AIProject/backend/src/infrastructure/database/models/user.py
- e:/AIProject/backend/src/infrastructure/database/models/__init__.py

STEP 2: 修复 user.py
1. applications 关系：back_populates 必须与 application.py 中一致
   - application.py 中关系名为 "user"
   - user.py 中应为: applications = relationship("Application", back_populates="user", lazy="selectin")
2. messages 关系：message.py 中关系名为 "user"
   - user.py 中应为: messages = relationship("Message", back_populates="user", lazy="selectin")
3. interviews 关系：interview.py 中关系名为 "user"
   - user.py 中应为: interviews = relationship("Interview", back_populates="user", lazy="selectin")
4. 删除不存在的 received_messages 关系（如果有的话）
5. 确保所有 back_populates 双向匹配

STEP 3: 修复 models/__init__.py
1. 确认导入的类名正确（与各模型文件定义的类名一致）
2. 导出所有 7 个模型: UserModel(如果叫这个), ResumeModel, Job, AnalysisReport, Application, Message, Interview
   - 注意: 各文件中类名可能不一致，以实际文件中的 class 名为准
3. 确保 import * 能注册所有模型到 Base.metadata

IMPORTANT: 读取各模型文件的类名再修改 __init__.py，不要假设类名！
`, { label: 'fix-user-models', phase: 'Schema Fix' }),
])

log('Schema Fix done: ' + schemaResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 2: Protocol Fix — 统一通信协议
// ============================================================
phase('Protocol Fix')

const protocolResults = await parallel([
  // Agent 4: 统一 WebSocket 协议 (后端 + 扩展 background)
  () => agent(`
CRITICAL FIX: 统一后端 WebSocket 和扩展 Background 之间的通信协议。

STEP 1: 读取两个文件了解当前协议定义：
- e:/AIProject/backend/src/api/websocket.py
- e:/AIProject/extension/entrypoints/background.ts

STEP 2: 定义统一协议 (两个文件必须严格遵守)：

Client -> Server 消息:
{
  "type": "auth",
  "token": "jwt_string"
}
{
  "type": "heartbeat"
}
{
  "type": "incoming_message",
  "platform": "boss",
  "peer_id": "chat_123",
  "peer_name": "张经理",
  "content": "你好",
  "timestamp": "2024-01-01T00:00:00Z"
}
{
  "type": "apply_result",
  "application_id": "uuid",
  "status": "success",
  "platform_response": "..."
}

Server -> Client 消息:
{
  "type": "auth_ok",
  "user_id": "uuid"
}
{
  "type": "reply",
  "platform": "boss",
  "peer_id": "chat_123",
  "reply_text": "您好！",
  "ai_generated": true
}
{
  "type": "apply_command",
  "application_id": "uuid",
  "platform": "boss",
  "job_url": "https://...",
  "resume_id": "uuid"
}
{
  "type": "error",
  "message": "..."
}

STEP 3: 修改 backend/src/api/websocket.py
- 消息处理器匹配以上协议
- auth 消息中 token 在顶层
- incoming_message 处理调用 AutoReplyService
- 返回 reply 消息时的字段名对齐

STEP 4: 修改 extension/entrypoints/background.ts
- WebSocket 消息发送/接收匹配以上协议
- auth: token 在顶层
- heartbeat: type="heartbeat" (不是 "ping")
- 收到 reply 消息时正确转发到 content script
- 收到 apply_command 时正确执行

IMPORTANT: 两个文件必须同时修改，协议必须完全一致。
先 Read 两个文件，再逐文件 Edit。不要重写整个文件。
`, { label: 'fix-ws-protocol', phase: 'Protocol Fix' }),

  // Agent 5: 修复 Content Script + Extension 配置 + 前端枚举
  () => agent(`
COORDINATION FIX: 修复扩展 Content Script、扩展配置、前端状态枚举。

STEP 1: 读取以下文件：
- e:/AIProject/extension/entrypoints/content.ts
- e:/AIProject/extension/lib/messaging.ts
- e:/AIProject/extension/wxt.config.ts
- e:/AIProject/frontend/app/interviews/page.tsx

STEP 2: 修复 content.ts
1. handleNewMessage 发送的消息格式对齐 background.ts 期望的格式:
   - 使用统一协议字段名: platform, peer_id, peer_name, content, timestamp
2. 收到 auto_reply 时正确填充回复:
   - 查找聊天输入框（平台特定选择器）
   - 填入 reply_text
   - 点击发送按钮

STEP 3: 修复 wxt.config.ts
1. action.default_popup 路径加上 entrypoints/ 前缀:
   "entrypoints/popup/index.html"
2. content_scripts 中 js 也加上 entrypoints/ 前缀:
   "entrypoints/content.ts"

STEP 4: 修复 frontend/app/interviews/page.tsx
1. Interview 接口的 status 类型补全为:
   "pending" | "confirmed" | "arranged" | "completed" | "cancelled" | "rescheduled"
2. 对应每个 status 的 Badge 颜色和文字:
   - pending: gray / 待确认
   - confirmed: blue / 已确认
   - arranged: indigo / 已安排
   - completed: green / 已完成
   - cancelled: red / 已取消
   - rescheduled: amber / 已改期

STEP 5: 修复 frontend/app/applications/page.tsx
1. Application 接口的 status 类型补全为:
   "pending" | "queued" | "running" | "success" | "failed" | "blocked" | "cancelled"
2. 对应每个 status 的 Badge

IMPORTANT: 先 Read 再 Edit。扩展文件用 TypeScript，前端文件用 TypeScript。
`, { label: 'fix-ext-frontend', phase: 'Protocol Fix' }),
])

log('Protocol Fix done: ' + protocolResults.filter(Boolean).length + ' agents')

// ============================================================
// Phase 3: Global Verification — 全面核验
// ============================================================
phase('Global Verify')

const verifyResult = await agent(`
你是项目首席架构师和质量保证专家。Phase 5 的 5 个修复 Agent 已完成修改，请进行全面的功能检查和全局核验。

## 核验策略：先功能后全局

### 第一步：功能检查 — 逐项验证修复效果

检查每个修复是否正确生效：

1. Migration 004 核验:
   - 读取 e:/AIProject/backend/alembic/versions/004_add_applications_messages_interviews.py
   - 逐列对比与对应的 ORM 模型文件是否一致
   - 检查: applications 表是否有 mode, platform_response, error_message, retry_count, max_retries 列？
   - 检查: messages 表是否有 platform, peer_id, peer_name, direction, is_auto_reply 等列？
   - 检查: interviews 表是否有 job_title, company, interview_time, format, link_or_address 等列？
   - 索引是否都创建了？

2. ApplicationService 列引用核验:
   - 读取 application_service.py
   - 确认 from_row 不再引用 platform, match_score, submitted_at
   - 确认 get_strategy_config/update_strategy_config 使用 users.preferences JSON 字段
   - 确认所有 SQL 表名为 "applications" (复数)

3. User 模型关系核验:
   - 读取 user.py
   - 确认 applications/messages/interviews 的 back_populates 值与子模型中一致
   - 读取 application.py, message.py, interview.py 确认 relationship 名称为 "user"
   - 确认双向匹配

4. models/__init__.py 核验:
   - 确认正确导出了所有 7 个模型
   - 确认类名与各文件定义一致

5. WebSocket 协议核验:
   - 读取 websocket.py 和 background.ts
   - 逐项对比消息类型和字段名是否一致
   - auth: token 是否在顶层？
   - heartbeat: 类型名是否是 "heartbeat"？
   - incoming_message: 字段名 peer_id, peer_name, content, timestamp？
   - reply: 字段名 reply_text？
   - apply_command: 字段名 job_url？

6. Content Script 核验:
   - 读取 content.ts
   - 消息发送格式是否对齐 background.ts？

7. 前端枚举核验:
   - 读取 interviews/page.tsx，status 类型是否有 6 个值？
   - 读取 applications/page.tsx，status 类型是否有 7 个值？

### 第二步：全局交叉验证

验证整个项目 (Phase 1-5) 的集成一致性：

A. 路由完整性：
   - main.py 挂载了哪些路由？列出所有 router include
   - 是否有重复 prefix？
   - 所有 import 路径是否正确？

B. 数据库完整性：
   - 4 个 Alembic migration 的 down_revision 链是否连续？
   - 所有 ORM 模型是否都注册到 Base.metadata（通过 models/__init__.py import）？

C. 前端路由完整性：
   - 列出所有前端页面及其对应的后端 API 端点
   - 确认每个页面的 API 调用路径正确（没有 /v1/ 双前缀）

D. Import 链完整性：
   - 从 main.py 出发，追踪每个 router 的 import 链
   - 确认没有循环 import
   - 确认所有引用的类名、函数名存在

### 第三步：端到端流程验证

流程 1 — 投递管理:
1. POST /api/v1/applications → ApplicationService → applications 表
2. GET /api/v1/applications → 列表返回
3. GET /api/v1/applications/stats → 统计
4. PUT /api/v1/applications/strategy → 策略配置
验证: 每个步骤涉及的文件和方法调用

流程 2 — 消息自动回复:
1. WebSocket 连接 → auth 认证
2. 收到 incoming_message → AutoReplyService.process_incoming_message()
3. 规则匹配 → 返回 reply
4. DB 存储到 messages 表
验证: 协议对齐、方法签名正确

流程 3 — 面试管理:
1. POST /api/v1/interviews → interviews 表
2. GET /api/v1/interviews → 列表
3. GET /api/v1/interviews/calendar → 日历
4. PATCH /api/v1/interviews/{id} → 状态更新
验证: 字段对齐、枚举完整

## 输出格式

### ✅ 功能检查结果
每个检查项的通过/失败状态

### ❌ 仍存在的问题
文件路径 + 具体问题 + 严重程度
如有问题，立即用 Edit 修复

### 🔧 端到端验证
每个流程的验证结果表

### 📊 全局项目健康度
- 总文件数
- 已知问题数 (已修复/剩余)
- 项目可启动？
- 哪些功能可直接使用？

## 修复规则（严格执行）
- 发现任何剩余问题 → 立即 Edit 修复
- 修复后再次验证确认
- 目的是让项目达到可启动、核心流程可跑通的状态

CRITICAL: 逐一核验，不跳过任何检查项！修到没问题为止！
`, { label: 'global-verify', phase: 'Global Verify' })

log('=== 全局核验完成 ===')
log(verifyResult)

return {
  schemaFix: schemaResults.filter(Boolean).length,
  protocolFix: protocolResults.filter(Boolean).length,
  verify: verifyResult ? 'completed' : 'skipped',
}

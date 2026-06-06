# Job Hunter Platform v3.0 — 人工配置与运行环境清单

> 本文档覆盖项目所有需要人工关注的配置点、可修改项和环境准备说明。
> 
> **最后更新：** 2026-06-06
> **项目版本：** v3.0（基于整洁架构 + FastAPI + Next.js + WXT）

---

## 目录
1. [运行环境准备](#1-运行环境准备)
2. [后端配置项（.env / config.py）](#2-后端配置项-env--configpy)
3. [AI 提示词（4 个可编辑模板）](#3-ai-提示词-4-个可编辑模板)
4. [自动回复规则表](#4-自动回复规则表)
5. [投递策略参数](#5-投递策略参数)
6. [爬虫配置](#6-爬虫配置)
7. [浏览器扩展配置](#7-浏览器扩展配置)
8. [前端配置](#8-前端配置)
9. [认证与安全](#9-认证与安全)
10. [数据库与缓存参数](#10-数据库与缓存参数)
11. [数据库迁移版本链](#11-数据库迁移版本链)
12. [命名规范与约定](#12-命名规范与约定)

---

## 1. 运行环境准备

### 1.1 系统依赖

| 依赖 | 版本要求 | 用途 |
|------|---------|------|
| Python | ≥ 3.12 | 后端运行时 |
| Node.js | ≥ 18 | 前端 + 扩展构建 |
| pnpm | ≥ 8 | Node.js 包管理器 |
| Docker & Docker Compose | 最新稳定版 | 本地基础设施 |
| PostgreSQL | 16（Docker 自动） | 主数据库 |
| Redis | 7（Docker 自动） | 缓存 + 消息队列 |
| MinIO | latest（Docker 自动） | 对象存储 |

### 1.2 Docker 基础设施启动

```bash
cd docker
docker compose -f docker-compose.yml up -d
```

这将启动三个服务：PostgreSQL 16 + pgvector、Redis 7、MinIO。

#### 🔧 **可修改配置项** → [docker/docker-compose.yml](docker/docker-compose.yml)

| 配置项 | 默认值 | 位置（行号） | 说明 |
|-------|--------|-------------|------|
| `POSTGRES_DB` | `job_hunter` | L18 | 数据库名 |
| `POSTGRES_USER` | `hunter` | L19 | 数据库用户 |
| `POSTGRES_PASSWORD` | `hunter123` | L20 | 数据库密码 ⚠️ 生产环境请修改 |
| PostgreSQL 端口映射 | `5432:5432` | L22 | 宿主机端口映射 |
| Redis 端口映射 | `6379:6379` | L47 | |
| MinIO 管理端口 | `9001:9001` | L71 | Web 控制台 |
| MinIO 用户 | `minioadmin` | L67 | |
| MinIO 密码 | `minioadmin123` | L68 | ⚠️ 生产环境请修改 |
| 网络名 | `job-hunter-net` | L98 | 容器间通信网络 |

### 1.3 后端 Python 依赖安装

```bash
cd backend
pip install -r requirements.txt
# 或使用 uv（推荐）
uv pip install -r requirements.txt
```

**依赖文件：** [backend/requirements.txt](backend/requirements.txt)

---

## 2. 后端配置项（.env / config.py）

需要从项目根目录创建 `backend/.env` 文件（**必须**），也可以设置系统环境变量。

#### 🔧 **可修改配置项** → [backend/src/config.py](backend/src/config.py)

| 环境变量名 | 默认值 | 行号 | 说明 | 必须修改？ |
|-----------|--------|------|------|-----------|
| `DATABASE_URL` | `postgresql+asyncpg://hunter:hunter123@localhost:5432/job_hunter` | L16 | 数据库连接串，与 docker-compose 中密码对应 | 密码需匹配 |
| `REDIS_URL` | `redis://localhost:6379/0` | L18 | Redis 连接地址 | 默认即可 |
| `JWT_SECRET_KEY` | `change-me-to-a-random-secret` | L21 | **JWT 签名密钥** | 🔴 **必改** |
| `JWT_ALGORITHM` | `HS256` | L22 | 签名算法 | 通常不动 |
| `JWT_EXPIRE_MINUTES` | `1440`（24h） | L23 | Token 过期时间 | 可调 |
| `DEEPSEEK_API_KEY` | `sk-your-key-here` | L26 | **DeepSeek API Key** | 🔴 **必改** |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | L27 | API 地址，可换其他兼容 API | 可选改 |
| `MINIO_ENDPOINT` | `localhost:9000` | L30 | MinIO 地址 | 默认即可 |
| `MINIO_ACCESS_KEY` | `minioadmin` | L31 | MinIO 访问密钥 | 与 docker-compose 一致 |
| `MINIO_SECRET_KEY` | `minioadmin123` | L32 | MinIO 密钥 | ⚠️ 生产改 |
| `MINIO_BUCKET` | `resumes` | L33 | 简历存储桶名 | 可选改 |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | L36 | 允许跨域的前端域名 | **部署时必须改** |
| `APP_DEBUG` | `True` | L11 | 是否开启调试模式（SQL 日志等） | **生产改为 False** |
| `APP_PORT` | `8000` | L12 | FastAPI 监听端口 | 可选改 |

**示例 `.env` 文件：**

```env
# ==========================================
# Job Hunter Backend — 环境变量配置
# ==========================================

# 数据库
DATABASE_URL=postgresql+asyncpg://hunter:hunter123@localhost:5432/job_hunter

# Redis
REDIS_URL=redis://localhost:6379/0

# JWT 认证（请修改为随机密钥！）
JWT_SECRET_KEY=your-random-secret-here-change-this
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# DeepSeek AI（请填入你的 API Key）
DEEPSEEK_API_KEY=sk-your-real-key-here
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

# MinIO 存储
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin123
MINIO_BUCKET=resumes

# CORS 允许的前端域名
CORS_ORIGINS=["http://localhost:3000"]

# 调试模式（生产环境请关闭）
APP_DEBUG=True
APP_ENV=development
```

### 数据库连接池参数

#### 🔧 **可修改配置项** → [backend/src/infrastructure/database/session.py](backend/src/infrastructure/database/session.py)

| 参数 | 默认值 | 行号 | 说明 |
|------|--------|------|------|
| `pool_size` | `20` | L64 | 连接池大小，并发高可调到 50+ |
| `max_overflow` | `10` | L65 | 超过 pool_size 时额外创建的连接数 |
| `pool_pre_ping` | `True` | L66 | 使用前 ping 检测连接有效性 |
| `echo` | `settings.app_debug` | L63 | 打印 SQL 日志，调试用 |

---

## 3. AI 提示词（4 个可编辑模板）

所有提示词集中在一个文件，**可直接手工编辑修改人设、规则和输出格式**。

### 3.1 简历优化提示词

#### 🔧 **可修改配置项** → [backend/src/infrastructure/ai/prompts.py:13-104](backend/src/infrastructure/ai/prompts.py#L13-L104)
**变量名：** `RESUME_OPTIMIZE_PROMPT`

| 可修改内容 | 行号范围 | 说明 |
|-----------|---------|------|
| **AI 人设** | L14-16 | 可改成"资深简历顾问"或"某行业 HR" |
| **岗位变量占位符** | L22-35 | `{resume_json}`, `{job_title}`, `{company}` 等模板变量 |
| **优化规则（6条）** | L37-48 | 技能匹配、量化成果、ATS 关键词等，可增删规则 |
| **输出 JSON 结构** | L50-103 | 可增减字段（如加个 `cover_letter`） |

### 3.2 岗位匹配分析提示词

#### 🔧 **可修改配置项** → [backend/src/infrastructure/ai/prompts.py:111-177](backend/src/infrastructure/ai/prompts.py#L111-L177)
**变量名：** `JOB_MATCH_PROMPT`

| 可修改内容 | 行号范围 | 说明 |
|-----------|---------|------|
| **AI 人设** | L112-114 | 可改成"某行业资深面试官" |
| **评估维度（5个）** | L131-136 | 硬技能、经验、学历、软技能、潜力，可增减维度权重 |
| **评分阈值** | L171-177 | `match_score ≥ 60` 算匹配，可调整 |
| **输出 JSON 结构** | L142-168 | 优劣势数量、学习路径详细程度都可改 |

### 3.3 自动聊天回复提示词

#### 🔧 **可修改配置项** → [backend/src/infrastructure/ai/prompts.py:184-239](backend/src/infrastructure/ai/prompts.py#L184-L239)
**变量名：** `CHAT_REPLY_PROMPT`

| 可修改内容 | 行号范围 | 说明 |
|-----------|---------|------|
| **身份设定** | L186-192 | ⚠️ **最需要改**：毕业年份、专业方向、个人风格 |
| **模板变量占位符** | L196-207 | chat_history, new_message, resume_summary, job_info |
| **回复规则（6条）** | L209-216 | 隐私保护、承诺尺度、语气风格，可增删 |
| **输出 JSON 结构** | L220-231 | `reply_text` + `extracted_info` 字段 |
| **常见场景示例** | L235-239 | 可扩展更多 HR 对话场景 |

> 💡 **建议**：把你的简历摘要和求职风格写进人设部分，AI 回复会更贴切

### 3.4 面试信息提取提示词

#### 🔧 **可修改配置项** → [backend/src/infrastructure/ai/prompts.py:245-290](backend/src/infrastructure/ai/prompts.py#L245-L290)
**变量名：** `INTERVIEW_EXTRACT_PROMPT`

| 可修改内容 | 行号范围 | 说明 |
|-----------|---------|------|
| **提取规则（8条）** | L253-267 | 时间格式、形式判断关键词、公司名提取规则 |
| **输出 JSON 结构** | L274-283 | has_interview, interview_time, format 等 7 个字段 |
| **注意事项** | L285-289 | 时间推算规则、是否允许编造信息 |

---

## 4. 自动回复规则表

AI 调用成本优化的核心——规则匹配命中时不调 AI，直接返回预制文字。

### 4.1 第一层：简单问题匹配器

#### 🔧 **可修改配置项** → [backend/src/infrastructure/ai/cost_control.py:32-47](backend/src/infrastructure/ai/cost_control.py#L32-L47)
**变量名：** `SIMPLE_QUESTION_PATTERNS`（字典）

这是一个**正则 → 回复**的映射字典，可以随意增删条目：

```python
# 当前规则（你可以增删改）
"^你好[!！。.]?$"          → "你好！我是 AI 助手，有什么可以帮您？"
"^什么时候到岗"            → "您好，到岗时间可以协商..."
"^发个简历"                → "好的，请稍等..."
"^期望薪资"                → "期望薪资可以根据岗位要求和面试情况具体协商。"
"^你是谁[?？]?$"           → "我是 AI 求职助手..."
"^(谢谢|感谢|多谢)[!！。.]?$"   → "不客气，随时为您服务！"
"^(再见|拜拜|bye|88)[!！。.]?$" → "再见，祝您求职顺利！"
```

> 💡 匹配成功的消息**完全不消耗 DeepSeek API 额度**

#### 🔧 **可修改配置项** → 内存缓存大小（同文件 L60 & L128）

| 参数 | 默认值 | 行号 | 说明 |
|------|--------|------|------|
| `memory_cache_size` | `1000` | L60（构造函数参数） | AI 结果的内存 LRU 缓存条数 |
| `REDIS_TTL_SECONDS` | `259200`（72h） | L127 | Redis 缓存过期时间 |

### 4.2 第二层：回复规则引擎

#### 🔧 **可修改配置项** → [backend/src/application/services/auto_reply_service.py:97-107](backend/src/application/services/auto_reply_service.py#L97-L107)
**类：** `ReplyRuleEngine.__init__`，`self.rules` 列表

每个规则是 `(正则模式, 回复文字, 是否需要简历)` 三元组：

```python
self.rules = [
    (r"你好|您好|hello|hi",                  "您好！感谢您的关注，我是应届毕业生...", False),
    (r"什么时候.*到岗|入职时间|到岗时间",        "我可以在毕业后尽快到岗...",           False),
    (r"期望薪资|薪资要求|期望.*工资",           "我对薪资持开放态度...",                False),
    (r"发.*简历|看看.*简历|提供.*简历",          "好的，我马上发给您我的最新简历！",       True),   # ← True=会发简历
    (r"面试|面聊|沟通一下",                    "好的，请问您方便什么时间？",             False),
    (r"实习|做过.*项目|有没有.*经验",           "有的，我在大学期间参与过相关项目和实习...", False),
    (r"谢谢|感谢|好的",                       "不客气！期待进一步沟通。",               False),
]
```

> 💡 `True` 标记的规则命中后，系统会自动拼接简历链接到回复中
> 💡 这个列表还可以通过 API `/api/v1/messages/auto-reply-rules` 动态增删

---

## 5. 投递策略参数

控制自动投递的行为模式、频率、风控。

### 5.1 ApplyStrategy 策略类

#### 🔧 **可修改配置项** → [backend/src/application/services/application_service.py:111-119](backend/src/application/services/application_service.py#L111-L119)
**类：** `ApplyStrategy.__init__`

| 参数 | 默认值 | 说明 | 推荐值 |
|------|--------|------|--------|
| `daily_limit` | `20` 次/天 | 每日最大投递数 | Boss 直聘建议 5-10 |
| `match_threshold` | `70` 分 | 低于此匹配分不投 | 60-80 之间 |
| `time_window_start` | `8` 点 | 投递开始时间 | 工作日建议 9 点 |
| `time_window_end` | `22` 点 | 投递结束时间 | 建议 18-20 点 |
| `platform_delay_min` | `30` 秒 | 平台间投递最小间隔 | 60 秒以上更安全 |
| `platform_delay_max` | `120` 秒 | 平台间投递最大间隔 | 300 秒更安全 |
| `enabled_platforms` | `[]`（空列表） | 启用的平台白名单 | 填 `["boss", "zhilian"]` |
| `mode` | `"semi_auto"` | 投递模式 | 推荐 `semi_auto`：`auto`=全自动, `manual`=仅提醒 |

> 💡 这些值也可以通过前端"设置"页面覆盖（存入 user.preferences）

### 5.2 投递状态状态机

#### 🔧 **可修改配置项** → [backend/src/application/services/application_service.py:29-39](backend/src/application/services/application_service.py#L29-L39)

```python
# 状态常量 — 定义了投递的完整生命周期
STATUS_PENDING  → STATUS_QUEUED → STATUS_RUNNING → STATUS_SUCCESS / STATUS_FAILED / STATUS_BLOCKED / STATUS_CANCELLED
```

---

## 6. 爬虫配置

### 6.1 BaseSpider 通用配置

#### 🔧 **可修改配置项** → [backend/src/infrastructure/spiders/base.py](backend/src/infrastructure/spiders/base.py)

| 配置 | 行号 | 默认值 | 说明 |
|------|------|--------|------|
| `USER_AGENTS` 指纹池 | L30-43 | 4 个常见 Chrome/Edge UA | **可增删**：越多指纹越多样 |
| `VIEWPORTS` 视口池 | L47-53 | 5 种分辨率（1366~1920） | **可增删**：模拟不同显示器 |
| `ANTI_DETECTION_SCRIPT` | L56-90 | 注入页面的 JS | ⚠️ **可修改**：覆盖 webdriver/chrome/plugins 等属性 |
| `COOKIES_DIR` | L27 | `spiders/cookies/` | Cookie 存储目录 |
| `MAX_RETRIES` | L93 | `3` | 页面导航/点击重试次数 |
| `RETRY_BASE_DELAY` | L94 | `1.0` 秒 | 重试初始等待 |
| `RETRY_BACKOFF_FACTOR` | L95 | `2.0` | 重试指数退避倍数 |

> 💡 `ANTI_DETECTION_SCRIPT` 是注入页面的第一个 JS，可以加更多反检测代码，比如修改 `navigator.hardwareConcurrency`、`WebGL` 等

### 6.2 Boss直聘专属配置

#### 🔧 **可修改配置项** → [backend/src/infrastructure/spiders/boss.py](backend/src/infrastructure/spiders/boss.py)

| 配置 | 行号 | 说明 |
|------|------|------|
| CSS 选择器 `SELECTORS` | L88-102 | ⚠️ **平台改版时需要更新** |
| 城市编码 `_CITY_CODE_MAP` | L54-82 | 支持 25 个城市，可扩充 |
| UA 列表 `_USER_AGENTS` | L35-48 | Boss 专用 UA（3 个）|
| 视口列表 `_get_viewport()` | L1005-1011 | 4 种分辨率 |

### 6.3 智联招聘专属配置

#### 🔧 **可修改配置项** → [backend/src/infrastructure/spiders/zhilian.py](backend/src/infrastructure/spiders/zhilian.py)

| 配置 | 行号 | 说明 |
|------|------|------|
| 城市编码 `ZHILIAN_CITY_MAP` | L24+ | 智联城市编码，可扩充 |

### 6.4 爬虫注册表

#### 🔧 **可修改配置项** → [backend/src/infrastructure/spiders/__init__.py:20-23](backend/src/infrastructure/spiders/__init__.py#L20-L23)

```python
SPIDER_REGISTRY = {
    "boss": BossSpider,       # Boss 直聘
    "zhilian": ZhilianSpider, # 智联招聘
}
```
> 💡 添加新招聘平台时，在这里注册新的 Spider 类

### 6.5 数据清洗管道

#### 🔧 **可修改配置项** → [backend/src/infrastructure/pipeline/cleaner.py](backend/src/infrastructure/pipeline/cleaner.py)

| 配置 | 行号 | 说明 |
|------|------|------|
| 薪资单位映射 `_UNIT_MULTIPLIERS` | L49+ | 中文"万/千"到数字的倍数 |

### 6.6 向量化配置

#### 🔧 **可修改配置项** → [backend/src/infrastructure/pipeline/vectorizer.py](backend/src/infrastructure/pipeline/vectorizer.py)

| 配置 | 行号 | 默认值 | 说明 |
|------|------|--------|------|
| `EMBEDDING_DIM` | L61 | `1536` | 嵌入向量维度 |
| `EMBEDDINGS_MODEL` | L65 | `deepseek-embedding` | DeepSeek 嵌入模型名 |
| `_JOB_TEXT_FIELDS` | L74-80 | 6 个字段 | 向量化的字段组合，可增删 |
| `_FALLBACK_VOCAB_SIZE` | L68 | `10000` | 降级 TF-IDF 词汇表大小 |

---

## 7. 浏览器扩展配置

### 7.1 WebSocket 连接与重连

#### 🔧 **可修改配置项** → [extension/entrypoints/background.ts](extension/entrypoints/background.ts)

| 参数 | 行号 | 默认值 | 说明 |
|------|------|--------|------|
| `DEFAULT_WS_URL` | L35 | `ws://localhost:8000/ws` | **后端 WebSocket 地址**（部署必改）|
| `RECONNECT_BASE_MS` | L38 | `1000`（秒） | 重连初始间隔 |
| `RECONNECT_MAX_MS` | L39 | `30000`（30 秒） | 重连最大间隔 |
| `HEARTBEAT_INTERVAL_S` | L42 | `25` 秒 | 扩展心跳频率 |
| `HEALTH_CHECK_MINUTES` | L48 | `1` 分钟 | 扩展健康检查频率 |

### 7.2 扩展权限域名

#### 🔧 **可修改配置项** → [extension/wxt.config.ts:18-24](extension/wxt.config.ts#L18-L24)

```typescript
host_permissions: [
  "*://*.zhipin.com/*",   // Boss直聘
  "*://*.zhaopin.com/*",  // 智联招聘
  "*://*.51job.com/*",    // 前程无忧
  "*://*.lagou.com/*",    // 拉勾
  "*://*.shixiseng.com/*",// 实习僧
  "*://localhost/*",      // 本地开发
]
```
> 💡 增加新的招聘平台时，加域名 + 更新 content.ts 中的 `PLATFORM_CONFIG`

### 7.3 Content Script 平台选择器

#### 🔧 **可修改配置项** → [extension/entrypoints/content.ts:59-153](extension/entrypoints/content.ts#L59-L153)
**字典：** `PLATFORM_CONFIG`

每个平台配置 6 项：
```typescript
{
  hostPatterns: string[],         // URL 匹配规则
  messageSelectors: string[],     // 消息元素的 CSS 选择器 ⚠️ 平台改版最常改
  chatInputSelector: string,      // 聊天输入框选择器
  sendButtonSelector: string,     // 发送按钮选择器
  applyButtonSelectors: string[], // 投递按钮选择器
  confirmSelectors: string[],     // 确认对话框选择器
}
```

> ⚠️ **招聘平台改版时，这是最需要更新的地方**。选择器不对会导致消息监听不到或投递失败

### 7.4 扩展消息协议

#### 🔧 **可修改配置项** → [extension/lib/messaging.ts](extension/lib/messaging.ts)

定义了 `MessageType` 枚举（L13-69）和消息载荷接口（L76-141），如果修改了后端 WebSocket 协议，需要同步修改。

### 7.5 平台检测

#### 🔧 **可修改配置项** → [extension/lib/platforms.ts](extension/lib/platforms.ts)

```
PlatformConfig 接口：name, domain, selectors（chatContainer, messageItem, inputBox, 等）
```
> 新增平台时在此配置域名 + 所有 DOM 选择器

---

## 8. 前端配置

### 8.1 API 客户端

#### 🔧 **可修改配置项** → [frontend/lib/api-client.ts](frontend/lib/api-client.ts)

| 配置 | 默认值 | 说明 |
|------|--------|------|
| `baseURL` | `http://localhost:8000/api/v1` | **部署到生产需改为实际域名** |
| `timeout` | 未设置 | 可添加请求超时 |

### 8.2 前端页面路由

#### 🔧 **可修改配置项** → [frontend/app/](frontend/app/)

当前页面：
- `/` — 仪表盘
- `/resumes` — 简历管理
- `/jobs` — 岗位搜索
- `/messages` — 消息中心
- `/interviews` — 面试日程
- `/applications` — 投递记录

---

## 9. 认证与安全

### 9.1 JWT 认证

#### 🔧 **可修改配置项** → [backend/src/api/deps/auth.py](backend/src/api/deps/auth.py)

| 配置 | 行号 | 默认 | 说明 |
|------|------|------|------|
| bcrypt 哈希方案 | L22 | `["bcrypt"]` | 可改其他算法 |
| Token 发放端点 | L27 | `/api/v1/auth/login` | OAuth2 登录路径 |

> JWT secret 和过期时间配置在第 2 节的 `.env` 中

---

## 10. 数据库与缓存参数

### 10.1 Redis 客户端

#### 🔧 **可修改配置项** → [backend/src/infrastructure/cache/redis_client.py](backend/src/infrastructure/cache/redis_client.py)

| 参数 | 行号 | 默认值 | 说明 |
|------|------|--------|------|
| 默认 SET TTL | L157 | `259200`（72h） | `set()` 方法默认过期时间 |
| `decode_responses` | L95 | `True` | 自动解码字节串 |

### 10.2 Celery 任务队列

#### 🔧 **可修改配置项** → [backend/src/infrastructure/celery/tasks.py](backend/src/infrastructure/celery/tasks.py)

| 参数 | 行号 | 默认值 | 说明 |
|------|------|--------|------|
| `broker` / `backend` | L22-23 | `settings.redis_url` | 队列和结果均基于 Redis |
| `task_acks_late` | L35 | `True` | 任务失败后 worker 可重试 |
| `worker_prefetch_multiplier` | L36 | `1` | 每次只预取 1 个任务 |

### 10.3 仪表盘统计窗口

#### 🔧 **可修改配置项** → [backend/src/application/services/dashboard_service.py](backend/src/application/services/dashboard_service.py)

| 参数 | 行号 | 默认值 | 说明 |
|------|------|--------|------|
| `_TREND_WINDOW_DAYS` | L33 | `7` 天 | 匹配趋势分析的时间窗口 |
| `_PENDING_APPLICATION_STATUSES` | L37-41 | `{pending, queued, running}` | 哪些状态算"投递进行中" |
| `_PENDING_INTERVIEW_STATUSES` | L44-47 | `{pending, confirmed, arranged}` | 哪些状态算"面试待处理" |

---

## 11. 数据库迁移版本链

**目录：** [backend/alembic/versions/](backend/alembic/versions/)

```
001_initial_users_resumes.py         → 用户 + 简历表
002_add_jobs_table.py                → 岗位表（含 pgvector 向量字段）
003_add_analysis_reports.py          → 分析报告表
004_add_applications_messages_interviews.py → 投递 + 消息 + 面试表
005_add_platform_accounts.py         → 平台账号绑定表
```

**迁移命令：**
```bash
# 升级到最新版本
alembic upgrade head

# 生成新迁移
alembic revision --autogenerate -m "描述"

# 回退一步
alembic downgrade -1
```

> **迁移配置文件：** [backend/alembic/env.py](backend/alembic/env.py)
> 使用 `settings.database_url` 作为连接串，继承 `.env` 配置

---

## 12. 命名规范与约定

| 项目 | 规范 | 说明 |
|------|------|------|
| 数据库表名 | `snake_case`（如 `users`, `analysis_reports`） | |
| 数据库字段/索引 | `snake_case`，索引名 `idx_表名_字段名` | |
| Python 变量/函数 | `snake_case` | |
| Python 类名 | `PascalCase` | |
| Python 文件名 | `snake_case` | |
| API 路由前缀 | `/api/v1` | |
| API 统一响应格式 | `{ code: 200, data: {}, message: "" }` | |
| 密码存储 | bcrypt（cost=10） | |
| 图片资源 | `frontend/public/images/` | |
| Favicon | `frontend/public/favicon.ico` | |

---

## 快速参考：部署前必须修改的项（按优先级）

| 优先级 | 配置项 | 文件位置 | 操作 |
|--------|--------|---------|------|
| 🔴 **必改** | `JWT_SECRET_KEY` | `backend/.env` → `config.py:21` | 生成随机密钥 |
| 🔴 **必改** | `DEEPSEEK_API_KEY` | `backend/.env` → `config.py:26` | 填入你的 DeepSeek Key |
| 🔴 **必改** | 创建 `.env` 文件 | `backend/.env` | 从上方示例复制 |
| 🔴 **必改** | PostgreSQL 密码 | 确保 `.env` 与 `docker-compose.yml` 一致 | |
| 🟡 **建议改** | 聊天提示词人设（毕业年份、方向） | `prompts.py:186-192` | 改成你的实际情况 |
| 🟡 **建议改** | 投递策略 daily_limit / mode | `application_service.py:111-119` | 按需调整 |
| 🟡 **建议改** | 扩展 WS 地址（部署时） | `background.ts:35` | 改为生产域名 |
| 🟡 **建议改** | 前端 API baseURL（部署时） | `api-client.ts` | 改为生产域名 |
| 🟡 **建议改** | CORS_ORIGINS（部署时） | `config.py:36` | 改为前端域名 |
| 🟡 **建议改** | APP_DEBUG（部署时） | `config.py:11` | 改为 False |
| 🟢 **按需改** | 4 个 AI 提示词内容 | `prompts.py` | 自定义人设和输出 |
| 🟢 **按需改** | 简单问题正则规则 | `cost_control.py:32-47` | 增删不调 AI 的回复 |
| 🟢 **按需改** | 回复规则引擎 | `auto_reply_service.py:97-107` | 增删自动回复模板 |
| 🟢 **按需改** | 爬虫 CSS 选择器（平台改版时） | `boss.py:88-102`, `content.ts:59-153` | 修复因改版失效的选择器 |
| 🟢 **按需改** | UA 指纹池 / 反检测脚本 | `base.py:30-90` | 增加更多浏览器指纹 |
| 🟢 **按需改** | 爬虫注册表（新增平台时） | `spiders/__init__.py:20-23` | 注册新 Spider 类 |
| 🟢 **按需改** | 扩展权限域名（新增平台时） | `wxt.config.ts:18-24` | 增加域名白名单 |

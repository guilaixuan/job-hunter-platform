/**
 * Job Hunter — Background Service Worker
 * ========================================
 * 扩展的后台大脑，负责：
 * 1. 与后端 WebSocket 长连接
 * 2. 消息路由（服务器 ↔ Content Script）
 * 3. Token 管理与心跳保活
 * 4. 自动重连与健康检查
 * 5. Popup 消息处理（状态查询、统计、日志）
 */

export default defineBackground(() => {

// ── 类型定义 ──────────────────────────────────────────────

/**
 * 统一 WebSocket 协议类型 — 与 backend/src/api/websocket.py 保持一致。
 * 所有字段均为顶层字段，不使用 "payload" 嵌套。
 */

/** 服务器 → 扩展的消息类型 */
type ServerMessage =
  | { type: "auth_ok"; user_id: string }
  | { type: "reply"; platform: string; peer_id: string; reply_text: string; ai_generated: boolean }
  | { type: "apply_command"; application_id: string; platform: string; job_url: string; resume_id: string }
  | { type: "error"; message: string }
  | { type: "heartbeat" };

/** Content Script → 扩展的消息类型 */
type ContentMessage =
  | { type: "incoming_message"; platform: string; peer_id: string; peer_name: string; content: string; timestamp: string }
  | { type: "apply_result"; application_id: string; status: string; platform_response: string }
  | { type: "page_loaded"; url: string; platform: string; title: string };

/** Popup → 扩展的消息类型 */
type PopupMessageType =
  | "get_status"
  | "get_stats"
  | "get_recent_activities"
  | "get_auto_reply_state"
  | "set_auto_reply"
  | "open_tab";

// ── 配置 ──────────────────────────────────────────────────

/** WebSocket 后端地址（可通过 storage 覆盖） */
const DEFAULT_WS_URL = "ws://localhost:8000/ws";

/** 重连策略：指数退避参数 */
const RECONNECT_BASE_MS = 1000;   // 首次重连 1s
const RECONNECT_MAX_MS = 30_000;  // 最大间隔 30s

/** 心跳间隔（秒） */
const HEARTBEAT_INTERVAL_S = 25;

/** 健康检查 alarm 名称 */
const HEALTH_CHECK_ALARM = "health-check";

/** 健康检查周期（分钟） */
const HEALTH_CHECK_MINUTES = 1;

// ── 运行时状态 ────────────────────────────────────────────

let ws: WebSocket | null = null;
let reconnectAttempt = 0;
let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
let heartbeatTimer: ReturnType<typeof setInterval> | null = null;
let isManualClose = false; // 手动关闭时不触发自动重连

// ── 活动日志（供 popup 读取） ──────────────────────────────
const activityLogs: Array<{ id: string; type: string; text: string; time: string; platform?: string }> = [];
const MAX_LOGS = 50;

function addActivity(
  type: "apply" | "message" | "interview" | "system",
  text: string,
  platform?: string,
): void {
  const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  activityLogs.unshift({ id, type, text, time: new Date().toISOString(), platform });
  if (activityLogs.length > MAX_LOGS) {
    activityLogs.pop();
  }
}

// ── 统计数据 ────────────────────────────────────────────────
const dailyStats = {
  todayApplications: 0,
  unreadMessages: 0,
  upcomingInterviews: 0,
};

// ── 自动回复开关 ────────────────────────────────────────────
let autoReplyEnabled = false;

// ── 工具函数 ──────────────────────────────────────────────

/** 带时间戳的日志 */
function log(level: "info" | "warn" | "error", msg: string, data?: unknown): void {
  const ts = new Date().toISOString();
  const prefix = `[JobHunter][${ts}]`;
  if (data !== undefined) {
    console[level](`${prefix} ${msg}`, data);
  } else {
    console[level](`${prefix} ${msg}`);
  }
}

/** 从 chrome.storage.local 获取 JWT */
async function getToken(): Promise<string | null> {
  try {
    const result = await chrome.storage.local.get("jwt");
    return result.jwt ?? null;
  } catch (err) {
    log("error", "读取 JWT 失败", err);
    return null;
  }
}

/** 写入 JWT 到 chrome.storage.local */
async function setToken(token: string): Promise<void> {
  try {
    await chrome.storage.local.set({ jwt: token });
    log("info", "JWT 已保存");
  } catch (err) {
    log("error", "保存 JWT 失败", err);
  }
}

/** 清除 JWT */
async function clearToken(): Promise<void> {
  try {
    await chrome.storage.local.remove("jwt");
    log("info", "JWT 已清除");
  } catch (err) {
    log("error", "清除 JWT 失败", err);
  }
}

/** 获取 WebSocket URL（优先使用 storage 中的配置） */
async function getWsUrl(): Promise<string> {
  try {
    const result = await chrome.storage.local.get("wsUrl");
    return (result.wsUrl as string) ?? DEFAULT_WS_URL;
  } catch {
    return DEFAULT_WS_URL;
  }
}

/** 发送浏览器通知 */
function sendNotification(title: string, message: string): void {
  chrome.notifications.create({
    type: "basic",
    iconUrl: "icons/icon.svg",
    title,
    message,
    priority: 2,
  });
}

// ── WebSocket 连接管理 ────────────────────────────────────

/** 建立 WebSocket 连接 */
async function connect(): Promise<void> {
  // 如果已有连接或正在连接，先释放旧连接
  if (ws) {
    isManualClose = true;
    ws.close();
    ws = null;
    isManualClose = false;
  }

  const wsUrl = await getWsUrl();
  log("info", `正在连接 WebSocket: ${wsUrl}`);

  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  // let socket: WebSocket;
  try {
    ws = new WebSocket(wsUrl);
  } catch (err) {
    log("error", "创建 WebSocket 失败", err);
    scheduleReconnect();
    return;
  }

  ws.onopen = async () => {
    log("info", "WebSocket 已连接");
    reconnectAttempt = 0; // 重置重连计数

    // 发送鉴权消息
    const token = await getToken();
    if (token) {
      sendToServer({ type: "auth", token });
    } else {
      log("warn", "没有 JWT，跳过鉴权");
    }

    // 启动心跳
    startHeartbeat();
  };

  ws.onmessage = (event: MessageEvent) => {
    try {
      const msg: ServerMessage = JSON.parse(event.data as string);
      handleServerMessage(msg);
    } catch (err) {
      log("error", "解析服务器消息失败", { raw: event.data, error: err });
    }
  };

  ws.onclose = (event: CloseEvent) => {
    log("warn", `WebSocket 已关闭 (code=${event.code}, reason=${event.reason})`);
    ws = null;
    stopHeartbeat();

    if (!isManualClose) {
      scheduleReconnect();
    }
  };

  ws.onerror = (event: Event) => {
    log("error", "WebSocket 发生错误", event);
    // onclose 会在 onerror 之后触发，重连逻辑放在 onclose 中
  };
}

/** 发送消息到服务器 */
function sendToServer(msg: Record<string, unknown>): void {
  if (!ws || ws.readyState !== WebSocket.OPEN) {
    log("warn", "WebSocket 未连接，无法发送消息", msg);
    return;
  }
  try {
    ws.send(JSON.stringify(msg));
  } catch (err) {
    log("error", "发送消息失败", { msg, error: err });
  }
}

/** 手动断开连接 */
function disconnect(): void {
  isManualClose = true;
  stopHeartbeat();
  clearReconnectTimer();
  if (ws) {
    ws.close();
    ws = null;
  }
}

// ── 重连逻辑 ──────────────────────────────────────────────

/** 计算当前重连等待时间（指数退避） */
function getReconnectDelay(): number {
  // base * 2^attempt，上限 max
  const delay = RECONNECT_BASE_MS * Math.pow(2, reconnectAttempt);
  return Math.min(delay, RECONNECT_MAX_MS);
}

/** 安排重连 */
function scheduleReconnect(): void {
  clearReconnectTimer();
  const delay = getReconnectDelay();
  reconnectAttempt++;
  log("info", `将在 ${delay}ms 后重连（第 ${reconnectAttempt} 次）`);
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connect();
  }, delay);
}

/** 清除重连定时器 */
function clearReconnectTimer(): void {
  if (reconnectTimer !== null) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

// ── 心跳 ──────────────────────────────────────────────────

/** 启动心跳定时器 */
function startHeartbeat(): void {
  stopHeartbeat();
  heartbeatTimer = setInterval(() => {
    sendToServer({ type: "heartbeat" });
  }, HEARTBEAT_INTERVAL_S * 1000);
}

/** 停止心跳定时器 */
function stopHeartbeat(): void {
  if (heartbeatTimer !== null) {
    clearInterval(heartbeatTimer);
    heartbeatTimer = null;
  }
}

// ── 服务器消息处理 ────────────────────────────────────────

/** 路由服务器发来的消息 */
function handleServerMessage(msg: ServerMessage): void {
  log("info", "收到服务器消息", msg.type);

  switch (msg.type) {
    case "reply":
      handleReply(msg);
      break;

    case "apply_command":
      handleApplyCommand(msg);
      break;

    case "error":
      handleServerError(msg);
      break;

    case "heartbeat":
      // 服务端心跳，静默处理
      break;

    case "auth_ok":
      log("info", "鉴权成功", { user_id: msg.user_id });
      sendNotification("Job Hunter", "已连接到后端服务");
      break;

    default:
      log("warn", "未知服务器消息类型", msg);
  }
}

/** 处理自动回复指令：转发给 content script */
function handleReply(msg: { platform: string; peer_id: string; reply_text: string; ai_generated: boolean }): void {
  log("info", `自动回复指令 - 平台:${msg.platform} peer_id:${msg.peer_id}`);

  chrome.tabs.query({}, (tabs) => {
    const targetTab = tabs.find((tab) =>
      tab.url?.includes(getPlatformDomain(msg.platform)),
    );

    if (!targetTab?.id) {
      log("warn", `没有找到 ${msg.platform} 的打开页面`);
      return;
    }

    // 转发给 content script（使用统一协议字段名）
    chrome.tabs.sendMessage(targetTab.id, {
      type: "reply",
      platform: msg.platform,
      peer_id: msg.peer_id,
      reply_text: msg.reply_text,
      ai_generated: msg.ai_generated,
    }).catch((err) => {
      log("error", "转发 reply 失败", err);
    });
  });
}

/** 处理投递指令：打开岗位页面 */
function handleApplyCommand(msg: { application_id: string; platform: string; job_url: string; resume_id: string }): void {
  log("info", `投递指令 - 平台:${msg.platform} URL:${msg.job_url} app_id:${msg.application_id}`);

  chrome.tabs.query({}, (tabs) => {
    const existingTab = tabs.find((tab) =>
      tab.url?.includes(getPlatformDomain(msg.platform)),
    );

    if (existingTab?.id) {
      // 在已有 tab 中导航到目标 URL
      chrome.tabs.update(existingTab.id, { url: msg.job_url, active: true });
    } else {
      // 创建新 tab
      chrome.tabs.create({ url: msg.job_url, active: true });
    }
  });

  // 存储当前投递上下文，供 content script 读取后执行自动填表
  chrome.storage.local.set({
    current_application: {
      application_id: msg.application_id,
      platform: msg.platform,
      job_url: msg.job_url,
      resume_id: msg.resume_id,
    },
  }).catch((err) => {
    log("error", "存储投递上下文失败", err);
  });
}

/** 处理服务器错误 */
function handleServerError(msg: { message: string }): void {
  log("error", `服务器错误: ${msg.message}`);
  sendNotification("Job Hunter 错误", msg.message);
}

// ── 运行时消息监听（Content Script + Popup） ────────────────

/** 检查是否为 Content Script 消息类型 */
function isContentMsgType(type: string): type is ContentMessage["type"] {
  return type === "incoming_message" || type === "apply_result" || type === "page_loaded";
}

/** 检查是否为 Popup 消息类型 */
function isPopupMsgType(type: string): type is PopupMessageType {
  return [
    "get_status",
    "get_stats",
    "get_recent_activities",
    "get_auto_reply_state",
    "set_auto_reply",
    "open_tab",
  ].includes(type);
}

/** 统一的消息监听器 —— 根据 type 分发到不同处理函数 */
chrome.runtime.onMessage.addListener(
  (
    message: Record<string, unknown> | undefined,
    sender: chrome.runtime.MessageSender,
    sendResponse: (response?: unknown) => void,
  ) => {
    if (!message || typeof message.type !== "string") return false;

    const msgType = message.type;

    // Popup 消息：需要 sendResponse 回调
    if (isPopupMsgType(msgType)) {
      void handlePopupMessage(message, sendResponse);
      return true; // 保持消息通道开放以便异步 sendResponse
    }

    // Content Script 消息：异步转发到服务器
    if (isContentMsgType(msgType)) {
      void handleContentMessage(message as unknown as ContentMessage, sender);
      return false;
    }

    return false;
  },
);

/** 处理 content script 消息 */
async function handleContentMessage(
  msg: ContentMessage,
  _sender: chrome.runtime.MessageSender,
): Promise<void> {
  log("info", "收到 Content Script 消息", msg.type);

  switch (msg.type) {
    case "incoming_message":
      // 转发聊天消息到服务器（扁平字段，与后端协议一致）
      sendToServer({
        type: "incoming_message",
        platform: msg.platform,
        peer_id: msg.peer_id,
        peer_name: msg.peer_name,
        content: msg.content,
        timestamp: msg.timestamp,
      });
      // 更新未读计数
      dailyStats.unreadMessages++;
      addActivity("message", `来自 ${msg.peer_name || msg.peer_id} 的新消息`, msg.platform);
      break;

    case "apply_result":
      // 转发投递结果到服务器（扁平字段，与后端协议一致）
      sendToServer({
        type: "apply_result",
        application_id: msg.application_id,
        status: msg.status,
        platform_response: msg.platform_response,
      });
      // 更新投递统计
      if (msg.status === "success") {
        dailyStats.todayApplications++;
        addActivity("apply", `投递 ${msg.application_id} 成功`, msg.platform_response);
      } else {
        addActivity("system", `投递 ${msg.application_id} 失败: ${msg.platform_response}`);
      }
      break;

    case "page_loaded":
      // 通知服务器页面已加载（扁平字段）
      sendToServer({
        type: "page_loaded",
        url: msg.url,
        platform: msg.platform,
        title: msg.title,
      });
      break;

    default:
      log("warn", "未知 Content Script 消息类型", msg);
  }
}

/** 处理 Popup 发送的消息 */
async function handlePopupMessage(
  msg: Record<string, unknown>,
  sendResponse: (response?: unknown) => void,
): Promise<void> {
  log("info", "收到 Popup 消息", msg.type);

  switch (msg.type) {
    case "get_status": {
      const isConnected = ws !== null && ws.readyState === WebSocket.OPEN;
      sendResponse({ connected: isConnected });
      break;
    }

    case "get_stats": {
      sendResponse(dailyStats);
      break;
    }

    case "get_recent_activities": {
      const limit = (msg.limit as number) ?? 5;
      sendResponse(activityLogs.slice(0, limit));
      break;
    }

    case "get_auto_reply_state": {
      sendResponse({ enabled: autoReplyEnabled });
      break;
    }

    case "set_auto_reply": {
      autoReplyEnabled = (msg.enabled as boolean) ?? false;
      log("info", `自动回复已${autoReplyEnabled ? "开启" : "关闭"}`);
      addActivity("system", `自动回复${autoReplyEnabled ? "已开启" : "已关闭"}`);
      sendResponse({ success: true });
      break;
    }

    case "open_tab": {
      const url = msg.url as string;
      if (url) {
        await chrome.tabs.create({ url });
        sendResponse({ success: true });
      } else {
        sendResponse({ success: false, error: "缺少 url 参数" });
      }
      break;
    }

    default:
      log("warn", "未知 Popup 消息类型", msg.type);
      sendResponse({ error: "未知消息类型" });
  }
}

// ── 平台辅助 ──────────────────────────────────────────────

/** 根据平台标识返回域名片段（用于 tab 匹配） */
function getPlatformDomain(platform: string): string {
  const map: Record<string, string> = {
    boss: "zhipin.com",
    zhilian: "zhaopin.com",
    "51job": "51job.com",
    lagou: "lagou.com",
    shixiseng: "shixiseng.com",
  };
  return map[platform] ?? platform;
}

// ── 健康检查 ──────────────────────────────────────────────

/** 定期健康检查 alarm */
chrome.alarms.create(HEALTH_CHECK_ALARM, {
  periodInMinutes: HEALTH_CHECK_MINUTES,
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === HEALTH_CHECK_ALARM) {
    void performHealthCheck();
  }
});

/** 执行健康检查 */
async function performHealthCheck(): Promise<void> {
  const isConnected = ws !== null && ws.readyState === WebSocket.OPEN;
  log("info", `健康检查 - WebSocket: ${isConnected ? "已连接" : "断开"}`);

  if (!isConnected && !isManualClose && reconnectTimer === null) {
    log("warn", "健康检查发现连接断开，触发重连");
    scheduleReconnect();
  }
}

// ── 安装/更新事件 ─────────────────────────────────────────

chrome.runtime.onInstalled.addListener(() => {
  log("info", "Job Hunter 扩展已安装/更新");
});

// ── Service Worker 生命周期 ───────────────────────────────

// Service Worker 可能随时被浏览器休眠，每次唤醒时检查连接
// 注意：在 Manifest V3 中，top-level code 在每次唤醒时都会执行
// 这里使用一个标记避免重复初始化
const INIT_FLAG = "__job_hunter_init__";

async function init(): Promise<void> {
  // 防止重复初始化（Service Worker 唤醒场景）
  try {
    const result = await chrome.storage.session.get(INIT_FLAG);
    if (result[INIT_FLAG]) {
      log("info", "已初始化，跳过重复连接");
      return;
    }
  } catch {
    // session storage 可能不可用，忽略
  }

  await chrome.storage.session.set({ [INIT_FLAG]: true });
  log("info", "Background Service Worker 启动");
  await connect();
}

  // 启动初始化
  void init();

}); // defineBackground

/*
 * DEPRECATED: This module is currently unused.
 * Kept for reference / future use.
 * Last reviewed: 2026-06-06
 */

/**
 * 扩展内部消息通信模块
 *
 * 提供 Background、Content Script、Popup、WebSocket Server 之间的类型安全消息传递。
 * 基于 Chrome Extension Messaging API（chrome.runtime.sendMessage / onMessage）。
 */

// ============================================================================
// 消息类型枚举
// ============================================================================

/** 所有消息类型的字符串标识 */
export enum MessageType {
  // ---- 简历相关 ----
  /** 请求解析简历文件 */
  PARSE_RESUME = 'PARSE_RESUME',
  /** 简历解析结果 */
  PARSE_RESUME_RESULT = 'PARSE_RESUME_RESULT',

  // ---- 岗位相关 ----
  /** 抓取当前页面岗位列表 */
  SCRAPE_JOBS = 'SCRAPE_JOBS',
  /** 岗位抓取结果 */
  SCRAPE_JOBS_RESULT = 'SCRAPE_JOBS_RESULT',
  /** 获取岗位详情 */
  GET_JOB_DETAIL = 'GET_JOB_DETAIL',
  /** 岗位详情结果 */
  JOB_DETAIL_RESULT = 'JOB_DETAIL_RESULT',

  // ---- 投递相关 ----
  /** 执行一键投递 */
  APPLY_JOB = 'APPLY_JOB',
  /** 投递结果 */
  APPLY_JOB_RESULT = 'APPLY_JOB_RESULT',
  /** 批量投递 */
  BATCH_APPLY = 'BATCH_APPLY',
  /** 批量投递进度 */
  BATCH_APPLY_PROGRESS = 'BATCH_APPLY_PROGRESS',

  // ---- 匹配度分析 ----
  /** 请求匹配度分析 */
  ANALYZE_MATCH = 'ANALYZE_MATCH',
  /** 匹配度分析结果 */
  MATCH_RESULT = 'MATCH_RESULT',

  // ---- 通信状态 ----
  /** WebSocket 已连接 */
  WS_CONNECTED = 'WS_CONNECTED',
  /** WebSocket 已断开 */
  WS_DISCONNECTED = 'WS_DISCONNECTED',
  /** WebSocket 收到消息 */
  WS_MESSAGE = 'WS_MESSAGE',
  /** 向服务端发送消息 */
  WS_SEND = 'WS_SEND',

  // ---- Popup 状态同步 ----
  /** 更新 Popup 状态 */
  UPDATE_POPUP_STATE = 'UPDATE_POPUP_STATE',
  /** 通知 Popup 显示提示 */
  SHOW_TOAST = 'SHOW_TOAST',

  // ---- 通用 ----
  /** 通用错误通知 */
  ERROR = 'ERROR',
  /** 心跳检测 */
  PING = 'PING',
  /** 心跳响应 */
  PONG = 'PONG',
}

// ============================================================================
// 消息载荷类型
// ============================================================================

/** 简历解析请求 */
export interface ParseResumePayload {
  fileUrl: string;
  fileName: string;
}

/** 岗位抓取请求 */
export interface ScrapeJobsPayload {
  url?: string;
  platform?: string;
  keyword?: string;
  limit?: number;
}

/** 投递请求 */
export interface ApplyJobPayload {
  jobId: string;
  resumeId: string;
  /** 可选的自定义招呼语 */
  greeting?: string;
}

/** 批量投递请求 */
export interface BatchApplyPayload {
  jobIds: string[];
  resumeId: string;
  /** 每次投递间隔（毫秒） */
  interval?: number;
}

/** 匹配度分析请求 */
export interface AnalyzeMatchPayload {
  jobId: string;
  resumeId: string;
}

/** 通用结果载荷 */
export interface ResultPayload<T = unknown> {
  success: boolean;
  data?: T;
  error?: string;
}

/** Toast 通知载荷 */
export interface ToastPayload {
  type: 'success' | 'error' | 'warning' | 'info';
  message: string;
  duration?: number;
}

/** Popup 状态载荷 */
export interface PopupStatePayload {
  isConnected: boolean;
  activeTab?: string;
  /** 当前已投递数量 */
  appliedCount?: number;
  /** 总岗位数 */
  totalJobs?: number;
}

/** WebSocket 消息载荷 */
export interface WsMessagePayload {
  event: string;
  data: unknown;
  timestamp: number;
}

// ============================================================================
// 消息联合类型
// ============================================================================

/** 所有扩展消息的联合类型 */
export type ExtensionMessage =
  | { type: MessageType.PARSE_RESUME; payload: ParseResumePayload }
  | { type: MessageType.PARSE_RESUME_RESULT; payload: ResultPayload }
  | { type: MessageType.SCRAPE_JOBS; payload: ScrapeJobsPayload }
  | { type: MessageType.SCRAPE_JOBS_RESULT; payload: ResultPayload }
  | { type: MessageType.GET_JOB_DETAIL; payload: { jobId: string } }
  | { type: MessageType.JOB_DETAIL_RESULT; payload: ResultPayload }
  | { type: MessageType.APPLY_JOB; payload: ApplyJobPayload }
  | { type: MessageType.APPLY_JOB_RESULT; payload: ResultPayload }
  | { type: MessageType.BATCH_APPLY; payload: BatchApplyPayload }
  | { type: MessageType.BATCH_APPLY_PROGRESS; payload: { current: number; total: number; success: number; failed: number } }
  | { type: MessageType.ANALYZE_MATCH; payload: AnalyzeMatchPayload }
  | { type: MessageType.MATCH_RESULT; payload: ResultPayload<{ score: number; details: string[] }> }
  | { type: MessageType.WS_CONNECTED; payload: Record<string, never> }
  | { type: MessageType.WS_DISCONNECTED; payload: Record<string, never> }
  | { type: MessageType.WS_MESSAGE; payload: WsMessagePayload }
  | { type: MessageType.WS_SEND; payload: WsMessagePayload }
  | { type: MessageType.UPDATE_POPUP_STATE; payload: PopupStatePayload }
  | { type: MessageType.SHOW_TOAST; payload: ToastPayload }
  | { type: MessageType.ERROR; payload: { code?: string; message: string } }
  | { type: MessageType.PING; payload: Record<string, never> }
  | { type: MessageType.PONG; payload: Record<string, never> };

// ============================================================================
// 方向性消息类型（语义别名，便于理解消息流向）
// ============================================================================

/** 发往 Background Script 的消息类型 */
export type BackgroundMessage = ExtensionMessage;

/** 发往 Content Script 的消息类型 */
export type ContentMessage = ExtensionMessage;

/** 从 WebSocket 服务端收到的消息类型 */
export type ServerMessage =
  | { type: MessageType.PARSE_RESUME_RESULT; payload: ResultPayload }
  | { type: MessageType.SCRAPE_JOBS_RESULT; payload: ResultPayload }
  | { type: MessageType.JOB_DETAIL_RESULT; payload: ResultPayload }
  | { type: MessageType.APPLY_JOB_RESULT; payload: ResultPayload }
  | { type: MessageType.MATCH_RESULT; payload: ResultPayload<{ score: number; details: string[] }> }
  | { type: MessageType.WS_CONNECTED; payload: Record<string, never> }
  | { type: MessageType.WS_DISCONNECTED; payload: Record<string, never> }
  | { type: MessageType.ERROR; payload: { code?: string; message: string } }
  | { type: MessageType.PONG; payload: Record<string, never> };

// ============================================================================
// 回调类型
// ============================================================================

/** 消息监听回调 */
export type MessageCallback<T extends ExtensionMessage = ExtensionMessage> = (
  message: T,
  sender: chrome.runtime.MessageSender,
) => void | Promise<void>;

/** 取消订阅函数 */
export type Unsubscribe = () => void;

// ============================================================================
// 消息发送函数
// ============================================================================

/**
 * 向 Background Script 发送消息并等待响应
 *
 * @param message - 要发送的消息
 * @returns Promise，resolve 为 Background 返回的响应
 *
 * @example
 * ```ts
 * const result = await sendToBackground({
 *   type: MessageType.SCRAPE_JOBS,
 *   payload: { keyword: '前端' }
 * });
 * ```
 */
export function sendToBackground<T = unknown>(
  message: BackgroundMessage,
): Promise<T> {
  return new Promise((resolve, reject) => {
    try {
      chrome.runtime.sendMessage(message, (response) => {
        // 检查是否发生错误（chrome.runtime.lastError 在连接断开等情况下设置）
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
          return;
        }
        resolve(response as T);
      });
    } catch (error) {
      reject(error);
    }
  });
}

/**
 * 向指定 Tab 的 Content Script 发送消息并等待响应
 *
 * @param tabId - 目标 Tab ID
 * @param message - 要发送的消息
 * @returns Promise，resolve 为 Content Script 返回的响应
 *
 * @example
 * ```ts
 * const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
 * const result = await sendToContent(tabs[0].id!, {
 *   type: MessageType.SCRAPE_JOBS,
 *   payload: {}
 * });
 * ```
 */
export function sendToContent<T = unknown>(
  tabId: number,
  message: ContentMessage,
): Promise<T> {
  return new Promise((resolve, reject) => {
    try {
      chrome.tabs.sendMessage(tabId, message, (response) => {
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
          return;
        }
        resolve(response as T);
      });
    } catch (error) {
      reject(error);
    }
  });
}

/**
 * 向 Popup 发送消息（单向，不等待响应）
 *
 * Popup 通过 chrome.runtime.onMessage 接收。
 * 注意：Popup 仅在打开时才能收到消息，关闭后无法接收。
 *
 * @param message - 要发送的消息
 *
 * @example
 * ```ts
 * sendToPopup({
 *   type: MessageType.SHOW_TOAST,
 *   payload: { type: 'success', message: '投递成功' }
 * });
 * ```
 */
export function sendToPopup(message: ExtensionMessage): void {
  try {
    chrome.runtime.sendMessage(message).catch(() => {
      // Popup 可能未打开，忽略发送失败
    });
  } catch {
    // 静默处理，Popup 未打开时不做任何事
  }
}

// ============================================================================
// 消息监听函数
// ============================================================================

/**
 * 注册消息监听器，返回取消订阅函数
 *
 * @param callback - 消息处理回调
 * @returns 调用后取消监听的函数
 *
 * @example
 * ```ts
 * const unsubscribe = onMessage((message, sender) => {
 *   console.log('收到消息:', message.type);
 * });
 *
 * // 组件卸载时取消监听
 * unsubscribe();
 * ```
 */
export function onMessage(
  callback: MessageCallback,
): Unsubscribe {
  chrome.runtime.onMessage.addListener(callback);

  return () => {
    chrome.runtime.onMessage.removeListener(callback);
  };
}

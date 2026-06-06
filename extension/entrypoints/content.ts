/**
 * content.ts - 内容脚本，注入到招聘平台页面中
 *
 * 职责：
 * 1. 消息监听：监听 DOM 中新出现的聊天消息
 * 2. 自动投递：接收后台指令执行投递操作
 * 3. 浮动 UI：在页面上显示扩展状态指示器
 * 4. 平台检测：自动识别当前招聘平台
 */

export default defineContentScript({
  matches: [
    "*://*.zhipin.com/*",
    "*://*.zhaopin.com/*",
    "*://*.51job.com/*",
    "*://*.lagou.com/*",
    "*://*.shixiseng.com/*",
  ],
  runAt: "document_idle",

  main() {

// ============================================================
// 类型定义
// ============================================================

/** 支持的招聘平台枚举 */
type Platform =
  | "boss"
  | "zhilian"
  | "51job"
  | "lagou"
  | "shixiseng"
  | "unknown";

/** 检测到的消息信息 */
interface DetectedMessage {
  platform: Platform;
  peerId: string;
  content: string;
  senderName: string;
  timestamp: string;
  isIncoming: boolean;
  element: Element;
  fingerprint: string;
}

/** 后台传来的自动投递命令（统一协议，字段与 WebSocket apply_command 一致） */
interface ApplyCommand {
  type: "apply_command";
  application_id: string;
  platform: string;
  job_url: string;
  resume_id: string;
}

/** 后台传来的自动回复载荷（统一协议，字段与 WebSocket reply 一致） */
interface AutoReplyPayload {
  type: "reply";
  platform: string;
  peer_id: string;
  reply_text: string;
  ai_generated: boolean;
}

// ============================================================
// 平台检测与选择器配置
// ============================================================

/** 平台选择器配置表 */
const PLATFORM_CONFIG: Record<
  Platform,
  {
    /** 匹配的 hostname 片段 */
    hostPatterns: string[];
    /** 新消息的 CSS 选择器列表 */
    messageSelectors: string[];
    /** 聊天输入框选择器 */
    chatInputSelector: string;
    /** 发送按钮选择器 */
    sendButtonSelector: string;
    /** 投递按钮选择器 */
    applyButtonSelectors: string[];
    /** 简历选择/确认选择器 */
    confirmSelectors: string[];
  }
> = {
  boss: {
    hostPatterns: ["zhipin.com", "bosszp.com"],
    messageSelectors: [
      ".chat-conversation .chat-message",
      ".msg-item",
      ".message-item",
    ],
    chatInputSelector: ".chat-input textarea, .chat-input .input-box, [contenteditable]",
    sendButtonSelector: ".chat-input .send-btn, .send-message-btn, button.send",
    applyButtonSelectors: [
      ".btn-apply",
      ".op-btn.op-btn-chat",
      ".btn-startchat",
      "a[ka^='job-detail-apply']",
    ],
    confirmSelectors: [".greet-reply-send", ".dialog-ok", ".btn-confirm"],
  },
  zhilian: {
    hostPatterns: ["zhaopin.com", "zhaopinapp.com"],
    messageSelectors: [".message-item", ".chat-item", ".im-msg"],
    chatInputSelector: "textarea.im-input, .chat-editor textarea, [contenteditable]",
    sendButtonSelector: ".im-send-btn, .send-btn, button.send-message",
    applyButtonSelectors: [
      ".apply-btn",
      ".btn-apply",
      ".job-apply",
      "a[href*='apply']",
    ],
    confirmSelectors: [".confirm-btn", ".dialog-submit", ".btn-submit"],
  },
  "51job": {
    hostPatterns: ["51job.com", "51jingying.com"],
    messageSelectors: [".msg-list .msg-item", ".msg-list .msg-item", ".chat-msg"],
    chatInputSelector: "textarea.msg-input, .chat-textarea, [contenteditable]",
    sendButtonSelector: ".send-btn, .msg-send, button.send",
    applyButtonSelectors: [
      ".jbtn-apply",
      ".btn-apply",
      ".apply-job",
      ".job-btn-apply",
    ],
    confirmSelectors: [".btn-confirm", ".dialog-ok", ".submit-btn"],
  },
  lagou: {
    hostPatterns: ["lagou.com"],
    messageSelectors: [".message-content", ".im-message", ".chat-msg-item"],
    chatInputSelector: "textarea.im-input, .chat-input textarea, [contenteditable]",
    sendButtonSelector: ".im-send, .send-btn, button.send-msg",
    applyButtonSelectors: [
      ".btn-apply",
      ".job-apply",
      ".send-resume-btn",
      "a[href*='deliver']",
    ],
    confirmSelectors: [".confirm-btn", ".dialog-confirm", ".btn-confirm"],
  },
  shixiseng: {
    hostPatterns: ["shixiseng.com"],
    messageSelectors: [".chat-message-item", ".msg-item", ".msg-bubble"],
    chatInputSelector: "textarea.chat-input, .msg-editor textarea, [contenteditable]",
    sendButtonSelector: ".send-btn, .chat-send, button.send",
    applyButtonSelectors: [
      ".btn-apply",
      ".apply-btn",
      ".job-deliver",
      "a[href*='apply']",
    ],
    confirmSelectors: [".confirm-btn", ".dialog-submit", ".btn-confirm"],
  },
  unknown: {
    hostPatterns: [],
    messageSelectors: [],
    chatInputSelector: "",
    sendButtonSelector: "",
    applyButtonSelectors: [],
    confirmSelectors: [],
  },
};

/** 检测当前平台 */
function detectPlatform(): Platform {
  const hostname = window.location.hostname.toLowerCase();
  for (const platform of Object.keys(PLATFORM_CONFIG) as Platform[]) {
    if (platform === "unknown") continue;
    const cfg = PLATFORM_CONFIG[platform];
    if (cfg.hostPatterns.some((p) => hostname.includes(p))) {
      return platform;
    }
  }
  return "unknown";
}

// ============================================================
// 消息去重与指纹
// ============================================================

/** 已处理消息的指纹集合 */
const processedFingerprints = new Set<string>();
/** 去重集合最大容量 */
const MAX_FINGERPRINTS = 500;

/** 生成消息指纹（用于去重） */
function generateFingerprint(msg: DetectedMessage): string {
  const raw = `${msg.platform}|${msg.peerId}|${msg.senderName}|${msg.content}|${msg.timestamp}`;
  // 简单哈希
  let hash = 0;
  for (let i = 0; i < raw.length; i++) {
    const c = raw.charCodeAt(i);
    hash = (hash << 5) - hash + c;
    hash |= 0;
  }
  return hash.toString(36);
}

/** 注册指纹并淘汰旧记录 */
function registerFingerprint(fp: string): void {
  if (processedFingerprints.size >= MAX_FINGERPRINTS) {
    // 淘汰最早的 100 条
    const toDelete = Math.min(100, processedFingerprints.size);
    let count = 0;
    for (const key of processedFingerprints) {
      if (count >= toDelete) break;
      processedFingerprints.delete(key);
      count++;
    }
  }
  processedFingerprints.add(fp);
}

/** 检查消息是否已处理 */
function isProcessed(fp: string): boolean {
  return processedFingerprints.has(fp);
}

// ============================================================
// 消息提取
// ============================================================

/** 当前平台 */
const currentPlatform = detectPlatform();

/** 从 DOM 元素提取消息内容 */
function extractMessage(element: Element): DetectedMessage | null {
  try {
    const platform = currentPlatform;
    if (platform === "unknown") return null;

    // 提取发送者名称
    let senderName = "";
    const nameEl =
      element.querySelector(".name, .nickname, .sender-name, .user-name") ??
      element.querySelector('[class*="name"]');
    if (nameEl) {
      senderName = (nameEl as HTMLElement).innerText?.trim() ?? "";
    }

    // 提取消息文本
    let content = "";
    const textEl =
      element.querySelector(".text, .msg-text, .content, .message-text, .bubble-text") ??
      element.querySelector("p, span");
    if (textEl) {
      content = (textEl as HTMLElement).innerText?.trim() ?? "";
    }
    if (!content) {
      content = (element as HTMLElement).innerText?.trim() ?? "";
    }

    // 提取时间戳
    let timestamp = "";
    const timeEl =
      element.querySelector(".time, .timestamp, .msg-time, .send-time") ??
      element.querySelector("time") ??
      element.querySelector('[class*="time"]');
    if (timeEl) {
      timestamp =
        (timeEl as HTMLElement).innerText?.trim() ||
        timeEl.getAttribute("datetime") ||
        "";
    }
    if (!timestamp) {
      timestamp = new Date().toISOString();
    }

    // 判断是否是自己发出的消息（通常自己发的消息有特定 class）
    const isSelf =
      element.classList.contains("self") ||
      element.classList.contains("my-message") ||
      element.classList.contains("mine") ||
      element.classList.contains("bubble-self") ||
      !!element.querySelector(".self, .my-message, .mine");

    // 获取对方 ID（通常从 URL 或 data 属性获取）
    let peerId = "";
    // 尝试从 data 属性获取
    const dataId =
      element.getAttribute("data-peer-id") ??
      element.getAttribute("data-user-id") ??
      element.getAttribute("data-id") ??
      element.closest("[data-peer-id]")?.getAttribute("data-peer-id") ??
      element.closest("[data-user-id]")?.getAttribute("data-user-id") ??
      element.closest("[data-id]")?.getAttribute("data-id");
    if (dataId) {
      peerId = dataId;
    } else {
      // 从 URL 提取
      const urlMatch = window.location.pathname.match(/(\d+)/);
      if (urlMatch) {
        peerId = urlMatch[1];
      } else {
        peerId = `${platform}_${senderName || "unknown"}`;
      }
    }

    const raw: DetectedMessage = {
      platform,
      peerId,
      content,
      senderName,
      timestamp,
      isIncoming: !isSelf,
      element,
      fingerprint: "",
    };
    raw.fingerprint = generateFingerprint(raw);
    return raw;
  } catch (err) {
    console.warn("[JobHunter] 提取消息失败:", err);
    return null;
  }
}

// ============================================================
// 后台通信
// ============================================================

/** 向后台发送消息并等待响应 */
function sendToBackground<T = unknown>(message: unknown): Promise<T> {
  return new Promise((resolve, reject) => {
    try {
      chrome.runtime.sendMessage(message, (response: T) => {
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
        } else {
          resolve(response);
        }
      });
    } catch (err) {
      reject(err);
    }
  });
}

/** 收到新消息后通知后台 */
async function handleNewMessage(msg: DetectedMessage): Promise<void> {
  if (!msg.isIncoming) return; // 只处理收到的消息
  if (isProcessed(msg.fingerprint)) return;
  if (!msg.content || !msg.content.trim()) return; // 忽略空消息

  registerFingerprint(msg.fingerprint);

  console.log("[JobHunter] 检测到新消息:", {
    platform: msg.platform,
    sender: msg.senderName,
    content: msg.content.substring(0, 50),
  });

  try {
    await sendToBackground({
      type: "incoming_message",
      platform: msg.platform,
      peer_id: msg.peerId,
      peer_name: msg.senderName,
      content: msg.content,
      timestamp: new Date().toISOString(),
    });
  } catch (err) {
    console.warn("[JobHunter] 后台通信失败:", err);
  }
}

/** 填充聊天输入框并点击发送 */
async function fillAndSendReply(text: string): Promise<void> {
  const cfg = PLATFORM_CONFIG[currentPlatform];
  if (!cfg.chatInputSelector) return;

  try {
    // 查找输入框
    const inputEl = document.querySelector(cfg.chatInputSelector) as HTMLElement | null;
    if (!inputEl) {
      console.warn("[JobHunter] 未找到聊天输入框:", cfg.chatInputSelector);
      return;
    }

    // 填充文本（兼容 contenteditable 和 textarea）
    if (inputEl.getAttribute("contenteditable") === "true" || inputEl.isContentEditable) {
      inputEl.focus();
      // 使用 ClipboardEvent 模拟粘贴以触发 React/Vue 的绑定
      const dataTransfer = new DataTransfer();
      dataTransfer.setData("text/plain", text);
      inputEl.dispatchEvent(
        new ClipboardEvent("paste", {
          clipboardData: dataTransfer,
          bubbles: true,
          cancelable: true,
        }),
      );
      // 备用方案：直接设置
      if (inputEl.innerText !== text) {
        inputEl.innerText = text;
        inputEl.dispatchEvent(new Event("input", { bubbles: true }));
      }
    } else {
      (inputEl as HTMLTextAreaElement).value = text;
      inputEl.dispatchEvent(new Event("input", { bubbles: true }));
      inputEl.dispatchEvent(new Event("change", { bubbles: true }));
    }

    // 短暂延迟后点击发送
    await delay(300 + Math.random() * 500);

    // 查找发送按钮
    const sendBtn = document.querySelector(cfg.sendButtonSelector) as HTMLElement | null;
    if (sendBtn) {
      sendBtn.click();
    } else {
      // 尝试回车发送
      inputEl.dispatchEvent(
        new KeyboardEvent("keydown", {
          key: "Enter",
          code: "Enter",
          keyCode: 13,
          bubbles: true,
          cancelable: true,
        }),
      );
    }
  } catch (err) {
    console.error("[JobHunter] 发送回复失败:", err);
  }
}

// ============================================================
// DOM 观察器（MutationObserver 监听新消息）
// ============================================================

/** 防抖定时器映射 */
const debounceTimers = new Map<string, ReturnType<typeof setTimeout>>();
/** 防抖间隔（毫秒） */
const DEBOUNCE_MS = 500;

/** 处理新增的 DOM 节点 */
function handleMutations(mutations: MutationRecord[]): void {
  for (const mutation of mutations) {
    for (const node of mutation.addedNodes) {
      if (!(node instanceof Element)) continue;

      // 检查该节点或其子节点是否匹配消息选择器
      const cfg = PLATFORM_CONFIG[currentPlatform];
      for (const selector of cfg.messageSelectors) {
        let matchedElements: Element[] = [];

        if (node.matches(selector)) {
          matchedElements.push(node);
        }
        // 同时检查子节点
        const children = node.querySelectorAll(selector);
        matchedElements.push(...Array.from(children));

        for (const el of matchedElements) {
          const msg = extractMessage(el);
          if (!msg) continue;

          // 防抖：同一指纹在短时间内只处理一次
          if (debounceTimers.has(msg.fingerprint)) {
            continue;
          }

          const timer = setTimeout(() => {
            debounceTimers.delete(msg.fingerprint);
            handleNewMessage(msg);
          }, DEBOUNCE_MS);

          debounceTimers.set(msg.fingerprint, timer);
        }
      }
    }
  }
}

/** 启动 DOM 观察器 */
function startObserver(): void {
  if (currentPlatform === "unknown") {
    console.log("[JobHunter] 未识别的平台，跳过消息监听");
    return;
  }

  const observer = new MutationObserver(handleMutations);
  observer.observe(document.body, {
    childList: true,
    subtree: true,
  });

  console.log(`[JobHunter] 消息监听已启动，平台: ${currentPlatform}`);
}

// ============================================================
// 自动投递功能
// ============================================================

/** 浮动确认 UI */
let confirmOverlay: HTMLDivElement | null = null;

/** 显示浮动确认弹窗 */
function showConfirmOverlay(
  buttonEl: Element,
  onConfirm: () => void,
  onCancel: () => void,
): void {
  removeConfirmOverlay();

  const rect = buttonEl.getBoundingClientRect();

  const overlay = document.createElement("div");
  overlay.id = "jh-confirm-overlay";
  overlay.style.cssText = `
    position: fixed; top: ${rect.top - 70}px; left: ${rect.left}px;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white; padding: 12px 18px; border-radius: 10px;
    box-shadow: 0 8px 32px rgba(0,0,0,0.3); z-index: 2147483647;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 14px; display: flex; gap: 10px; align-items: center;
    animation: jhFadeIn 0.2s ease; pointer-events: auto;
  `;

  overlay.innerHTML = `
    <span style="white-space: nowrap;">🎯 确认投递简历？</span>
    <button id="jh-confirm-yes" style="
      background: rgba(255,255,255,0.25); border: 1px solid rgba(255,255,255,0.4);
      color: white; padding: 4px 14px; border-radius: 6px; cursor: pointer;
      font-size: 13px; font-weight: 600;
    ">确认</button>
    <button id="jh-confirm-no" style="
      background: transparent; border: 1px solid rgba(255,255,255,0.3);
      color: white; padding: 4px 14px; border-radius: 6px; cursor: pointer;
      font-size: 13px;
    ">取消</button>
  `;

  // 动画样式
  const style = document.createElement("style");
  style.textContent = `
    @keyframes jhFadeIn {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }
  `;
  document.head.appendChild(style);

  document.body.appendChild(overlay);
  confirmOverlay = overlay;

  // 事件绑定
  document.getElementById("jh-confirm-yes")?.addEventListener("click", () => {
    removeConfirmOverlay();
    onConfirm();
  });
  document.getElementById("jh-confirm-no")?.addEventListener("click", () => {
    removeConfirmOverlay();
    onCancel();
  });

  // 高亮原投递按钮
  (buttonEl as HTMLElement).style.outline = "3px solid #667eea";
  (buttonEl as HTMLElement).style.outlineOffset = "2px";
}

/** 移除浮动确认弹窗 */
function removeConfirmOverlay(): void {
  if (confirmOverlay) {
    confirmOverlay.remove();
    confirmOverlay = null;
  }
}

/** 查找投递按钮 */
function findApplyButton(): Element | null {
  const cfg = PLATFORM_CONFIG[currentPlatform];
  for (const selector of cfg.applyButtonSelectors) {
    const el = document.querySelector(selector);
    if (el && isVisible(el)) return el;
  }
  return null;
}

/** 检查元素是否可见 */
function isVisible(el: Element): boolean {
  const rect = el.getBoundingClientRect();
  const style = window.getComputedStyle(el);
  return (
    rect.width > 0 &&
    rect.height > 0 &&
    style.display !== "none" &&
    style.visibility !== "hidden" &&
    parseFloat(style.opacity) > 0
  );
}

/** 处理自动投递命令 */
async function handleApplyCommand(cmd: ApplyCommand): Promise<void> {
  console.log("[JobHunter] 收到投递命令:", cmd);

  try {
    // 如果不在岗位页面，先导航
    if (!window.location.href.includes(cmd.job_url)) {
      window.location.href = cmd.job_url;
      // 等待页面加载完成后继续（通过 URL 变化检测）
      return; // 页面会重新加载，重新注入 content script
    }

    // 查找投递按钮
    const maxRetries = 10;
    let applyBtn: Element | null = null;

    for (let i = 0; i < maxRetries; i++) {
      await delay(1000);
      applyBtn = findApplyButton();
      if (applyBtn) break;
      console.log(`[JobHunter] 等待投递按钮出现... (${i + 1}/${maxRetries})`);
    }

    if (!applyBtn) {
      sendToBackground({
        type: "apply_result",
        application_id: cmd.application_id,
        status: "failed",
        platform_response: "未找到投递按钮",
      });
      console.warn("[JobHunter] 未找到投递按钮");
      return;
    }

    // 半自动模式需要用户确认（默认为半自动）
    const isSemiAuto = true; // 后续可从 application 详情获取 mode
    if (isSemiAuto) {
      showConfirmOverlay(
        applyBtn,
        async () => {
          await executeApply(applyBtn!, cmd);
        },
        () => {
          sendToBackground({
            type: "apply_result",
            application_id: cmd.application_id,
            status: "failed",
            platform_response: "用户取消投递",
          });
        },
      );
    } else {
      // 全自动模式：直接点击
      await executeApply(applyBtn, cmd);
    }
  } catch (err) {
    console.error("[JobHunter] 投递执行失败:", err);
    sendToBackground({
      type: "apply_result",
      application_id: cmd.application_id,
      status: "failed",
      platform_response: String(err),
    });
  }
}

/** 执行投递操作 */
async function executeApply(button: Element, cmd: ApplyCommand): Promise<void> {
  (button as HTMLElement).click();

  // 等待弹窗出现
  await delay(1500);

  // 尝试填写/确认简历
  const cfg = PLATFORM_CONFIG[currentPlatform];
  for (const selector of cfg.confirmSelectors) {
    const confirmBtn = document.querySelector(selector) as HTMLElement | null;
    if (confirmBtn && isVisible(confirmBtn)) {
      await delay(500 + Math.random() * 500);
      confirmBtn.click();
      console.log("[JobHunter] 已点击确认按钮:", selector);
      break;
    }
  }

  // 等待结果
  await delay(2000);

  // 检测是否投递成功（页面上的提示信息）
  const successIndicators = [
    ".success-tip",
    ".apply-success",
    ".deliver-success",
    '[class*="success"]',
    ".toast-success",
  ];
  let success = false;
  for (const selector of successIndicators) {
    const el = document.querySelector(selector);
    if (el && isVisible(el)) {
      success = true;
      break;
    }
  }

  sendToBackground({
    type: "apply_result",
    application_id: cmd.application_id,
    status: success ? "success" : "failed",
    platform_response: success ? "OK" : "投递可能失败",
  });

  console.log(`[JobHunter] 投递${success ? "成功" : "可能失败"}`);
}

/** 工具函数：延迟 */
function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// ============================================================
// 浮动状态指示器
// ============================================================

let floatingIndicator: HTMLDivElement | null = null;

/** 创建浮动指示器 */
function createFloatingIndicator(): void {
  if (floatingIndicator) return;

  const indicator = document.createElement("div");
  indicator.id = "jh-floating-indicator";
  indicator.style.cssText = `
    position: fixed; bottom: 20px; right: 20px; z-index: 2147483646;
    background: rgba(30, 30, 40, 0.92); color: #e0e0e0;
    padding: 8px 14px; border-radius: 20px; font-size: 12px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    display: flex; align-items: center; gap: 8px; cursor: pointer;
    box-shadow: 0 4px 16px rgba(0,0,0,0.35); user-select: none;
    transition: transform 0.15s ease, box-shadow 0.15s ease;
  `;
  indicator.addEventListener("mouseenter", () => {
    indicator.style.transform = "translateY(-2px)";
    indicator.style.boxShadow = "0 6px 24px rgba(0,0,0,0.45)";
  });
  indicator.addEventListener("mouseleave", () => {
    indicator.style.transform = "translateY(0)";
    indicator.style.boxShadow = "0 4px 16px rgba(0,0,0,0.35)";
  });
  indicator.addEventListener("click", () => {
    // 点击打开扩展弹窗
    try {
      chrome.runtime.sendMessage({ type: "open_popup" });
    } catch {
      // 某些情况下扩展弹窗无法通过 API 打开，忽略
    }
  });

  updateIndicatorDot(indicator, false);

  document.body.appendChild(indicator);
  floatingIndicator = indicator;

  // 启动连接状态轮询
  startConnectionPolling(indicator);
}

/** 更新指示器连接状态 */
function updateIndicatorDot(indicator: HTMLElement, connected: boolean): void {
  const color = connected ? "#4ade80" : "#f87171";
  const label = "Job Hunter Active";
  indicator.innerHTML = `
    <span style="
      display: inline-block; width: 8px; height: 8px; border-radius: 50%;
      background: ${color}; box-shadow: 0 0 6px ${color};
      flex-shrink: 0;
    "></span>
    <span style="white-space: nowrap;">${label}</span>
  `;
}

/** 轮询连接状态 */
function startConnectionPolling(indicator: HTMLElement): void {
  const check = () => {
    try {
      // 尝试 ping 后台
      chrome.runtime.sendMessage({ type: "ping" }, (response) => {
        const connected =
          !chrome.runtime.lastError && response && (response as Record<string, unknown>).pong;
        updateIndicatorDot(indicator, connected);
      });
    } catch {
      updateIndicatorDot(indicator, false);
    }
  };

  // 初始检查
  check();
  // 每 10 秒检查一次
  setInterval(check, 10000);
}

// ============================================================
// 后台消息监听
// ============================================================

/** 监听来自后台的消息 */
chrome.runtime.onMessage.addListener(
  (message: unknown, _sender, sendResponse: (response?: unknown) => void) => {
    const msg = message as Record<string, unknown>;
    if (!msg || typeof msg !== "object") return;

    // 投递命令
    if (msg.type === "apply_command") {
      handleApplyCommand(msg as unknown as ApplyCommand);
      sendResponse({ received: true });
      return true; // 保持消息通道开放
    }

    // 自动回复命令（由后台从 WebSocket 服务器转发，协议与 Server→Client reply 一致）
    if (msg.type === "reply") {
      const reply = msg as unknown as AutoReplyPayload;
      if (reply?.reply_text) {
        fillAndSendReply(reply.reply_text);
        sendResponse({ received: true });
      }
      return true;
    }

    // Ping 检查（供 popup / background 检测 content script 连接状态）
    if (msg.type === "ping") {
      sendResponse({ type: "pong", platform: currentPlatform });
      return true;
    }
  },
);

// ============================================================
// 初始化
// ============================================================

/** 初始化内容脚本 */
function init(): void {
  console.log(
    `[JobHunter] Content script 已加载，平台: ${currentPlatform}`,
  );

  // 启动 DOM 观察器监听新消息
  startObserver();

  // 创建浮动状态指示器（仅在支持的平台上显示）
  if (currentPlatform !== "unknown") {
    // 延迟创建，确保 DOM 完全加载
    if (document.readyState === "complete") {
      createFloatingIndicator();
    } else {
      window.addEventListener("load", createFloatingIndicator);
    }
  }
}

  // 启动
  init();

  }, // main
}); // defineContentScript

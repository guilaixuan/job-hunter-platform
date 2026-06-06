/*
 * DEPRECATED: This module is currently unused.
 * Kept for reference / future use.
 * Last reviewed: 2026-06-06
 */

/**
 * 招聘平台检测与选择器配置模块
 *
 * 根据当前页面 URL 自动识别平台，并返回对应的 DOM 选择器配置。
 * 支持的平台：Boss直聘、智联招聘、前程无忧、拉勾、实习僧。
 */

// ============================================================================
// 平台配置接口
// ============================================================================

/** DOM 选择器集合 */
export interface PlatformSelectors {
  /** 岗位列表/聊天的外层容器 */
  chatContainer: string;
  /** 单条消息/岗位卡片元素 */
  messageItem: string;
  /** 消息正文/岗位描述文字 */
  messageText: string;
  /** 发送者名称/公司名称 */
  senderName: string;
  /** 输入框 */
  inputBox: string;
  /** 发送按钮 */
  sendButton: string;
  /** 投递/申请按钮 */
  applyButton: string;
  /** 登录状态指示器（用于判断是否已登录） */
  loginIndicator: string;
}

/** 平台配置 */
export interface PlatformConfig {
  /** 平台中文名称 */
  name: string;
  /** 平台域名关键字（用于 URL 匹配） */
  domain: string;
  /** 平台对应的 DOM 选择器 */
  selectors: PlatformSelectors;
}

// ============================================================================
// 预配置平台列表
// ============================================================================

/** 所有支持的招聘平台配置 */
const PLATFORMS: PlatformConfig[] = [
  {
    name: 'Boss直聘',
    domain: 'zhipin.com',
    selectors: {
      chatContainer: '.chat-conversation, .chat-list',
      messageItem: '.chat-item, .conversation-item',
      messageText: '.chat-message-text, .message-text',
      senderName: '.chat-sender-name, .sender-name',
      inputBox: '.chat-input textarea, .input-box textarea',
      sendButton: '.chat-send-btn, .send-btn button',
      applyButton: '.btn-apply, .op-btn.apply, .dialog-apply-btn',
      loginIndicator: '.user-nav, .header-login-btn',
    },
  },
  {
    name: '智联招聘',
    domain: 'zhaopin.com',
    selectors: {
      chatContainer: '.message-list, .chat-list__container',
      messageItem: '.message-list__item, .chat-item',
      messageText: '.message__content, .chat-content__text',
      senderName: '.message__sender, .chat-sender__name',
      inputBox: '.chat-editor__textarea, .reply-input textarea',
      sendButton: '.chat-editor__send, .send-btn',
      applyButton: '.job-apply__btn, .btn-apply, .apply-job-btn',
      loginIndicator: '.user-center__login, .header__user-info',
    },
  },
  {
    name: '前程无忧',
    domain: '51job.com',
    selectors: {
      chatContainer: '.msg-list, .dialog-box',
      messageItem: '.msg-item, .dialog-item',
      messageText: '.msg-content, .dialog-text',
      senderName: '.msg-sender, .dialog-sender',
      inputBox: '.msg-input textarea, .dialog-input textarea',
      sendButton: '.msg-send-btn, .dialog-send-btn',
      applyButton: '.btn-apply, .job-apply, .apply-btn',
      loginIndicator: '.top-login, .header-login',
    },
  },
  {
    name: '拉勾',
    domain: 'lagou.com',
    selectors: {
      chatContainer: '.im-panel, .chat-window',
      messageItem: '.im-message, .chat-message-item',
      messageText: '.im-message__content, .message-body',
      senderName: '.im-message__name, .message-sender',
      inputBox: '.im-editor__textarea, .chat-input textarea',
      sendButton: '.im-editor__send, .chat-send-btn',
      applyButton: '.btn-deliver, .apply-btn, .deliver-resume',
      loginIndicator: '.login-btn, .user-menu',
    },
  },
  {
    name: '实习僧',
    domain: 'shixiseng.com',
    selectors: {
      chatContainer: '.chat-box, .message-container',
      messageItem: '.chat-message, .msg-row',
      messageText: '.chat-text, .msg-text',
      senderName: '.chat-name, .msg-sender',
      inputBox: '.chat-textarea, .msg-input textarea',
      sendButton: '.chat-send, .send-msg-btn',
      applyButton: '.btn-apply-intern, .apply-btn, .post-apply',
      loginIndicator: '.nav-login, .header-user',
    },
  },
];

// ============================================================================
// 工具函数
// ============================================================================

/**
 * 根据 URL 检测当前页面所属的招聘平台
 *
 * @param url - 页面 URL 字符串
 * @returns 匹配到的 PlatformConfig，未匹配则返回 null
 *
 * @example
 * ```ts
 * const platform = detectPlatform('https://www.zhipin.com/web/chat');
 * console.log(platform?.name); // "Boss直聘"
 * ```
 */
export function detectPlatform(url: string): PlatformConfig | null {
  if (!url) return null;

  try {
    const hostname = new URL(url).hostname.toLowerCase();
    return (
      PLATFORMS.find((platform) => hostname.includes(platform.domain)) ?? null
    );
  } catch {
    // URL 解析失败（如 chrome:// 等内部页面）
    return null;
  }
}

/**
 * 获取指定平台的某个 DOM 选择器
 *
 * @param platform - 平台配置对象
 * @param selectorKey - 选择器键名
 * @returns 对应的 CSS 选择器字符串，未找到返回空字符串
 *
 * @example
 * ```ts
 * const platform = detectPlatform(window.location.href);
 * if (platform) {
 *   const btn = document.querySelector(getSelector(platform, 'applyButton'));
 * }
 * ```
 */
export function getSelector(
  platform: PlatformConfig,
  selectorKey: keyof PlatformSelectors,
): string {
  return platform.selectors[selectorKey] ?? '';
}

/**
 * 获取所有已支持的平台域名清单（用于 manifest.json 的 content_scripts.matches）
 *
 * @returns 域名匹配模式数组
 *
 * @example
 * ```ts
 * // manifest.json
 * {
 *   "content_scripts": [{
 *     "matches": getAllPlatformMatches(),
 *     "js": ["content.js"]
 *   }]
 * }
 * ```
 */
export function getAllPlatformMatches(): string[] {
  return PLATFORMS.map((p) => `*://*.${p.domain}/*`);
}

/**
 * 获取所有已支持的平台名称列表
 *
 * @returns 平台名称数组
 */
export function getSupportedPlatformNames(): string[] {
  return PLATFORMS.map((p) => p.name);
}

/**
 * 根据平台名称查找配置
 *
 * @param name - 平台中文名称
 * @returns 匹配到的 PlatformConfig，未匹配则返回 undefined
 */
export function getPlatformByName(name: string): PlatformConfig | undefined {
  return PLATFORMS.find((p) => p.name === name);
}

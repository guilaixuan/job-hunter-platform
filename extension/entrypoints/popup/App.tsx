/**
 * App.tsx - 扩展弹窗主组件
 *
 * 功能：
 * 1. 连接状态指示器（绿点/红点 + 文字）
 * 2. 快速统计：今日投递、未读消息、即将面试
 * 3. 快捷操作按钮
 * 4. 最近活动动态
 * 5. 自动回复开关
 * 6. 设置入口
 */

import React, { useEffect, useState, useCallback } from "react";

// ============================================================
// 类型定义
// ============================================================

/** 从后台获取的连接状态 */
interface ConnectionStatus {
  connected: boolean;
  platform?: string;
}

/** 快速统计数据 */
interface QuickStats {
  todayApplications: number;
  unreadMessages: number;
  upcomingInterviews: number;
}

/** 最近活动条目 */
interface ActivityItem {
  id: string;
  type: "apply" | "message" | "interview" | "system";
  text: string;
  time: string;
  platform?: string;
}

/** 自动回复状态 */
interface AutoReplyState {
  enabled: boolean;
}

// ============================================================
// 样式常量
// ============================================================

const styles: Record<string, React.CSSProperties> = {
  container: {
    width: 360,
    height: 500,
    background: "#f5f7fa",
    display: "flex",
    flexDirection: "column",
    overflow: "hidden",
    fontFamily:
      '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans SC", sans-serif',
  },
  header: {
    background: "linear-gradient(135deg, #667eea 0%, #764ba2 100%)",
    padding: "16px 20px",
    color: "#ffffff",
    flexShrink: 0,
  },
  headerTop: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: 700,
    letterSpacing: 0.5,
  },
  statusRow: {
    display: "flex",
    alignItems: "center",
    gap: 6,
    marginTop: 6,
    fontSize: 12,
    opacity: 0.9,
  },
  statusDot: (connected: boolean): React.CSSProperties => ({
    width: 8,
    height: 8,
    borderRadius: "50%",
    background: connected ? "#4ade80" : "#f87171",
    boxShadow: connected ? "0 0 6px #4ade80" : "0 0 6px #f87171",
  }),
  body: {
    flex: 1,
    overflowY: "auto",
    padding: "14px 16px",
    display: "flex",
    flexDirection: "column",
    gap: 14,
  },
  sectionTitle: {
    fontSize: 13,
    fontWeight: 600,
    color: "#374151",
    marginBottom: 6,
  },
  statsGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(3, 1fr)",
    gap: 8,
  },
  statCard: {
    background: "#ffffff",
    borderRadius: 10,
    padding: "12px 10px",
    textAlign: "center" as const,
    boxShadow: "0 1px 3px rgba(0,0,0,0.08)",
  },
  statValue: {
    fontSize: 22,
    fontWeight: 700,
    color: "#667eea",
    lineHeight: 1.1,
  },
  statLabel: {
    fontSize: 11,
    color: "#9ca3af",
    marginTop: 4,
  },
  actionGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(3, 1fr)",
    gap: 8,
  },
  actionBtn: {
    background: "#ffffff",
    border: "1px solid #e5e7eb",
    borderRadius: 10,
    padding: "10px 6px",
    display: "flex",
    flexDirection: "column" as const,
    alignItems: "center",
    gap: 4,
    cursor: "pointer",
    fontSize: 12,
    color: "#374151",
    transition: "box-shadow 0.15s, transform 0.15s",
    boxShadow: "0 1px 2px rgba(0,0,0,0.04)",
  },
  activityList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: 6,
    maxHeight: 120,
    overflowY: "auto",
  },
  activityItem: {
    display: "flex",
    alignItems: "flex-start",
    gap: 8,
    padding: "6px 10px",
    background: "#ffffff",
    borderRadius: 8,
    fontSize: 12,
    lineHeight: 1.5,
    boxShadow: "0 1px 2px rgba(0,0,0,0.04)",
  },
  activityDot: (type: string): React.CSSProperties => ({
    width: 6,
    height: 6,
    borderRadius: "50%",
    flexShrink: 0,
    marginTop: 5,
    background:
      type === "apply"
        ? "#3b82f6"
        : type === "message"
          ? "#f59e0b"
          : type === "interview"
            ? "#10b981"
            : "#9ca3af",
  }),
  activityText: {
    flex: 1,
    color: "#4b5563",
  },
  activityTime: {
    color: "#9ca3af",
    fontSize: 10,
    whiteSpace: "nowrap" as const,
  },
  toggleRow: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    background: "#ffffff",
    borderRadius: 10,
    padding: "10px 14px",
    boxShadow: "0 1px 2px rgba(0,0,0,0.04)",
  },
  toggleLabel: {
    fontSize: 13,
    fontWeight: 500,
    color: "#374151",
  },
  toggleSubLabel: {
    fontSize: 11,
    color: "#9ca3af",
  },
  toggleSwitch: (enabled: boolean): React.CSSProperties => ({
    width: 44,
    height: 24,
    borderRadius: 12,
    background: enabled ? "#667eea" : "#d1d5db",
    position: "relative" as const,
    cursor: "pointer",
    transition: "background 0.2s",
    flexShrink: 0,
  }),
  toggleKnob: (enabled: boolean): React.CSSProperties => ({
    width: 20,
    height: 20,
    borderRadius: "50%",
    background: "#ffffff",
    position: "absolute" as const,
    top: 2,
    left: enabled ? 22 : 2,
    transition: "left 0.2s",
    boxShadow: "0 1px 3px rgba(0,0,0,0.2)",
  }),
  footer: {
    borderTop: "1px solid #e5e7eb",
    padding: "10px 16px",
    display: "flex",
    justifyContent: "center",
    flexShrink: 0,
  },
  settingsLink: {
    fontSize: 12,
    color: "#667eea",
    cursor: "pointer",
    textDecoration: "none",
    background: "none",
    border: "none",
    padding: 0,
  },
  emptyState: {
    textAlign: "center" as const,
    color: "#9ca3af",
    fontSize: 12,
    padding: "10px 0",
  },
};

// ============================================================
// 组件
// ============================================================

const App: React.FC = () => {
  const [connected, setConnected] = useState(false);
  const [stats, setStats] = useState<QuickStats>({
    todayApplications: 0,
    unreadMessages: 0,
    upcomingInterviews: 0,
  });
  const [activities, setActivities] = useState<ActivityItem[]>([]);
  const [autoReply, setAutoReply] = useState(false);
  const [loading, setLoading] = useState(true);

  // ---- 获取连接状态 ----
  const fetchConnectionStatus = useCallback(() => {
    try {
      chrome.runtime.sendMessage(
        { type: "get_status" },
        (response: ConnectionStatus | undefined) => {
          if (chrome.runtime.lastError) {
            setConnected(false);
            return;
          }
          setConnected(response?.connected ?? false);
        },
      );
    } catch {
      setConnected(false);
    }
  }, []);

  // ---- 获取统计数据 ----
  const fetchStats = useCallback(async () => {
    try {
      // 尝试从后台获取统计
      const response = await new Promise<QuickStats | undefined>((resolve) => {
        chrome.runtime.sendMessage({ type: "get_stats" }, (resp) => {
          if (chrome.runtime.lastError) {
            resolve(undefined);
            return;
          }
          resolve(resp as QuickStats | undefined);
        });
      });

      if (response) {
        setStats(response);
      }

      // 获取活动动态
      const activityResp = await new Promise<ActivityItem[] | undefined>(
        (resolve) => {
          chrome.runtime.sendMessage(
            { type: "get_recent_activities", limit: 5 },
            (resp) => {
              if (chrome.runtime.lastError) {
                resolve(undefined);
                return;
              }
              resolve(resp as ActivityItem[] | undefined);
            },
          );
        },
      );

      if (activityResp && activityResp.length > 0) {
        setActivities(activityResp);
      }

      // 获取自动回复状态
      const replyResp = await new Promise<AutoReplyState | undefined>(
        (resolve) => {
          chrome.runtime.sendMessage({ type: "get_auto_reply_state" }, (resp) => {
            if (chrome.runtime.lastError) {
              resolve(undefined);
              return;
            }
            resolve(resp as AutoReplyState | undefined);
          });
        },
      );

      if (replyResp) {
        setAutoReply(replyResp.enabled);
      }
    } catch (err) {
      console.warn("[JobHunter] 获取统计数据失败:", err);
    } finally {
      setLoading(false);
    }
  }, []);

  // ---- 切换自动回复 ----
  const toggleAutoReply = useCallback(() => {
    const newState = !autoReply;
    setAutoReply(newState);

    chrome.runtime.sendMessage({
      type: "set_auto_reply",
      enabled: newState,
    });
  }, [autoReply]);

  // ---- 打开新标签页 ----
  const openTab = useCallback((path: string) => {
    try {
      chrome.runtime.sendMessage({
        type: "open_tab",
        url: chrome.runtime.getURL(path),
      });
    } catch {
      // 备用方案
      window.open(chrome.runtime.getURL(path), "_blank");
    }
  }, []);

  // ---- 格式化时间 ----
  const formatTime = (isoStr: string): string => {
    try {
      const date = new Date(isoStr);
      const now = new Date();
      const diffMs = now.getTime() - date.getTime();
      const diffMin = Math.floor(diffMs / 60000);

      if (diffMin < 1) return "刚刚";
      if (diffMin < 60) return `${diffMin}分钟前`;
      const diffHour = Math.floor(diffMin / 60);
      if (diffHour < 24) return `${diffHour}小时前`;
      const diffDay = Math.floor(diffHour / 24);
      if (diffDay <= 7) return `${diffDay}天前`;
      return date.toLocaleDateString("zh-CN");
    } catch {
      return "";
    }
  };

  // ---- 初始化 ----
  useEffect(() => {
    fetchConnectionStatus();
    fetchStats();

    // 定期刷新连接状态
    const connInterval = setInterval(fetchConnectionStatus, 5000);
    // 定期刷新数据
    const dataInterval = setInterval(fetchStats, 30000);

    return () => {
      clearInterval(connInterval);
      clearInterval(dataInterval);
    };
  }, [fetchConnectionStatus, fetchStats]);

  // ============================================================
  // 渲染
  // ============================================================

  return (
    <div style={styles.container}>
      {/* 头部 */}
      <div style={styles.header}>
        <div style={styles.headerTop}>
          <span style={styles.headerTitle}>🎯 Job Hunter</span>
          <span style={{ fontSize: 11, opacity: 0.75 }}>v1.0</span>
        </div>
        <div style={styles.statusRow}>
          <span style={styles.statusDot(connected)} />
          <span>{connected ? "已连接 · 监控中" : "未连接"}</span>
        </div>
      </div>

      {/* 主体 */}
      <div style={styles.body}>
        {/* 快速统计 */}
        <div>
          <div style={styles.sectionTitle}>📊 今日概览</div>
          <div style={styles.statsGrid}>
            <div style={styles.statCard}>
              <div style={styles.statValue}>
                {loading ? "-" : stats.todayApplications}
              </div>
              <div style={styles.statLabel}>投递次数</div>
            </div>
            <div style={styles.statCard}>
              <div style={styles.statValue}>
                {loading ? "-" : stats.unreadMessages}
              </div>
              <div style={styles.statLabel}>未读消息</div>
            </div>
            <div style={styles.statCard}>
              <div style={styles.statValue}>
                {loading ? "-" : stats.upcomingInterviews}
              </div>
              <div style={styles.statLabel}>待面试</div>
            </div>
          </div>
        </div>

        {/* 快捷操作 */}
        <div>
          <div style={styles.sectionTitle}>⚡ 快捷操作</div>
          <div style={styles.actionGrid}>
            <button
              style={styles.actionBtn}
              onClick={() => openTab("/jobs")}
              onMouseEnter={(e) => {
                e.currentTarget.style.boxShadow = "0 4px 12px rgba(102,126,234,0.25)";
                e.currentTarget.style.transform = "translateY(-1px)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.boxShadow = "0 1px 2px rgba(0,0,0,0.04)";
                e.currentTarget.style.transform = "translateY(0)";
              }}
            >
              <span style={{ fontSize: 20 }}>🔍</span>
              <span>搜索岗位</span>
            </button>
            <button
              style={styles.actionBtn}
              onClick={() => openTab("/resumes")}
              onMouseEnter={(e) => {
                e.currentTarget.style.boxShadow = "0 4px 12px rgba(102,126,234,0.25)";
                e.currentTarget.style.transform = "translateY(-1px)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.boxShadow = "0 1px 2px rgba(0,0,0,0.04)";
                e.currentTarget.style.transform = "translateY(0)";
              }}
            >
              <span style={{ fontSize: 20 }}>📄</span>
              <span>我的简历</span>
            </button>
            <button
              style={styles.actionBtn}
              onClick={() => openTab("/messages")}
              onMouseEnter={(e) => {
                e.currentTarget.style.boxShadow = "0 4px 12px rgba(102,126,234,0.25)";
                e.currentTarget.style.transform = "translateY(-1px)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.boxShadow = "0 1px 2px rgba(0,0,0,0.04)";
                e.currentTarget.style.transform = "translateY(0)";
              }}
            >
              <span style={{ fontSize: 20 }}>💬</span>
              <span>消息中心</span>
            </button>
          </div>
        </div>

        {/* 最近活动 */}
        <div>
          <div style={styles.sectionTitle}>📋 最近动态</div>
          {activities.length === 0 ? (
            <div style={styles.emptyState}>
              {loading ? "加载中..." : "暂无活动记录"}
            </div>
          ) : (
            <div style={styles.activityList}>
              {activities.map((item) => (
                <div key={item.id} style={styles.activityItem}>
                  <span style={styles.activityDot(item.type)} />
                  <span style={styles.activityText}>
                    {item.platform ? `[${item.platform}] ` : ""}
                    {item.text}
                  </span>
                  <span style={styles.activityTime}>
                    {formatTime(item.time)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* 自动回复开关 */}
        <div style={styles.toggleRow}>
          <div>
            <div style={styles.toggleLabel}>🤖 自动回复</div>
            <div style={styles.toggleSubLabel}>
              {autoReply ? "已开启 · 自动回复新消息" : "已关闭 · 不自动回复"}
            </div>
          </div>
          <div
            style={styles.toggleSwitch(autoReply)}
            onClick={toggleAutoReply}
            role="switch"
            aria-checked={autoReply}
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                toggleAutoReply();
              }
            }}
          >
            <div style={styles.toggleKnob(autoReply)} />
          </div>
        </div>
      </div>

      {/* 底部 */}
      <div style={styles.footer}>
        <button
          style={styles.settingsLink}
          onClick={() => openTab("/settings")}
        >
          ⚙️ 设置
        </button>
      </div>
    </div>
  );
};

export default App;

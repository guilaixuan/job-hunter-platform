"use client";

import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  Send,
  Bot,
  User,
  MessageCircle,
  Search,
  ArrowLeft,
  AlertCircle,
  RefreshCw,
  ChevronLeft,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { cn, formatRelativeDate } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth-store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Card } from "@/components/ui/card";

/* ================================================================
   Types
   ================================================================ */

interface Conversation {
  platform: string;
  peer_id: string;
  peer_name: string;
  latest_content: string;
  latest_direction: string;
  latest_timestamp: string;
  unread_count: number;
  latest_is_auto_reply: boolean;
}

interface Message {
  id: string;
  sender_id: string;
  receiver_id: string;
  content: string;
  timestamp: string;
  is_read?: boolean;
  direction: "incoming" | "outgoing";
  sender_id?: string;
  receiver_id?: string;
  is_auto_reply: boolean;
}

/* ================================================================
   Constants
   ================================================================ */

const PLATFORM_LABELS: Record<string, string> = {
  boss: "Boss直聘",
  zhilian: "智联招聘",
  "51job": "前程无忧",
  shixiseng: "实习僧",
  lagou: "拉勾",
  nowcoder: "牛客网",
};

const PLATFORM_COLORS: Record<string, string> = {
  boss: "bg-blue-500",
  zhilian: "bg-emerald-500",
  "51job": "bg-amber-500",
  shixiseng: "bg-purple-500",
  lagou: "bg-sky-500",
  nowcoder: "bg-pink-500",
};

const AVATAR_COLORS = [
  "bg-blue-500",
  "bg-emerald-500",
  "bg-violet-500",
  "bg-amber-500",
  "bg-rose-500",
  "bg-cyan-500",
  "bg-pink-500",
  "bg-teal-500",
];

function getAvatarColor(name: string): string {
  let hash = 0;
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash);
  }
  return AVATAR_COLORS[Math.abs(hash) % AVATAR_COLORS.length];
}

/* ================================================================
   Helpers
   ================================================================ */

function formatMessageTime(dateStr: string): string {
  const d = new Date(dateStr);
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const target = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const diffMs = today.getTime() - target.getTime();
  const diffDays = Math.round(diffMs / 86400000);

  if (diffDays === 0) {
    return new Intl.DateTimeFormat("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(d);
  }
  if (diffDays === 1) return "昨天";
  if (diffDays < 7) {
    const days = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
    return days[d.getDay()];
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  }).format(d);
}

function shouldShowTimestamp(
  messages: Message[],
  index: number,
): boolean {
  if (index === 0) return true;
  const current = new Date(messages[index].timestamp);
  const prev = new Date(messages[index - 1].timestamp);
  const diffMin = (current.getTime() - prev.getTime()) / 60000;
  return diffMin > 5;
}

function formatChatTime(dateStr: string): string {
  const d = new Date(dateStr);
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

/* ================================================================
   Skeleton Components
   ================================================================ */

function ConversationSkeleton() {
  return (
    <div className="space-y-0">
      {Array.from({ length: 8 }).map((_, i) => (
        <div
          key={i}
          className="flex items-center gap-3 px-4 py-3.5"
        >
          <Skeleton className="h-10 w-10 shrink-0 rounded-full" />
          <div className="flex-1 min-w-0 space-y-1.5">
            <div className="flex items-center justify-between">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="h-3 w-12" />
            </div>
            <Skeleton className="h-3.5 w-3/4" />
          </div>
        </div>
      ))}
    </div>
  );
}

function ChatSkeleton() {
  return (
    <div className="flex-1 flex flex-col items-center justify-center p-8">
      <Skeleton className="h-10 w-10 rounded-full mb-4" />
      <Skeleton className="h-4 w-48 mb-2" />
      <Skeleton className="h-3 w-32" />
    </div>
  );
}

/* ================================================================
   Conversation List Item
   ================================================================ */

function ConversationItem({
  conv,
  isActive,
  onClick,
}: {
  conv: Conversation;
  isActive: boolean;
  onClick: () => void;
}) {
  const initial = conv.peer_name.charAt(0);
  const avatarColor = getAvatarColor(conv.peer_name);

  return (
    <button
      onClick={onClick}
      className={cn(
        "flex items-center gap-3 w-full px-4 py-3.5 text-left transition-all duration-150",
        "hover:bg-[var(--color-bg-tertiary)]",
        isActive
          ? "border-l-[3px] border-l-[var(--color-accent)] bg-[var(--color-accent-light)] pl-[13px]"
          : "border-l-[3px] border-l-transparent",
      )}
    >
      {/* Avatar */}
      <div className="relative shrink-0">
        <div
          className={cn(
            "flex h-10 w-10 items-center justify-center rounded-full text-sm font-bold text-white",
            avatarColor,
          )}
        >
          {initial}
        </div>
        {conv.latest_is_auto_reply && (
          <span className="absolute -right-0.5 -bottom-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-white dark:bg-slate-800">
            <Bot className="h-3 w-3 text-[var(--color-accent)]" />
          </span>
        )}
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between">
          <span className="text-sm font-medium text-[var(--color-text-primary)] truncate">
            {conv.peer_name}
          </span>
          <span className="text-[11px] text-[var(--color-text-muted)] shrink-0 ml-2">
            {formatMessageTime(conv.latest_timestamp)}
          </span>
        </div>
        <div className="flex items-center justify-between mt-0.5">
          <span className="text-xs text-[var(--color-text-secondary)] truncate">
            {conv.latest_content || "暂无不消息"}
          </span>
          {conv.unread_count > 0 && (
            <span className="ml-2 inline-flex h-5 min-w-[1.25rem] items-center justify-center rounded-full bg-[var(--color-accent)] px-1.5 text-[10px] font-semibold text-white">
              {conv.unread_count > 99 ? "99+" : conv.unread_count}
            </span>
          )}
        </div>
      </div>
    </button>
  );
}

/* ================================================================
   Message Bubble
   ================================================================ */

function MessageBubble({
  message,
  prevSenderType,
}: {
  message: Message;
  prevSenderType: string | null;
}) {
  const isSelf = message.direction === "outgoing";
  const isAutoReply = message.is_auto_reply;
  const isConsecutive = prevSenderType === message.direction;

  return (
    <div
      className={cn(
        "flex mb-0.5",
        isSelf ? "justify-end" : "justify-start",
        !isConsecutive && (isSelf ? "mt-3" : "mt-3"),
      )}
    >
      {/* Peer avatar (only show on first message in group) */}
      {!isSelf && !isConsecutive && (
        <div className="mr-2 shrink-0 self-end">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-300 dark:bg-slate-600">
            <User className="h-4 w-4 text-white" />
          </div>
        </div>
      )}
      {!isSelf && isConsecutive && <div className="w-8 mr-2 shrink-0" />}

      <div className={cn("max-w-[75%]", isSelf ? "order-first mr-2" : "")}>
        {/* Bubble */}
        <div
          className={cn(
            "relative px-3.5 py-2 rounded-2xl text-sm leading-relaxed break-words",
            isSelf &&
              "bg-[var(--color-accent)] text-white rounded-br-md",
            isAutoReply &&
              "bg-blue-50 border border-blue-200 text-slate-700 rounded-bl-md dark:bg-blue-950 dark:border-blue-800 dark:text-slate-200",
            !isSelf &&
              !isAutoReply &&
              "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)] rounded-bl-md",
          )}
        >
          {/* Auto-reply indicator */}
          {isAutoReply && (
            <span className="inline-flex items-center gap-1 text-[10px] text-blue-500 dark:text-blue-400 mb-1 font-medium">
              <Bot className="h-3 w-3" />
              AI 自动回复
            </span>
          )}
          {isAutoReply && <br />}
          {message.content}
        </div>
      </div>
    </div>
  );
}

/* ================================================================
   Chat View
   ================================================================ */

function ChatView({
  platform,
  peerId,
  peerName,
  autoReplyEnabled,
  onBack,
}: {
  platform: string;
  peerId: string;
  peerName: string;
  autoReplyEnabled: boolean;
  onBack: () => void;
}) {
  const queryClient = useQueryClient();
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [newMessage, setNewMessage] = useState("");

  // ── Query: Fetch messages ────────────────────────────────────

  const {
    data: messages,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery<Message[]>({
    queryKey: ["messages", platform, peerId],
    queryFn: () =>
      api.get<Message[]>(`/messages/${platform}/${peerId}`),
    enabled: !!platform && !!peerId,
  });

  // ── Mutation: Send message ───────────────────────────────────

  const sendMutation = useMutation({
    mutationFn: (content: string) =>
      api.post("/messages/send", {
        platform,
        peer_id: peerId,
        content,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["messages", platform, peerId],
      });
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });

  // ── Mutation: Mark read ──────────────────────────────────────

  const markReadMutation = useMutation({
    mutationFn: (messageIds: string[]) =>
      api.post("/messages/mark-read", {
        message_ids: messageIds,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });

  // ── Mark unread messages as read ─────────────────────────────

  useEffect(() => {
    if (messages && messages.length > 0) {
      const unreadIds = messages
        .filter((m) => m.is_read === false)
        .map((m) => m.id);
      if (unreadIds.length > 0) {
        markReadMutation.mutate(unreadIds);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages]);

  // ── Auto-scroll to bottom ────────────────────────────────────

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Focus input on mount
  useEffect(() => {
    inputRef.current?.focus();
  }, [platform, peerId]);

  // ── Handlers ─────────────────────────────────────────────────

  const handleSend = useCallback(() => {
    const trimmed = newMessage.trim();
    if (!trimmed || sendMutation.isPending) return;
    sendMutation.mutate(trimmed, {
      onSuccess: () => setNewMessage(""),
    });
  }, [newMessage, sendMutation]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    },
    [handleSend],
  );

  // ── Loading State ────────────────────────────────────────────

  if (isLoading) {
    return (
      <div className="flex-1 flex flex-col">
        {/* Chat header */}
        <div className="flex items-center gap-3 border-b border-[var(--color-border)] px-4 py-3">
          <Button variant="ghost" size="icon" className="lg:hidden shrink-0" onClick={onBack}>
            <ChevronLeft className="h-5 w-5" />
          </Button>
          <Skeleton className="h-5 w-32" />
        </div>
        <div className="flex-1 flex items-center justify-center">
          <Skeleton className="h-6 w-6 rounded-full animate-spin" />
        </div>
      </div>
    );
  }

  // ── Render ───────────────────────────────────────────────────

  return (
    <div className="flex-1 flex flex-col min-w-0">
      {/* ── Chat Header ── */}
      <div className="flex items-center gap-3 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-4 py-3">
        {/* Mobile back button */}
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden shrink-0"
          onClick={onBack}
        >
          <ChevronLeft className="h-5 w-5" />
        </Button>

        {/* Peer info */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-[var(--color-text-primary)] truncate">
              {peerName}
            </span>
            <Badge variant="outline" className="text-[10px] shrink-0">
              {PLATFORM_LABELS[platform] ?? platform}
            </Badge>
          </div>
        </div>

        {/* Auto-reply status */}
        {autoReplyEnabled && (
          <div className="flex items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-1 text-[11px] text-blue-600 dark:bg-blue-950 dark:text-blue-400">
            <Bot className="h-3 w-3" />
            <span className="hidden sm:inline">自动回复中</span>
          </div>
        )}
      </div>

      {/* ── Message List ── */}
      <div className="flex-1 overflow-y-auto px-4 py-3 bg-[var(--color-bg-primary)]">
        {/* Error state */}
        {isError && (
          <div className="flex flex-col items-center justify-center py-16">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-red-100 dark:bg-red-950 mb-4">
              <AlertCircle className="h-6 w-6 text-red-600 dark:text-red-400" />
            </div>
            <p className="text-sm font-medium text-red-700 dark:text-red-400">
              加载失败
            </p>
            <p className="mt-1 text-xs text-red-600/80 dark:text-red-400/70">
              {error instanceof Error ? error.message : "获取消息失败"}
            </p>
            <Button variant="outline" size="sm" onClick={() => refetch()} className="mt-4">
              <RefreshCw className="h-3.5 w-3.5" />
              重试
            </Button>
          </div>
        )}

        {/* Messages */}
        {messages &&
          (messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full py-16">
              <div className="flex h-16 w-16 items-center justify-center rounded-3xl bg-[var(--color-bg-tertiary)] mb-4">
                <MessageCircle className="h-8 w-8 text-[var(--color-text-muted)]" />
              </div>
              <p className="text-sm text-[var(--color-text-secondary)]">
                暂无消息记录
              </p>
              <p className="text-xs text-[var(--color-text-muted)] mt-1">
                发送第一条消息开始对话
              </p>
            </div>
          ) : (
            messages.map((msg, idx) => {
              const prev = idx > 0 ? messages[idx - 1].direction : null;
              const showTimestamp = shouldShowTimestamp(messages, idx);

              return (
                <div key={msg.id}>
                  {showTimestamp && (
                    <div className="flex justify-center my-3">
                      <span className="text-[11px] text-[var(--color-text-muted)] bg-[var(--color-bg-primary)] px-2 py-0.5 rounded">
                        {formatChatTime(msg.timestamp)}
                      </span>
                    </div>
                  )}
                  <MessageBubble
                    message={msg}
                    prevSenderType={prev}
                  />
                </div>
              );
            })
          ))}
        <div ref={messagesEndRef} />
      </div>

      {/* ── Input Area ── */}
      <div className="border-t border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-4 py-3">
        {autoReplyEnabled && (
          <div className="flex items-center gap-1.5 mb-2 text-[11px] text-blue-500 dark:text-blue-400">
            <Bot className="h-3.5 w-3.5" />
            <span>AI 自动回复已开启</span>
          </div>
        )}
        <div className="flex items-center gap-2">
          <Input
            ref={inputRef}
            value={newMessage}
            onChange={(e) => setNewMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入消息..."
            className="flex-1"
            disabled={sendMutation.isPending}
          />
          <Button
            size="icon"
            onClick={handleSend}
            disabled={!newMessage.trim() || sendMutation.isPending}
            className="shrink-0"
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}

/* ================================================================
   Empty Chat State
   ================================================================ */

function EmptyChat() {
  return (
    <div className="hidden lg:flex flex-1 flex-col items-center justify-center bg-[var(--color-bg-primary)] p-8">
      <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-gradient-to-br from-indigo-100 via-violet-100 to-purple-100 dark:from-indigo-950 dark:via-violet-950 dark:to-purple-950 mb-6 shadow-inner">
        <MessageCircle className="h-10 w-10 text-indigo-400 dark:text-indigo-300" />
      </div>
      <h3 className="text-lg font-semibold text-[var(--color-text-secondary)]">
        选择一个会话开始聊天
      </h3>
      <p className="mt-1.5 text-sm text-[var(--color-text-muted)]">
        从左侧选择一个对话或开始新的沟通
      </p>
    </div>
  );
}

/* ================================================================
   Page Component
   ================================================================ */

export default function MessagesPage() {
  const router = useRouter();
  const { token, isAuthenticated } = useAuthStore();

  const [activePlatform, setActivePlatform] = useState<string | null>(null);
  const [activePeerId, setActivePeerId] = useState<string | null>(null);
  const [activePeerName, setActivePeerName] = useState("");
  const [activeAutoReply, setActiveAutoReply] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [mobileShowChat, setMobileShowChat] = useState(false);

  // ── Auth check ───────────────────────────────────────────────

  useEffect(() => {
    if (!isAuthenticated && !token) {
      router.replace(`/login?redirect=${encodeURIComponent("/messages")}`);
    }
  }, [isAuthenticated, token, router]);

  // ── Query: Fetch conversations ───────────────────────────────

  const {
    data: conversations,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery<Conversation[]>({
    queryKey: ["conversations"],
    queryFn: () => api.get<Conversation[]>("/messages"),
    enabled: !!token,
    refetchInterval: 15_000, // Poll every 15s for new messages
  });

  // ── Filtered conversations ───────────────────────────────────

  const filteredConversations = useMemo(() => {
    if (!conversations) return [];
    if (!searchQuery.trim()) return conversations;
    const q = searchQuery.toLowerCase();
    return conversations.filter(
      (c) =>
        c.peer_name.toLowerCase().includes(q) ||
        c.latest_content.toLowerCase().includes(q),
    );
  }, [conversations, searchQuery]);

  // ── Handlers ─────────────────────────────────────────────────

  const selectConversation = useCallback(
    (conv: Conversation) => {
      setActivePlatform(conv.platform);
      setActivePeerId(conv.peer_id);
      setActivePeerName(conv.peer_name);
      setActiveAutoReply(conv.latest_is_auto_reply);
      setMobileShowChat(true);
    },
    [],
  );

  const handleBack = useCallback(() => {
    setMobileShowChat(false);
  }, []);

  // ── Not authenticated yet ────────────────────────────────────

  if (!isAuthenticated && !token) {
    return null;
  }

  return (
    <div className="flex h-[calc(100vh-3.5rem)]">
      {/* ── Left Panel: Conversation List ── */}
      <div
        className={cn(
          "flex flex-col border-r border-[var(--color-border)] bg-[var(--color-bg-secondary)]",
          "w-full lg:w-[320px] lg:min-w-[320px]",
          mobileShowChat ? "hidden lg:flex" : "flex",
        )}
      >
        {/* Header */}
        <div className="border-b border-[var(--color-border)] px-4 py-3.5">
          <h2 className="text-base font-bold text-[var(--color-text-primary)]">
            消息
          </h2>
        </div>

        {/* Search */}
        <div className="px-3 py-2.5">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--color-text-muted)]" />
            <Input
              placeholder="搜索会话..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-9 h-9 text-sm"
            />
          </div>
        </div>

        {/* Conversation list */}
        <div className="flex-1 overflow-y-auto">
          {/* Loading */}
          {isLoading && <ConversationSkeleton />}

          {/* Error */}
          {isError && !isLoading && (
            <div className="flex flex-col items-center justify-center py-12 px-4">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-red-100 dark:bg-red-950 mb-4">
                <AlertCircle className="h-6 w-6 text-red-600 dark:text-red-400" />
              </div>
              <p className="text-sm font-medium text-red-700 dark:text-red-400">
                加载失败
              </p>
              <p className="mt-1 text-xs text-red-600/80 dark:text-red-400/70">
                {error instanceof Error ? error.message : "获取会话列表失败"}
              </p>
              <Button variant="outline" size="sm" onClick={() => refetch()} className="mt-4">
                <RefreshCw className="h-3.5 w-3.5" />
                重试
              </Button>
            </div>
          )}

          {/* Empty */}
          {!isLoading && !isError && conversations && conversations.length === 0 && (
            <div className="flex flex-col items-center justify-center py-16 px-4">
              <div className="flex h-16 w-16 items-center justify-center rounded-3xl bg-[var(--color-bg-tertiary)] mb-4">
                <MessageCircle className="h-8 w-8 text-[var(--color-text-muted)]" />
              </div>
              <p className="text-sm font-medium text-[var(--color-text-secondary)]">
                暂无消息
              </p>
              <p className="mt-1 text-xs text-[var(--color-text-muted)] text-center">
                还没有任何会话，去投递简历开始沟通吧
              </p>
            </div>
          )}

          {/* Conversation items */}
          {!isLoading &&
            !isError &&
            filteredConversations.map((conv) => (
              <ConversationItem
                key={`${conv.platform}-${conv.peer_id}`}
                conv={conv}
                isActive={
                  activePlatform === conv.platform &&
                  activePeerId === conv.peer_id
                }
                onClick={() => selectConversation(conv)}
              />
            ))}

          {/* No search results */}
          {!isLoading &&
            !isError &&
            conversations &&
            conversations.length > 0 &&
            filteredConversations.length === 0 && (
              <div className="flex flex-col items-center justify-center py-12 px-4">
                <Search className="h-8 w-8 text-[var(--color-text-muted)] mb-3" />
                <p className="text-sm text-[var(--color-text-secondary)]">
                  未找到匹配的会话
                </p>
              </div>
            )}
        </div>
      </div>

      {/* ── Right Panel: Chat View or Empty ── */}
      {activePlatform && activePeerId ? (
        <ChatView
          platform={activePlatform}
          peerId={activePeerId}
          peerName={activePeerName}
          autoReplyEnabled={activeAutoReply}
          onBack={handleBack}
        />
      ) : (
        <EmptyChat />
      )}
    </div>
  );
}

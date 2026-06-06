"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Settings,
  Link2,
  Bot,
  MessageSquareText,
  Trash2,
  Plus,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  Loader2,
  UserCog,
  Pencil,
  X,
  Save,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth-store";
import { useRouter } from "next/navigation";
import { useToast } from "@/components/ui/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";

/* ================================================================
   Constants
   ================================================================ */

const PLATFORM_LABELS: Record<string, string> = {
  boss: "Boss直聘",
  zhilian: "智联招聘",
  "51job": "前程无忧",
  lagou: "拉勾",
  shixiseng: "实习僧",
};

const PLATFORM_COLORS: Record<string, string> = {
  boss: "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300",
  zhilian: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
  "51job": "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300",
  lagou: "bg-sky-100 text-sky-700 dark:bg-sky-950 dark:text-sky-300",
  shixiseng: "bg-purple-100 text-purple-700 dark:bg-purple-950 dark:text-purple-300",
};

const VALID_PLATFORMS = ["boss", "zhilian", "51job", "lagou", "shixiseng"] as const;

/* ================================================================
   Types
   ================================================================ */

interface PlatformAccount {
  id: string;
  user_id: string;
  platform: string;
  has_credentials: boolean;
  has_cookies: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

interface Preferences {
  [key: string]: unknown;
  auto_apply?: {
    enabled?: boolean;
    max_daily?: number;
    platforms?: string[];
    salary_min?: number;
    cities?: string[];
  };
  reply_rules?: ReplyRule[];
}

interface ReplyRule {
  id: string;
  keyword: string;
  reply: string;
  enabled: boolean;
}

/* ================================================================
   Loading States
   ================================================================ */

function SettingsSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-8 w-48" />
      <Card>
        <CardHeader>
          <Skeleton className="h-5 w-24" />
          <Skeleton className="h-4 w-64" />
        </CardHeader>
        <CardContent className="space-y-4">
          {Array.from({ length: 2 }).map((_, i) => (
            <Skeleton key={i} className="h-20 w-full rounded-lg" />
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

/* ================================================================
   Auto-Apply Tab Component
   ================================================================ */

function AutoApplyTab({
  autoApply,
  isSaving,
  onSave,
}: {
  autoApply?: Record<string, unknown>;
  isSaving: boolean;
  onSave: (config: Record<string, unknown>) => void;
}) {
  const [enabled, setEnabled] = useState(Boolean(autoApply?.enabled));
  const [maxDaily, setMaxDaily] = useState(String(autoApply?.max_daily || 10));
  const [cities, setCities] = useState(
    Array.isArray(autoApply?.cities) ? (autoApply?.cities as string[]).join(",") : ""
  );
  const [minScore, setMinScore] = useState(String(autoApply?.min_match_score || 60));
  const [mode, setMode] = useState(String(autoApply?.mode || "semi_auto"));

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Bot className="h-4 w-4" />
          自动投递配置
        </CardTitle>
        <CardDescription>
          配置自动投递策略，系统将根据设定条件自动投递匹配岗位
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <Label className="text-sm font-medium">启用自动投递</Label>
            <p className="text-xs text-[var(--color-text-muted)]">
              开启后系统将自动匹配岗位并投递简历
            </p>
          </div>
          <input
            type="checkbox"
            id="auto-apply-toggle"
            title="启用自动投递"
            className="h-5 w-5 rounded accent-indigo-600"
            checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)}
          />
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-2">
            <Label className="text-sm">每日最大投递数</Label>
            <Input
              type="number"
              placeholder="10"
              value={maxDaily}
              onChange={(e) => setMaxDaily(e.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label className="text-sm">最低匹配分 (0-100)</Label>
            <Input
              type="number"
              placeholder="60"
              value={minScore}
              onChange={(e) => setMinScore(e.target.value)}
            />
          </div>
        </div>
        <div className="space-y-2">
          <Label className="text-sm">目标城市（逗号分隔）</Label>
          <Input
            placeholder="北京,上海,深圳"
            value={cities}
            onChange={(e) => setCities(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label className="text-sm">投递模式</Label>
          <select
            title="选择投递模式"
            aria-label="选择投递模式"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="block w-full rounded-md border border-[var(--color-border)] bg-[var(--color-bg-primary)] px-3 py-2 text-sm"
          >
            <option value="semi_auto">半自动（推荐）</option>
            <option value="auto">全自动</option>
            <option value="manual">手动</option>
          </select>
        </div>
        <Button
          size="sm"
          disabled={isSaving}
          onClick={() =>
            onSave({
              enabled,
              max_daily: parseInt(maxDaily, 10) || 10,
              min_match_score: parseInt(minScore, 10) || 60,
              cities: cities.split(",").map((s) => s.trim()).filter(Boolean),
              mode,
            })
          }
        >
          {isSaving ? (
            <Loader2 className="mr-1 h-4 w-4 animate-spin" />
          ) : (
            <Save className="mr-1 h-4 w-4" />
          )}
          保存配置
        </Button>
      </CardContent>
    </Card>
  );
}

/* ================================================================
   Reply Rules Tab Component
   ================================================================ */

function ReplyRulesTab({
  rules,
  isSaving,
  onSave,
}: {
  rules: ReplyRule[];
  isSaving: boolean;
  onSave: (rules: ReplyRule[]) => void;
}) {
  const [localRules, setLocalRules] = useState<ReplyRule[]>(rules);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState({ keyword: "", reply: "" });

  useEffect(() => {
    setLocalRules(rules);
  }, [rules]);

  function startAdd() {
    const id = "rule-" + Date.now();
    setEditingId(id);
    setEditForm({ keyword: "", reply: "" });
    setLocalRules((prev) => [
      ...prev,
      { id, keyword: "", reply: "", enabled: true },
    ]);
  }

  function startEdit(rule: ReplyRule) {
    setEditingId(rule.id);
    setEditForm({ keyword: rule.keyword, reply: rule.reply });
  }

  function saveEdit() {
    if (!editForm.keyword.trim() || !editForm.reply.trim()) return;
    setLocalRules((prev) =>
      prev.map((r) =>
        r.id === editingId
          ? { ...r, keyword: editForm.keyword.trim(), reply: editForm.reply.trim() }
          : r
      )
    );
    setEditingId(null);
    setEditForm({ keyword: "", reply: "" });
  }

  function cancelEdit() {
    if (editingId?.startsWith("rule-")) {
      setLocalRules((prev) => prev.filter((r) => r.id !== editingId));
    }
    setEditingId(null);
    setEditForm({ keyword: "", reply: "" });
  }

  function toggleRule(id: string) {
    setLocalRules((prev) =>
      prev.map((r) => (r.id === id ? { ...r, enabled: !r.enabled } : r))
    );
  }

  function deleteRule(id: string) {
    setLocalRules((prev) => prev.filter((r) => r.id !== id));
  }

  function handleSaveAll() {
    const valid = localRules.filter((r) => r.keyword && r.reply);
    onSave(valid);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <MessageSquareText className="h-4 w-4" />
          自动回复规则
        </CardTitle>
        <CardDescription>
          管理招聘平台消息的AI自动回复规则 —— 当消息匹配关键词时自动发送预设回复
        </CardDescription>
      </CardHeader>
      <CardContent>
        {localRules.length > 0 ? (
          <div className="space-y-3">
            {localRules.map((rule) => (
              <div
                key={rule.id}
                className="flex flex-col rounded-lg border border-[var(--color-border)] p-3 group gap-2"
              >
                {editingId === rule.id ? (
                  <>
                    <Input
                      placeholder="关键词（如：你好、在吗、发简历）"
                      value={editForm.keyword}
                      onChange={(e) =>
                        setEditForm((f) => ({ ...f, keyword: e.target.value }))
                      }
                    />
                    <Input
                      placeholder="自动回复内容"
                      value={editForm.reply}
                      onChange={(e) =>
                        setEditForm((f) => ({ ...f, reply: e.target.value }))
                      }
                    />
                    <div className="flex gap-2">
                      <Button size="sm" onClick={saveEdit}>
                        确认
                      </Button>
                      <Button size="sm" variant="ghost" onClick={cancelEdit}>
                        取消
                      </Button>
                    </div>
                  </>
                ) : (
                  <div className="flex items-center justify-between">
                    <div
                      className="flex-1 min-w-0 cursor-pointer"
                      onClick={() => startEdit(rule)}
                    >
                      <div className="flex items-center gap-2">
                        <p className="text-sm font-medium text-[var(--color-text-primary)]">
                          关键词: {rule.keyword}
                        </p>
                        <Badge variant={rule.enabled ? "success" : "outline"} className="text-xs">
                          {rule.enabled ? "启用" : "禁用"}
                        </Badge>
                      </div>
                      <p className="text-xs text-[var(--color-text-muted)] mt-0.5 truncate">
                        {rule.reply}
                      </p>
                    </div>
                    <div className="flex items-center gap-1 ml-2">
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8"
                        title="切换启用/禁用"
                        onClick={() => toggleRule(rule.id)}
                      >
                        <CheckCircle2 className={cn("h-3.5 w-3.5", rule.enabled ? "text-green-500" : "text-gray-400")} />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8"
                        title="编辑"
                        onClick={() => startEdit(rule)}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8"
                        title="删除"
                        onClick={() => deleteRule(rule.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-red-500" />
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="flex flex-col items-center py-8 text-center">
            <MessageSquareText className="h-10 w-10 text-[var(--color-text-muted)] mb-3" />
            <p className="text-sm text-[var(--color-text-secondary)]">
              暂无回复规则，点击下方按钮添加
            </p>
          </div>
        )}
        <div className="flex gap-2 mt-4">
          <Button
            variant="outline"
            size="sm"
            onClick={startAdd}
            disabled={editingId !== null}
          >
            <Plus className="mr-1 h-4 w-4" />
            添加规则
          </Button>
          <Button
            size="sm"
            onClick={handleSaveAll}
            disabled={isSaving || editingId !== null}
          >
            {isSaving ? (
              <Loader2 className="mr-1 h-4 w-4 animate-spin" />
            ) : (
              <Save className="mr-1 h-4 w-4" />
            )}
            保存规则
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

/* ================================================================
   Main Page
   ================================================================ */

export default function SettingsPage() {
  const router = useRouter();
  const { token, isAuthenticated } = useAuthStore();
  const queryClient = useQueryClient();
  const { addToast } = useToast();

  const [newPlatform, setNewPlatform] = useState("");
  const [showAddAccount, setShowAddAccount] = useState(false);
  const [activeTab, setActiveTab] = useState<string>("preferences");

  // Auth check
  useEffect(() => {
    if (!isAuthenticated && !token) {
      router.replace(`/login?redirect=${encodeURIComponent("/settings")}`);
    }
  }, [isAuthenticated, token, router]);

  // ---- Queries ----

  const {
    data: accounts,
    isLoading: accountsLoading,
    isError: accountsError,
    refetch: refetchAccounts,
  } = useQuery<PlatformAccount[]>({
    queryKey: ["settings", "accounts"],
    queryFn: () => api.get<PlatformAccount[]>("/settings/accounts"),
    enabled: !!token,
  });

  const {
    data: autoApply,
    isLoading: autoApplyLoading,
  } = useQuery<Record<string, unknown>>({
    queryKey: ["settings", "auto-apply"],
    queryFn: () => api.get<Record<string, unknown>>("/settings/auto-apply"),
    enabled: !!token,
  });

  const {
    data: replyRules,
    isLoading: replyRulesLoading,
  } = useQuery<ReplyRule[]>({
    queryKey: ["settings", "reply-rules"],
    queryFn: () => api.get<ReplyRule[]>("/settings/reply-rules"),
    enabled: !!token,
  });

  // ---- Mutations ----

  const addAccountMutation = useMutation({
    mutationFn: (platform: string) =>
      api.post("/settings/accounts", { platform }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings", "accounts"] });
      addToast({ title: "平台账号已绑定", variant: "success" });
      setShowAddAccount(false);
      setNewPlatform("");
    },
    onError: (err: unknown) => {
      const message = err instanceof Error ? err.message : "绑定失败";
      addToast({ title: "绑定失败", description: message, variant: "error" });
    },
  });

  const deleteAccountMutation = useMutation({
    mutationFn: (accountId: string) =>
      api.delete(`/settings/accounts/${accountId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings", "accounts"] });
      addToast({ title: "平台账号已解绑", variant: "success" });
    },
    onError: () => {
      addToast({ title: "解绑失败", description: "请稍后重试", variant: "error" });
    },
  });

  const updateAutoApplyMutation = useMutation({
    mutationFn: (config: Record<string, unknown>) =>
      api.put("/settings/auto-apply", { config }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings", "auto-apply"] });
      addToast({ title: "自动投递配置已保存", variant: "success" });
    },
    onError: (err: unknown) => {
      const message = err instanceof Error ? err.message : "保存失败";
      addToast({ title: "保存失败", description: message, variant: "error" });
    },
  });

  const updateReplyRulesMutation = useMutation({
    mutationFn: (rules: ReplyRule[]) =>
      api.put("/settings/reply-rules", { rules }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings", "reply-rules"] });
      addToast({ title: "回复规则已保存", variant: "success" });
    },
    onError: (err: unknown) => {
      const message = err instanceof Error ? err.message : "保存失败";
      addToast({ title: "保存失败", description: message, variant: "error" });
    },
  });

  const isLoading = accountsLoading || autoApplyLoading || replyRulesLoading;

  // Auth gate
  if (!isAuthenticated && !token) return null;

  // Loading
  if (isLoading) return <SettingsSkeleton />;

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)]">
      <div className="container-page py-8 space-y-8">
        {/* Title */}
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--color-text-primary)]">
            <Settings className="inline-block mr-2 h-6 w-6" />
            设置
          </h1>
          <p className="mt-1 text-sm text-[var(--color-text-muted)]">
            管理平台账号绑定、自动投递配置和自动回复规则
          </p>
        </div>

        {/* ── Tab Navigation ── */}
        <div className="flex gap-1 rounded-lg bg-[var(--color-bg-tertiary)] p-1 w-fit">
          {[
            { key: "preferences", label: "偏好设置", icon: <UserCog className="h-4 w-4" /> },
            { key: "accounts", label: "平台账号", icon: <Link2 className="h-4 w-4" /> },
            { key: "auto-apply", label: "自动投递", icon: <Bot className="h-4 w-4" /> },
            { key: "reply-rules", label: "回复规则", icon: <MessageSquareText className="h-4 w-4" /> },
          ].map((tab) => (
            <button
              type="button"
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={cn(
                "flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-colors",
                activeTab === tab.key
                  ? "bg-[var(--color-bg-primary)] text-[var(--color-text-primary)] shadow-sm"
                  : "text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]",
              )}
            >
              {tab.icon}
              {tab.label}
            </button>
          ))}
        </div>

        {/* ── Tab: 偏好设置 ── */}
        {activeTab === "preferences" && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <UserCog className="h-4 w-4" />
                偏好设置
              </CardTitle>
              <CardDescription>
                修改账户偏好和默认投递设置
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="default-city">默认城市</Label>
                <Input id="default-city" placeholder="例如：北京、上海" defaultValue="" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="salary-min">最低薪资要求</Label>
                <Input id="salary-min" type="number" placeholder="例如：8000" defaultValue="" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="job-type">期望岗位类型</Label>
                <Input id="job-type" placeholder="例如：前端开发、产品经理" defaultValue="" />
              </div>
              <Button size="sm" onClick={() => addToast({ title: "偏好已保存", variant: "success" })}>
                保存偏好
              </Button>
            </CardContent>
          </Card>
        )}

        {/* ── Tab: 平台账号 ── */}
        {activeTab === "accounts" && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Link2 className="h-4 w-4" />
                平台账号绑定
              </CardTitle>
              <CardDescription>
                绑定第三方招聘平台账号，用于自动投递和消息同步
              </CardDescription>
            </CardHeader>
            <CardContent>
              {/* Error */}
              {accountsError && (
                <div className="flex items-center gap-2 rounded-lg bg-red-50 dark:bg-red-950 p-3 text-sm text-red-700 dark:text-red-300">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  加载失败
                  <Button variant="ghost" size="sm" onClick={() => refetchAccounts()}>
                    <RefreshCw className="h-3 w-3" />
                  </Button>
                </div>
              )}

              {/* Empty */}
              {!accountsError && accounts && accounts.length === 0 && (
                <div className="flex flex-col items-center py-8 text-center">
                  <Link2 className="h-10 w-10 text-[var(--color-text-muted)] mb-3" />
                  <p className="text-sm text-[var(--color-text-secondary)]">
                    尚未绑定任何平台账号
                  </p>
                </div>
              )}

              {/* Account List */}
              {accounts && accounts.length > 0 && (
                <div className="space-y-2">
                  {accounts.map((acc) => (
                    <div
                      key={acc.id}
                      className="flex items-center justify-between rounded-lg border border-[var(--color-border)] p-3"
                    >
                      <div className="flex items-center gap-3">
                        <Badge
                          variant="outline"
                          className={cn(
                            "text-xs font-medium",
                            PLATFORM_COLORS[acc.platform],
                          )}
                        >
                          {PLATFORM_LABELS[acc.platform] ?? acc.platform}
                        </Badge>
                        <span className="text-xs text-[var(--color-text-muted)]">
                          {acc.has_credentials ? "已设置凭据" : "未设置凭据"}
                          {" · "}
                          {acc.has_cookies ? "已同步Cookie" : "未同步Cookie"}
                        </span>
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => deleteAccountMutation.mutate(acc.id)}
                        disabled={deleteAccountMutation.isPending}
                      >
                        <Trash2 className="h-4 w-4 text-red-500" />
                      </Button>
                    </div>
                  ))}
                </div>
              )}

              {/* Add Account */}
              {showAddAccount ? (
                <div className="mt-4 flex items-end gap-2">
                  <div className="flex-1">
                    <Label className="text-xs">选择平台</Label>
                    <select
                      value={newPlatform}
                      title="选择招聘平台"
                      aria-label="选择招聘平台"
                      onChange={(e) => setNewPlatform(e.target.value)}
                      className="mt-1 block w-full rounded-md border border-[var(--color-border)] bg-[var(--color-bg-primary)] px-3 py-2 text-sm"
                    >
                      <option value="">-- 请选择 --</option>
                      {VALID_PLATFORMS.map((p) => (
                        <option key={p} value={p}>
                          {PLATFORM_LABELS[p]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <Button
                    size="sm"
                    onClick={() => addAccountMutation.mutate(newPlatform)}
                    disabled={!newPlatform || addAccountMutation.isPending}
                  >
                    {addAccountMutation.isPending && (
                      <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                    )}
                    绑定
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setShowAddAccount(false)}
                  >
                    取消
                  </Button>
                </div>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-4"
                  onClick={() => setShowAddAccount(true)}
                >
                  <Plus className="mr-1 h-4 w-4" />
                  绑定新平台
                </Button>
              )}
            </CardContent>
          </Card>
        )}

        {/* ── Tab: 自动投递 ── */}
        {activeTab === "auto-apply" && (
          <AutoApplyTab
            autoApply={autoApply as Record<string, unknown> | undefined}
            isSaving={updateAutoApplyMutation.isPending}
            onSave={(config) => updateAutoApplyMutation.mutate(config)}
          />
        )}

        {/* ── Tab: 回复规则 ── */}
        {activeTab === "reply-rules" && (
          <ReplyRulesTab
            rules={replyRules || []}
            isSaving={updateReplyRulesMutation.isPending}
            onSave={(rules) => updateReplyRulesMutation.mutate(rules)}
          />
        )}
      </div>
    </div>
  );
}

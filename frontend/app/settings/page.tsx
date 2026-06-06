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
   Main Page
   ================================================================ */

export default function SettingsPage() {
  const router = useRouter();
  const { token, isAuthenticated } = useAuthStore();
  const queryClient = useQueryClient();
  const { addToast } = useToast();

  const [newPlatform, setNewPlatform] = useState("");
  const [showAddAccount, setShowAddAccount] = useState(false);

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

        {/* ---- Platform Accounts ---- */}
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

        {/* ---- Auto Apply Config ---- */}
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
          <CardContent>
            {autoApply && Object.keys(autoApply).length > 0 ? (
              <pre className="rounded-lg bg-[var(--color-bg-tertiary)] p-4 text-xs overflow-auto">
                {JSON.stringify(autoApply, null, 2)}
              </pre>
            ) : (
              <p className="text-sm text-[var(--color-text-muted)] py-4 text-center">
                尚未配置自动投递规则
              </p>
            )}
          </CardContent>
        </Card>

        {/* ---- Reply Rules ---- */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <MessageSquareText className="h-4 w-4" />
              自动回复规则
            </CardTitle>
            <CardDescription>
              管理招聘平台消息的 AI 自动回复规则
            </CardDescription>
          </CardHeader>
          <CardContent>
            {replyRules && replyRules.length > 0 ? (
              <div className="space-y-3">
                {replyRules.map((rule) => (
                  <div
                    key={rule.id}
                    className="flex items-center justify-between rounded-lg border border-[var(--color-border)] p-3"
                  >
                    <div>
                      <p className="text-sm font-medium text-[var(--color-text-primary)]">
                        {rule.keyword}
                      </p>
                      <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
                        {rule.reply}
                      </p>
                    </div>
                    <Badge variant={rule.enabled ? "success" : "outline"}>
                      {rule.enabled ? "启用" : "禁用"}
                    </Badge>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-[var(--color-text-muted)] py-4 text-center">
                暂无回复规则
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

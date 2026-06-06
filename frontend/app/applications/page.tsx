"use client";

import { useState, useCallback, useMemo, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  Send,
  Calendar,
  CheckCircle,
  TrendingUp,
  Filter,
  ChevronDown,
  ChevronUp,
  ChevronLeft,
  ChevronRight,
  Search,
  X,
  ExternalLink,
  FileText,
  AlertCircle,
  BarChart3,
  PieChart,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api-client";
import { useAuthStore } from "@/stores/auth-store";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Input } from "@/components/ui/input";

/* ================================================================
   Types
   ================================================================ */

type ApplicationStatus =
  | "pending"
  | "queued"
  | "running"
  | "success"
  | "failed"
  | "blocked"
  | "cancelled";

interface Application {
  id: string;
  job_title?: string;
  company?: string;
  platform?: string;
  applied_at: string;
  status: ApplicationStatus;
  resume_name?: string | null;
  platform_response: string | null;
  error_message: string | null;
}

interface ApplicationListResponse {
  items: Application[];
  total: number;
  page: number;
  page_size: number;
}

interface DailyTrendItem {
  date: string;
  count: number;
}

interface PlatformBreakdown {
  platform: string;
  count: number;
  percentage: number;
}

interface ApplicationStats {
  total: number;
  today_count: number;
  by_status: Record<string, number>;
  success_rate: number;
  daily_trend: DailyTrendItem[];
  by_platform: Record<string, number>;
}

interface ApplicationFilters {
  status: string;
  dateFrom: string;
  dateTo: string;
  keyword: string;
  page: number;
  pageSize: number;
}

/* ================================================================
   Constants
   ================================================================ */

const STATUS_CONFIG: Record<
  ApplicationStatus,
  { label: string; variant: "outline" | "info" | "success" | "destructive" | "warning" | "secondary"; className?: string }
> = {
  pending: { label: "待处理", variant: "outline", className: "border-slate-300 text-slate-600 dark:border-slate-600 dark:text-slate-400" },
  queued: { label: "排队中", variant: "info" },
  running: { label: "投递中", variant: "info", className: "bg-sky-100 text-sky-700 border-sky-200 dark:bg-sky-900/30 dark:text-sky-400 animate-pulse" },
  success: { label: "已投递", variant: "success" },
  failed: { label: "投递失败", variant: "destructive" },
  blocked: { label: "被拦截", variant: "warning" },
  cancelled: { label: "已取消", variant: "secondary", className: "border-slate-300 text-slate-500 dark:border-slate-600 dark:text-slate-400" },
};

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

const PLATFORM_BAR_COLORS: Record<string, string> = {
  boss: "bg-blue-400",
  zhilian: "bg-emerald-400",
  "51job": "bg-amber-400",
  shixiseng: "bg-purple-400",
  lagou: "bg-sky-400",
  nowcoder: "bg-pink-400",
};

const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "全部状态" },
  { value: "pending", label: "待处理" },
  { value: "queued", label: "排队中" },
  { value: "running", label: "投递中" },
  { value: "success", label: "已投递" },
  { value: "failed", label: "投递失败" },
  { value: "blocked", label: "被拦截" },
  { value: "cancelled", label: "已取消" },
];

const DEFAULT_FILTERS: ApplicationFilters = {
  status: "",
  dateFrom: "",
  dateTo: "",
  keyword: "",
  page: 1,
  pageSize: 10,
};

/* ================================================================
   Helpers
   ================================================================ */

function formatDateTime(isoStr: string): string {
  const d = new Date(isoStr);
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

function formatDateShort(isoStr: string): string {
  const d = new Date(isoStr);
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  }).format(d);
}

function formatRelativeTime(dateStr: string): string {
  const d = new Date(dateStr);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  const diffHr = Math.floor(diffMs / 3600000);
  const diffDay = Math.floor(diffMs / 86400000);

  if (diffMin < 1) return "刚刚";
  if (diffMin < 60) return `${diffMin}分钟前`;
  if (diffHr < 24) return `${diffHr}小时前`;
  if (diffDay < 7) return `${diffDay}天前`;
  return formatDateShort(dateStr);
}

function getPlatformLabel(platform: string): string {
  return PLATFORM_LABELS[platform] ?? platform;
}

function getPlatformColor(platform: string): string {
  return PLATFORM_COLORS[platform] ?? "bg-slate-400";
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

/* ================================================================
   Stats Cards
   ================================================================ */

interface StatsCardsProps {
  stats: ApplicationStats | undefined;
  isLoading: boolean;
}

function StatsCards({ stats, isLoading }: StatsCardsProps) {
  const successCount = stats?.by_status?.success ?? 0;
  const cards = [
    {
      label: "总投递数",
      value: stats?.total ?? 0,
      icon: <Send className="h-5 w-5" />,
      color: "text-indigo-600 dark:text-indigo-400",
      bg: "bg-indigo-50 dark:bg-indigo-950/30",
    },
    {
      label: "今日投递",
      value: stats?.today_count ?? 0,
      icon: <Calendar className="h-5 w-5" />,
      color: "text-sky-600 dark:text-sky-400",
      bg: "bg-sky-50 dark:bg-sky-950/30",
    },
    {
      label: "成功数",
      value: successCount,
      icon: <CheckCircle className="h-5 w-5" />,
      color: "text-emerald-600 dark:text-emerald-400",
      bg: "bg-emerald-50 dark:bg-emerald-950/30",
    },
    {
      label: "通过率",
      value: stats ? formatPercent(stats.success_rate) : "0.0%",
      icon: <TrendingUp className="h-5 w-5" />,
      color: "text-purple-600 dark:text-purple-400",
      bg: "bg-purple-50 dark:bg-purple-950/30",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {cards.map((card) => (
        <div
          key={card.label}
          className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-center gap-2">
            <div className={cn("flex h-9 w-9 items-center justify-center rounded-lg", card.bg, card.color)}>
              {card.icon}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                {card.label}
              </p>
              {isLoading ? (
                <Skeleton className="mt-1 h-6 w-16" />
              ) : (
                <p className="text-xl font-bold text-slate-800 dark:text-slate-200">
                  {card.value}
                </p>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

/* ================================================================
   Stats Section (Collapsible)
   ================================================================ */

interface StatsSectionProps {
  stats: ApplicationStats | undefined;
  isLoading: boolean;
}

function StatsSection({ stats, isLoading }: StatsSectionProps) {
  const [open, setOpen] = useState(false);

  if (isLoading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <Skeleton className="h-6 w-36 mb-4" />
        <div className="flex gap-6">
          <div className="flex-1 space-y-2">
            {Array.from({ length: 7 }).map((_, i) => (
              <Skeleton key={i} className="h-5 w-full" style={{ width: `${40 + Math.random() * 60}%` }} />
            ))}
          </div>
          <Skeleton className="h-32 w-32 rounded-full shrink-0" />
        </div>
      </div>
    );
  }

  if (!stats) return null;

  const maxTrendCount = Math.max(...stats.daily_trend.map((d) => d.count), 1);

  // Convert by_platform dict to array for pie chart
  const platformEntries = Object.entries(stats.by_platform);
  const totalPlatformCount = platformEntries.reduce((sum, [, c]) => sum + c, 0);
  const platformData: PlatformBreakdown[] = platformEntries.map(([platform, count]) => ({
    platform,
    count,
    percentage: totalPlatformCount > 0 ? count / totalPlatformCount : 0,
  }));

  // Pie chart: calculate conic-gradient
  let pieGradient = "conic-gradient(";
  let cumulativeDeg = 0;
  const pieSegments: { platform: string; startDeg: number; endDeg: number }[] = [];

  platformData.forEach((p, idx) => {
    const deg = p.percentage * 360;
    const startDeg = cumulativeDeg;
    cumulativeDeg += deg;
    pieSegments.push({ platform: p.platform, startDeg, endDeg: cumulativeDeg });
    const color = getPlatformColor(p.platform);
    pieGradient += `${color} ${startDeg}deg ${cumulativeDeg}deg`;
    if (idx < platformData.length - 1) pieGradient += ", ";
  });

  if (platformData.length === 0) {
    pieGradient += "#e2e8f0 0deg 360deg";
  }
  pieGradient += ")";

  return (
    <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      {/* Toggle header */}
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between p-4 text-left"
      >
        <div className="flex items-center gap-2">
          <BarChart3 className="h-5 w-5 text-slate-500 dark:text-slate-400" />
          <span className="text-sm font-semibold text-slate-700 dark:text-slate-300">
            投递统计
          </span>
        </div>
        {open ? (
          <ChevronUp className="h-4 w-4 text-slate-400" />
        ) : (
          <ChevronDown className="h-4 w-4 text-slate-400" />
        )}
      </button>

      {open && (
        <div className="border-t border-slate-200 p-4 dark:border-slate-700">
          <div className="flex flex-col gap-6 lg:flex-row">
            {/* ── Daily trend bar chart ── */}
            <div className="flex-1 min-w-0">
              <h4 className="mb-3 text-xs font-medium text-slate-500 dark:text-slate-400">
                每日投递趋势
              </h4>
              {stats.daily_trend.length === 0 ? (
                <p className="py-8 text-center text-sm text-slate-400">暂无数据</p>
              ) : (
                <div className="flex items-end gap-1.5" style={{ height: "160px" }}>
                  {stats.daily_trend.map((item) => {
                    const heightPct = maxTrendCount > 0 ? (item.count / maxTrendCount) * 100 : 0;
                    return (
                      <div
                        key={item.date}
                        className="group relative flex flex-1 flex-col items-center justify-end"
                      >
                        {/* Tooltip */}
                        <div className="invisible absolute -top-8 left-1/2 z-10 -translate-x-1/2 whitespace-nowrap rounded bg-slate-800 px-2 py-1 text-xs text-white opacity-0 transition-all group-hover:visible group-hover:opacity-100 dark:bg-slate-700">
                          {item.date}: {item.count}次
                        </div>
                        {/* Bar */}
                        <div
                          className="w-full max-w-[24px] rounded-t bg-indigo-400 transition-all hover:bg-indigo-500 dark:bg-indigo-500 dark:hover:bg-indigo-400"
                          style={{ height: `${Math.max(heightPct, 2)}%` }}
                        />
                        {/* Date label */}
                        <span className="mt-1 text-[10px] text-slate-400 dark:text-slate-500 truncate w-full text-center">
                          {formatDateShort(item.date)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* ── Platform pie chart ── */}
            <div className="shrink-0">
              <h4 className="mb-3 text-xs font-medium text-slate-500 dark:text-slate-400">
                平台分布
              </h4>
              {platformData.length === 0 ? (
                <p className="py-8 text-center text-sm text-slate-400">暂无数据</p>
              ) : (
                <div className="flex flex-col items-center gap-4 sm:flex-row">
                  {/* Pie circle */}
                  <div
                    className="h-32 w-32 shrink-0 rounded-full shadow-inner"
                    style={{ background: pieGradient }}
                  />
                  {/* Legend */}
                  <div className="space-y-1.5">
                    {platformData.map((p) => (
                      <div key={p.platform} className="flex items-center gap-2 text-sm">
                        <span
                          className={cn("h-3 w-3 rounded-full shrink-0", getPlatformColor(p.platform))}
                        />
                        <span className="text-slate-600 dark:text-slate-400 min-w-[70px]">
                          {getPlatformLabel(p.platform)}
                        </span>
                        <span className="font-medium text-slate-700 dark:text-slate-300">
                          {p.count}
                        </span>
                        <span className="text-xs text-slate-400">
                          ({formatPercent(p.percentage)})
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* ================================================================
   Pagination
   ================================================================ */

interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
}

function Pagination({ page, pageSize, total, onChange }: PaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  if (totalPages <= 1) return null;

  const pages: (number | "...")[] = [];
  if (totalPages <= 7) {
    for (let i = 1; i <= totalPages; i++) pages.push(i);
  } else {
    pages.push(1);
    if (page > 3) pages.push("...");
    for (
      let i = Math.max(2, page - 1);
      i <= Math.min(totalPages - 1, page + 1);
      i++
    ) {
      pages.push(i);
    }
    if (page < totalPages - 2) pages.push("...");
    pages.push(totalPages);
  }

  return (
    <div className="flex items-center justify-center gap-1 pt-6">
      <button
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
        className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 text-sm text-slate-600 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
      >
        <ChevronLeft className="h-4 w-4" />
      </button>

      {pages.map((p, idx) =>
        p === "..." ? (
          <span
            key={`dots-${idx}`}
            className="inline-flex h-9 w-9 items-center justify-center text-sm text-slate-400"
          >
            ...
          </span>
        ) : (
          <button
            key={p}
            onClick={() => onChange(p)}
            className={cn(
              "inline-flex h-9 min-w-[2.25rem] items-center justify-center rounded-md border px-2 text-sm transition-colors",
              p === page
                ? "border-indigo-300 bg-indigo-50 font-semibold text-indigo-700 dark:border-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"
                : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800",
            )}
          >
            {p}
          </button>
        ),
      )}

      <button
        disabled={page >= totalPages}
        onClick={() => onChange(page + 1)}
        className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 text-sm text-slate-600 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
      >
        <ChevronRight className="h-4 w-4" />
      </button>
    </div>
  );
}

/* ================================================================
   Table / Card Row (Desktop / Mobile)
   ================================================================ */

interface ApplicationRowProps {
  app: Application;
  onStatusChange: (id: string, status: ApplicationStatus) => void;
  isMutating: boolean;
}

function ApplicationRow({ app, onStatusChange, isMutating }: ApplicationRowProps) {
  const [expanded, setExpanded] = useState(false);
  const statusCfg = STATUS_CONFIG[app.status] ?? STATUS_CONFIG.pending;

  return (
    <>
      {/* Desktop: table row */}
      <tr
        className={cn(
          "hidden cursor-pointer border-b border-slate-100 transition-colors hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/50 md:table-row",
          expanded && "bg-slate-50 dark:bg-slate-800/50",
        )}
        onClick={() => setExpanded(!expanded)}
      >
        <td className="px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-slate-800 dark:text-slate-200">
              {app.job_title}
            </span>
            {expanded ? (
              <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
            )}
          </div>
        </td>
        <td className="px-4 py-3 text-sm text-slate-600 dark:text-slate-400">
          {app.company}
        </td>
        <td className="px-4 py-3">
          <span className="text-sm text-slate-600 dark:text-slate-400">
            {getPlatformLabel(app.platform)}
          </span>
        </td>
        <td className="px-4 py-3 text-sm text-slate-500 dark:text-slate-400 whitespace-nowrap">
          {formatRelativeTime(app.applied_at)}
        </td>
        <td className="px-4 py-3">
          <Badge
            variant={statusCfg.variant}
            className={cn("whitespace-nowrap", statusCfg.className)}
          >
            {statusCfg.label}
          </Badge>
        </td>
        <td className="px-4 py-3">
          <div className="flex items-center gap-1">
            {app.status === "failed" || app.status === "blocked" ? (
              <Button
                size="sm"
                variant="outline"
                onClick={(e) => {
                  e.stopPropagation();
                  onStatusChange(app.id, "queued");
                }}
                disabled={isMutating}
                className="h-8 text-xs"
              >
                重试
              </Button>
            ) : null}
            {app.status === "pending" || app.status === "queued" ? (
              <Button
                size="sm"
                variant="ghost"
                onClick={(e) => {
                  e.stopPropagation();
                  onStatusChange(app.id, "cancelled");
                }}
                disabled={isMutating}
                className="h-8 text-xs text-slate-500 hover:text-red-500"
              >
                取消
              </Button>
            ) : null}
            {app.status === "success" && (
              <span className="text-xs text-slate-400">—</span>
            )}
          </div>
        </td>
      </tr>

      {/* Expandable detail row (desktop) */}
      {expanded && (
        <tr className="hidden bg-slate-50/70 dark:bg-slate-800/30 md:table-row">
          <td colSpan={6} className="px-4 py-3">
            <div className="flex flex-wrap gap-x-8 gap-y-2 text-sm">
              {app.resume_name && (
                <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-400">
                  <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  <span className="text-xs text-slate-400">使用简历：</span>
                  <span className="font-medium text-slate-700 dark:text-slate-300">
                    {app.resume_name}
                  </span>
                </div>
              )}
              {app.platform_response && (
                <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-400">
                  <ExternalLink className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  <span className="text-xs text-slate-400">平台响应：</span>
                  <span className="text-slate-600 dark:text-slate-400 line-clamp-2 max-w-[300px]">
                    {app.platform_response}
                  </span>
                </div>
              )}
              {app.error_message && (
                <div className="flex items-start gap-1.5 text-red-600 dark:text-red-400">
                  <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                  <span className="text-xs text-red-500">错误信息：</span>
                  <span className="text-red-600 dark:text-red-400 line-clamp-2 max-w-[300px]">
                    {app.error_message}
                  </span>
                </div>
              )}
              {!app.resume_name && !app.platform_response && !app.error_message && (
                <span className="text-xs text-slate-400">暂无详细信息</span>
              )}
              <div className="text-xs text-slate-400">
                投递时间：{formatDateTime(app.applied_at)}
              </div>
            </div>
          </td>
        </tr>
      )}

      {/* Mobile: card */}
      <div
        className="block rounded-xl border border-slate-200 bg-white p-4 transition-colors hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:hover:bg-slate-800/50 md:hidden"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-200 truncate">
                {app.job_title}
              </h4>
              {expanded ? (
                <ChevronUp className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              {app.company} · {getPlatformLabel(app.platform)}
            </p>
          </div>
          <Badge
            variant={statusCfg.variant}
            className={cn("shrink-0", statusCfg.className)}
          >
            {statusCfg.label}
          </Badge>
        </div>

        <div className="mt-2 flex items-center justify-between">
          <span className="text-xs text-slate-400">{formatRelativeTime(app.applied_at)}</span>
          <div className="flex items-center gap-1">
            {app.status === "failed" || app.status === "blocked" ? (
              <Button
                size="sm"
                variant="outline"
                onClick={(e) => {
                  e.stopPropagation();
                  onStatusChange(app.id, "queued");
                }}
                disabled={isMutating}
                className="h-7 text-xs"
              >
                重试
              </Button>
            ) : null}
            {app.status === "pending" || app.status === "queued" ? (
              <Button
                size="sm"
                variant="ghost"
                onClick={(e) => {
                  e.stopPropagation();
                  onStatusChange(app.id, "cancelled");
                }}
                disabled={isMutating}
                className="h-7 text-xs text-slate-500 hover:text-red-500"
              >
                取消
              </Button>
            ) : null}
          </div>
        </div>

        {/* Expanded detail (mobile) */}
        {expanded && (
          <div className="mt-3 space-y-2 border-t border-slate-100 pt-3 dark:border-slate-800">
            {app.resume_name && (
              <div className="flex items-center gap-1.5 text-xs">
                <FileText className="h-3 w-3 text-slate-400" />
                <span className="text-slate-400">简历：</span>
                <span className="font-medium text-slate-700 dark:text-slate-300">
                  {app.resume_name}
                </span>
              </div>
            )}
            {app.platform_response && (
              <div className="text-xs">
                <span className="text-slate-400">平台响应：</span>
                <span className="text-slate-600 dark:text-slate-400">
                  {app.platform_response}
                </span>
              </div>
            )}
            {app.error_message && (
              <div className="flex items-start gap-1 text-xs text-red-600 dark:text-red-400">
                <AlertCircle className="h-3 w-3 shrink-0 mt-0.5" />
                <span>{app.error_message}</span>
              </div>
            )}
            <div className="text-xs text-slate-400">
              投递时间：{formatDateTime(app.applied_at)}
            </div>
          </div>
        )}
      </div>
    </>
  );
}

/* ================================================================
   Skeleton (desktop table)
   ================================================================ */

function TableSkeleton() {
  return (
    <div className="hidden md:block">
      <table className="w-full">
        <thead>
          <tr className="border-b border-slate-200 dark:border-slate-700">
            <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">岗位</th>
            <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">公司</th>
            <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">平台</th>
            <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">投递时间</th>
            <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">状态</th>
            <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">操作</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: 5 }).map((_, i) => (
            <tr key={i} className="border-b border-slate-100 dark:border-slate-800">
              <td className="px-4 py-3"><Skeleton className="h-4 w-32" /></td>
              <td className="px-4 py-3"><Skeleton className="h-4 w-24" /></td>
              <td className="px-4 py-3"><Skeleton className="h-4 w-16" /></td>
              <td className="px-4 py-3"><Skeleton className="h-4 w-20" /></td>
              <td className="px-4 py-3"><Skeleton className="h-5 w-14 rounded-full" /></td>
              <td className="px-4 py-3"><Skeleton className="h-8 w-12 rounded-md" /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CardSkeleton() {
  return (
    <div className="block md:hidden space-y-3">
      {Array.from({ length: 5 }).map((_, i) => (
        <div
          key={i}
          className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-start justify-between">
            <div className="space-y-2 flex-1">
              <Skeleton className="h-4 w-3/4" />
              <Skeleton className="h-3 w-1/2" />
            </div>
            <Skeleton className="h-5 w-14 rounded-full shrink-0" />
          </div>
          <div className="mt-3 flex items-center justify-between">
            <Skeleton className="h-3 w-16" />
            <Skeleton className="h-7 w-10 rounded-md" />
          </div>
        </div>
      ))}
    </div>
  );
}

/* ================================================================
   Empty / Error States
   ================================================================ */

function EmptyState({ onReset }: { onReset: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="mb-6 text-6xl">📮</div>
      <h3 className="text-lg font-semibold text-slate-700 dark:text-slate-300">
        暂无投递记录
      </h3>
      <p className="mt-2 max-w-sm text-sm text-slate-500 dark:text-slate-400">
        还没有投递记录，或当前筛选条件没有匹配结果
      </p>
      <Button variant="outline" onClick={onReset} className="mt-6">
        重置筛选条件
      </Button>
    </div>
  );
}

function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="mb-6 text-5xl">⚠️</div>
      <h3 className="text-lg font-semibold text-slate-700 dark:text-slate-300">
        加载失败
      </h3>
      <p className="mt-2 max-w-sm text-sm text-slate-500 dark:text-slate-400">
        {message || "获取投递记录时出现问题，请稍后重试"}
      </p>
      <Button variant="outline" onClick={onRetry} className="mt-6">
        重试
      </Button>
    </div>
  );
}

/* ================================================================
   Main Page
   ================================================================ */

export default function ApplicationsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  const [filters, setFilters] = useState<ApplicationFilters>(DEFAULT_FILTERS);
  const [mutatingId, setMutatingId] = useState<string | null>(null);

  // ── Auth guard ──────────────────────────────────────────────
  useEffect(() => {
    if (!isAuthenticated) {
      router.replace(`/login?redirect=${encodeURIComponent("/applications")}`);
    }
  }, [isAuthenticated, router]);

  // ── Queries ─────────────────────────────────────────────────

  const {
    data: listData,
    isLoading: listLoading,
    isError: listIsError,
    error: listError,
    refetch: refetchList,
  } = useQuery<ApplicationListResponse>({
    queryKey: ["applications", filters],
    queryFn: () => {
      const params: Record<string, unknown> = {
        page: filters.page,
        page_size: filters.pageSize,
      };
      if (filters.status) params.status = filters.status;
      if (filters.dateFrom) params.date_from = filters.dateFrom;
      if (filters.dateTo) params.date_to = filters.dateTo;
      if (filters.keyword) params.keyword = filters.keyword;
      return api.get<ApplicationListResponse>("/applications", params as Record<string, unknown>);
    },
    enabled: isAuthenticated,
  });

  const {
    data: statsData,
    isLoading: statsLoading,
  } = useQuery<ApplicationStats>({
    queryKey: ["applications", "stats"],
    queryFn: () => api.get<ApplicationStats>("/applications/stats"),
    enabled: isAuthenticated,
  });

  // ── Mutations ───────────────────────────────────────────────

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: ApplicationStatus }) =>
      api.patch(`/applications/${id}/status`, { status }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["applications"] });
      setMutatingId(null);
    },
    onError: () => {
      setMutatingId(null);
    },
  });

  // ── Handlers ────────────────────────────────────────────────

  const handleStatusChange = useCallback(
    (id: string, status: ApplicationStatus) => {
      setMutatingId(id);
      statusMutation.mutate({ id, status });
    },
    [statusMutation],
  );

  const handleFilterChange = useCallback(
    (patch: Partial<ApplicationFilters>) => {
      setFilters((prev) => ({ ...prev, ...patch, page: 1 }));
    },
    [],
  );

  const handleReset = useCallback(() => {
    setFilters(DEFAULT_FILTERS);
  }, []);

  const handlePageChange = useCallback((page: number) => {
    setFilters((prev) => ({ ...prev, page }));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const isMutating = mutatingId !== null;

  // ── Derived ─────────────────────────────────────────────────

  const hasActiveFilters = filters.status || filters.dateFrom || filters.dateTo || filters.keyword;

  // ── Render ──────────────────────────────────────────────────

  if (!isAuthenticated) return null;

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)]">
      {/* Header */}
      <section className="border-b border-[var(--color-border)] bg-white dark:bg-slate-900">
        <div className="container-page py-6 sm:py-8">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
            📊 投递记录
          </h1>
          <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
            追踪每一次简历投递的状态与结果
          </p>

          {/* Stats cards */}
          <div className="mt-5">
            <StatsCards stats={statsData} isLoading={statsLoading} />
          </div>
        </div>
      </section>

      {/* Main content */}
      <div className="container-page py-6">
        <div className="flex flex-col gap-6">
          {/* ── Stats Section (Collapsible) ── */}
          <StatsSection stats={statsData} isLoading={statsLoading} />

          {/* ── Filter Bar ── */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex flex-wrap items-center gap-3">
              {/* Status filter */}
              <select
                value={filters.status}
                onChange={(e) => handleFilterChange({ status: e.target.value })}
                className="h-9 rounded-md border border-input bg-background px-3 py-1 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              >
                {STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>

              {/* Date range */}
              <div className="flex items-center gap-2">
                <Input
                  type="date"
                  value={filters.dateFrom}
                  onChange={(e) => handleFilterChange({ dateFrom: e.target.value })}
                  className="h-9 w-36 text-sm"
                  placeholder="开始日期"
                />
                <span className="text-xs text-slate-400">至</span>
                <Input
                  type="date"
                  value={filters.dateTo}
                  onChange={(e) => handleFilterChange({ dateTo: e.target.value })}
                  className="h-9 w-36 text-sm"
                  placeholder="结束日期"
                />
              </div>

              {/* Keyword search */}
              <div className="relative flex-1 min-w-[160px] max-w-xs">
                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <Input
                  placeholder="搜索岗位/公司..."
                  value={filters.keyword}
                  onChange={(e) => handleFilterChange({ keyword: e.target.value })}
                  className="h-9 pl-9 text-sm"
                />
              </div>

              {/* Reset */}
              {hasActiveFilters && (
                <button
                  onClick={handleReset}
                  className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-300 transition-colors"
                >
                  <X className="h-4 w-4" />
                  重置
                </button>
              )}
            </div>
          </div>

          {/* ── Table / Card List ── */}

          {/* Desktop table header (always visible, even when loading, to show structure) */}
          <div className="hidden overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 md:block">
            <table className="w-full">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/50 dark:border-slate-700 dark:bg-slate-800/50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">
                    岗位
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">
                    公司
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">
                    平台
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">
                    投递时间
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">
                    状态
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400">
                    操作
                  </th>
                </tr>
              </thead>
            </table>

            {/* Loading */}
            {listLoading && <TableSkeleton />}

            {/* Error */}
            {listIsError && !listLoading && (
              <div className="p-8">
                <ErrorState
                  message={listError instanceof Error ? listError.message : "未知错误"}
                  onRetry={() => refetchList()}
                />
              </div>
            )}

            {/* Empty */}
            {!listLoading && !listIsError && listData && listData.items.length === 0 && (
              <div className="p-8">
                <EmptyState onReset={handleReset} />
              </div>
            )}

            {/* Data rows */}
            {!listLoading && !listIsError && listData && listData.items.length > 0 && (
              <table className="w-full">
                <tbody>
                  {listData.items.map((app) => (
                    <ApplicationRow
                      key={app.id}
                      app={app}
                      onStatusChange={handleStatusChange}
                      isMutating={isMutating}
                    />
                  ))}
                </tbody>
              </table>
            )}
          </div>

          {/* Mobile: cards */}
          <div className="md:hidden">
            {/* Loading */}
            {listLoading && <CardSkeleton />}

            {/* Error */}
            {listIsError && !listLoading && (
              <ErrorState
                message={listError instanceof Error ? listError.message : "未知错误"}
                onRetry={() => refetchList()}
              />
            )}

            {/* Empty */}
            {!listLoading && !listIsError && listData && listData.items.length === 0 && (
              <EmptyState onReset={handleReset} />
            )}

            {/* Data cards */}
            {!listLoading && !listIsError && listData && listData.items.length > 0 && (
              <div className="space-y-2">
                {listData.items.map((app) => (
                  <ApplicationRow
                    key={app.id}
                    app={app}
                    onStatusChange={handleStatusChange}
                    isMutating={isMutating}
                  />
                ))}
              </div>
            )}
          </div>

          {/* ── Pagination ── */}
          {listData && !listIsError && (
            <Pagination
              page={listData.page}
              pageSize={listData.page_size}
              total={listData.total}
              onChange={handlePageChange}
            />
          )}
        </div>
      </div>
    </div>
  );
}

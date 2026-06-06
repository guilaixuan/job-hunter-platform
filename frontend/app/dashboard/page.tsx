"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  BriefcaseBusiness,
  Globe,
  Send,
  Calendar,
  MessageSquare,
  TrendingUp,
  BarChart3,
  Search,
  FileText,
  ListChecks,
  Clock,
  RefreshCw,
  AlertCircle,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

/* ================================================================
   Types
   ================================================================ */

interface MatchTrendPoint {
  date: string;
  avg_score: number | null;
}

interface PlatformDistribution {
  platform: string;
  count: number;
}

interface DashboardStats {
  total_jobs: number;
  today_jobs: number;
  total_applications: number;
  success_applications: number;
  pending_applications: number;
  pending_interviews: number;
  match_trend: MatchTrendPoint[];
  platform_distribution: Record<string, number>;
  recent_messages_count: number;
  unread_messages_count: number;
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
  boss: "#6366f1",
  zhilian: "#10b981",
  "51job": "#f59e0b",
  shixiseng: "#a855f7",
  lagou: "#0ea5e9",
  nowcoder: "#ec4899",
};

/* ================================================================
   Helpers
   ================================================================ */

function getTodayString(): string {
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
    weekday: "long",
  }).format(new Date());
}

function formatShortDate(dateStr: string): string {
  const d = new Date(dateStr);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

/* ================================================================
   Loading States
   ================================================================ */

function StatCardSkeleton() {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="flex items-start justify-between">
          <div className="space-y-3 flex-1">
            <Skeleton className="h-4 w-16" />
            <Skeleton className="h-8 w-12" />
            <Skeleton className="h-3 w-24" />
          </div>
          <Skeleton className="h-10 w-10 rounded-xl" />
        </div>
      </CardContent>
    </Card>
  );
}

function ChartCardSkeleton() {
  return (
    <Card>
      <CardHeader className="pb-2">
        <Skeleton className="h-5 w-32" />
      </CardHeader>
      <CardContent>
        <Skeleton className="h-48 w-full rounded-lg" />
      </CardContent>
    </Card>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-6">
      {/* Title area skeleton */}
      <div className="space-y-2">
        <Skeleton className="h-9 w-48" />
        <Skeleton className="h-5 w-64" />
      </div>

      {/* Stat cards skeleton */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <StatCardSkeleton key={i} />
        ))}
      </div>

      {/* Charts skeleton */}
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCardSkeleton />
        <ChartCardSkeleton />
      </div>

      {/* Quick actions skeleton */}
      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <Card key={i}>
            <CardContent className="p-5">
              <div className="space-y-3">
                <Skeleton className="h-10 w-10 rounded-xl" />
                <Skeleton className="h-5 w-24" />
                <Skeleton className="h-4 w-32" />
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}

/* ================================================================
   Error State
   ================================================================ */

function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="mb-6 flex h-16 w-16 items-center justify-center rounded-2xl bg-red-100 dark:bg-red-950">
        <AlertCircle className="h-8 w-8 text-red-600 dark:text-red-400" />
      </div>
      <h3 className="text-lg font-semibold text-slate-700 dark:text-slate-300">
        加载失败
      </h3>
      <p className="mt-2 max-w-sm text-sm text-slate-500 dark:text-slate-400">
        {message || "获取仪表盘数据时出现问题，请稍后重试"}
      </p>
      <Button variant="outline" onClick={onRetry} className="mt-6">
        <RefreshCw className="mr-2 h-4 w-4" />
        重试
      </Button>
    </div>
  );
}

/* ================================================================
   Empty State
   ================================================================ */

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="relative mb-8 flex h-48 w-48 items-center justify-center overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-100 via-violet-100 to-purple-100 shadow-inner dark:from-indigo-950 dark:via-violet-950 dark:to-purple-950">
        <div className="absolute -left-6 -top-6 h-24 w-24 rounded-full bg-gradient-to-br from-indigo-200/60 to-transparent dark:from-indigo-800/40" />
        <div className="absolute -bottom-4 -right-4 h-28 w-28 rounded-full bg-gradient-to-tl from-violet-200/60 to-transparent dark:from-violet-800/40" />
        <div className="relative flex h-20 w-20 items-center justify-center rounded-2xl bg-white/80 shadow-lg backdrop-blur-sm dark:bg-slate-800/80">
          <Sparkles className="h-10 w-10 text-indigo-400 dark:text-indigo-300" />
        </div>
      </div>
      <h2 className="text-xl font-bold text-slate-800 dark:text-slate-200">
        欢迎使用求职仪表盘
      </h2>
      <p className="mt-2 max-w-sm text-sm leading-relaxed text-slate-500 dark:text-slate-400">
        开始投递岗位并完善简历后，这里将展示你的求职数据概览
      </p>
      <Link href="/jobs" className="mt-8">
        <Button size="lg" variant="gradient">
          <Search className="mr-2 h-5 w-5" />
          去搜索岗位
        </Button>
      </Link>
    </div>
  );
}

/* ================================================================
   Stat Card
   ================================================================ */

interface StatCardProps {
  title: string;
  value: number | string;
  subtitle?: string;
  icon: React.ReactNode;
  badge?: { text: string; variant: "success" | "warning" | "destructive" | "purple" };
  accentColor: string;
}

function StatCard({ title, value, subtitle, icon, badge, accentColor }: StatCardProps) {
  return (
    <Card className="group relative overflow-hidden transition-all duration-300 hover:shadow-lg hover:shadow-slate-200/50 hover:-translate-y-0.5 dark:hover:shadow-slate-900/50">
      {/* Color accent bar on top */}
      <div
        className="absolute inset-x-0 top-0 h-1 opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        style={{ background: accentColor }}
      />

      <CardContent className="p-5">
        <div className="flex items-start justify-between">
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-slate-500 dark:text-slate-400">
              {title}
            </p>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white tabular-nums">
                {typeof value === "number" ? value.toLocaleString("zh-CN") : value}
              </span>
              {badge && (
                <Badge variant={badge.variant} className="shrink-0">
                  {badge.text}
                </Badge>
              )}
            </div>
            {subtitle && (
              <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
                {subtitle}
              </p>
            )}
          </div>

          {/* Icon */}
          <div
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition-colors duration-300"
            style={{
              backgroundColor: `${accentColor}15`,
              color: accentColor,
            }}
          >
            {icon}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

/* ================================================================
   SVG Line Chart — Match Score Trend (Past 7 Days)
   ================================================================ */

interface LineChartProps {
  data: MatchTrendPoint[];
}

function MatchTrendChart({ data }: LineChartProps) {
  if (data.length === 0) {
    return (
      <div className="flex h-48 items-center justify-center text-sm text-slate-400 dark:text-slate-500">
        暂无趋势数据
      </div>
    );
  }

  const width = 600;
  const height = 220;
  const padding = { top: 20, right: 24, bottom: 32, left: 40 };
  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;

  const scores = data.map((d) => d.avg_score ?? 0);
  const minScore = 0;
  const maxScore = 100;

  const yTicks = [0, 25, 50, 75, 100];

  const scaleX = (i: number) =>
    padding.left + (i / Math.max(data.length - 1, 1)) * plotWidth;
  const scaleY = (score: number) =>
    padding.top + plotHeight - ((score - minScore) / (maxScore - minScore)) * plotHeight;

  const points = data
    .map((d, i) => `${scaleX(i)},${scaleY((d.avg_score ?? 0))}`)
    .join(" ");
  const areaPath = `${points} ${scaleX(data.length - 1)},${padding.top + plotHeight} ${scaleX(0)},${padding.top + plotHeight}`;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-auto w-full"
      preserveAspectRatio="xMidYMid meet"
    >
      {/* Grid lines */}
      {yTicks.map((tick) => (
        <g key={`grid-${tick}`}>
          <line
            x1={padding.left}
            y1={scaleY(tick)}
            x2={width - padding.right}
            y2={scaleY(tick)}
            stroke="var(--color-border, #e2e8f0)"
            strokeDasharray="4 3"
            strokeWidth={0.5}
          />
          <text
            x={padding.left - 8}
            y={scaleY(tick) + 4}
            textAnchor="end"
            className="fill-slate-400 text-[10px]"
          >
            {tick}
          </text>
        </g>
      ))}

      {/* Area fill */}
      <defs>
        <linearGradient id="matchGradient" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--color-accent, #6366f1)" stopOpacity={0.2} />
          <stop offset="100%" stopColor="var(--color-accent, #6366f1)" stopOpacity={0.02} />
        </linearGradient>
      </defs>
      <polygon points={areaPath} fill="url(#matchGradient)" />

      {/* Line */}
      <polyline
        points={points}
        fill="none"
        stroke="var(--color-accent, #6366f1)"
        strokeWidth={2.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Data dots */}
      {data.map((d, i) => (
        <g key={d.date}>
          <circle
            cx={scaleX(i)}
            cy={scaleY((d.avg_score ?? 0))}
            r={4}
            className="fill-white dark:fill-slate-900"
            stroke="var(--color-accent, #6366f1)"
            strokeWidth={2.5}
          />
          {/* Hover tooltip area */}
          <title>{`${formatShortDate(d.date)}: ${(d.avg_score ?? 0)}分`}</title>
        </g>
      ))}

      {/* X-axis labels */}
      {data.map((d, i) => (
        <text
          key={`x-${d.date}`}
          x={scaleX(i)}
          y={height - 6}
          textAnchor="middle"
          className="fill-slate-400 text-[10px]"
        >
          {formatShortDate(d.date)}
        </text>
      ))}
    </svg>
  );
}

/* ================================================================
   SVG Bar Chart — Platform Distribution
   ================================================================ */

interface BarChartProps {
  data: PlatformDistribution[];
}

function PlatformDistributionChart({ data }: BarChartProps) {
  if (data.length === 0) {
    return (
      <div className="flex h-48 items-center justify-center text-sm text-slate-400 dark:text-slate-500">
        暂无平台数据
      </div>
    );
  }

  // Sort descending by count
  const sorted = [...data].sort((a, b) => b.count - a.count);
  const maxCount = sorted[0]?.count ?? 0;
  const barHeight = 28;
  const gap = 12;
  const leftLabelWidth = 70;
  const rightValueWidth = 44;
  const padding = { top: 8, right: 4, bottom: 4, left: 4 };
  const chartWidth = 600;
  const chartHeight = padding.top + sorted.length * (barHeight + gap) - gap + padding.bottom;
  const barAreaWidth = chartWidth - leftLabelWidth - rightValueWidth - padding.left - padding.right;

  const scaleX = (count: number) => (maxCount > 0 ? (count / maxCount) * barAreaWidth : 0);

  return (
    <svg
      viewBox={`0 0 ${chartWidth} ${chartHeight}`}
      className="h-auto w-full"
      preserveAspectRatio="xMidYMid meet"
    >
      {sorted.map((item, i) => {
        const y = padding.top + i * (barHeight + gap);
        const barWidth = Math.max(scaleX(item.count), 4);
        const color = PLATFORM_COLORS[item.platform] ?? "#94a3b8";
        const label = PLATFORM_LABELS[item.platform] ?? item.platform;

        return (
          <g key={item.platform}>
            {/* Platform label */}
            <text
              x={padding.left + leftLabelWidth - 8}
              y={y + barHeight / 2 + 4}
              textAnchor="end"
              className="fill-slate-600 text-[11px] dark:fill-slate-400"
            >
              {label}
            </text>

            {/* Bar background */}
            <rect
              x={padding.left + leftLabelWidth}
              y={y}
              width={barAreaWidth}
              height={barHeight}
              rx={6}
              ry={6}
              className="fill-slate-100 dark:fill-slate-800"
            />

            {/* Bar fill */}
            <rect
              x={padding.left + leftLabelWidth}
              y={y}
              width={barWidth}
              height={barHeight}
              rx={6}
              ry={6}
              fill={color}
              opacity={0.85}
            />

            {/* Count label */}
            <text
              x={padding.left + leftLabelWidth + barWidth + 6}
              y={y + barHeight / 2 + 4}
              className="fill-slate-500 text-[11px] font-medium dark:fill-slate-400"
            >
              {item.count}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/* ================================================================
   Quick Action Card
   ================================================================ */

interface QuickActionProps {
  href: string;
  icon: React.ReactNode;
  title: string;
  description: string;
  gradient: string;
  iconBg: string;
  iconColor: string;
}

function QuickActionCard({
  href,
  icon,
  title,
  description,
  gradient,
  iconBg,
  iconColor,
}: QuickActionProps) {
  return (
    <Link href={href} className="group block">
      <Card
        className={cn(
          "h-full transition-all duration-300",
          "hover:shadow-lg hover:shadow-slate-200/50 hover:-translate-y-0.5",
          "dark:hover:shadow-slate-900/50",
        )}
      >
        {/* Gradient hover overlay */}
        <div
          className={cn(
            "absolute inset-0 rounded-lg bg-gradient-to-br opacity-0 transition-opacity duration-300 group-hover:opacity-100",
            gradient,
          )}
        />

        <CardContent className="relative p-5">
          <div
            className={cn(
              "mb-3 flex h-10 w-10 items-center justify-center rounded-xl transition-transform duration-300 group-hover:scale-110",
              iconBg,
              iconColor,
            )}
          >
            {icon}
          </div>
          <h4 className="text-sm font-semibold text-slate-900 dark:text-white">
            {title}
          </h4>
          <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
            {description}
          </p>
        </CardContent>
      </Card>
    </Link>
  );
}

/* ================================================================
   Main Page
   ================================================================ */

export default function DashboardPage() {
  // ── Query ──────────────────────────────────────────────────

  const {
    data,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery<DashboardStats>({
    queryKey: ["dashboard", "stats"],
    queryFn: () => api.get<DashboardStats>("/dashboard/stats"),
    staleTime: 2 * 60 * 1000, // 2 minutes — dashboard is somewhat real-time
  });

  // ── Derived ────────────────────────────────────────────────

  const applicationProgress = data
    ? data.total_applications > 0
      ? `${data.success_applications} / ${data.total_applications}`
      : "0 / 0"
    : null;

  const progressPercent = data
    ? data.total_applications > 0
      ? Math.round((data.success_applications / data.total_applications) * 100)
      : 0
    : 0;

  // Convert platform_distribution dict to array for the chart
  const platformDistribution = data?.platform_distribution
    ? Object.entries(data.platform_distribution).map(([platform, count]) => ({
        platform,
        count,
      }))
    : [];

  // Determine content state
  const hasData = data && (
    data.total_jobs > 0 ||
    data.total_applications > 0 ||
    data.pending_interviews > 0 ||
    data.unread_messages_count > 0 ||
    data.match_trend.length > 0 ||
    platformDistribution.length > 0
  );

  // ── Render ────────────────────────────────────────────────

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)]">
      <div className="container-page py-6 sm:py-8 lg:py-10">
        {/* ================================================================
            Loading
            ================================================================ */}
        {isLoading && <DashboardSkeleton />}

        {/* ================================================================
            Error
            ================================================================ */}
        {isError && !isLoading && (
          <ErrorState
            message={
              error instanceof Error
                ? error.message
                : "获取仪表盘数据失败，请检查网络连接后重试"
            }
            onRetry={() => refetch()}
          />
        )}

        {/* ================================================================
            Empty
            ================================================================ */}
        {!isLoading && !isError && !hasData && <EmptyState />}

        {/* ================================================================
            Content
            ================================================================ */}
        {!isLoading && !isError && hasData && (
          <div className="space-y-6">
            {/* ── Title Area ── */}
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
                📊 求职仪表盘
              </h1>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                {getTodayString()}
              </p>
            </div>

            {/* ── Stat Cards (4 cols) ── */}
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {/* 岗位总数 */}
              <StatCard
                title="岗位总数"
                value={data.total_jobs}
                icon={<BriefcaseBusiness className="h-5 w-5" />}
                accentColor="var(--color-accent, #6366f1)"
                badge={
                  data.today_jobs > 0
                    ? {
                        text: `+${data.today_jobs} 今日新增`,
                        variant: "purple",
                      }
                    : undefined
                }
              />

              {/* 投递进度 */}
              <StatCard
                title="投递进度"
                value={applicationProgress ?? "0 / 0"}
                icon={<Send className="h-5 w-5" />}
                accentColor="#3b82f6"
                subtitle={
                  data.total_applications > 0
                    ? `成功率 ${progressPercent}%`
                    : "暂无投递记录"
                }
              />

              {/* 面试待办 */}
              <StatCard
                title="面试待办"
                value={data.pending_interviews}
                icon={<Calendar className="h-5 w-5" />}
                accentColor="#f59e0b"
                badge={
                  data.pending_interviews > 0
                    ? {
                        text: `${data.pending_interviews} 个待处理`,
                        variant: "warning",
                      }
                    : undefined
                }
                subtitle={data.pending_interviews === 0 ? "暂无待处理面试" : undefined}
              />

              {/* 未读消息 */}
              <StatCard
                title="未读消息"
                value={data.unread_messages_count}
                icon={<MessageSquare className="h-5 w-5" />}
                accentColor="#ef4444"
                badge={
                  data.unread_messages_count > 0
                    ? {
                        text: `${data.unread_messages_count} 条未读`,
                        variant: "destructive",
                      }
                    : undefined
                }
                subtitle={data.unread_messages_count === 0 ? "全部已读" : undefined}
              />
            </div>

            {/* ── Charts Row (2 cols) ── */}
            <div className="grid gap-4 lg:grid-cols-2">
              {/* Match Trend Line Chart */}
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-base font-semibold">
                    <TrendingUp className="h-4 w-4 text-indigo-500" />
                    近7天匹配分数趋势
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <MatchTrendChart data={data.match_trend} />
                </CardContent>
              </Card>

              {/* Platform Distribution Bar Chart */}
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-base font-semibold">
                    <BarChart3 className="h-4 w-4 text-indigo-500" />
                    平台岗位分布
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <PlatformDistributionChart data={platformDistribution} />
                </CardContent>
              </Card>
            </div>

            {/* ── Quick Actions ── */}
            <div>
              <h2 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">
                快捷操作
              </h2>
              <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
                <QuickActionCard
                  href="/jobs"
                  icon={<Search className="h-5 w-5" />}
                  title="搜岗位"
                  description="浏览最新校招岗位，精准匹配你的求职方向"
                  gradient="from-blue-500/10 to-cyan-500/10"
                  iconBg="bg-blue-100 dark:bg-blue-950"
                  iconColor="text-blue-600 dark:text-blue-400"
                />

                <QuickActionCard
                  href="/jobs"
                  icon={<Globe className="h-5 w-5" />}
                  title="多平台抓取"
                  description="一键从 Boss直聘、智联、前程无忧等多平台抓取最新岗位"
                  gradient="from-rose-500/10 to-pink-500/10"
                  iconBg="bg-rose-100 dark:bg-rose-950"
                  iconColor="text-rose-600 dark:text-rose-400"
                />

                <QuickActionCard
                  href="/resumes"
                  icon={<FileText className="h-5 w-5" />}
                  title="优化简历"
                  description="AI 驱动的简历分析与优化，提升简历通过率"
                  gradient="from-violet-500/10 to-purple-500/10"
                  iconBg="bg-violet-100 dark:bg-violet-950"
                  iconColor="text-violet-600 dark:text-violet-400"
                />

                <QuickActionCard
                  href="/applications"
                  icon={<ListChecks className="h-5 w-5" />}
                  title="查看投递"
                  description="追踪投递进度，了解每一份简历的去向与状态"
                  gradient="from-emerald-500/10 to-teal-500/10"
                  iconBg="bg-emerald-100 dark:bg-emerald-950"
                  iconColor="text-emerald-600 dark:text-emerald-400"
                />

                <QuickActionCard
                  href="/interviews"
                  icon={<Clock className="h-5 w-5" />}
                  title="面试日程"
                  description="管理面试安排，不错过任何一个重要机会"
                  gradient="from-amber-500/10 to-orange-500/10"
                  iconBg="bg-amber-100 dark:bg-amber-950"
                  iconColor="text-amber-600 dark:text-amber-400"
                />
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

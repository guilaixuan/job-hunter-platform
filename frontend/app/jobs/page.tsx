"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  Search,
  MapPin,
  Briefcase,
  GraduationCap,
  Clock,
  Filter,
  X,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api-client";
import { formatSalary } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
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

interface JobItem {
  id: string;
  title: string;
  company: string;
  platform: string;
  salary_min: number | null;
  salary_max: number | null;
  location: string;
  experience_required: string;
  education_required: string;
  tags: string[];
  posted_at: string;
}

interface JobsResponse {
  items: JobItem[];
  total: number;
  page: number;
  page_size: number;
}

interface JobFilters {
  keyword: string;
  platforms: string[];
  city: string;
  salaryMin: string;
  salaryMax: string;
  experience: string;
  education: string;
  sort: string;
  page: number;
  pageSize: number;
}

/* ================================================================
   Constants
   ================================================================ */

const PLATFORMS = [
  { key: "boss", label: "Boss直聘" },
  { key: "zhilian", label: "智联招聘" },
  { key: "51job", label: "前程无忧" },
  { key: "shixiseng", label: "实习僧" },
  { key: "lagou", label: "拉勾" },
  { key: "nowcoder", label: "牛客网" },
];

const EXPERIENCE_OPTIONS = [
  { value: "", label: "不限" },
  { value: "应届生", label: "应届生" },
  { value: "1-3年", label: "1-3年" },
  { value: "3-5年", label: "3-5年" },
  { value: "5-10年", label: "5-10年" },
];

const EDUCATION_OPTIONS = [
  { value: "", label: "不限" },
  { value: "大专", label: "大专" },
  { value: "本科", label: "本科" },
  { value: "硕士", label: "硕士" },
  { value: "博士", label: "博士" },
];

const SORT_OPTIONS = [
  { value: "posted_at", label: "最新发布" },
  { value: "salary_max", label: "薪资最高" },
  { value: "relevance", label: "最相关" },
];

const DEFAULT_FILTERS: JobFilters = {
  keyword: "",
  platforms: [],
  city: "",
  salaryMin: "",
  salaryMax: "",
  experience: "",
  education: "",
  sort: "latest",
  page: 1,
  pageSize: 10,
};

/* ================================================================
   Helpers
   ================================================================ */

function getRelativeTime(dateStr: string): string {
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
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  }).format(d);
}

function getPlatformBadgeVariant(
  platform: string,
): "primary" | "success" | "warning" | "purple" | "info" | "pink" | "outline" {
  const map: Record<string, "primary" | "success" | "warning" | "purple" | "info" | "pink"> = {
    boss: "primary",
    zhilian: "success",
    "51job": "warning",
    shixiseng: "purple",
    lagou: "info",
    nowcoder: "pink",
  };
  return map[platform] ?? "outline";
}

const TAG_COLORS: Record<number, "primary" | "success" | "purple" | "warning" | "info" | "pink" | "orange"> = {
  0: "primary",
  1: "success",
  2: "purple",
  3: "warning",
  4: "info",
  5: "pink",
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

/* ================================================================
   Skeleton Card
   ================================================================ */

function JobCardSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex gap-4">
        <Skeleton className="h-12 w-12 shrink-0 rounded-full" />
        <div className="flex-1 space-y-3">
          <Skeleton className="h-5 w-3/4" />
          <div className="flex items-center gap-3">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-5 w-16 rounded-full" />
          </div>
          <Skeleton className="h-4 w-32" />
          <div className="flex items-center gap-2">
            <Skeleton className="h-4 w-16" />
            <Skeleton className="h-4 w-16" />
            <Skeleton className="h-4 w-16" />
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Skeleton className="h-5 w-14 rounded-full" />
            <Skeleton className="h-5 w-20 rounded-full" />
            <Skeleton className="h-5 w-12 rounded-full" />
          </div>
        </div>
      </div>
    </div>
  );
}

/* ================================================================
   Job Card
   ================================================================ */

function JobCard({ job }: { job: JobItem }) {
  const companyInitial = job.company.charAt(0);

  return (
    <Link
      href={`/jobs/${job.id}`}
      className="group block rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition-all duration-300 hover:-translate-y-1 hover:shadow-lg hover:shadow-slate-200/50 dark:border-slate-800 dark:bg-slate-900 dark:hover:shadow-slate-900/50"
    >
      <div className="flex gap-4">
        {/* Company logo placeholder */}
        <div
          className={cn(
            "flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-lg font-bold text-white",
            PLATFORM_COLORS[job.platform] ?? "bg-slate-400",
          )}
        >
          {companyInitial}
        </div>

        {/* Main content */}
        <div className="flex-1 min-w-0">
          {/* Title */}
          <h3 className="text-base font-semibold text-slate-900 transition-colors group-hover:text-indigo-600 dark:text-white dark:group-hover:text-indigo-400">
            {job.title}
          </h3>

          {/* Company + platform badge */}
          <div className="mt-1 flex items-center gap-2">
            <span className="text-sm text-slate-600 dark:text-slate-400">
              {job.company}
            </span>
            <Badge variant={getPlatformBadgeVariant(job.platform)}>
              {PLATFORM_LABELS[job.platform] ?? job.platform}
            </Badge>
          </div>

          {/* Salary */}
          <p className="mt-1.5 text-sm font-semibold text-emerald-600 dark:text-emerald-400">
            {formatSalary(job.salary_min, job.salary_max)}
          </p>

          {/* Location · Experience · Education */}
          <div className="mt-1.5 flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3 w-3" />
              {job.location}
            </span>
            <span className="text-slate-300 dark:text-slate-600">·</span>
            <span className="inline-flex items-center gap-1">
              <Briefcase className="h-3 w-3" />
              {job.experience_required}
            </span>
            <span className="text-slate-300 dark:text-slate-600">·</span>
            <span className="inline-flex items-center gap-1">
              <GraduationCap className="h-3 w-3" />
              {job.education_required}
            </span>
          </div>

          {/* Tags */}
          {job.tags.length > 0 && (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {job.tags.map((tag, idx) => (
                <Badge key={tag} variant={TAG_COLORS[idx % 7] ?? "outline"}>
                  {tag}
                </Badge>
              ))}
            </div>
          )}

          {/* Bottom row */}
          <div className="mt-3 flex items-center justify-between">
            <span className="inline-flex items-center gap-1 text-xs text-slate-400 dark:text-slate-500">
              <Clock className="h-3 w-3" />
              {getRelativeTime(job.posted_at)}
            </span>
            <Button variant="outline" size="sm" asChild>
              <span>查看详情</span>
            </Button>
          </div>
        </div>
      </div>
    </Link>
  );
}

/* ================================================================
   Filters Sidebar
   ================================================================ */

interface FiltersSidebarProps {
  filters: JobFilters;
  onFilterChange: (patch: Partial<JobFilters>) => void;
  onSearch: () => void;
  onReset: () => void;
  className?: string;
  onClose?: () => void;
}

function FiltersSidebar({
  filters,
  onFilterChange,
  onSearch,
  onReset,
  className,
  onClose,
}: FiltersSidebarProps) {
  const togglePlatform = (key: string) => {
    const next = filters.platforms.includes(key)
      ? filters.platforms.filter((p) => p !== key)
      : [...filters.platforms, key];
    onFilterChange({ platforms: next });
  };

  return (
    <div className={cn("flex flex-col gap-5", className)}>
      {/* Mobile header */}
      <div className="flex items-center justify-between lg:hidden">
        <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-300">
          筛选条件
        </h3>
        {onClose && (
          <button
            onClick={onClose}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* 关键词 */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
          关键词
        </label>
        <div className="relative">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            placeholder="岗位/公司/技能"
            value={filters.keyword}
            onChange={(e) => onFilterChange({ keyword: e.target.value })}
            className="pl-9"
          />
        </div>
      </div>

      {/* 平台 */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
          平台
        </label>
        <div className="space-y-1.5">
          {PLATFORMS.map((p) => (
            <label
              key={p.key}
              className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm transition-colors hover:bg-slate-50 dark:hover:bg-slate-800"
            >
              <input
                type="checkbox"
                checked={filters.platforms.includes(p.key)}
                onChange={() => togglePlatform(p.key)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <span className="text-slate-700 dark:text-slate-300">
                {p.label}
              </span>
            </label>
          ))}
        </div>
      </div>

      {/* 城市 */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
          城市
        </label>
        <Input
          placeholder="输入城市名称"
          value={filters.city}
          onChange={(e) => onFilterChange({ city: e.target.value })}
          list="city-suggestions"
        />
        <datalist id="city-suggestions">
          <option value="北京" />
          <option value="上海" />
          <option value="广州" />
          <option value="深圳" />
          <option value="杭州" />
          <option value="成都" />
          <option value="武汉" />
          <option value="南京" />
          <option value="西安" />
          <option value="苏州" />
        </datalist>
      </div>

      {/* 薪资范围 */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
          薪资范围 (K/月)
        </label>
        <div className="flex items-center gap-2">
          <Input
            type="number"
            placeholder="最低"
            value={filters.salaryMin}
            onChange={(e) => onFilterChange({ salaryMin: e.target.value })}
            min={0}
            className="flex-1"
          />
          <span className="text-xs text-slate-400">—</span>
          <Input
            type="number"
            placeholder="最高"
            value={filters.salaryMax}
            onChange={(e) => onFilterChange({ salaryMax: e.target.value })}
            min={0}
            className="flex-1"
          />
        </div>
      </div>

      {/* 经验要求 */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
          经验要求
        </label>
        <select
          value={filters.experience}
          onChange={(e) => onFilterChange({ experience: e.target.value })}
          className="h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          {EXPERIENCE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      {/* 学历要求 */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
          学历要求
        </label>
        <select
          value={filters.education}
          onChange={(e) => onFilterChange({ education: e.target.value })}
          className="h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          {EDUCATION_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      {/* 排序 */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-500 dark:text-slate-400">
          排序
        </label>
        <select
          value={filters.sort}
          onChange={(e) => onFilterChange({ sort: e.target.value })}
          className="h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          {SORT_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      {/* Action buttons */}
      <div className="flex flex-col gap-2 pt-2">
        <Button
          variant="gradient"
          onClick={onSearch}
          className="w-full"
        >
          <Search className="mr-2 h-4 w-4" />
          搜索
        </Button>
        <Button variant="ghost" onClick={onReset} className="w-full">
          重置
        </Button>
      </div>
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
   Empty State
   ================================================================ */

function EmptyState({ onReset }: { onReset: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      {/* Illustration */}
      <div className="mb-6 text-6xl">🔍</div>
      <h3 className="text-lg font-semibold text-slate-700 dark:text-slate-300">
        没找到匹配的岗位
      </h3>
      <p className="mt-2 max-w-sm text-sm text-slate-500 dark:text-slate-400">
        没有找到符合当前筛选条件的岗位，试试调整筛选条件或关键词
      </p>
      <Button variant="outline" onClick={onReset} className="mt-6">
        重置筛选条件
      </Button>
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
      <div className="mb-6 text-5xl">⚠️</div>
      <h3 className="text-lg font-semibold text-slate-700 dark:text-slate-300">
        加载失败
      </h3>
      <p className="mt-2 max-w-sm text-sm text-slate-500 dark:text-slate-400">
        {message || "获取岗位列表时出现问题，请稍后重试"}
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

export default function JobsPage() {
  const [filters, setFilters] = useState<JobFilters>(DEFAULT_FILTERS);
  const [debouncedFilters, setDebouncedFilters] = useState(filters);
  const [mobileFilterOpen, setMobileFilterOpen] = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Debounce keyword input (300ms)
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      setDebouncedFilters(filters);
    }, 300);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [filters]);

  // Cleanup on unmount
  useEffect(() => {
    const ref = debounceRef.current;
    return () => {
      if (ref) clearTimeout(ref);
    };
  }, []);

  // ── Query ────────────────────────────────────────────────

  const {
    data,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery<JobsResponse>({
    queryKey: ["jobs", debouncedFilters],
    queryFn: async () => {
      const params: Record<string, unknown> = {
        keywords: debouncedFilters.keyword || undefined,
        platform:
          debouncedFilters.platforms.length > 0
            ? debouncedFilters.platforms.join(",")
            : undefined,
        city: debouncedFilters.city || undefined,
        salary_min: debouncedFilters.salaryMin || undefined,
        salary_max: debouncedFilters.salaryMax || undefined,
        experience: debouncedFilters.experience || undefined,
        education: debouncedFilters.education || undefined,
        sort_by: debouncedFilters.sort === "latest" ? "posted_at" : debouncedFilters.sort,
        sort_order: "desc",
        page: debouncedFilters.page,
        page_size: debouncedFilters.pageSize,
      };

      // Remove undefined values
      Object.keys(params).forEach((k) => {
        if (params[k] === undefined) delete params[k];
      });

      return api.get<JobsResponse>("/jobs", params as Record<string, unknown>);
    },
  });

  // ── Handlers ─────────────────────────────────────────────

  const handleFilterChange = useCallback((patch: Partial<JobFilters>) => {
    setFilters((prev) => ({ ...prev, ...patch, page: 1 }));
  }, []);

  const handleSearch = useCallback(() => {
    setDebouncedFilters((prev) => ({ ...filters, page: 1 }));
    setMobileFilterOpen(false);
  }, [filters]);

  const handleReset = useCallback(() => {
    setFilters(DEFAULT_FILTERS);
    setDebouncedFilters(DEFAULT_FILTERS);
  }, []);

  const handlePageChange = useCallback(
    (page: number) => {
      setFilters((prev) => ({ ...prev, page }));
      setDebouncedFilters((prev) => ({ ...prev, page }));
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [],
  );

  // ── Render ───────────────────────────────────────────────

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)]">
      {/* Header */}
      <section className="border-b border-[var(--color-border)] bg-white dark:bg-slate-900">
        <div className="container-page py-8 sm:py-10">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
            🔍 岗位搜索
          </h1>
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
            搜索海量校招岗位，精准匹配你的职业起点
          </p>
        </div>
      </section>

      {/* Main content */}
      <div className="container-page py-6">
        <div className="flex gap-6">
          {/* ── Mobile filter toggle ── */}
          <div className="lg:hidden w-full mb-2">
            <Button
              variant="outline"
              onClick={() => setMobileFilterOpen(true)}
              className="w-full"
            >
              <Filter className="mr-2 h-4 w-4" />
              筛选条件
            </Button>
          </div>

          {/* ── Filters Sidebar (Desktop) ── */}
          <aside className="hidden lg:block w-72 shrink-0">
            <div className="sticky top-20 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <FiltersSidebar
                filters={filters}
                onFilterChange={handleFilterChange}
                onSearch={handleSearch}
                onReset={handleReset}
              />
            </div>
          </aside>

          {/* ── Filters Sidebar (Mobile overlay) ── */}
          {mobileFilterOpen && (
            <div className="fixed inset-0 z-50 lg:hidden">
              {/* Backdrop */}
              <div
                className="absolute inset-0 bg-black/40 backdrop-blur-sm"
                onClick={() => setMobileFilterOpen(false)}
              />
              {/* Drawer */}
              <div className="absolute left-0 top-0 bottom-0 w-72 animate-slide-up bg-white p-5 shadow-xl dark:bg-slate-900 overflow-y-auto">
                <FiltersSidebar
                  filters={filters}
                  onFilterChange={handleFilterChange}
                  onSearch={handleSearch}
                  onReset={handleReset}
                  onClose={() => setMobileFilterOpen(false)}
                />
              </div>
            </div>
          )}

          {/* ── Job List ── */}
          <div className="flex-1 min-w-0">
            {/* Results count */}
            {!isLoading && data && (
              <p className="mb-4 text-sm text-slate-500 dark:text-slate-400">
                找到{" "}
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  {data.total}
                </span>{" "}
                个岗位
              </p>
            )}

            {/* Loading: skeleton cards */}
            {isLoading && (
              <div className="space-y-4">
                {Array.from({ length: 5 }).map((_, i) => (
                  <JobCardSkeleton key={i} />
                ))}
              </div>
            )}

            {/* Error */}
            {isError && !isLoading && (
              <ErrorState
                message={
                  error instanceof Error
                    ? error.message
                    : "未知错误"
                }
                onRetry={() => refetch()}
              />
            )}

            {/* Empty */}
            {!isLoading && !isError && data && data.items.length === 0 && (
              <EmptyState onReset={handleReset} />
            )}

            {/* Job cards */}
            {!isLoading && !isError && data && data.items.length > 0 && (
              <>
                <div className="space-y-3">
                  {data.items.map((job) => (
                    <JobCard key={job.id} job={job} />
                  ))}
                </div>

                {/* Pagination */}
                <Pagination
                  page={data.page}
                  pageSize={data.page_size}
                  total={data.total}
                  onChange={handlePageChange}
                />
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

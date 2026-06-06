"use client";

import { useCallback } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Phone,
  Mail,
  GraduationCap,
  Plus,
  FileText,
  Clock,
  RefreshCw,
  AlertCircle,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { cn, formatRelativeDate } from "@/lib/utils";
import { useAuthStore } from "@/stores/auth-store";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";

/* ================================================================
   Types
   ================================================================ */

interface Education {
  school: string;
  degree: string;
  major: string;
  start_date?: string;
  end_date?: string;
  gpa?: number;
}

interface Resume {
  id: string;          // UUID string from backend
  version: number;
  name: string;
  phone: string;
  email: string;
  education?: Education[];
  skills?: string[];    // Backend stores as JSON array of strings
  updated_at: string;
  is_current: boolean;
}

/* ================================================================
   Constants
   ================================================================ */

const VERSION_COLORS = [
  "primary",
  "purple",
  "pink",
  "info",
  "teal",
  "orange",
] as const;

const SKILL_COLORS = [
  "primary",
  "purple",
  "pink",
  "info",
  "teal",
  "orange",
  "success",
  "warning",
] as const;

/* ================================================================
   Helpers
   ================================================================ */

function relativeUpdate(date: string): string {
  return `${formatRelativeDate(date)}更新`;
}

/* ================================================================
   Loading State
   ================================================================ */

function LoadingSkeleton() {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {Array.from({ length: 4 }).map((_, i) => (
        <Card key={i} className="overflow-hidden">
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <Skeleton className="h-6 w-14 rounded-full" />
              <Skeleton className="h-4 w-20" />
            </div>
            <Skeleton className="mt-3 h-7 w-48" />
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-center gap-6">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-4 w-40" />
            </div>
            <div className="flex items-center gap-2">
              <Skeleton className="h-4 w-4 rounded" />
              <Skeleton className="h-4 w-36" />
            </div>
            <div className="flex flex-wrap gap-1.5">
              <Skeleton className="h-5 w-12 rounded-full" />
              <Skeleton className="h-5 w-16 rounded-full" />
              <Skeleton className="h-5 w-10 rounded-full" />
            </div>
          </CardContent>
          <CardFooter className="gap-2">
            <Skeleton className="h-9 w-16 rounded-lg" />
            <Skeleton className="h-9 w-16 rounded-lg" />
          </CardFooter>
        </Card>
      ))}
    </div>
  );
}

/* ================================================================
   Error State
   ================================================================ */

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <Card className="border-red-200 bg-red-50/50 dark:border-red-900 dark:bg-red-950/20">
      <CardContent className="flex flex-col items-center gap-4 py-12">
        <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-red-100 dark:bg-red-950">
          <AlertCircle className="h-7 w-7 text-red-600 dark:text-red-400" />
        </div>
        <div className="text-center">
          <p className="text-sm font-medium text-red-700 dark:text-red-400">
            加载失败
          </p>
          <p className="mt-1 text-xs text-red-600/80 dark:text-red-400/70">
            {message}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" />
          重试
        </Button>
      </CardContent>
    </Card>
  );
}

/* ================================================================
   Empty State
   ================================================================ */

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-16">
      {/* Illustration area */}
      <div className="relative mb-8 flex h-48 w-48 items-center justify-center overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-100 via-violet-100 to-purple-100 shadow-inner dark:from-indigo-950 dark:via-violet-950 dark:to-purple-950">
        {/* Decorative circles */}
        <div className="absolute -left-6 -top-6 h-24 w-24 rounded-full bg-gradient-to-br from-indigo-200/60 to-transparent dark:from-indigo-800/40" />
        <div className="absolute -bottom-4 -right-4 h-28 w-28 rounded-full bg-gradient-to-tl from-violet-200/60 to-transparent dark:from-violet-800/40" />
        <div className="absolute left-1/2 top-1/2 h-16 w-16 -translate-x-1/2 -translate-y-1/2 rounded-full bg-gradient-to-br from-purple-200/40 to-transparent dark:from-purple-700/30" />

        {/* Center icon */}
        <div className="relative flex h-20 w-20 items-center justify-center rounded-2xl bg-white/80 shadow-lg backdrop-blur-sm dark:bg-slate-800/80">
          <FileText className="h-10 w-10 text-indigo-400 dark:text-indigo-300" />
        </div>
      </div>

      {/* Text */}
      <h2 className="text-xl font-bold text-slate-800 dark:text-slate-200">
        还没有简历
      </h2>
      <p className="mt-2 max-w-sm text-center text-sm leading-relaxed text-slate-500 dark:text-slate-400">
        创建你的第一份简历，开启求职之旅
      </p>

      {/* CTA */}
      <Link href="/resumes/new" className="mt-8">
        <Button size="lg">
          <Plus className="h-5 w-5" />
          创建简历
        </Button>
      </Link>
    </div>
  );
}

/* ================================================================
   Resume Card
   ================================================================ */

function ResumeCard({
  resume,
  onDelete,
  isDeleting,
}: {
  resume: Resume;
  onDelete: (id: string) => void;
  isDeleting: boolean;
}) {
  const versionColor =
    VERSION_COLORS[(resume.version - 1) % VERSION_COLORS.length];
  const firstSchool = resume.education?.[0]?.school;

  return (
    <Card
      className={cn(
        "group relative overflow-hidden transition-all duration-300",
        "hover:shadow-lg hover:shadow-slate-200/50 hover:-translate-y-0.5",
        "dark:hover:shadow-slate-900/50",
        isDeleting && "pointer-events-none opacity-50",
      )}
    >
      {/* Subtle gradient accent on top */}
      <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-indigo-400 via-violet-400 to-purple-400 opacity-0 transition-opacity duration-300 group-hover:opacity-100" />

      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          {/* Version badge */}
          <Badge variant={versionColor}>v{resume.version}</Badge>

          {/* Status badges */}
          <div className="flex items-center gap-1.5">
            {resume.is_current && (
              <Badge
                variant="success"
                className="gap-1"
              >
                <span className="relative flex h-1.5 w-1.5">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                  <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-500" />
                </span>
                当前使用
              </Badge>
            )}
          </div>
        </div>

        {/* Resume name */}
        <h3 className="mt-3 text-xl font-bold text-slate-900 dark:text-white">
          {resume.name}
        </h3>
      </CardHeader>

      <CardContent className="space-y-3">
        {/* Phone & Email */}
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
          {resume.phone && (
            <span className="inline-flex items-center gap-1.5 text-sm text-slate-500 dark:text-slate-400">
              <Phone className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" />
              {resume.phone}
            </span>
          )}
          {resume.email && (
            <span className="inline-flex items-center gap-1.5 text-sm text-slate-500 dark:text-slate-400">
              <Mail className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" />
              {resume.email}
            </span>
          )}
        </div>

        {/* Education summary */}
        {firstSchool && (
          <div className="flex items-center gap-1.5 text-sm text-slate-500 dark:text-slate-400">
            <GraduationCap className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" />
            <span className="truncate">{firstSchool}</span>
          </div>
        )}

        {/* Skills */}
        {resume.skills && resume.skills.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {resume.skills.map((skill, idx) => (
              <Badge
                key={skill}
                variant={SKILL_COLORS[idx % SKILL_COLORS.length]}
                className="text-[11px]"
              >
                {skill}
              </Badge>
            ))}
          </div>
        )}

        {/* Updated time */}
        <div className="flex items-center gap-1.5 pt-1 text-xs text-slate-400 dark:text-slate-500">
          <Clock className="h-3 w-3" />
          <span>{relativeUpdate(resume.updated_at)}</span>
        </div>
      </CardContent>

      <CardFooter className="gap-2">
        <Link href={`/resumes/${resume.id}/edit`}>
          <Button variant="outline" size="sm">
            编辑
          </Button>
        </Link>
        <Button
          variant="destructive"
          size="sm"
          disabled={isDeleting}
          onClick={() => onDelete(resume.id)}
        >
          删除
        </Button>
      </CardFooter>
    </Card>
  );
}

/* ================================================================
   Page Component
   ================================================================ */

export default function ResumesPage() {
  const token = useAuthStore((s) => s.token);
  const queryClient = useQueryClient();

  // ── Query: Fetch resumes ──────────────────────────────────────
  const {
    data: resumes,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery<Resume[]>({
    queryKey: ["resumes"],
    queryFn: () => api.get<Resume[]>("/resumes"),
    enabled: !!token,
  });

  // ── Mutation: Delete resume ───────────────────────────────────
  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/resumes/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["resumes"] });
    },
  });

  const handleDelete = useCallback(
    (id: string) => {
      if (!window.confirm("确定删除这份简历吗？")) return;
      deleteMutation.mutate(id);
    },
    [deleteMutation],
  );

  // ── Render ────────────────────────────────────────────────────

  return (
    <div className="min-h-screen">
      <div className="max-w-5xl mx-auto px-4 py-8">
        {/* ================================================================
            Page Header
            ================================================================ */}
        <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-3xl font-extrabold tracking-tight">
              <span className="bg-gradient-to-r from-indigo-600 via-violet-600 to-purple-600 bg-clip-text text-transparent dark:from-indigo-400 dark:via-violet-400 dark:to-purple-400">
                我的简历
              </span>
            </h1>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              管理你的所有简历版本
            </p>
          </div>

          {/* Create button — visible only when there are resumes */}
          {resumes && resumes.length > 0 && (
            <Link href="/resumes/new">
              <Button size="lg">
                <Plus className="h-5 w-5" />
                创建简历
              </Button>
            </Link>
          )}
        </div>

        {/* ================================================================
            Content Area
            ================================================================ */}
        <div className="mt-8">
          {/* Loading */}
          {isLoading && <LoadingSkeleton />}

          {/* Error */}
          {isError && !isLoading && (
            <ErrorState
              message={
                error instanceof Error
                  ? error.message
                  : "获取简历列表失败，请检查网络连接后重试"
              }
              onRetry={() => refetch()}
            />
          )}

          {/* Empty */}
          {!isLoading && !isError && resumes && resumes.length === 0 && (
            <EmptyState />
          )}

          {/* Resume Grid */}
          {!isLoading && !isError && resumes && resumes.length > 0 && (
            <div className="grid gap-6 lg:grid-cols-2">
              {resumes.map((resume) => (
                <ResumeCard
                  key={resume.id}
                  resume={resume}
                  onDelete={handleDelete}
                  isDeleting={
                    deleteMutation.isPending &&
                    deleteMutation.variables === resume.id
                  }
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

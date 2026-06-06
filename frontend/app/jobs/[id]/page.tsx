"use client";

import { useState, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  Building2,
  MapPin,
  Briefcase,
  GraduationCap,
  Clock,
  Heart,
  Send,
  ArrowLeft,
  ExternalLink,
  ChevronRight,
  Users,
  Factory,
  LogIn,
  AlertCircle,
  Loader2,
} from "lucide-react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { api } from "@/lib/api-client";
import { formatSalary, formatRelativeDate, cn } from "@/lib/utils";
import { useToast } from "@/components/ui/toast";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuthStore } from "@/stores/auth-store";
import AnalysisPanel from "@/components/analysis/analysis-panel";

/* ================================================================
   Types
   ================================================================ */

interface JobDetail {
  id: string;
  title: string;
  company: string;
  platform: string;
  salary_min: number | null;
  salary_max: number | null;
  salary_unit: string;
  location: string;
  experience_required: string;
  education_required: string;
  tags: string[];
  responsibilities: string;
  requirements: string;
  benefits: string[];
  company_size: string;
  company_industry: string;
  url: string;
  created_at: string;
  updated_at: string;
}

interface SimilarJob {
  id: string;
  title: string;
  company: string;
  salary_min: number | null;
  salary_max: number | null;
}

/* ================================================================
   Loading Skeleton
   ================================================================ */

function JobDetailSkeleton() {
  return (
    <div className="container-page py-6 animate-pulse">
      {/* Breadcrumb skeleton */}
      <div className="mb-6 flex items-center gap-2">
        <Skeleton className="h-4 w-10" />
        <Skeleton className="h-4 w-4" />
        <Skeleton className="h-4 w-14" />
        <Skeleton className="h-4 w-4" />
        <Skeleton className="h-4 w-32" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[3fr_1fr] gap-6">
        {/* Left column */}
        <div className="space-y-6">
          {/* Header card */}
          <Card>
            <CardContent className="p-6 space-y-5">
              <Skeleton className="h-8 w-3/4" />
              <div className="flex items-center gap-3">
                <Skeleton className="h-5 w-32" />
                <Skeleton className="h-5 w-20 rounded-full" />
              </div>
              <Skeleton className="h-7 w-48" />
              <div className="flex flex-wrap gap-4">
                <Skeleton className="h-5 w-20" />
                <Skeleton className="h-5 w-16" />
                <Skeleton className="h-5 w-20" />
              </div>
              <div className="flex gap-2">
                <Skeleton className="h-6 w-16 rounded-full" />
                <Skeleton className="h-6 w-20 rounded-full" />
                <Skeleton className="h-6 w-14 rounded-full" />
              </div>
            </CardContent>
          </Card>

          {/* Quick actions */}
          <Card>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div className="flex gap-3">
                  <Skeleton className="h-10 w-28 rounded-md" />
                  <Skeleton className="h-10 w-32 rounded-md" />
                </div>
                <Skeleton className="h-5 w-24" />
              </div>
            </CardContent>
          </Card>

          {/* Description cards */}
          {[1, 2, 3].map((i) => (
            <Card key={i}>
              <CardHeader>
                <Skeleton className="h-6 w-32" />
              </CardHeader>
              <CardContent className="space-y-3">
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-3/4" />
                <Skeleton className="h-4 w-5/6" />
                {i === 3 && (
                  <div className="flex gap-2 pt-2">
                    <Skeleton className="h-7 w-20 rounded-full" />
                    <Skeleton className="h-7 w-24 rounded-full" />
                    <Skeleton className="h-7 w-16 rounded-full" />
                  </div>
                )}
              </CardContent>
            </Card>
          ))}

          {/* Company card */}
          <Card>
            <CardHeader>
              <Skeleton className="h-6 w-28" />
            </CardHeader>
            <CardContent className="space-y-3">
              <Skeleton className="h-5 w-40" />
              <Skeleton className="h-5 w-36" />
              <Skeleton className="h-5 w-48" />
            </CardContent>
          </Card>
        </div>

        {/* Right column */}
        <div className="space-y-6">
          <Card>
            <CardContent className="p-6">
              <Skeleton className="h-6 w-36 mb-3" />
              <Skeleton className="h-32 w-full rounded-lg" />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <Skeleton className="h-6 w-28" />
            </CardHeader>
            <CardContent className="space-y-4">
              {[1, 2, 3].map((i) => (
                <div key={i} className="space-y-1.5">
                  <Skeleton className="h-5 w-40" />
                  <Skeleton className="h-4 w-24" />
                  <Skeleton className="h-4 w-20" />
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

/* ================================================================
   Error State
   ================================================================ */

function JobNotFound() {
  const router = useRouter();

  return (
    <div className="container-page py-20">
      <div className="mx-auto max-w-md text-center">
        <div className="mx-auto mb-6 flex h-20 w-20 items-center justify-center rounded-full bg-slate-100 dark:bg-slate-800">
          <AlertCircle className="h-10 w-10 text-slate-400" />
        </div>
        <h2 className="text-xl font-bold text-[var(--color-text-primary)] mb-2">
          岗位不存在或已下架
        </h2>
        <p className="text-sm text-[var(--color-text-secondary)] mb-8">
          该岗位可能已被删除或链接失效，请返回搜索页浏览其他岗位。
        </p>
        <div className="flex justify-center gap-3">
          <Button variant="outline" onClick={() => router.back()}>
            返回上一页
          </Button>
          <Button variant="gradient" onClick={() => router.push("/jobs")}>
            浏览更多岗位
          </Button>
        </div>
      </div>
    </div>
  );
}

/* ================================================================
   Main Page Component
   ================================================================ */

export default function JobDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();
  const { addToast } = useToast();

  const [isFavorited, setIsFavorited] = useState(false);
  const [isApplied, setIsApplied] = useState(false);
  const [isApplying, setIsApplying] = useState(false);

  // Check favorites from localStorage on mount
  useEffect(() => {
    try {
      const favs: string[] = JSON.parse(localStorage.getItem("job_favorites") || "[]");
      setIsFavorited(favs.includes(id));
    } catch { /* ignore */ }
  }, [id]);

  // Check real application status
  useEffect(() => {
    if (!id || !isAuthenticated) return;
    api.get<{ items: Array<{ id: string }> }>(`/applications?job_id=${id}`)
      .then((res) => {
        setIsApplied(res.items && res.items.length > 0);
      })
      .catch(() => { /* ignore */ });
  }, [id, isAuthenticated]);

  const applyMutation = useMutation({
    mutationFn: () => api.post("/applications", { job_id: id }),
    onSuccess: () => {
      setIsApplied(true);
      addToast({ title: "投递成功", description: "简历已成功投递", variant: "success" });
    },
    onError: (err: unknown) => {
      const message = err instanceof Error ? err.message : "投递失败，请稍后重试";
      addToast({ title: "投递失败", description: message, variant: "error" });
    },
  });

  const handleFavorite = () => {
    try {
      const favs: string[] = JSON.parse(localStorage.getItem("job_favorites") || "[]");
      let next: string[];
      if (isFavorited) {
        next = favs.filter((jid) => jid !== id);
      } else {
        if (!favs.includes(id)) next = [...favs, id];
        else next = favs;
      }
      localStorage.setItem("job_favorites", JSON.stringify(next));
      setIsFavorited(!isFavorited);
      addToast({ title: isFavorited ? "已取消收藏" : "已收藏", variant: "success" });
    } catch {
      addToast({ title: "操作失败", variant: "error" });
    }
  };
  const {
    data: job,
    isLoading: jobLoading,
    isError: jobError,
    error,
  } = useQuery<JobDetail>({
    queryKey: ["job", id],
    queryFn: async () => {
      const res = await api.get<{ job: JobDetail; similar_jobs: SimilarJob[] }>("/jobs/" + id);
      return res.job;
    },
    enabled: !!id,
    retry: 1,
  });

  // --- Fetch similar jobs ---
  const { data: similarJobs } = useQuery<SimilarJob[]>({
    queryKey: ["job", id, "similar"],
    queryFn: () => api.get<SimilarJob[]>("/jobs/" + id + "/similar"),
    enabled: !!id && !!job,
    retry: 1,
  });

  // ═══════════════════════════════════════════
  // Loading
  // ═══════════════════════════════════════════
  if (jobLoading) {
    return <JobDetailSkeleton />;
  }

  // ═══════════════════════════════════════════
  // Error / 404
  // ═══════════════════════════════════════════
  if (jobError || !job) {
    return <JobNotFound />;
  }

  // ═══════════════════════════════════════════
  // Render
  // ═══════════════════════════════════════════
  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)]">
      {/* ── Breadcrumb ── */}
      <div className="border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
        <div className="container-page py-3">
          <nav className="flex items-center gap-1.5 text-sm text-[var(--color-text-muted)]">
            <Link
              href="/"
              className="hover:text-[var(--color-accent)] transition-colors"
            >
              首页
            </Link>
            <ChevronRight className="h-3.5 w-3.5" />
            <Link
              href="/jobs"
              className="hover:text-[var(--color-accent)] transition-colors"
            >
              岗位搜索
            </Link>
            <ChevronRight className="h-3.5 w-3.5" />
            <span className="text-[var(--color-text-secondary)] truncate max-w-[200px] sm:max-w-xs">
              {job.title}
            </span>
          </nav>
        </div>
      </div>

      {/* ── Back link ── */}
      <div className="container-page pt-4 pb-2">
        <button
          onClick={() => router.back()}
          className="inline-flex items-center gap-1.5 text-sm text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          返回搜索结果
        </button>
      </div>

      {/* ── Main Content: 2-Column Layout ── */}
      <div className="container-page pb-12">
        <div className="grid grid-cols-1 lg:grid-cols-[3fr_1fr] gap-6">
          {/* ══════════════════════════════════
              LEFT COLUMN
              ══════════════════════════════════ */}
          <div className="space-y-6">
            {/* ── 1. Header Card ── */}
            <Card className="overflow-hidden">
              <CardContent className="p-6 sm:p-8 space-y-5">
                {/* Title */}
                <h1 className="text-2xl sm:text-3xl font-bold text-[var(--color-text-primary)] leading-tight">
                  {job.title}
                </h1>

                {/* Company + Platform badge */}
                <div className="flex flex-wrap items-center gap-3">
                  <div className="flex items-center gap-1.5 text-[var(--color-text-secondary)]">
                    <Building2 className="h-4 w-4" />
                    <span className="font-medium text-[var(--color-text-primary)]">
                      {job.company}
                    </span>
                  </div>
                  {job.platform && (
                    <Badge variant="outline" className="text-xs font-normal gap-1">
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-[var(--color-accent)]" />
                      {job.platform}
                    </Badge>
                  )}
                </div>

                {/* Salary */}
                <div>
                  <span className="text-2xl sm:text-3xl font-extrabold text-emerald-600 dark:text-emerald-400">
                    {job.salary_min != null || job.salary_max != null
                      ? `¥${formatSalary(job.salary_min, job.salary_max, job.salary_unit || "/月")}`
                      : "面议"}
                  </span>
                </div>

                {/* Location · Experience · Education */}
                <div className="flex flex-wrap items-center gap-4 text-sm text-[var(--color-text-secondary)]">
                  {job.location && (
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-4 w-4" />
                      {job.location}
                    </span>
                  )}
                  {job.experience_required && (
                    <span className="inline-flex items-center gap-1">
                      <Briefcase className="h-4 w-4" />
                      {job.experience_required}
                    </span>
                  )}
                  {job.education_required && (
                    <span className="inline-flex items-center gap-1">
                      <GraduationCap className="h-4 w-4" />
                      {job.education_required}
                    </span>
                  )}
                </div>

                {/* Tags */}
                {job.tags && job.tags.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {job.tags.map((tag) => (
                      <Badge key={tag} variant="secondary" className="text-xs">
                        {tag}
                      </Badge>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* ── 2. Quick Actions Bar (sticky) ── */}
            <div className="sticky top-14 z-30">
              <Card className="shadow-md border-[var(--color-border)]">
                <CardContent className="p-4 flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
                  <div className="flex items-center gap-3 flex-1">
                    <Button
                      variant="outline"
                      size="lg"
                      className="gap-2 flex-1 sm:flex-initial"
                      onClick={handleFavorite}
                    >
                      <Heart
                        className={cn(
                          "h-5 w-5",
                          isFavorited && "fill-red-500 text-red-500"
                        )}
                      />
                      {isFavorited ? "已收藏" : "收藏"}
                    </Button>
                    <Button
                      variant="gradient"
                      size="lg"
                      className="gap-2 flex-1 sm:flex-initial"
                      disabled={isApplied || isApplying}
                      onClick={() => {
                        if (!isAuthenticated) {
                          router.push(
                            "/login?redirect=" +
                              encodeURIComponent(window.location.pathname)
                          );
                          return;
                        }
                        if (!isApplied) {
                          setIsApplying(true);
                          applyMutation.mutate(undefined, {
                            onSettled: () => setIsApplying(false),
                          });
                        }
                      }}
                    >
                      {isApplying ? (
                        <Loader2 className="h-5 w-5 animate-spin" />
                      ) : (
                        <Send className="h-5 w-5" />
                      )}
                      {isApplied ? "已投递" : isApplying ? "投递中..." : "立即投递"}
                    </Button>
                  </div>
                  {/* Posted Time */}
                  <div className="shrink-0 flex items-center gap-1.5 text-xs text-[var(--color-text-muted)] sm:ml-auto">
                    <Clock className="h-3.5 w-3.5" />
                    <span>发布于 {formatRelativeDate(job.created_at)}</span>
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* ── 3. Job Description Sections ── */}

            {/* a. Responsibilities */}
            {job.responsibilities && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg flex items-center gap-2">
                    <span>📋</span>
                    岗位职责
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div
                    className="prose prose-sm max-w-none text-[var(--color-text-secondary)] leading-relaxed whitespace-pre-line"
                    dangerouslySetInnerHTML={{ __html: job.responsibilities }}
                  />
                </CardContent>
              </Card>
            )}

            {/* b. Requirements */}
            {job.requirements && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg flex items-center gap-2">
                    <span>📝</span>
                    任职要求
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div
                    className="prose prose-sm max-w-none text-[var(--color-text-secondary)] leading-relaxed whitespace-pre-line"
                    dangerouslySetInnerHTML={{ __html: job.requirements }}
                  />
                </CardContent>
              </Card>
            )}

            {/* c. Benefits */}
            {job.benefits && job.benefits.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg flex items-center gap-2">
                    <span>🎁</span>
                    福利待遇
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="flex flex-wrap gap-2">
                    {job.benefits.map((benefit) => (
                      <Badge
                        key={benefit}
                        variant="success"
                        className="text-sm px-3 py-1.5"
                      >
                        {benefit}
                      </Badge>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

            {/* ── 4. Company Info Card ── */}
            <Card>
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Building2 className="h-5 w-5" />
                  {job.company}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {job.company_size && (
                  <div className="flex items-center gap-2 text-sm text-[var(--color-text-secondary)]">
                    <Users className="h-4 w-4 text-[var(--color-text-muted)]" />
                    <span>规模：{job.company_size}</span>
                  </div>
                )}
                {job.company_industry && (
                  <div className="flex items-center gap-2 text-sm text-[var(--color-text-secondary)]">
                    <Factory className="h-4 w-4 text-[var(--color-text-muted)]" />
                    <span>行业：{job.company_industry}</span>
                  </div>
                )}
                {job.url && (
                  <div className="pt-2">
                    <a
                      href={job.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 text-sm text-[var(--color-accent)] hover:text-[var(--color-accent-hover)] transition-colors"
                    >
                      <ExternalLink className="h-4 w-4" />
                      查看原始链接
                    </a>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* ══════════════════════════════════
              RIGHT COLUMN
              ══════════════════════════════════ */}
          <div className="space-y-6">
            {/* ── AI Analysis Card ── */}
            {isAuthenticated ? (
              <AnalysisPanel jobId={id} jobTitle={job.title} />
            ) : (
              /* ── Login CTA ── */
              <Card className="overflow-hidden border-indigo-200 dark:border-indigo-900">
                <div className="h-1 bg-gradient-to-r from-indigo-500 via-violet-500 to-purple-500" />
                <CardContent className="p-6 space-y-4 text-center">
                  <LogIn className="h-10 w-10 text-indigo-400 mx-auto" />
                  <div>
                    <h3 className="text-base font-bold text-[var(--color-text-primary)] mb-1">
                      登录后查看匹配度
                    </h3>
                    <p className="text-sm text-[var(--color-text-secondary)]">
                      上传简历，让 AI 分析你与该岗位的匹配程度
                    </p>
                  </div>
                  <Button
                    variant="gradient"
                    className="w-full gap-2"
                    onClick={() =>
                      router.push(
                        "/login?redirect=" +
                          encodeURIComponent(window.location.pathname)
                      )
                    }
                  >
                    <LogIn className="h-4 w-4" />
                    登录 / 注册
                  </Button>
                </CardContent>
              </Card>
            )}

            {/* ── Similar Jobs Card ── */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base flex items-center gap-2">
                  <Briefcase className="h-4 w-4 text-[var(--color-text-muted)]" />
                  相似岗位
                </CardTitle>
              </CardHeader>
              <CardContent>
                {!similarJobs || similarJobs.length === 0 ? (
                  <p className="text-sm text-[var(--color-text-muted)] py-4 text-center">
                    暂无相似岗位推荐
                  </p>
                ) : (
                  <div className="space-y-3">
                    {similarJobs.slice(0, 5).map((sj) => (
                      <Link
                        key={sj.id}
                        href={"/jobs/" + sj.id}
                        className="block rounded-lg border border-[var(--color-border)] p-3 hover:border-[var(--color-accent)] hover:bg-[var(--color-accent-light)]/50 transition-all group"
                      >
                        <h4 className="text-sm font-medium text-[var(--color-text-primary)] group-hover:text-[var(--color-accent)] transition-colors line-clamp-2">
                          {sj.title}
                        </h4>
                        <p className="text-xs text-[var(--color-text-secondary)] mt-1">
                          {sj.company}
                        </p>
                        <p className="text-xs font-semibold text-emerald-600 dark:text-emerald-400 mt-0.5">
                          ¥
                          {formatSalary(
                            sj.salary_min,
                            sj.salary_max,
                          )}
                        </p>
                      </Link>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}

"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import {
  CheckCircle,
  AlertTriangle,
  TrendingUp,
  Target,
  BookOpen,
  RefreshCw,
  Zap,
  Loader2,
  XCircle,
  Clock,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/* ================================================================
   Types
   ================================================================ */

interface Dimension {
  name: string;
  score: number;
}

interface ImprovementSuggestion {
  aspect: string;
  current_status: string;
  suggested_action: string;
  priority: string;
}

interface LearningPathItem {
  topic: string;
  resources: string | string[];
  estimated_time: string;
  reason: string;
}

interface AnalysisResult {
  match_score: number;
  competitive_advantages: string[];
  disadvantages: string[];
  dimensions?: Dimension[];
  improvement_suggestions: ImprovementSuggestion[];
  learning_path: LearningPathItem[];
  is_cached: boolean;
  report_id?: string;
  created_at?: string;
}

interface SSEEvent {
  stage: "content" | "result" | "error" | "fetching" | "analyzing";
  content?: string;
  data?: AnalysisResult;
  message?: string;
  error?: string;
}

interface AnalysisPanelProps {
  jobId: string;
  jobTitle: string;
  onClose?: () => void;
}

type AnalysisState = "idle" | "loading" | "complete" | "error";

/* ================================================================
   Helpers
   ================================================================ */

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function estimateDimensions(result: AnalysisResult): Dimension[] {
  if (result.dimensions && result.dimensions.length > 0) {
    return result.dimensions;
  }

  const score = result.match_score;
  const advCount = result.competitive_advantages.length;
  const disCount = result.disadvantages.length;
  const ratio = advCount / Math.max(1, advCount + disCount);
  const hasLearningPath =
    result.learning_path && result.learning_path.length > 0;

  return [
    {
      name: "技能匹配",
      score: Math.round(clamp(score + (advCount >= 3 ? 5 : -5), 0, 100)),
    },
    {
      name: "经验匹配",
      score: Math.round(clamp(score + (advCount >= 2 ? 3 : -3), 0, 100)),
    },
    { name: "学历匹配", score: Math.round(clamp(score - 2, 0, 100)) },
    {
      name: "综合素质",
      score: Math.round(clamp(score + (ratio > 0.5 ? 4 : -4), 0, 100)),
    },
    {
      name: "发展潜力",
      score: Math.round(clamp(score + (hasLearningPath ? 8 : -5), 0, 100)),
    },
  ];
}

function getScoreColor(score: number): string {
  if (score >= 70) return "text-emerald-500";
  if (score >= 40) return "text-amber-500";
  return "text-red-500";
}

function getScoreRingColor(score: number): string {
  if (score >= 70) return "stroke-emerald-500";
  if (score >= 40) return "stroke-amber-500";
  return "stroke-red-500";
}

function getScoreBgColor(score: number): string {
  if (score >= 70) return "bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300";
  if (score >= 40) return "bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300";
  return "bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300";
}

function getPriorityBadgeVariant(
  priority: "high" | "medium" | "low",
): "destructive" | "warning" | "success" {
  if (priority === "high") return "destructive";
  if (priority === "medium") return "warning";
  return "success";
}

/* ================================================================
   Score Gauge – SVG ring gauge (0–100)
   ================================================================ */

function ScoreGauge({ score, animated = true }: { score: number; animated?: boolean }) {
  const radius = 80;
  const circumference = 2 * Math.PI * radius;
  const [offset, setOffset] = useState(circumference);
  const colorClass = getScoreRingColor(score);

  useEffect(() => {
    if (animated) {
      // Trigger animation on next frame
      const raf = requestAnimationFrame(() => {
        setOffset(circumference * (1 - score / 100));
      });
      return () => cancelAnimationFrame(raf);
    } else {
      setOffset(circumference * (1 - score / 100));
    }
  }, [score, circumference, animated]);

  return (
    <div className="flex flex-col items-center">
      <div className="relative inline-flex items-center justify-center">
        <svg width="200" height="200" viewBox="0 0 200 200" className="drop-shadow-lg">
          {/* Background ring */}
          <circle
            cx="100"
            cy="100"
            r={radius}
            fill="none"
            stroke="currentColor"
            className="text-slate-200 dark:text-slate-700"
            strokeWidth="12"
          />
          {/* Progress ring */}
          <circle
            cx="100"
            cy="100"
            r={radius}
            fill="none"
            className={colorClass}
            strokeWidth="12"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            style={{
              transition: "stroke-dashoffset 1.2s cubic-bezier(0.4, 0, 0.2, 1)",
              transform: "rotate(-90deg)",
              transformOrigin: "100px 100px",
            }}
          />
        </svg>
        {/* Score number in center */}
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className={cn("text-4xl font-extrabold tracking-tight", getScoreColor(score))}>
            {score}
          </span>
          <span className="text-xs text-[var(--color-text-muted)] mt-0.5">匹配度</span>
        </div>
      </div>
    </div>
  );
}

/* ================================================================
   Dimension Radar – SVG pentagon radar chart
   ================================================================ */

function DimensionRadar({ dimensions }: { dimensions: Dimension[] }) {
  const cx = 150;
  const cy = 150;
  const r = 120;
  const levels = [0.2, 0.4, 0.6, 0.8, 1.0];
  const angleSlice = (2 * Math.PI) / dimensions.length;
  const startAngle = -Math.PI / 2; // start from top

  const getPoint = useCallback(
    (i: number, value: number) => {
      const angle = startAngle + i * angleSlice;
      return {
        x: cx + r * value * Math.cos(angle),
        y: cy + r * value * Math.sin(angle),
      };
    },
    [angleSlice],
  );

  const dataPoints = dimensions.map((d, i) => getPoint(i, d.score / 100));
  const dataPolygon = dataPoints.map((p) => `${p.x},${p.y}`).join(" ");

  return (
    <svg
      viewBox="0 0 300 300"
      className="w-full max-w-xs mx-auto"
      role="img"
      aria-label="能力雷达图"
    >
      {/* Grid levels */}
      {levels.map((level) => {
        const pts = dimensions.map((_, i) => getPoint(i, level));
        const ptsStr = pts.map((p) => `${p.x},${p.y}`).join(" ");
        return (
          <polygon
            key={level}
            points={ptsStr}
            fill="none"
            stroke="currentColor"
            className="text-slate-200 dark:text-slate-700"
            strokeWidth="1"
          />
        );
      })}

      {/* Axis lines */}
      {dimensions.map((_, i) => {
        const p = getPoint(i, 1);
        return (
          <line
            key={`axis-${i}`}
            x1={cx}
            y1={cy}
            x2={p.x}
            y2={p.y}
            stroke="currentColor"
            className="text-slate-200 dark:text-slate-700"
            strokeWidth="1"
          />
        );
      })}

      {/* Data polygon */}
      <polygon
        points={dataPolygon}
        fill="rgba(99, 102, 241, 0.15)"
        stroke="rgb(99, 102, 241)"
        strokeWidth="2"
      />

      {/* Data points */}
      {dataPoints.map((p, i) => (
        <circle
          key={`dot-${i}`}
          cx={p.x}
          cy={p.y}
          r="4"
          fill="rgb(99, 102, 241)"
          className="drop-shadow-sm"
        />
      ))}

      {/* Labels */}
      {dimensions.map((d, i) => {
        const p = getPoint(i, 1.18);
        return (
          <text
            key={`label-${i}`}
            x={p.x}
            y={p.y}
            textAnchor="middle"
            dominantBaseline="middle"
            style={{ fontSize: "12px", fill: "#64748b" }}
          >
            {d.name}
          </text>
        );
      })}
    </svg>
  );
}

/* ================================================================
   Improvement Card
   ================================================================ */

function ImprovementCard({ suggestion }: { suggestion: ImprovementSuggestion }) {
  return (
    <div className="rounded-lg border border-[var(--color-border)] p-4 hover:border-indigo-200 dark:hover:border-indigo-800 transition-colors">
      <div className="flex items-start justify-between gap-3 mb-2">
        <h4 className="text-sm font-semibold text-[var(--color-text-primary)]">
          {suggestion.aspect}
        </h4>
        <Badge variant={getPriorityBadgeVariant((suggestion.priority || "medium") as "high" | "medium" | "low")} className="shrink-0 text-xs">
          {suggestion.priority || "中优先"}
        </Badge>
      </div>
      <div className="space-y-1">
        <p className="text-xs text-[var(--color-text-muted)]">
          现状：{suggestion.current_status}
        </p>
        <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
          建议：{suggestion.suggested_action}
        </p>
      </div>
    </div>
  );
}

/* ================================================================
   Learning Path Block
   ================================================================ */

function LearningPathBlock({ item }: { item: LearningPathItem }) {
  const resources = Array.isArray(item.resources) ? item.resources : [item.resources];

  return (
    <div className="rounded-lg border border-[var(--color-border)] p-4">
      <h4 className="text-sm font-semibold text-[var(--color-text-primary)] mb-1">
        {item.topic}
      </h4>
      <p className="text-xs text-[var(--color-text-muted)] mb-2 flex items-center gap-1">
        <Clock className="h-3 w-3" />
        {item.estimated_time}
      </p>
      <p className="text-xs text-[var(--color-text-secondary)] mb-3">
        {item.reason}
      </p>
      {resources.length > 0 && (
        <ul className="space-y-1">
          {resources.filter(Boolean).map((res, idx) => (
            <li key={idx} className="flex items-start gap-2">
              <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-[10px] font-bold text-indigo-600 dark:bg-indigo-900 dark:text-indigo-300">
                {idx + 1}
              </span>
              <span className="text-xs text-[var(--color-text-secondary)] break-all">
                {res}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* ================================================================
   Animation Dots
   ================================================================ */

function AnimatedDots() {
  return (
    <span className="inline-flex ml-1" aria-hidden="true">
      <span className="animate-bounce [animation-delay:0ms]">.</span>
      <span className="animate-bounce [animation-delay:150ms]">.</span>
      <span className="animate-bounce [animation-delay:300ms]">.</span>
    </span>
  );
}

/* ================================================================
   Main Component
   ================================================================ */

export default function AnalysisPanel({ jobId, jobTitle, onClose }: AnalysisPanelProps) {
  const [state, setState] = useState<AnalysisState>("idle");
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [errorMessage, setErrorMessage] = useState<string>("");
  const [streamText, setStreamText] = useState<string>("");
  const abortRef = useRef<AbortController | null>(null);
  const resultReceivedRef = useRef(false);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (abortRef.current) {
        abortRef.current.abort();
      }
    };
  }, []);

  /* ── Start analysis via SSE ── */
  const startAnalysis = useCallback(async () => {
    setState("loading");
    setStreamText("");
    setErrorMessage("");
    setResult(null);
    resultReceivedRef.current = false;

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const token =
        typeof window !== "undefined"
          ? localStorage.getItem("auth_token")
          : null;

      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1"}/analysis/match/stream`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
          body: JSON.stringify({ job_id: jobId }),
          signal: controller.signal,
        },
      );

      if (!response.ok) {
        throw new Error(`请求失败 (${response.status})`);
      }

      const reader = response.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop()!;

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed || !trimmed.startsWith("data:")) continue;

          const jsonStr = trimmed.startsWith("data: ")
            ? trimmed.slice(6)
            : trimmed.slice(5);

          try {
            const event: SSEEvent = JSON.parse(jsonStr);

            if (event.stage === "fetching" || event.stage === "analyzing") {
              if (event.message) {
                setStreamText(event.message);
              }
            } else if (event.stage === "content" && event.content) {
              setStreamText((prev) => prev + event.content);
            } else if (event.stage === "result" && event.data) {
              setResult(event.data);
              setState("complete");
              resultReceivedRef.current = true;
              return; // Done – exit the read loop
            } else if (event.stage === "error") {
              throw new Error(event.message ?? event.error ?? "分析服务返回错误");
            }
          } catch (parseErr) {
            // Skip unparseable SSE lines (e.g. keep-alive comments)
            if (parseErr instanceof SyntaxError) continue;
            throw parseErr;
          }
        }
      }

      // If loop ends without result stage, treat as incomplete
      if (!resultReceivedRef.current) {
        throw new Error("分析流意外结束，请重试");
      }
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") {
        // Intentionally aborted – do nothing
        return;
      }
      setErrorMessage(
        err instanceof Error ? err.message : "分析服务异常，请稍后重试",
      );
      setState("error");
    } finally {
      abortRef.current = null;
    }
  }, [jobId]);

  /* ── Reset to idle ── */
  const resetAnalysis = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    setState("idle");
    setResult(null);
    setStreamText("");
    setErrorMessage("");
  }, []);

  /* ═══════════════════════════════════════
     RENDER: Idle state
     ═══════════════════════════════════════ */
  if (state === "idle") {
    return (
      <Card className="overflow-hidden border-indigo-200 dark:border-indigo-900">
        <div className="h-1 bg-gradient-to-r from-indigo-500 via-violet-500 to-purple-500" />
        <CardContent className="p-6 space-y-5">
          <h3 className="text-lg font-bold text-[var(--color-text-primary)] flex items-center gap-2">
            <Target className="h-5 w-5 text-indigo-500" />
            AI 竞争力分析
          </h3>

          <div className="flex flex-col items-center justify-center rounded-xl bg-gradient-to-br from-indigo-50 to-purple-50 dark:from-indigo-950 dark:to-purple-950 p-6 text-center">
            <Zap className="h-12 w-12 text-indigo-400 mb-3" />
            <p className="text-sm font-medium text-[var(--color-text-primary)] mb-1">
              智能匹配度分析
            </p>
            <p className="text-xs text-[var(--color-text-muted)] mb-4 max-w-xs">
              AI 将深度分析 <span className="font-medium text-[var(--color-text-primary)]">{jobTitle}</span> 与
              您的简历匹配程度，提供竞争力评估与提升建议
            </p>
            <Button variant="gradient" size="lg" className="gap-2" onClick={startAnalysis}>
              <TrendingUp className="h-5 w-5" />
              开始分析
            </Button>
          </div>

          <p className="text-xs text-center text-[var(--color-text-muted)]">
            基于大数据模型进行多维度分析，结果仅供参考
          </p>
        </CardContent>
      </Card>
    );
  }

  /* ═══════════════════════════════════════
     RENDER: Loading state
     ═══════════════════════════════════════ */
  if (state === "loading") {
    return (
      <Card className="overflow-hidden border-indigo-200 dark:border-indigo-900">
        <div className="h-1 bg-gradient-to-r from-indigo-500 via-violet-500 to-purple-500" />
        <CardContent className="p-6 space-y-5">
          <h3 className="text-lg font-bold text-[var(--color-text-primary)] flex items-center gap-2">
            <Loader2 className="h-5 w-5 text-indigo-500 animate-spin" />
            AI 分析中
          </h3>

          <div className="rounded-xl bg-gradient-to-br from-indigo-50 to-purple-50 dark:from-indigo-950 dark:to-purple-950 p-6">
            {/* Progress indicator */}
            <div className="flex items-center gap-3 mb-4">
              <div className="flex-1 h-2 rounded-full bg-indigo-200 dark:bg-indigo-800 overflow-hidden">
                <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-purple-500 animate-pulse w-2/3" />
              </div>
              <span className="text-xs font-medium text-indigo-600 dark:text-indigo-400">
                <AnimatedDots />
              </span>
            </div>

            {/* Streaming status */}
            {streamText ? (
              <div className="text-sm text-[var(--color-text-secondary)] leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
                {streamText}
                <span className="inline-block w-1.5 h-4 bg-indigo-500 animate-pulse ml-0.5 align-middle" />
              </div>
            ) : (
              <div className="space-y-2">
                <p className="text-sm text-[var(--color-text-secondary)] flex items-center gap-2">
                  <Loader2 className="h-4 w-4 text-indigo-400 animate-spin" />
                  正在加载岗位数据
                </p>
              </div>
            )}
          </div>

          <Button variant="outline" size="sm" className="w-full" onClick={resetAnalysis}>
            取消分析
          </Button>
        </CardContent>
      </Card>
    );
  }

  /* ═══════════════════════════════════════
     RENDER: Error state
     ═══════════════════════════════════════ */
  if (state === "error") {
    return (
      <Card className="overflow-hidden border-red-200 dark:border-red-900">
        <div className="h-1 bg-red-500" />
        <CardContent className="p-6 space-y-5 text-center">
          <XCircle className="h-10 w-10 text-red-400 mx-auto" />
          <div>
            <h3 className="text-base font-bold text-[var(--color-text-primary)] mb-1">
              分析失败
            </h3>
            <p className="text-sm text-[var(--color-text-secondary)]">
              {errorMessage}
            </p>
          </div>
          <Button variant="gradient" className="gap-2" onClick={startAnalysis}>
            <RefreshCw className="h-4 w-4" />
            重新分析
          </Button>
        </CardContent>
      </Card>
    );
  }

  /* ═══════════════════════════════════════
     RENDER: Complete state
     ═══════════════════════════════════════ */
  if (state === "complete" && result) {
    const dimensions = estimateDimensions(result);

    return (
      <Card className="overflow-hidden border-indigo-200 dark:border-indigo-900">
        <div
          className={cn(
            "h-1",
            result.match_score >= 70
              ? "bg-gradient-to-r from-emerald-500 to-emerald-400"
              : result.match_score >= 40
                ? "bg-gradient-to-r from-amber-500 to-amber-400"
                : "bg-gradient-to-r from-red-500 to-red-400",
          )}
        />
        <CardContent className="p-6 space-y-6">
          {/* Header row */}
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-bold text-[var(--color-text-primary)] flex items-center gap-2">
              <Target className="h-5 w-5 text-indigo-500" />
              AI 竞争力分析
            </h3>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" className="gap-1.5" onClick={resetAnalysis}>
                <RefreshCw className="h-3.5 w-3.5" />
                重新分析
              </Button>
              {onClose && (
                <Button variant="ghost" size="sm" onClick={onClose}>
                  关闭
                </Button>
              )}
            </div>
          </div>

          {/* Cached indicator */}
          {result.is_cached && (
            <div className="flex items-center justify-center">
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 dark:bg-slate-800 px-3 py-1 text-xs text-[var(--color-text-muted)]">
                <Clock className="h-3 w-3" />
                来自缓存{result.created_at ? ` · ${new Date(result.created_at).toLocaleDateString()}` : ""}
              </span>
            </div>
          )}

          {/* a. Match Score Gauge */}
          <div className="py-3">
            <ScoreGauge score={result.match_score} />
            <p className="text-center text-xs text-[var(--color-text-muted)] mt-3">
              综合匹配度评分
            </p>
          </div>

          {/* b. Competitive Advantages */}
          {result.competitive_advantages.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-sm font-semibold text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5">
                <CheckCircle className="h-4 w-4" />
                竞争优势
              </h4>
              <ul className="space-y-2">
                {result.competitive_advantages.map((adv, idx) => (
                  <li
                    key={idx}
                    className="flex items-start gap-2 text-sm text-[var(--color-text-secondary)]"
                  >
                    <CheckCircle className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                    <span>{adv}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* c. Disadvantages */}
          {result.disadvantages.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-sm font-semibold text-amber-600 dark:text-amber-400 flex items-center gap-1.5">
                <AlertTriangle className="h-4 w-4" />
                不足之处
              </h4>
              <ul className="space-y-2">
                {result.disadvantages.map((dis, idx) => (
                  <li
                    key={idx}
                    className="flex items-start gap-2 text-sm text-[var(--color-text-secondary)]"
                  >
                    <AlertTriangle className="h-4 w-4 text-amber-500 shrink-0 mt-0.5" />
                    <span>{dis}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* d. Match Radar */}
          <div className="space-y-3">
            <h4 className="text-sm font-semibold text-[var(--color-text-primary)] flex items-center gap-1.5">
              <Target className="h-4 w-4 text-indigo-500" />
              能力维度分析
            </h4>
            <div className="rounded-xl bg-gradient-to-br from-slate-50 to-indigo-50 dark:from-slate-900 dark:to-indigo-950 p-4">
              <DimensionRadar dimensions={dimensions} />
              {/* Legend */}
              <div className="flex flex-wrap justify-center gap-3 mt-3">
                {dimensions.map((d) => (
                  <div key={d.name} className="flex items-center gap-1.5 text-xs">
                    <span
                      className={cn(
                        "inline-block h-2 w-2 rounded-full",
                        d.score >= 70
                          ? "bg-emerald-500"
                          : d.score >= 40
                            ? "bg-amber-500"
                            : "bg-red-500",
                      )}
                    />
                    <span className="text-[var(--color-text-muted)]">{d.name}</span>
                    <span className="font-semibold text-[var(--color-text-primary)]">
                      {d.score}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* e. Improvement Suggestions */}
          {result.improvement_suggestions.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-sm font-semibold text-[var(--color-text-primary)] flex items-center gap-1.5">
                <TrendingUp className="h-4 w-4 text-indigo-500" />
                提升建议
              </h4>
              <div className="space-y-2.5">
                {result.improvement_suggestions.map((sug, idx) => (
                  <ImprovementCard key={idx} suggestion={sug} />
                ))}
              </div>
            </div>
          )}

          {/* f. Learning Path */}
          {result.learning_path.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-sm font-semibold text-[var(--color-text-primary)] flex items-center gap-1.5">
                <BookOpen className="h-4 w-4 text-indigo-500" />
                学习路径
              </h4>
              <div className="space-y-3">
                {result.learning_path.map((item, idx) => (
                  <LearningPathBlock key={idx} item={item} />
                ))}
              </div>
            </div>
          )}

          {/* Re-analyze footer button */}
          <div className="pt-2 border-t border-[var(--color-border)]">
            <Button variant="outline" size="sm" className="w-full gap-1.5" onClick={resetAnalysis}>
              <RefreshCw className="h-4 w-4" />
              重新分析
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  // Fallback (should not reach)
  return null;
}

"use client";

import React, { useState, useCallback } from "react";
import {
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  CheckCircle2,
  Circle,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";

/* -------------------------------------------------------------------------- */
/*  Types                                                                     */
/* -------------------------------------------------------------------------- */

export interface LearningPathItem {
  topic: string;
  resources: string[];
  estimated_time: string;
  reason: string;
  priority?: "high" | "medium" | "low";
}

export interface LearningPathProps {
  items: LearningPathItem[];
  title?: string;
  emptyMessage?: string;
}

/* -------------------------------------------------------------------------- */
/*  Helpers                                                                   */
/* -------------------------------------------------------------------------- */

const priorityConfig: Record<
  NonNullable<LearningPathItem["priority"]>,
  { label: string; variant: "destructive" | "warning" | "success" }
> = {
  high: { label: "高优先级", variant: "destructive" },
  medium: { label: "中优先级", variant: "warning" },
  low: { label: "低优先级", variant: "success" },
};

/* -------------------------------------------------------------------------- */
/*  Component                                                                 */
/* -------------------------------------------------------------------------- */

export default function LearningPath({
  items,
  title = "学习路径",
  emptyMessage = "暂无学习路径建议",
}: LearningPathProps) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [completed, setCompleted] = useState<Set<number>>(new Set());

  /* ---- toggle expand ---- */
  const toggleExpand = useCallback((idx: number) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(idx) ? next.delete(idx) : next.add(idx);
      return next;
    });
  }, []);

  /* ---- toggle completion ---- */
  const toggleComplete = useCallback((idx: number) => {
    setCompleted((prev) => {
      const next = new Set(prev);
      next.has(idx) ? next.delete(idx) : next.add(idx);
      return next;
    });
  }, []);

  /* ---- empty state ---- */
  if (!items || items.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-gray-300 bg-gray-50 py-16 dark:border-gray-700 dark:bg-gray-900/50">
        <div className="mb-3 rounded-full bg-gray-100 p-3 dark:bg-gray-800">
          <Circle className="h-6 w-6 text-gray-400 dark:text-gray-500" />
        </div>
        <p className="text-sm text-muted-foreground">{emptyMessage}</p>
      </div>
    );
  }

  /* ---- timeline ---- */
  return (
    <div className="w-full">
      {/* Title */}
      {title && (
        <h3 className="mb-6 text-lg font-semibold text-foreground">
          {title}
        </h3>
      )}

      {/* Timeline */}
      <div className="relative ml-4">
        {/* Connecting line – indigo → violet gradient */}
        <div className="absolute left-[17px] top-2 bottom-2 w-0.5 bg-gradient-to-b from-indigo-500 via-violet-500 to-purple-500" />

        <div className="relative space-y-8">
          {items.map((item, idx) => {
            const isExpanded = expanded.has(idx);
            const isCompleted = completed.has(idx);
            const prio = item.priority ?? "medium";
            const prioCfg = priorityConfig[prio];

            return (
              <div key={idx} className="flex gap-3">
                {/* ---- Timeline dot / completion marker ---- */}
                <button
                  type="button"
                  onClick={() => toggleComplete(idx)}
                  className="relative z-10 mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                  title={isCompleted ? "标记为未完成" : "标记为已完成"}
                >
                  {isCompleted ? (
                    <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                  ) : prio === "high" ? (
                    <Circle className="h-5 w-5 text-red-400" />
                  ) : prio === "medium" ? (
                    <Circle className="h-5 w-5 text-amber-400" />
                  ) : (
                    <Circle className="h-5 w-5 text-green-400" />
                  )}
                </button>

                {/* ---- Card ---- */}
                <div
                  className={cn(
                    "flex-1 rounded-lg border bg-card text-card-foreground shadow-sm transition-all duration-200",
                    isCompleted && "opacity-60",
                  )}
                >
                  <div className="p-4">
                    {/* Header row: step + priority + time */}
                    <div className="mb-2 flex flex-wrap items-center gap-2">
                      {/* Step number */}
                      <span
                        className={cn(
                          "inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold text-white",
                          isCompleted
                            ? "bg-emerald-500"
                            : "bg-gradient-to-br from-indigo-500 to-violet-500",
                        )}
                      >
                        {idx + 1}
                      </span>

                      {/* Priority badge */}
                      <Badge variant={prioCfg.variant}>
                        {prioCfg.label}
                      </Badge>

                      {/* Estimated time */}
                      <span className="ml-auto inline-flex items-center gap-1 rounded-md bg-gray-100 px-2 py-0.5 text-xs text-gray-600 dark:bg-gray-800 dark:text-gray-400">
                        <Clock className="h-3 w-3" />
                        {item.estimated_time}
                      </span>
                    </div>

                    {/* Topic */}
                    <h4
                      className={cn(
                        "text-base font-bold text-foreground",
                        isCompleted && "line-through decoration-gray-400",
                      )}
                    >
                      {item.topic}
                    </h4>

                    {/* Reason */}
                    <p className="mt-1 text-sm italic text-muted-foreground">
                      {item.reason}
                    </p>

                    {/* Expand toggle */}
                    <button
                      type="button"
                      onClick={() => toggleExpand(idx)}
                      className={cn(
                        "mt-3 inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                        "bg-indigo-50 text-indigo-700 hover:bg-indigo-100",
                        "dark:bg-indigo-900/30 dark:text-indigo-300 dark:hover:bg-indigo-900/50",
                      )}
                    >
                      {isExpanded ? (
                        <>
                          <ChevronUp className="h-3.5 w-3.5" />
                          收起学习资源
                        </>
                      ) : (
                        <>
                          <ChevronDown className="h-3.5 w-3.5" />
                          查看学习资源
                        </>
                      )}
                      <span className="ml-1 rounded-full bg-indigo-200 px-1.5 text-[10px] font-semibold text-indigo-700 dark:bg-indigo-800 dark:text-indigo-300">
                        {item.resources.length}
                      </span>
                    </button>

                    {/* Expandable resource list */}
                    <div
                      className={cn(
                        "overflow-hidden transition-all duration-300 ease-in-out",
                        isExpanded ? "max-h-96 opacity-100" : "max-h-0 opacity-0",
                      )}
                    >
                      <ul className="mt-3 space-y-1.5 border-t border-gray-100 pt-3 dark:border-gray-800">
                        {item.resources.map((resource, rIdx) => (
                          <li key={rIdx}>
                            <a
                              href={resource}
                              target="_blank"
                              rel="noopener noreferrer"
                              className={cn(
                                "inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-sm transition-colors",
                                "text-primary hover:bg-primary-50 hover:text-primary-700",
                                "dark:hover:bg-primary-950 dark:hover:text-primary-300",
                              )}
                            >
                              <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                              <span className="truncate max-w-[320px] sm:max-w-[480px]">
                                {resource}
                              </span>
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

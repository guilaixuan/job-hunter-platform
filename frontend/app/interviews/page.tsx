"use client";

import { useState, useCallback, useMemo, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  ChevronLeft,
  ChevronRight,
  Plus,
  Clock,
  MapPin,
  Phone,
  User,
  Bot,
  UserPlus,
  Check,
  RefreshCw,
  X,
  ChevronDown,
  ChevronUp,
  CalendarDays,
  Building2,
  Monitor,
  Video,
  PhoneCall,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api-client";
import { useAuthStore } from "@/stores/auth-store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";

/* ================================================================
   Types
   ================================================================ */

interface Interview {
  id: string;
  job_title: string;
  company: string;
  interview_time: string;
  format: "online" | "offline" | "phone";
  link_or_address: string | null;
  contact_person: string | null;
  contact_phone: string | null;
  notes: string | null;
  status: "pending" | "confirmed" | "arranged" | "completed" | "cancelled" | "rescheduled";
  source: "auto_extracted" | "manual";
  created_at?: string;
}

interface CalendarDay {
  date: string;
  count: number;
}

interface CalendarResponse {
  days: CalendarDay[];
}

interface InterviewFormData {
  job_title: string;
  company: string;
  interview_time: string;
  format: string;
  link_or_address: string;
  contact_person: string;
  contact_phone: string;
  notes: string;
}

/* ================================================================
   Constants
   ================================================================ */

const STATUS_CONFIG: Record<
  string,
  { label: string; variant: "secondary" | "info" | "success" | "destructive" | "warning" | "outline"; className?: string }
> = {
  pending: { label: "待确认", variant: "secondary", className: "bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300" },
  confirmed: { label: "已确认", variant: "info" },
  arranged: { label: "已安排", variant: "info", className: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400" },
  completed: { label: "已完成", variant: "success" },
  cancelled: { label: "已取消", variant: "destructive" },
  rescheduled: { label: "已改期", variant: "warning" },
};

const FORMAT_CONFIG: Record<
  string,
  { label: string; variant: "success" | "info" | "warning"; icon: React.ReactNode }
> = {
  online: { label: "线上", variant: "success", icon: <Monitor className="h-3 w-3" /> },
  offline: { label: "线下", variant: "info", icon: <Video className="h-3 w-3" /> },
  phone: { label: "电话", variant: "warning", icon: <PhoneCall className="h-3 w-3" /> },
};

const DEFAULT_FORM: InterviewFormData = {
  job_title: "",
  company: "",
  interview_time: "",
  format: "online",
  link_or_address: "",
  contact_person: "",
  contact_phone: "",
  notes: "",
};

/* ================================================================
   Helpers
   ================================================================ */

function formatTime(isoStr: string): string {
  const d = new Date(isoStr);
  return new Intl.DateTimeFormat("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

function formatDateFull(isoStr: string): string {
  const d = new Date(isoStr);
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
    weekday: "short",
  }).format(d);
}

function formatDateInput(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  const h = String(date.getHours()).padStart(2, "0");
  const min = String(date.getMinutes()).padStart(2, "0");
  return `${y}-${m}-${d}T${h}:${min}`;
}

function isToday(date: Date): boolean {
  const now = new Date();
  return (
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate()
  );
}

function isSameDate(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

function toDateKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/* ================================================================
   Calendar Hook
   ================================================================ */

function useCalendar() {
  const [viewDate, setViewDate] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });

  const year = viewDate.getFullYear();
  const month = viewDate.getMonth();

  const daysInMonth = useMemo(() => {
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const days: Date[] = [];
    // Pad to start from Monday
    const startDow = firstDay.getDay();
    const padStart = startDow === 0 ? 6 : startDow - 1;
    for (let i = padStart; i > 0; i--) {
      const d = new Date(year, month, 1 - i);
      days.push(d);
    }
    for (let d = 1; d <= lastDay.getDate(); d++) {
      days.push(new Date(year, month, d));
    }
    // Pad to fill last row (multiple of 7)
    const endDow = lastDay.getDay();
    const padEnd = endDow === 0 ? 0 : 7 - endDow;
    for (let i = 1; i <= padEnd; i++) {
      days.push(new Date(year, month + 1, i));
    }
    return days;
  }, [year, month]);

  const goPrev = useCallback(() => {
    setViewDate((d) => new Date(d.getFullYear(), d.getMonth() - 1, 1));
  }, []);

  const goNext = useCallback(() => {
    setViewDate((d) => new Date(d.getFullYear(), d.getMonth() + 1, 1));
  }, []);

  const goToday = useCallback(() => {
    const now = new Date();
    setViewDate(new Date(now.getFullYear(), now.getMonth(), 1));
  }, []);

  return { viewDate, year, month, daysInMonth, goPrev, goNext, goToday };
}

/* ================================================================
   Skeleton Components
   ================================================================ */

function InterviewCardSkeleton() {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="flex gap-4">
          <div className="flex flex-col items-center shrink-0">
            <Skeleton className="h-8 w-20 rounded-md" />
            <Skeleton className="mt-1 h-4 w-14" />
          </div>
          <div className="flex-1 space-y-3">
            <Skeleton className="h-5 w-2/3" />
            <Skeleton className="h-4 w-1/3" />
            <div className="flex items-center gap-2">
              <Skeleton className="h-4 w-16" />
              <Skeleton className="h-5 w-12 rounded-full" />
              <Skeleton className="h-5 w-14 rounded-full" />
            </div>
            <div className="flex items-center gap-3 pt-2">
              <Skeleton className="h-9 w-20 rounded-md" />
              <Skeleton className="h-9 w-20 rounded-md" />
              <Skeleton className="h-9 w-16 rounded-md" />
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

/* ================================================================
   Calendar Strip
   ================================================================ */

interface CalendarStripProps {
  year: number;
  month: number;
  daysInMonth: Date[];
  selectedDate: string | null;
  onSelectDate: (dateKey: string | null) => void;
  onPrev: () => void;
  onNext: () => void;
  onToday: () => void;
  interviewDates: Set<string>;
  isLoading: boolean;
}

function CalendarStrip({
  year,
  month,
  daysInMonth,
  selectedDate,
  onSelectDate,
  onPrev,
  onNext,
  onToday,
  interviewDates,
  isLoading,
}: CalendarStripProps) {
  const monthLabel = new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "long",
  }).format(new Date(year, month, 1));

  const weekDays = ["一", "二", "三", "四", "五", "六", "日"];

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
      {/* Header */}
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <button
            onClick={onPrev}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-500 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-200 min-w-[120px] text-center">
            {monthLabel}
          </h3>
          <button
            onClick={onNext}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-500 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
        <button
          onClick={onToday}
          className="text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 transition-colors"
        >
          今天
        </button>
      </div>

      {/* Weekday headers */}
      <div className="grid grid-cols-7 mb-1">
        {weekDays.map((wd) => (
          <div
            key={wd}
            className="text-center text-xs font-medium text-slate-400 dark:text-slate-500 py-1"
          >
            {wd}
          </div>
        ))}
      </div>

      {/* Day cells */}
      <div className="grid grid-cols-7 gap-0.5">
        {daysInMonth.map((date) => {
          const key = toDateKey(date);
          const isCurrentMonth = date.getMonth() === month;
          const dayIsToday = isToday(date);
          const isSelected = selectedDate === key;
          const hasInterview = interviewDates.has(key);

          return (
            <button
              key={key}
              onClick={() => {
                if (!isCurrentMonth) return;
                onSelectDate(isSelected ? null : key);
              }}
              disabled={!isCurrentMonth}
              className={cn(
                "relative flex flex-col items-center justify-center rounded-lg py-1.5 text-sm transition-all duration-150",
                !isCurrentMonth && "opacity-30 cursor-default",
                isCurrentMonth && !isSelected && !dayIsToday && "hover:bg-slate-100 dark:hover:bg-slate-800",
                isSelected && "bg-indigo-600 text-white shadow-md",
                dayIsToday && !isSelected && "bg-indigo-100 text-indigo-700 font-semibold dark:bg-indigo-900/40 dark:text-indigo-300",
                isCurrentMonth && !isSelected && "text-slate-700 dark:text-slate-300",
              )}
            >
              <span className={cn("text-sm leading-none", dayIsToday && !isSelected && "font-bold")}>
                {date.getDate()}
              </span>
              {isLoading ? (
                <span className="mt-0.5 h-1 w-1 rounded-full bg-transparent" />
              ) : hasInterview ? (
                <span
                  className={cn(
                    "mt-0.5 h-1.5 w-1.5 rounded-full",
                    isSelected ? "bg-white" : dayIsToday ? "bg-indigo-600" : "bg-indigo-400",
                  )}
                />
              ) : (
                <span className="mt-0.5 h-1.5 w-1.5" />
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/* ================================================================
   Interview Card
   ================================================================ */

interface InterviewCardProps {
  interview: Interview;
  onConfirm: (id: string) => void;
  onReschedule: (id: string) => void;
  onCancel: (id: string) => void;
  isMutating: boolean;
}

function InterviewCard({
  interview,
  onConfirm,
  onReschedule,
  onCancel,
  isMutating,
}: InterviewCardProps) {
  const [notesOpen, setNotesOpen] = useState(false);
  const statusCfg = STATUS_CONFIG[interview.status] ?? STATUS_CONFIG.pending;
  const formatCfg = FORMAT_CONFIG[interview.format] ?? FORMAT_CONFIG.online;
  const timeStr = formatTime(interview.interview_time);
  const dateStr = formatDateFull(interview.interview_time);

  const isActionable = interview.status === "pending" || interview.status === "confirmed";

  return (
    <Card
      className={cn(
        "transition-all duration-200 hover:shadow-md",
        interview.status === "cancelled" && "opacity-60",
      )}
    >
      <CardContent className="p-5">
        <div className="flex gap-4">
          {/* Time column */}
          <div className="flex flex-col items-center shrink-0 pt-0.5">
            <span className="text-xl font-bold text-slate-800 dark:text-slate-200 leading-none">
              {timeStr}
            </span>
            <span className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              {interview.format === "online"
                ? "线上"
                : interview.format === "offline"
                  ? "线下"
                  : "电话"}
            </span>
          </div>

          {/* Main content */}
          <div className="flex-1 min-w-0">
            {/* Job title */}
            <h4 className="text-base font-semibold text-slate-900 dark:text-white">
              {interview.job_title}
            </h4>

            {/* Company */}
            <div className="mt-0.5 flex items-center gap-1.5 text-sm text-slate-600 dark:text-slate-400">
              <Building2 className="h-3.5 w-3.5 shrink-0" />
              <span>{interview.company}</span>
            </div>

            {/* Date + Format badge + Status badge */}
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {dateStr}
              </span>
              <Badge variant={formatCfg.variant}>
                <span className="inline-flex items-center gap-1">
                  {formatCfg.icon}
                  {formatCfg.label}
                </span>
              </Badge>
              <Badge variant={statusCfg.variant} className={statusCfg.className}>{statusCfg.label}</Badge>
            </div>

            {/* Link / Address */}
            {interview.link_or_address && (
              <div className="mt-2 flex items-start gap-1.5 text-sm text-slate-600 dark:text-slate-400">
                <MapPin className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                {interview.link_or_address.startsWith("http") ? (
                  <a
                    href={interview.link_or_address}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 underline underline-offset-2"
                  >
                    {interview.link_or_address}
                  </a>
                ) : (
                  <span>{interview.link_or_address}</span>
                )}
              </div>
            )}

            {/* Contact */}
            {(interview.contact_person || interview.contact_phone) && (
              <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-600 dark:text-slate-400">
                {interview.contact_person && (
                  <span className="inline-flex items-center gap-1">
                    <User className="h-3.5 w-3.5" />
                    {interview.contact_person}
                  </span>
                )}
                {interview.contact_phone && (
                  <span className="inline-flex items-center gap-1">
                    <Phone className="h-3.5 w-3.5" />
                    <a
                      href={`tel:${interview.contact_phone}`}
                      className="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300"
                    >
                      {interview.contact_phone}
                    </a>
                  </span>
                )}
              </div>
            )}

            {/* Source */}
            <div className="mt-2 flex items-center gap-1 text-xs text-slate-400 dark:text-slate-500">
              {interview.source === "auto_extracted" ? (
                <>
                  <Bot className="h-3 w-3" />
                  <span>自动提取</span>
                </>
              ) : (
                <>
                  <UserPlus className="h-3 w-3" />
                  <span>手动添加</span>
                </>
              )}
            </div>

            {/* Action buttons */}
            {isActionable && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {interview.status === "pending" && (
                  <Button
                    size="sm"
                    variant="gradient"
                    disabled={isMutating}
                    onClick={() => onConfirm(interview.id)}
                  >
                    <Check className="mr-1.5 h-3.5 w-3.5" />
                    确认参加
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  disabled={isMutating}
                  onClick={() => onReschedule(interview.id)}
                >
                  <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                  重新安排
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={isMutating}
                  onClick={() => onCancel(interview.id)}
                  className="text-red-500 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/30"
                >
                  <X className="mr-1.5 h-3.5 w-3.5" />
                  取消
                </Button>
              </div>
            )}

            {/* Notes (expandable) */}
            {interview.notes && (
              <div className="mt-3">
                <button
                  onClick={() => setNotesOpen(!notesOpen)}
                  className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-300 transition-colors"
                >
                  {notesOpen ? (
                    <ChevronUp className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5" />
                  )}
                  备注
                </button>
                {notesOpen && (
                  <div className="mt-1.5 rounded-md bg-slate-50 p-3 text-sm text-slate-600 dark:bg-slate-800 dark:text-slate-400 whitespace-pre-wrap">
                    {interview.notes}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

/* ================================================================
   Add Interview Dialog
   ================================================================ */

interface AddInterviewDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function AddInterviewDialog({ open, onOpenChange }: AddInterviewDialogProps) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<InterviewFormData>(DEFAULT_FORM);

  const createMutation = useMutation({
    mutationFn: (data: InterviewFormData) =>
      api.post<Interview>("/interviews", {
        ...data,
        interview_time: data.interview_time
          ? new Date(data.interview_time).toISOString()
          : null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["interviews"] });
      setForm(DEFAULT_FORM);
      onOpenChange(false);
    },
  });

  const updateField = (field: keyof InterviewFormData, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.job_title.trim() || !form.company.trim()) return;
    createMutation.mutate(form);
  };

  const resetForm = () => {
    setForm(DEFAULT_FORM);
    createMutation.reset();
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>添加面试</DialogTitle>
          <DialogDescription>
            手动记录面试安排，填写以下信息
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4 mt-2">
          {/* 岗位名称 * */}
          <div className="space-y-1.5">
            <Label htmlFor="job_title">
              岗位名称 <span className="text-red-500">*</span>
            </Label>
            <Input
              id="job_title"
              placeholder="如：前端开发工程师"
              value={form.job_title}
              onChange={(e) => updateField("job_title", e.target.value)}
              required
            />
          </div>

          {/* 公司名称 * */}
          <div className="space-y-1.5">
            <Label htmlFor="company">
              公司名称 <span className="text-red-500">*</span>
            </Label>
            <Input
              id="company"
              placeholder="如：字节跳动"
              value={form.company}
              onChange={(e) => updateField("company", e.target.value)}
              required
            />
          </div>

          {/* 面试时间 */}
          <div className="space-y-1.5">
            <Label htmlFor="interview_time">面试时间</Label>
            <Input
              id="interview_time"
              type="datetime-local"
              value={form.interview_time}
              onChange={(e) => updateField("interview_time", e.target.value)}
            />
          </div>

          {/* 面试形式 */}
          <div className="space-y-1.5">
            <Label htmlFor="format">面试形式</Label>
            <select
              id="format"
              value={form.format}
              onChange={(e) => updateField("format", e.target.value)}
              className="h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            >
              <option value="online">线上</option>
              <option value="offline">线下</option>
              <option value="phone">电话</option>
            </select>
          </div>

          {/* 链接/地址 */}
          <div className="space-y-1.5">
            <Label htmlFor="link_or_address">
              {form.format === "phone" ? "电话号码" : form.format === "online" ? "会议链接" : "面试地址"}
            </Label>
            <Input
              id="link_or_address"
              placeholder={
                form.format === "phone"
                  ? "如：13800138000"
                  : form.format === "online"
                    ? "如：https://meeting.tencent.com/..."
                    : "如：北京市海淀区中关村大街1号"
              }
              value={form.link_or_address}
              onChange={(e) => updateField("link_or_address", e.target.value)}
            />
          </div>

          {/* 联系人 + 电话 */}
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="contact_person">联系人</Label>
              <Input
                id="contact_person"
                placeholder="如：HR 张女士"
                value={form.contact_person}
                onChange={(e) => updateField("contact_person", e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="contact_phone">联系电话</Label>
              <Input
                id="contact_phone"
                placeholder="如：13800138000"
                value={form.contact_phone}
                onChange={(e) => updateField("contact_phone", e.target.value)}
              />
            </div>
          </div>

          {/* 备注 */}
          <div className="space-y-1.5">
            <Label htmlFor="notes">备注</Label>
            <Textarea
              id="notes"
              placeholder="其他需要记录的信息..."
              rows={3}
              value={form.notes}
              onChange={(e) => updateField("notes", e.target.value)}
            />
          </div>

          {/* Error display */}
          {createMutation.isError && (
            <div className="rounded-md bg-red-50 p-3 text-sm text-red-600 dark:bg-red-950/30 dark:text-red-400">
              {(createMutation.error as Error)?.message || "添加失败，请重试"}
            </div>
          )}

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={resetForm}
              disabled={createMutation.isPending}
            >
              重置
            </Button>
            <Button
              type="submit"
              variant="gradient"
              disabled={createMutation.isPending || !form.job_title.trim() || !form.company.trim()}
            >
              {createMutation.isPending ? "添加中..." : "添加"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/* ================================================================
   Empty State
   ================================================================ */

function EmptyState({ onAdd }: { onAdd: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="mb-6 text-6xl">📅</div>
      <h3 className="text-lg font-semibold text-slate-700 dark:text-slate-300">
        暂无面试安排
      </h3>
      <p className="mt-2 max-w-sm text-sm text-slate-500 dark:text-slate-400">
        {`当前日期没有面试安排，或还没有任何面试记录`}
      </p>
      <Button variant="gradient" onClick={onAdd} className="mt-6">
        <Plus className="mr-2 h-4 w-4" />
        添加面试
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
        {message || "获取面试列表时出现问题，请稍后重试"}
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

export default function InterviewsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [mutatingId, setMutatingId] = useState<string | null>(null);

  const calendar = useCalendar();

  // ── Auth guard ──────────────────────────────────────────────
  useEffect(() => {
    if (!isAuthenticated) {
      router.replace(`/login?redirect=${encodeURIComponent("/interviews")}`);
    }
  }, [isAuthenticated, router]);

  // ── Calendar query ──────────────────────────────────────────

  const {
    data: calendarData,
    isLoading: calendarLoading,
  } = useQuery<CalendarResponse>({
    queryKey: ["interviews", "calendar", calendar.year, calendar.month],
    queryFn: () =>
      api.get<CalendarResponse>(
        `/interviews/calendar?year=${calendar.year}&month=${calendar.month + 1}`,
      ),
    enabled: isAuthenticated,
  });

  const interviewDates = useMemo(() => {
    if (!calendarData?.days) return new Set<string>();
    return new Set(calendarData.days.map((d) => d.date));
  }, [calendarData]);

  // ── Interview list query ────────────────────────────────────

  const {
    data: interviews,
    isLoading: listLoading,
    isError,
    error,
    refetch,
  } = useQuery<Interview[]>({
    queryKey: ["interviews", selectedDate ?? "upcoming"],
    queryFn: () => {
      const params: Record<string, string> = {};
      if (selectedDate) {
        params.from_date = selectedDate + "T00:00:00";
        params.to_date = selectedDate + "T23:59:59";
      }
      return api.get<Interview[]>("/interviews", params);
    },
    enabled: isAuthenticated,
  });

  // ── Mutations ───────────────────────────────────────────────

  const confirmMutation = useMutation({
    mutationFn: (id: string) =>
      api.patch<Interview>(`/interviews/${id}`, { status: "confirmed" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["interviews"] });
      setMutatingId(null);
    },
    onError: () => setMutatingId(null),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) =>
      api.patch<Interview>(`/interviews/${id}`, { status: "cancelled" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["interviews"] });
      setMutatingId(null);
    },
    onError: () => setMutatingId(null),
  });

  const rescheduleMutation = useMutation({
    mutationFn: ({ id, newTime }: { id: string; newTime: string }) =>
      api.patch<Interview>(`/interviews/${id}`, {
        interview_time: newTime,
        status: "pending",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["interviews"] });
      setMutatingId(null);
    },
    onError: () => setMutatingId(null),
  });

  // ── Handlers ────────────────────────────────────────────────

  const handleConfirm = useCallback(
    (id: string) => {
      setMutatingId(id);
      confirmMutation.mutate(id);
    },
    [confirmMutation],
  );

  const handleReschedule = useCallback(
    (id: string) => {
      // Prompt for new date/time
      const newTime = window.prompt("请输入新的面试时间 (YYYY-MM-DDTHH:mm):");
      if (!newTime) return;
      try {
        const isoTime = new Date(newTime).toISOString();
        if (isNaN(new Date(newTime).getTime())) {
          throw new Error("Invalid date");
        }
        setMutatingId(id);
        rescheduleMutation.mutate({ id, newTime: isoTime });
      } catch {
        alert("无效的日期格式，请输入正确的日期时间 (如 2026-06-15T14:00)");
      }
    },
    [rescheduleMutation],
  );

  const handleCancel = useCallback(
    (id: string) => {
      if (!window.confirm("确定取消这个面试吗？")) return;
      setMutatingId(id);
      cancelMutation.mutate(id);
    },
    [cancelMutation],
  );

  const isMutating = mutatingId !== null;

  // ── Render ──────────────────────────────────────────────────

  if (!isAuthenticated) return null;

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)]">
      {/* Header */}
      <section className="border-b border-[var(--color-border)] bg-white dark:bg-slate-900">
        <div className="container-page py-6 sm:py-8">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
                📋 面试管理
              </h1>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                跟踪和管理你的所有面试安排
              </p>
            </div>
            <Button variant="gradient" onClick={() => setDialogOpen(true)}>
              <Plus className="mr-2 h-4 w-4" />
              添加面试
            </Button>
          </div>
        </div>
      </section>

      {/* Main content */}
      <div className="container-page py-6">
        <div className="flex flex-col gap-6">
          {/* ── Calendar Strip ── */}
          <CalendarStrip
            year={calendar.year}
            month={calendar.month}
            daysInMonth={calendar.daysInMonth}
            selectedDate={selectedDate}
            onSelectDate={setSelectedDate}
            onPrev={calendar.goPrev}
            onNext={calendar.goNext}
            onToday={calendar.goToday}
            interviewDates={interviewDates}
            isLoading={calendarLoading}
          />

          {/* Active filter indicator */}
          {selectedDate && (
            <div className="flex items-center gap-2 text-sm">
              <span className="text-slate-500 dark:text-slate-400">
                筛选日期：
              </span>
              <Badge variant="info" className="gap-1">
                {selectedDate}
                <button
                  onClick={() => setSelectedDate(null)}
                  className="ml-0.5 rounded-full p-0.5 hover:bg-sky-200 dark:hover:bg-sky-800 transition-colors"
                >
                  <X className="h-3 w-3" />
                </button>
              </Badge>
              <button
                onClick={() => setSelectedDate(null)}
                className="text-xs text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300"
              >
                查看全部
              </button>
            </div>
          )}

          {/* ── Interview List ── */}
          <div>
            {/* Loading: skeleton cards */}
            {listLoading && (
              <div className="space-y-3">
                {Array.from({ length: 4 }).map((_, i) => (
                  <InterviewCardSkeleton key={i} />
                ))}
              </div>
            )}

            {/* Error */}
            {isError && !listLoading && (
              <ErrorState
                message={
                  error instanceof Error ? error.message : "未知错误"
                }
                onRetry={() => refetch()}
              />
            )}

            {/* Empty */}
            {!listLoading && !isError && interviews && interviews.length === 0 && (
              <EmptyState onAdd={() => setDialogOpen(true)} />
            )}

            {/* Interview cards */}
            {!listLoading && !isError && interviews && interviews.length > 0 && (
              <div className="space-y-3">
                {interviews.map((interview) => (
                  <InterviewCard
                    key={interview.id}
                    interview={interview}
                    onConfirm={handleConfirm}
                    onReschedule={handleReschedule}
                    onCancel={handleCancel}
                    isMutating={isMutating}
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ── Add Interview Dialog ── */}
      <AddInterviewDialog open={dialogOpen} onOpenChange={setDialogOpen} />
    </div>
  );
}

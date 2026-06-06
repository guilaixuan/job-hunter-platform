import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Merge Tailwind CSS classes with conflict resolution.
 * Standard shadcn/ui pattern: clsx for conditional logic, twMerge for specificity.
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Format a salary range into a human-readable string.
 *
 * @param min - Minimum salary (nullable, can be 0 or "面议")
 * @param max - Maximum salary (nullable)
 * @param unit - Unit of the salary, e.g. "K/月", "万/年", "元/天"
 * @returns Formatted salary string, e.g. "15K - 25K/月" or "面议"
 */
export function formatSalary(
  min: number | null | undefined,
  max: number | null | undefined,
  unit: string = "K/月",
): string {
  if (min == null && max == null) return "面议";

  if (min != null && max != null && min === max) {
    return `${min}${unit}`;
  }

  const minStr = min != null ? `${min}${unit}` : "";
  const maxStr = max != null ? `${max}${unit}` : "";

  if (minStr && maxStr) return `${minStr} - ${maxStr}`;
  if (minStr) return `${minStr}起`;
  return `最高${maxStr}`;
}

/**
 * Format a date into zh-CN locale string.
 *
 * @param date - Date object, ISO string, or timestamp (number)
 * @param options - Intl.DateTimeFormatOptions overrides
 * @returns Formatted date string, e.g. "2026年6月6日 14:30"
 */
export function formatDate(
  date: Date | string | number,
  options?: Intl.DateTimeFormatOptions,
): string {
  const d = typeof date === "string" || typeof date === "number"
    ? new Date(date)
    : date;

  const defaultOptions: Intl.DateTimeFormatOptions = {
    year: "numeric",
    month: "long",
    day: "numeric",
    ...options,
  };

  return new Intl.DateTimeFormat("zh-CN", defaultOptions).format(d);
}

/** Shorthand: format date + time for zh-CN */
export function formatDateTime(date: Date | string | number): string {
  return formatDate(date, {
    year: "numeric",
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Shorthand: format relative time label (e.g. "今天", "昨天") for recent dates in zh-CN */
export function formatRelativeDate(date: Date | string | number): string {
  const d = typeof date === "string" || typeof date === "number"
    ? new Date(date)
    : date;

  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const target = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const diffMs = today.getTime() - target.getTime();
  const diffDays = Math.round(diffMs / 86400000);

  if (diffDays === 0) return "今天";
  if (diffDays === 1) return "昨天";
  if (diffDays === 2) return "前天";
  if (diffDays < 7) return `${diffDays}天前`;

  return formatDate(d);
}

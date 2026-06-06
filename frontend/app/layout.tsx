import type { Metadata } from "next";
import Link from "next/link";
import { Inter } from "next/font/google";
import Providers from "./providers";
import "./globals.css";

// ---------------------------------------------------------------------------
// Font
// ---------------------------------------------------------------------------
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

// ---------------------------------------------------------------------------
// Metadata
// ---------------------------------------------------------------------------
export const metadata: Metadata = {
  title: "Job Hunter | 应届生求职助手",
  description:
    "Job Hunter 是一款面向应届毕业生的智能求职助手，聚合全网校招岗位，支持 AI 简历优化、职位匹配度分析、一键投递与求职进度追踪。",
  keywords: ["应届生", "求职", "校招", "简历优化", "AI", "岗位推荐"],
};

// ---------------------------------------------------------------------------
// Root Layout (Server Component)
// ---------------------------------------------------------------------------
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN" className={inter.variable}>
      <body className="min-h-screen flex flex-col">
        <Providers>
          {/* ---- Header ---- */}
          <header className="sticky top-0 z-50 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)]/80 backdrop-blur-md">
            <nav className="container-page flex h-14 items-center justify-between">
              <a
                href="/"
                className="flex items-center gap-2 text-lg font-bold tracking-tight text-[var(--color-text-primary)] no-underline transition-colors hover:text-[var(--color-accent)]"
              >
                <span role="img" aria-label="Logo" title="Job Hunter">
                  🎯
                </span>
                <span>Job Hunter</span>
              </a>

              {/* Primary navigation */}
              <div className="flex items-center gap-4 text-sm text-[var(--color-text-secondary)]">
                <span className="cursor-default">应届生求职助手</span>
                <Link
                  href="/dashboard"
                  className="text-sm text-slate-600 hover:text-slate-900 transition-colors no-underline"
                >
                  📊 仪表盘
                </Link>
                <Link
                  href="/resumes"
                  className="text-sm text-slate-600 hover:text-slate-900 transition-colors no-underline"
                >
                  📄 简历
                </Link>
                <Link
                  href="/jobs"
                  className="text-sm text-slate-600 hover:text-slate-900 transition-colors no-underline"
                >
                  🔍 岗位
                </Link>
                <Link
                  href="/messages"
                  className="text-sm text-slate-600 hover:text-slate-900 transition-colors no-underline"
                >
                  💬 消息
                </Link>
                <Link
                  href="/interviews"
                  className="text-sm text-slate-600 hover:text-slate-900 transition-colors no-underline"
                >
                  📅 面试
                </Link>
                <Link
                  href="/applications"
                  className="text-sm text-slate-600 hover:text-slate-900 transition-colors no-underline"
                >
                  📊 投递
                </Link>
                <Link
                  href="/settings"
                  className="text-sm text-slate-600 hover:text-slate-900 transition-colors no-underline"
                >
                  ⚙️ 设置
                </Link>
              </div>
            </nav>
          </header>

          {/* ---- Main ---- */}
          <main className="flex-1">{children}</main>

          {/* ---- Footer ---- */}
          <footer className="border-t border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
            <div className="container-page flex h-12 items-center justify-center text-xs text-[var(--color-text-muted)]">
              &copy; {new Date().getFullYear()} Job Hunter · 应届生求职助手
            </div>
          </footer>
        </Providers>
      </body>
    </html>
  );
}

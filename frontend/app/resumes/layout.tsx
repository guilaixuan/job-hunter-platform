import Link from "next/link";

// ---------------------------------------------------------------------------
// Resumes Layout — breadcrumb + page content
// ---------------------------------------------------------------------------
export default function ResumesLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div>
      {/* Breadcrumb */}
      <nav
        aria-label="面包屑导航"
        className="container-page py-3 text-sm text-[var(--color-text-muted)]"
      >
        <ol className="flex items-center gap-1.5">
          <li>
            <Link
              href="/"
              className="text-[var(--color-text-secondary)] hover:text-[var(--color-accent)] transition-colors no-underline"
            >
              首页
            </Link>
          </li>
          <li aria-hidden="true" className="select-none">
            ›
          </li>
          <li className="text-[var(--color-text-primary)] font-medium">
            简历管理
          </li>
        </ol>
      </nav>

      {children}
    </div>
  );
}

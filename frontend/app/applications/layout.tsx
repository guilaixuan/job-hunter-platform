import Link from "next/link";

export default function ApplicationsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div>
      <nav
        aria-label="面包屑导航"
        className="container-page pt-4 text-sm text-[var(--color-text-muted)]"
      >
        <Link href="/" className="hover:text-[var(--color-accent)] transition-colors no-underline">
          首页
        </Link>
        <span className="mx-2">/</span>
        <span className="text-[var(--color-text-primary)]">投递记录</span>
      </nav>

      {children}
    </div>
  );
}

import Link from "next/link";
import {
  Search,
  Sparkles,
  Target,
  Send,
  CalendarCheck,
  GraduationCap,
  ArrowRight,
} from "lucide-react";
import { cn } from "@/lib/utils";

/* ================================================================
   Feature Card Data
   ================================================================ */
const features = [
  {
    emoji: "🌐",
    icon: Search,
    title: "多平台岗位抓取",
    description:
      "一键抓取 Boss直聘、智联招聘、前程无忧等主流平台岗位信息，实时同步不遗漏",
    gradient: "from-blue-500/10 to-cyan-500/10",
    iconColor: "text-blue-600",
    iconBg: "bg-blue-100",
  },
  {
    emoji: "✨",
    icon: Sparkles,
    title: "AI 简历优化",
    description:
      "智能分析岗位 JD，自动优化简历关键词与项目描述，大幅提升简历通过率",
    gradient: "from-violet-500/10 to-purple-500/10",
    iconColor: "text-violet-600",
    iconBg: "bg-violet-100",
  },
  {
    emoji: "🎯",
    icon: Target,
    title: "智能岗位匹配",
    description:
      "基于你的技能、经验和期望，AI 精准匹配最合适的岗位，匹配度一目了然",
    gradient: "from-rose-500/10 to-pink-500/10",
    iconColor: "text-rose-600",
    iconBg: "bg-rose-100",
  },
  {
    emoji: "🚀",
    icon: Send,
    title: "自动投递",
    description:
      "设置投递策略，系统自动完成岗位筛选与简历投递，7x24 小时不间断帮你找工作",
    gradient: "from-amber-500/10 to-orange-500/10",
    iconColor: "text-amber-600",
    iconBg: "bg-amber-100",
  },
  {
    emoji: "📋",
    icon: CalendarCheck,
    title: "面试管理",
    description:
      "统一管理面试邀请与日程，AI 面试模拟练习，帮你从容应对每一场面试",
    gradient: "from-emerald-500/10 to-teal-500/10",
    iconColor: "text-emerald-600",
    iconBg: "bg-emerald-100",
  },
  {
    emoji: "📚",
    icon: GraduationCap,
    title: "学习路径",
    description:
      "根据目标岗位的技能要求，生成个性化学习计划，补齐短板快速成长",
    gradient: "from-sky-500/10 to-indigo-500/10",
    iconColor: "text-sky-600",
    iconBg: "bg-sky-100",
  },
];

/* ================================================================
   Page Component
   ================================================================ */
export default function HomePage() {
  return (
    <main className="min-h-screen">
      {/* ================================================================
          Hero Section
          ================================================================ */}
      <section className="relative overflow-hidden">
        {/* Animated gradient background */}
        <div className="absolute inset-0 bg-gradient-to-br from-indigo-50 via-white to-purple-50 dark:from-slate-900 dark:via-slate-900 dark:to-indigo-950" />
        <div
          className="absolute inset-0 opacity-30 dark:opacity-20"
          style={{
            backgroundImage:
              "radial-gradient(circle at 20% 80%, rgba(99, 102, 241, 0.15) 0%, transparent 50%), radial-gradient(circle at 80% 20%, rgba(139, 92, 246, 0.15) 0%, transparent 50%), radial-gradient(circle at 50% 50%, rgba(14, 165, 233, 0.08) 0%, transparent 50%)",
          }}
        />

        <div className="container-page relative py-16 sm:py-24 lg:py-32">
          <div className="mx-auto max-w-3xl text-center">
            {/* Badge */}
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-indigo-50 px-4 py-1.5 text-sm font-medium text-indigo-700 dark:border-indigo-800 dark:bg-indigo-950 dark:text-indigo-300">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-green-400 opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-green-500" />
              </span>
              AI 引擎已就绪
            </div>

            {/* Title */}
            <h1 className="text-4xl font-extrabold tracking-tight text-slate-900 dark:text-white sm:text-5xl lg:text-6xl">
              <span className="block">🎓</span>
              <span className="mt-4 block bg-gradient-to-r from-indigo-600 via-violet-600 to-purple-600 bg-clip-text text-transparent dark:from-indigo-400 dark:via-violet-400 dark:to-purple-400">
                应届生专属求职助手
              </span>
            </h1>

            {/* Subtitle */}
            <p className="mt-6 text-lg leading-relaxed text-slate-600 dark:text-slate-400 sm:text-xl">
              AI 驱动的智能求职平台
              <br className="sm:hidden" />
              <span className="text-slate-400 dark:text-slate-500">
                {" "}
                — 从岗位发现到面试通关，全程 AI 助你拿下心仪 Offer
              </span>
            </p>

            {/* CTA */}
            <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
              <Link
                href="/register"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-8 py-3.5 text-base font-semibold text-white shadow-lg shadow-indigo-500/25 transition-all duration-300 hover:from-indigo-500 hover:to-violet-500 hover:shadow-xl hover:shadow-indigo-500/30 hover:-translate-y-0.5 active:translate-y-0 dark:shadow-indigo-700/30"
              >
                开始使用
                <ArrowRight className="h-5 w-5" />
              </Link>
              <Link
                href="#features"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white/80 px-8 py-3.5 text-base font-semibold text-slate-700 backdrop-blur transition-all duration-300 hover:border-slate-300 hover:bg-white dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-300 dark:hover:border-slate-600 dark:hover:bg-slate-800"
              >
                了解更多
              </Link>
            </div>
          </div>
        </div>

        {/* Bottom wave divider */}
        <div className="absolute bottom-0 left-0 right-0 h-16 bg-gradient-to-t from-white to-transparent dark:from-slate-950" />
      </section>

      {/* ================================================================
          Features Section
          ================================================================ */}
      <section id="features" className="relative bg-white py-16 dark:bg-slate-950 sm:py-24">
        <div className="container-page">
          {/* Section header */}
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-4xl">
              智能求职，一步到位
            </h2>
            <p className="mt-4 text-lg text-slate-600 dark:text-slate-400">
              覆盖求职全流程，AI 赋能每一个关键环节
            </p>
          </div>

          {/* Feature cards grid — 3 columns on desktop, 2 on tablet, 1 on mobile */}
          <div className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {features.map((feature, index) => {
              const Icon = feature.icon;

              return (
                <div
                  key={feature.title}
                  className={cn(
                    "group relative overflow-hidden rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition-all duration-300",
                    "hover:shadow-lg hover:shadow-slate-200/50 hover:-translate-y-1",
                    "dark:border-slate-800 dark:bg-slate-900 dark:hover:shadow-slate-900/50",
                  )}
                  style={{ animationDelay: `${index * 80}ms` }}
                >
                  {/* Gradient accent on hover */}
                  <div
                    className={cn(
                      "absolute inset-0 bg-gradient-to-br opacity-0 transition-opacity duration-300 group-hover:opacity-100",
                      feature.gradient,
                    )}
                  />

                  {/* Content */}
                  <div className="relative">
                    {/* Icon */}
                    <div
                      className={cn(
                        "mb-4 flex h-12 w-12 items-center justify-center rounded-xl transition-transform duration-300 group-hover:scale-110",
                        feature.iconBg,
                        feature.iconColor,
                      )}
                    >
                      <Icon className="h-6 w-6" />
                    </div>

                    {/* Emoji + title */}
                    <h3 className="flex items-center gap-2 text-lg font-semibold text-slate-900 dark:text-white">
                      <span>{feature.emoji}</span>
                      <span>{feature.title}</span>
                    </h3>

                    {/* Description */}
                    <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                      {feature.description}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Bottom CTA */}
          <div className="mt-16 text-center">
            <p className="text-sm text-slate-500 dark:text-slate-500">
              已有 10,000+ 应届生通过本平台找到心仪工作
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}

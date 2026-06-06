// ============================================================================
// Analysis Utility Functions — dimension scoring, relative time, score colors
// ============================================================================

/** Shape of the analysis object consumed by dimension-score estimators. */
export interface AnalysisInput {
  competitive_advantages: string[]
  disadvantages: string[]
  match_score: number
  improvement_suggestions: Array<{ aspect: string; priority: string }>
}

/** A single dimension score entry. */
export interface DimensionScore {
  name: string
  score: number
  maxScore: number
}

// ---- Dimension Identifiers -------------------------------------------------

const DIMENSION_KEYS = [
  "技能匹配",
  "经验匹配",
  "学历匹配",
  "综合素质",
  "发展潜力",
] as const

// ---- Helpers ---------------------------------------------------------------

/** Check whether any disadvantage mentions experience-related terms. */
function hasExperienceGap(disadvantages: string[]): boolean {
  const expTerms = /经验|年限|经历|年资|资历/i
  return disadvantages.some((d) => expTerms.test(d))
}

/** Check whether any improvement suggestion touches on education. */
function hasEducationSuggestion(
  suggestions: AnalysisInput["improvement_suggestions"],
): boolean {
  const eduTerms = /学历|学位|教育|专业|学校|院校/i
  return suggestions.some((s) => eduTerms.test(s.aspect))
}

/**
 * Distribute a base score across five dimensions with controlled variation.
 *
 * Strategy:
 *  - Start from `match_score` as the target average.
 *  - Apply per-dimension modifiers driven by the analysis data (keywords in
 *    advantages / disadvantages / suggestions).
 *  - Clamp every dimension to [0, 100] and round to integers.
 */
function distributeScores(
  matchScore: number,
  modifiers: number[],
): number[] {
  const raw = modifiers.map((m) => matchScore + m)
  // Pull extremes toward the mean so the average stays close to matchScore.
  const avg = raw.reduce((a, b) => a + b, 0) / raw.length
  const drift = avg - matchScore

  // If the modifier-driven average drifted too far, nudge each dimension back.
  const adjusted = raw.map((v) => {
    let corrected = v - drift * 0.5 // damped correction
    corrected = Math.round(corrected)
    return Math.max(0, Math.min(100, corrected))
  })

  return adjusted
}

// ---- Public API ------------------------------------------------------------

/**
 * Generate estimated dimension scores from an analysis result.
 *
 * The five dimensions are:
 * 1. 技能匹配 — driven by match_score and advantage keyword richness
 * 2. 经验匹配 — penalised when disadvantages mention experience gaps
 * 3. 学历匹配 — boosted when improvement suggestions touch on education
 * 4. 综合素质 — overall match_score adjusted by the number of advantages
 * 5. 发展潜力 — lifted by the volume of improvement suggestions
 *
 * The average of the five scores is kept close to the overall `match_score`
 * while still reflecting the nuanced signals in the analysis data.
 */
export function estimateDimensionScores(analysis: AnalysisInput): DimensionScore[] {
  const { competitive_advantages, disadvantages, match_score, improvement_suggestions } =
    analysis

  const advCount = competitive_advantages.length
  const suggCount = improvement_suggestions.length

  // Base modifiers per dimension (will be fine-tuned below).
  const modifiers: number[] = []

  // 1. 技能匹配
  //    More advantages → higher skill alignment.  Rich keyword list also helps.
  const skillBoost = Math.min(advCount * 3, 15)
  modifiers.push(skillBoost)

  // 2. 经验匹配
  //    If disadvantages mention experience gaps, apply a penalty.
  const expGap = hasExperienceGap(disadvantages) ? -12 : 2
  modifiers.push(expGap)

  // 3. 学历匹配
  //    If suggestions mention education, give a small lift.
  const eduBoost = hasEducationSuggestion(improvement_suggestions) ? 8 : -2
  modifiers.push(eduBoost)

  // 4. 综合素质
  //    Balanced by advantage count: many advantages → well-rounded.
  const generalBoost = advCount >= 3 ? 5 : advCount >= 1 ? 0 : -5
  modifiers.push(generalBoost)

  // 5. 发展潜力
  //    More improvement suggestions suggest room to grow.
  const growthBoost = Math.min(suggCount * 4, 12)
  modifiers.push(growthBoost)

  const scores = distributeScores(match_score, modifiers)

  return DIMENSION_KEYS.map((name, i) => ({
    name,
    score: scores[i],
    maxScore: 100,
  }))
}

/**
 * Format an ISO date string into a Chinese relative-time label.
 *
 * Examples:
 *   < 1 minute  → "刚刚"
 *   < 60 min    → "X分钟前"
 *   < 24 h      → "X小时前"
 *   < 7 d       → "X天前"
 *   otherwise   → "X周前"
 */
export function formatRelativeTime(dateStr: string): string {
  const now = Date.now()
  const then = new Date(dateStr).getTime()

  if (Number.isNaN(then)) {
    return "刚刚" // fallback for invalid date strings
  }

  const diffMs = now - then
  const seconds = Math.floor(diffMs / 1000)
  const minutes = Math.floor(seconds / 60)
  const hours = Math.floor(minutes / 60)
  const days = Math.floor(hours / 24)
  const weeks = Math.floor(days / 7)

  if (seconds < 60) return "刚刚"
  if (minutes < 60) return `${minutes}分钟前`
  if (hours < 24) return `${hours}小时前`
  if (days < 7) return `${days}天前`
  return `${weeks}周前`
}

/**
 * Return a Tailwind text color class for a 0-100 score.
 *
 *   < 40  → text-red-500    (low match)
 *   < 70  → text-amber-500  (moderate match)
 *   >= 70 → text-green-500  (good match)
 */
export function getScoreColor(score: number): string {
  if (score < 40) return "text-red-500"
  if (score < 70) return "text-amber-500"
  return "text-green-500"
}

/**
 * Return a Tailwind background color class for a gauge / ring element.
 *
 *   < 40  → bg-red-500
 *   < 70  → bg-amber-500
 *   >= 70 → bg-green-500
 */
export function getScoreBgColor(score: number): string {
  if (score < 40) return "bg-red-500"
  if (score < 70) return "bg-amber-500"
  return "bg-green-500"
}

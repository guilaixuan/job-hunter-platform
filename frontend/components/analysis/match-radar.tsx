"use client"

import { useMemo, useState, useEffect, useRef, useCallback } from "react"

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

export interface Dimension {
  /** Display name for the axis (e.g. "技能匹配") */
  name: string
  /** Current numeric score (0 – maxScore) */
  score: number
  /** Maximum possible score for this dimension */
  maxScore: number
}

export interface MatchRadarProps {
  /** 3-6 dimensions to chart */
  dimensions: Dimension[]
  /** SVG canvas width/height in px (default 300) */
  size?: number
  /** Accent colour for the data polygon and points (default indigo-500) */
  color?: string
}

/* ------------------------------------------------------------------ */
/*  Constants                                                          */
/* ------------------------------------------------------------------ */

const GRID_LEVELS = [0.33, 0.66, 1.0] as const
const LABEL_OFFSET = 38 // px beyond max radius for dimension names
const SCORE_OFFSET = 16 // px offset from data vertex for score number
const POINT_RADIUS = 4
const ANIM_DURATION = 600 // ms

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

/** Convert polar coords (angle in radians, 0 = right, clockwise) to cartesian. */
function polarToCartesian(
  cx: number,
  cy: number,
  r: number,
  angleRad: number,
): { x: number; y: number } {
  return {
    x: cx + r * Math.cos(angleRad),
    y: cy + r * Math.sin(angleRad),
  }
}

/** Clamp a value between 0 and 1. */
function clamp01(v: number): number {
  return Math.min(Math.max(v, 0), 1)
}

/** Ease-out cubic for smooth deceleration. */
function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3)
}

/* ------------------------------------------------------------------ */
/*  Component                                                          */
/* ------------------------------------------------------------------ */

export default function MatchRadar({
  dimensions,
  size = 300,
  color = "#6366f1",
}: MatchRadarProps) {
  /* ---- derived layout -------------------------------------------- */
  const n = Math.max(3, Math.min(dimensions.length, 6))
  const center = size / 2
  const radius = center - 60 // leave room for outer labels
  const angleStep = (2 * Math.PI) / n
  const startAngle = -Math.PI / 2 // first vertex at top

  /* ---- animated ratios (0..1) ------------------------------------ */
  const [animatedRatios, setAnimatedRatios] = useState<number[]>(() =>
    dimensions.slice(0, n).map(() => 0),
  )
  const animId = useRef(0)
  const prevScores = useRef<string>("")

  useEffect(() => {
    // Build a fingerprint so we only animate when scores actually change
    const fingerprint = dimensions
      .slice(0, n)
      .map((d) => `${d.score}/${d.maxScore}`)
      .join(",")
    if (fingerprint === prevScores.current) return
    prevScores.current = fingerprint

    const targets = dimensions
      .slice(0, n)
      .map((d) => clamp01(d.score / d.maxScore))
    const starts = [...animatedRatios]
    const t0 = performance.now()

    function frame(now: number) {
      const elapsed = now - t0
      const raw = Math.min(elapsed / ANIM_DURATION, 1)
      const eased = easeOutCubic(raw)
      setAnimatedRatios(starts.map((s, i) => s + (targets[i] - s) * eased))
      if (raw < 1) animId.current = requestAnimationFrame(frame)
    }

    cancelAnimationFrame(animId.current)
    animId.current = requestAnimationFrame(frame)
    return () => cancelAnimationFrame(animId.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dimensions, n])

  /* ---- geometry -------------------------------------------------- */
  const geo = useMemo(() => {
    const angles = Array.from({ length: n }, (_, i) => startAngle + i * angleStep)

    // grid polygons (33%, 66%, 100%)
    const gridPaths = GRID_LEVELS.map((level) =>
      angles
        .map((a) => polarToCartesian(center, center, radius * level, a))
        .map((p) => `${p.x},${p.y}`)
        .join(" "),
    )

    // data vertices
    const dataPoints = angles.map((a, i) =>
      polarToCartesian(center, center, radius * (animatedRatios[i] ?? 0), a),
    )

    // outer-ring vertices (100 %)
    const outerPoints = angles.map((a) =>
      polarToCartesian(center, center, radius, a),
    )

    // label anchor points (just beyond outer ring)
    const labelPoints = angles.map((a) =>
      polarToCartesian(center, center, radius + LABEL_OFFSET, a),
    )

    // axis lines from center to each outer vertex
    const axisPath = outerPoints
      .map((p) => `M ${center} ${center} L ${p.x} ${p.y}`)
      .join(" ")

    // closed data polygon path
    const dataPath =
      dataPoints
        .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`)
        .join(" ") + " Z"

    return { angles, gridPaths, dataPoints, outerPoints, labelPoints, axisPath, dataPath }
  }, [n, center, radius, startAngle, angleStep, animatedRatios])

  /* ---- label text-anchor heuristics ------------------------------ */
  const labelAnchor = useCallback(
    (i: number): { textAnchor: "start" | "middle" | "end"; dx: number; dy: number } => {
      const a = startAngle + i * angleStep
      const cos = Math.cos(a)
      const sin = Math.sin(a)

      if (Math.abs(cos) < 0.08) {
        // near vertical — center, nudge vertically
        return { textAnchor: "middle", dx: 0, dy: sin > 0 ? 5 : -5 }
      }
      if (cos > 0) return { textAnchor: "start", dx: 2, dy: 0 }
      return { textAnchor: "end", dx: -2, dy: 0 }
    },
    [startAngle, angleStep],
  )

  /* ---- gradient ID must be unique per instance ------------------- */
  const gradientId = useMemo(
    () => `radar-grad-${Math.random().toString(36).slice(2, 8)}`,
    [],
  )

  /* ---- guard: no dimensions -------------------------------------- */
  if (!dimensions || dimensions.length < 3) {
    return (
      <div
        className="flex items-center justify-center rounded-lg border border-dashed border-gray-300 bg-gray-50 text-gray-400 text-sm dark:border-gray-600 dark:bg-gray-800 dark:text-gray-500"
        style={{ width: size, height: size }}
      >
        需要至少 3 个维度
      </div>
    )
  }

  /* ---- render ---------------------------------------------------- */
  return (
    <div
      className="inline-flex items-center justify-center"
      style={{ width: size, height: size }}
      role="img"
      aria-label={`匹配度雷达图，共 ${n} 个维度`}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="overflow-visible"
        aria-hidden="true"
      >
        {/* ---- defs: radial gradient for data fill ---- */}
        <defs>
          <radialGradient id={gradientId} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={color} stopOpacity={0.35} />
            <stop offset="70%" stopColor={color} stopOpacity={0.12} />
            <stop offset="100%" stopColor={color} stopOpacity={0.04} />
          </radialGradient>
        </defs>

        {/* ---- grid polygons (33%, 66%, 100%) ---- */}
        {geo.gridPaths.map((pts, i) => (
          <polygon
            key={`grid-${i}`}
            points={pts}
            fill="none"
            stroke={i === 2 ? "#d1d5db" : "#e5e7eb"}
            strokeWidth={i === 2 ? 1.5 : 1}
            className="dark:[stroke:var(--grid-strong,#4b5563)] dark:[&:nth-child(odd)]:[stroke:var(--grid-weak,#374151)]"
            style={
              i === 2
                ? { stroke: "var(--grid-strong, #d1d5db)" }
                : { stroke: "var(--grid-weak, #e5e7eb)" }
            }
          />
        ))}

        {/* ---- axis lines ---- */}
        <path
          d={geo.axisPath}
          stroke="var(--grid-weak, #e5e7eb)"
          strokeWidth={0.5}
          fill="none"
        />

        {/* ---- percentage markers on top axis ---- */}
        {GRID_LEVELS.map((level, i) => {
          // place small label just to the right of the top axis
          const p = polarToCartesian(center, center, radius * level, startAngle)
          return i < GRID_LEVELS.length - 1 ? (
            <text
              key={`pct-${i}`}
              x={p.x + 6}
              y={p.y - 4}
              className="fill-gray-400 text-[10px] select-none dark:fill-gray-500"
            >
              {Math.round(level * 100)}%
            </text>
          ) : null
        })}

        {/* ---- data polygon fill ---- */}
        <polygon
          points={geo.dataPoints.map((p) => `${p.x},${p.y}`).join(" ")}
          fill={`url(#${gradientId})`}
          stroke={color}
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
          style={{ transition: "all 500ms ease-out" }}
        />

        {/* ---- data vertex circles ---- */}
        {geo.dataPoints.map((p, i) => (
          <circle
            key={`dot-${i}`}
            cx={p.x}
            cy={p.y}
            r={POINT_RADIUS}
            fill="#fff"
            stroke={color}
            strokeWidth={2}
            style={{ transition: "all 500ms ease-out" }}
          />
        ))}

        {/* ---- score numbers (near each vertex) ---- */}
        {geo.dataPoints.map((p, i) => {
          const a = startAngle + i * angleStep
          const sp = polarToCartesian(p.x, p.y, SCORE_OFFSET, a)
          return (
            <text
              key={`score-${i}`}
              x={sp.x}
              y={sp.y}
              textAnchor="middle"
              dominantBaseline="central"
              className="fill-gray-700 text-xs font-semibold select-none dark:fill-gray-200"
              fontSize={12}
              style={{ transition: "all 500ms ease-out" }}
            >
              {dimensions[i].score}
            </text>
          )
        })}

        {/* ---- dimension name labels (outer ring) ---- */}
        {geo.labelPoints.map((p, i) => {
          const { textAnchor, dx, dy } = labelAnchor(i)
          return (
            <text
              key={`label-${i}`}
              x={p.x + dx}
              y={p.y + dy}
              textAnchor={textAnchor}
              dominantBaseline="central"
              className="fill-gray-600 text-xs select-none dark:fill-gray-400"
              fontSize={12}
            >
              {dimensions[i].name}
            </text>
          )
        })}
      </svg>
    </div>
  )
}

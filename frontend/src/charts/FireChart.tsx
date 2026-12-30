import { useState, type MouseEvent } from 'react'

import { useTooltip } from '../components/Tooltip'
import type { Point } from '../lib/fire'
import { formatMonth, formatPercent, formatWholeMoney } from '../lib/format'
import { tickStep } from '../lib/ticks'

const W = 1000
const H = 320
const LEFT = 90
const RIGHT = 24
const TOP = 26
const BOTTOM = 30
const PLOT = H - TOP - BOTTOM

const day = (iso: string) => Date.parse(iso) / 86_400_000

function yearTicks(from: string, to: string): string[] {
  const [first, last] = [Number(from.slice(0, 4)) + 1, Number(to.slice(0, 4))]
  const step = [1, 2, 5, 10].find((s) => (last - first) / s <= 9) ?? 20
  const out: string[] = []
  for (let y = Math.ceil(first / step) * step; y <= last; y += step) out.push(`${y}-01-01`)
  return out
}

interface Props {
  history: Point[]
  /** Starts on the last point of the history. */
  projection: Point[]
  target: number
}

/** Investments so far (solid), where they are heading (dashed), and the FIRE number. */
export function FireChart({ history, projection, target }: Props) {
  const tooltip = useTooltip()
  const [active, setActive] = useState<Point | null>(null)
  const now = history[history.length - 1]
  const end = projection[projection.length - 1]
  const from = history[0].date
  const to = end.date
  const max = Math.max(target, end.amount, ...history.map((p) => p.amount), 1)
  const step = tickStep(max)
  const top = Math.ceil(max / step) * step
  const span = Math.max(day(to) - day(from), 1)
  const x = (iso: string) => LEFT + ((day(iso) - day(from)) / span) * (W - LEFT - RIGHT)
  const y = (amount: number) => TOP + PLOT * (1 - amount / top)
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step)
  const path = (points: Point[]) => points.map((p, i) => `${i ? 'L' : 'M'}${x(p.date)},${y(p.amount)}`).join(' ')
  const stops = [...history, ...projection.slice(1)]

  const onMove = (e: MouseEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const at = LEFT + ((e.clientX - box.left) / box.width) * (W - LEFT - RIGHT)
    const p = stops.reduce((best, s) => (Math.abs(x(s.date) - at) < Math.abs(x(best.date) - at) ? s : best))
    setActive(p)
    tooltip.show(
      e,
      <>
        <strong>{formatMonth(p.date)}</strong>
        <div>{p.date > now.date ? 'Projected' : 'Invested'} {formatWholeMoney(p.amount)}</div>
        <div>{formatPercent(p.amount / target)} of your FIRE number</div>
      </>,
    )
  }

  return (
    <div className="viz-frame">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="lines"
        role="img"
        aria-label={`Investments from ${formatMonth(from)}: ${formatWholeMoney(now.amount)} now, projected ${formatWholeMoney(end.amount)} by ${formatMonth(to)}. FIRE number ${formatWholeMoney(target)}.`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(t)} y2={y(t)} className={t === 0 ? 'axis' : 'gridline'} />
            <text x={LEFT - 10} y={y(t)} dy="0.35em" textAnchor="end" className="tick">{formatWholeMoney(t)}</text>
          </g>
        ))}
        {yearTicks(from, to).map((d) => (
          <text key={d} x={x(d)} y={H - 8} textAnchor="middle" className="tick">{d.slice(0, 4)}</text>
        ))}
        <line x1={LEFT} x2={W - RIGHT} y1={y(target)} y2={y(target)} className="target-line" />
        <text x={LEFT + 8} y={y(target) - 8} className="end-label">FIRE number {formatWholeMoney(target)}</text>
        <path d={path(projection)} className="value-line projected" />
        <path d={path(history)} className="value-line" />
        <circle cx={x(now.date)} cy={y(now.amount)} r={5} className="value-dot" />
        {active && (
          <>
            <line x1={x(active.date)} x2={x(active.date)} y1={TOP} y2={TOP + PLOT} className="crosshair" />
            <circle cx={x(active.date)} cy={y(active.amount)} r={5} className="value-dot" />
          </>
        )}
        <rect
          x={LEFT} y={TOP} width={W - LEFT - RIGHT} height={PLOT} fill="transparent"
          onMouseMove={onMove}
          onMouseLeave={() => { setActive(null); tooltip.hide() }}
        />
      </svg>
      {tooltip.node}
    </div>
  )
}

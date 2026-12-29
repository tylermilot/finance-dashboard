import { useId } from 'react'

import type { EarningsPeriod } from '../api/types'
import { useTooltip } from '../components/Tooltip'
import { formatMoney, formatPercent, formatWholeMoney, monthName, periodName } from '../lib/format'

const W = 1000
const H = 320
const LEFT = 64
const TOP = 24 // room for the totals above the bars
const BOTTOM = 42
const PLOT = H - TOP - BOTTOM
const SEGMENT_GAP = 2

const SERIES = [
  { key: 'regular', name: 'Regular pay', color: 'var(--series-1)' },
  { key: 'bonus', name: 'Bonus', color: 'var(--series-2)' },
  { key: 'employer_match', name: 'Employer 401(k) match', color: 'var(--series-3)' },
] as const

function earned(p: EarningsPeriod): number {
  return p.gross + p.employer_match
}

/** A round step (1, 2 or 5 times a power of ten) giving about four gridlines. */
function tickStep(max: number): number {
  const rough = max / 4
  const power = 10 ** Math.floor(Math.log10(rough))
  return ([1, 2, 5, 10].find((m) => m * power >= rough) ?? 10) * power
}

/** A bar segment with rounded top corners when it is the top of its stack. */
function segmentPath(x: number, y: number, w: number, h: number, rounded: boolean): string {
  const r = rounded ? Math.min(4, h) : 0
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`
}

/** Money earned per period, stacked by kind, with a line marking take-home pay. */
export function EarningsChart({ periods }: { periods: EarningsPeriod[] }) {
  const tooltip = useTooltip()
  const hatch = useId()
  const max = Math.max(...periods.map(earned))
  const step = tickStep(max)
  const top = Math.ceil(max / step) * step
  const y = (amount: number) => TOP + PLOT * (1 - amount / top)
  const slot = (W - LEFT) / periods.length
  const barW = Math.min(slot * 0.55, 48)
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step)
  const yearly = periods[0].month === null
  const used = SERIES.filter((s) => periods.some((p) => p[s.key] > 0))
  const anyEstimate = periods.some((p) => p.estimated > 0)

  const tip = (p: EarningsPeriod) => (
    <>
      <strong>{p.month === null ? p.year : `${monthName(p.month)} ${p.year}`}</strong>
      {used.filter((s) => p[s.key] > 0).map((s) => (
        <div key={s.key}>
          <span className="swatch" style={{ background: s.color }} /> {s.name} {formatMoney(p[s.key])}
        </div>
      ))}
      <div>
        Take-home {formatMoney(p.take_home)} ({formatPercent(p.gross > 0 ? p.take_home / p.gross : 0)} of gross pay)
      </div>
      {p.from_w2 > 0 && (
        <div className="muted">{p.month === null ? 'From your W-2' : 'W-2 total, split by paycheck deposits'}</div>
      )}
      {p.estimated > 0 && <div className="muted">Includes {formatMoney(p.estimated)} estimated from salary</div>}
    </>
  )

  return (
    <div className="viz-frame">
      <ul className="chart-key">
        {used.map((s) => (
          <li key={s.key}>
            <span className="swatch" style={{ background: s.color }} /> {s.name}
          </li>
        ))}
        <li>
          <span className="line-key" /> Take-home pay
        </li>
        {anyEstimate && (
          <li>
            <span className="hatch-key" /> Estimated from salary
          </li>
        )}
      </ul>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="bars"
        role="img"
        aria-label={`Money earned: ${periods.map((p) => `${periodName(p)} ${formatWholeMoney(earned(p))}`).join(', ')}. The table view lists every amount.`}
      >
        <defs>
          <pattern id={hatch} width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="8" className="hatch-line" />
          </pattern>
        </defs>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={W} y1={y(t)} y2={y(t)} className={t === 0 ? 'axis' : 'gridline'} />
            <text x={LEFT - 10} y={y(t)} dy="0.35em" textAnchor="end" className="tick">
              {formatWholeMoney(t)}
            </text>
          </g>
        ))}
        {periods.map((p, i) => {
          const x = LEFT + slot * i + (slot - barW) / 2
          const parts = SERIES.filter((s) => p[s.key] > 0)
          let base = 0
          const segments = parts.map((s, n) => {
            const from = base
            base += p[s.key]
            const gap = n > 0 ? SEGMENT_GAP : 0
            return { ...s, y: y(base), h: Math.max(y(from) - y(base) - gap, 1), last: n === parts.length - 1 }
          })
          return (
            <g key={periodName(p)}>
              {segments.map((s) => (
                <path key={s.key} d={segmentPath(x, s.y, barW, s.h, s.last)} fill={s.color} />
              ))}
              {p.estimated > 0 && (
                <rect x={x} y={y(p.estimated)} width={barW} height={y(0) - y(p.estimated)} fill={`url(#${hatch})`} />
              )}
              {p.take_home > 0 && (
                <>
                  <line x1={x - 7} x2={x + barW + 7} y1={y(p.take_home)} y2={y(p.take_home)} className="marker-ring" />
                  <line x1={x - 6} x2={x + barW + 6} y1={y(p.take_home)} y2={y(p.take_home)} className="marker" />
                </>
              )}
              {yearly && earned(p) > 0 && (
                <text x={x + barW / 2} y={y(earned(p)) - 8} textAnchor="middle" className="bar-total">
                  {formatWholeMoney(earned(p))}
                </text>
              )}
              <text x={x + barW / 2} y={H - BOTTOM + 20} textAnchor="middle" className="tick">
                {periodName(p)}
              </text>
              <rect
                x={LEFT + slot * i}
                y={TOP}
                width={slot}
                height={PLOT}
                className="hit"
                onMouseMove={(e) => earned(p) > 0 && tooltip.show(e, tip(p))}
                onMouseLeave={tooltip.hide}
              />
            </g>
          )
        })}
      </svg>
      {tooltip.node}
    </div>
  )
}

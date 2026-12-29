import { useState, type MouseEvent } from 'react'

import type { InvestmentPoint } from '../api/types'
import { useTooltip } from '../components/Tooltip'
import { formatChange, formatDate, formatMoney, formatWholeMoney, monthName } from '../lib/format'
import { tickStep } from '../lib/ticks'

const W = 500
const H = 230
const LEFT = 58
const RIGHT = 8
const TOP = 10
const BOTTOM = 28
const PLOT = H - TOP - BOTTOM

const day = (iso: string) => Date.parse(iso) / 86_400_000

interface Props {
  name: string
  points: InvestmentPoint[]
  /** Shared by every chart in the panel, so their heights and dates compare. */
  max: number
  from: string
  to: string
}

/** One account's value over time against the money put in. */
export function InvestmentChart({ name, points, max, from, to }: Props) {
  const tooltip = useTooltip()
  const [active, setActive] = useState<number | null>(null)
  const step = tickStep(max)
  const top = Math.ceil(max / step) * step
  const start = day(from)
  const span = Math.max(day(to) - start, 1)
  const x = (iso: string) => LEFT + ((day(iso) - start) / span) * (W - LEFT - RIGHT)
  const y = (amount: number) => TOP + PLOT * (1 - amount / top)
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step)

  const value = points.map((p, i) => `${i ? 'L' : 'M'}${x(p.date)},${y(p.value)}`).join(' ')
  // Money goes in on one day, so this line moves in steps.
  const putIn = points.map((p, i) => (i ? `H${x(p.date)} V${y(p.put_in)}` : `M${x(p.date)},${y(p.put_in)}`)).join(' ')

  const years: string[] = []
  for (let year = Number(from.slice(0, 4)) + 1; `${year}-01-01` <= to; year++) years.push(`${year}-01-01`)

  const onMove = (e: MouseEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const at = LEFT + ((e.clientX - box.left) / box.width) * (W - LEFT - RIGHT)
    const nearest = points.reduce((best, p, i) => (Math.abs(x(p.date) - at) < Math.abs(x(points[best].date) - at) ? i : best), 0)
    const p = points[nearest]
    setActive(nearest)
    tooltip.show(
      e,
      <>
        <strong>{formatDate(p.date)}</strong>
        <div><span className="line-key value-key" /> Worth {formatMoney(p.value)}</div>
        <div><span className="line-key put-in-key" /> Put in {formatMoney(p.put_in)}</div>
        <div>Gain {formatChange(p.value - p.put_in)}</div>
      </>,
    )
  }
  const last = points[points.length - 1]
  const shown = active === null ? null : points[active]

  return (
    <div className="viz-frame">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="lines"
        role="img"
        aria-label={`${name} from ${formatDate(points[0].date)} to ${formatDate(last.date)}: worth ${formatWholeMoney(last.value)}, ${formatWholeMoney(last.put_in)} put in.`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(t)} y2={y(t)} className={t === 0 ? 'axis' : 'gridline'} />
            <text x={LEFT - 8} y={y(t)} dy="0.35em" textAnchor="end" className="tick">{formatWholeMoney(t)}</text>
          </g>
        ))}
        {years.map((d) => (
          <text key={d} x={x(d)} y={H - 8} textAnchor="middle" className="tick">{`${monthName(1)} ${d.slice(0, 4)}`}</text>
        ))}
        <path d={putIn} className="put-in-line" />
        <path d={value} className="value-line" />
        {shown && (
          <>
            <line x1={x(shown.date)} x2={x(shown.date)} y1={TOP} y2={TOP + PLOT} className="crosshair" />
            <circle cx={x(shown.date)} cy={y(shown.put_in)} r={4} className="put-in-dot" />
            <circle cx={x(shown.date)} cy={y(shown.value)} r={4} className="value-dot" />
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
